"""Persistent per-worker XMage processes (P4 + P5): one server, one spectator, one bridge per seat name.

The original runner starts a spectator and four bridge JVMs for every game and a server every
`games_per_server` games. A `WorkerSession` starts them once and reuses them, using mage-bench's own
multi-game support:

- the spectator runs with `-Dxmage.observer.keepAlive=true` and creates one table per JSON line on
  its stdin (`ObserverMageFrame.handleKeepAliveCommand`), writing that game's privileged logs into the
  game directory named in the command; its health server answers `/wait-for-ready` (table id) and
  `/wait-for-game-end` as long polls, so nothing polls log files;
- each bridge runs with `-Dxmage.bridge.keepAlive=true` and joins the next table through the MCP tool
  `join_table` (`BridgeCallbackHandler.joinNextTable`), which builds a fresh callback handler (no
  game state carries over) and loads the deck for that game.

The Python side creates a new `Player` per game (fresh agent memory) and a new `SeatController`, so
decision numbering and recordings are per game exactly as before. A session is torn down and replaced
after any failed game, after `perf.session_max_games` games, or when the server's resident memory passes
`perf.session_max_server_rss_mb`.
"""

from __future__ import annotations

import json
import os
import shutil
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

from .bridge import BridgeClient
from .config import LabConfig, SeatConfig
from .engine import (JVM_OPENS, MAIN_CLASSES, PORT_TRIES, REPO_ROOT, SPECTATOR_USER, USERNAME_MAX, Engine, EngineError,
                     PortError, PortWatch, ProcessGroup, bridge_port_base, client_dir, drop_seeds, free_port, health_port_base,
                     release_client_dirs, release_ports, start_bridge, start_multi_bridge, wait_for)
from .runner import Server, make_server, perf_jvm_flags


def _post_json(url: str, body: dict[str, Any], timeout: float) -> dict[str, Any]:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


class WorkerSession:
    def __init__(self, cfg: LabConfig, engine: Engine, run_dir: Path, wid: int, log=print):
        self.cfg = cfg
        self.engine = engine
        self.run_dir = run_dir
        self.wid = wid
        self.log = log
        self.server: Server | None = None
        self.group = ProcessGroup()
        # the shard (sim.shard_of) and process id keep parallel shards' sessions apart (gate run csi-dev40e: two
        # shards' worker 0 started in the same second and shared one directory)
        shard = (os.environ.get("COMMANDER_LAB_SHARD") or "").replace("/", "of")
        self.dir = run_dir / f"session-w{wid}{'-s' + shard if shard else ''}-{os.getpid()}-{int(time.time())}"
        self.health_port = 0
        self._ports: list[int] = []        # claimed for the seats and the spectator; given back by stop()
        self.spectator = None
        self.clients: dict[str, BridgeClient] = {}
        self.games = 0
        self.start_s: float | None = None
        self.unreported_start_s: float | None = None
        self.broken = False
        self._port_watch: PortWatch | None = None

    # ------------------------------------------------------------------ lifecycle
    def start(self, seat_names: list[str]) -> "WorkerSession":
        t0 = time.monotonic()
        perf = self.cfg.perf
        self.dir.mkdir(parents=True, exist_ok=True)
        if perf.one_process:
            return self._start_node(seat_names, t0)
        self.server = make_server(self.cfg, self.engine, self.run_dir).start()
        ports: dict[str, int] = {}
        if perf.reuse_seats:
            # neutral logins: each table is joined under the names of its game (engine patch 0032), so any four decks can use
            # this session. Without it a round of many decks started a new engine for every game.
            seat_names = [f"Seat{i + 1}" for i in range(len(seat_names))]
        for name in seat_names:
            mcp_port = self._claim_port(bridge_port_base(self.server.port))
            ports[name] = mcp_port
            if not perf.shared_bridge_jvm:
                start_bridge(self.engine, self.group, self.server.port, name, deck=Path(""), mcp_port=mcp_port,
                             seat_dir=self.dir / f"bridge-{name}", heap_mb=perf.bridge_heap_mb,
                             max_interactions_per_turn=self.cfg.game.bridge_max_interactions_per_turn,
                             host=self.server.host,
                             extra_jvm=perf_jvm_flags(perf) + ["-Dxmage.bridge.keepAlive=true"],
                             bridge_log=perf.recording == "full")
            self.clients[name] = BridgeClient(mcp_port, keepalive=perf.http_keepalive)
        if perf.shared_bridge_jvm:
            start_multi_bridge(self.engine, self.group, self.server.port, ports, self.dir / "bridges",
                               heap_mb=perf.shared_bridge_heap_mb,
                               max_interactions_per_turn=self.cfg.game.bridge_max_interactions_per_turn,
                               host=self.server.host, extra_jvm=perf_jvm_flags(perf))
        self._start_spectator()          # waits until it is ready; the bridges load their card data meanwhile
        return self._await_seats(t0)

    def _start_node(self, seat_names: list[str], t0: float) -> "WorkerSession":
        """Everything in one JVM (LabNode). The spectator's commands go to the server process, whose log is everybody's."""
        perf = self.cfg.perf
        if perf.reuse_seats:
            seat_names = [f"Seat{i + 1}" for i in range(len(seat_names))]

        def node(server: Server) -> dict[str, Any]:
            ports = {name: self._claim_port(bridge_port_base(server.port)) for name in seat_names}
            self.clients = {name: BridgeClient(p, keepalive=perf.http_keepalive) for name, p in ports.items()}
            jvm, env = self._spectator_setup(server)
            jvm += ["-Dxmage.lab.tablePollMs=100",        # a new table is seen at once, not after 2 s + 1 s (engine patch 0033)
                    f"-Dxmage.bridge.errorlogDir={self.dir}",
                    f"-Dxmage.bridge.maxInteractionsPerTurn={self.cfg.game.bridge_max_interactions_per_turn}"]
            return {"jvm": jvm, "env": env, "args": ["--server", server.host, "--port", str(server.port),
                                                    *(a for name, p in ports.items() for a in ("--seat", f"{name}={p}"))]}

        self.server = make_server(self.cfg, self.engine, self.run_dir)
        self.server.start(node)
        self.spectator = self.server.group.procs["server"]
        self._await_spectator(self.server.dir / "server.log")
        return self._await_seats(t0)

    def _await_seats(self, t0: float) -> "WorkerSession":
        errors: list[BaseException] = []
        threads = []

        def ready(client: BridgeClient) -> None:
            try:
                client.wait_ready(240)
            except BaseException as exc:  # noqa: BLE001 - reported below
                errors.append(exc)

        for c in self.clients.values():
            t = threading.Thread(target=ready, args=(c,), daemon=True)
            t.start()
            threads.append(t)
        for t in threads:
            t.join()
        if errors:
            raise EngineError(f"bridge start failed: {errors[0]}")
        self.start_s = self.unreported_start_s = round(time.monotonic() - t0, 3)
        self.log(f"worker {self.wid}: session ready in {self.start_s:.1f}s (server, spectator, "
                 f"{len(self.clients)} bridges)")
        return self

    def _spectator_setup(self, server: Server) -> tuple[list[str], dict[str, str]]:
        """The system properties and the environment of the spectator at this server."""
        port = server.port
        self.health_port = self._claim_port(health_port_base(port))
        port_file = self.dir / "spectator-health-port.txt"
        user = f"{SPECTATOR_USER}{port % 1000}_{int(time.time()) % 10000}"[:USERNAME_MAX]
        jvm = ["-Dxmage.aiPuppeteer.autoConnect=true", "-Dxmage.aiPuppeteer.disableWhatsNew=true",
               f"-Dxmage.aiPuppeteer.server={server.host}", f"-Dxmage.aiPuppeteer.port={port}",
               f"-Dxmage.aiPuppeteer.user={user}", "-Dxmage.aiPuppeteer.password=",
               "-Dxmage.observer.keepAlive=true", f"-Dxmage.observer.healthPort={self.health_port}",
               f"-Dxmage.observer.healthPortFile={port_file}",
               f"-Dxmage.observer.gameDir={self.dir}", "-Dxmage.observer.noWindow=true",
               "-Djava.util.prefs.PreferencesFactory=commanderlab.MemoryPreferencesFactory"]
        env = {"XMAGE_AI_PUPPETEER_USER": user, "XMAGE_AI_PUPPETEER_PASSWORD": "",
               "XMAGE_AI_PUPPETEER_SERVER": server.host, "XMAGE_AI_PUPPETEER_PORT": str(port),
               "XMAGE_AI_PUPPETEER_DISABLE_WHATS_NEW": "1"}
        return jvm, env

    def _start_spectator(self) -> None:
        perf = self.cfg.perf
        own, env = self._spectator_setup(self.server)
        jvm = [JVM_OPENS, f"-Xmx{perf.spectator_heap_mb}m", *perf_jvm_flags(perf), *own]
        tools = REPO_ROOT / "engine-tools" / "target" / "classes"
        cp = str(tools) + os.pathsep + self.engine.classpath("Mage.Client.Observer")
        args = [str(self.engine.java), *jvm, "-cp", cp, MAIN_CLASSES["Mage.Client.Observer"]]
        log = self.dir / "spectator.log"
        self.spectator = self.group.start("spectator", args, client_dir(self.engine, self.dir, "Mage.Client.Observer", "spectator"), log, env, stdin_pipe=True)
        self._await_spectator(log)

    def _await_spectator(self, log: Path) -> None:
        perf = self.cfg.perf
        port_file = self.dir / "spectator-health-port.txt"
        self._port_watch = PortWatch(log)
        wait_for(lambda: port_file.exists() and port_file.read_text().strip().isdigit(), 300,
                 "spectator health server", self.spectator, log, interval=perf.ready_poll_s)
        self.health_port = int(port_file.read_text().strip())
        with urllib.request.urlopen(f"http://127.0.0.1:{self.health_port}/wait-for-commands?timeout=300",
                                    timeout=310) as resp:
            res = json.loads(resp.read().decode("utf-8"))
        if res.get("status") != "ready":
            raise EngineError(f"spectator not ready for commands: {res}")

    def alive(self) -> bool:
        if self.broken or self.server is None or not self.server.alive():
            return False
        procs = self.group.procs
        return all(p.poll() is None for p in procs.values())

    def server_rss_mb(self) -> float | None:
        try:
            import psutil

            p = self.server.group.procs.get("server") if self.server else None
            return psutil.Process(p.pid).memory_info().rss / 2**20 if p else None
        except Exception:  # noqa: BLE001 - psutil is optional
            return None

    def _claim_port(self, start: int) -> int:
        self._ports.append(free_port(start))
        return self._ports[-1]

    def stop(self) -> None:
        # a session that ends well leaves no client folders behind; after a failure they stay for the diagnosis
        ended_well = self.start_s is not None and not self.broken and all(p.poll() is None for p in self.group.procs.values())
        self.group.stop_all()
        if self.server:
            self.server.stop()
        while self._ports:                     # round tr-w02n: a worker had used up its 500 after 125 sessions, and 34 games never began
            release_ports(self._ports.pop())
        if self.start_s is None:
            drop_seeds(self.dir)
        release_client_dirs(self.dir, ended_well)

    # ------------------------------------------------------------------ per game
    def begin_game(self, game_dir: Path, seats: list[SeatConfig], players_config: dict[str, Any],
                   timeout: float = 300) -> tuple[str, dict[int, BridgeClient]]:
        """Create the table, join every bridge seat, and return (table id, seat index -> client)."""
        privileged = game_dir / "privileged"
        privileged.mkdir(parents=True, exist_ok=True)
        cmd = {"gameDir": str(privileged), "playersConfig": players_config, "winsNeeded": 1}
        for attempt in range(1, PORT_TRIES + 1):
            try:
                res = self._create_table(cmd, privileged, timeout)
                break
            except PortError as exc:
                if attempt == PORT_TRIES or self.cfg.perf.one_process:
                    raise
                self.log(f"worker {self.wid}: {exc}; starting the spectator again ({attempt + 1}/{PORT_TRIES})")
                self._restart_spectator(attempt)
        if not res.get("ready") or not res.get("tableId"):
            raise EngineError(f"spectator did not create a table: {res}")
        table_id = res["tableId"]
        clients: dict[int, BridgeClient] = {}
        errors: list[str] = []

        def join(i: int, seat: SeatConfig) -> None:
            client = clients[i]
            args = {"deck_path": str(seat.deck), "table_id": table_id}
            if self.cfg.perf.reuse_seats:
                args["seat_name"] = seat.name
            try:
                out = client.call("join_table", args, timeout=timeout)
            except Exception as exc:  # noqa: BLE001 - a seat that did not join fails the game
                errors.append(f"{seat.name}: {type(exc).__name__}: {exc}")
                return
            if not out.get("joined"):
                errors.append(f"{seat.name}: {out}")

        threads = []
        for i, seat in enumerate(seats):
            if seat.type == "native":      # it sits in the engine: its name's client would take another player's seat
                continue
            login = f"Seat{i + 1}" if self.cfg.perf.reuse_seats else seat.name
            if login in self.clients:
                clients[i] = self.clients[login]
                clients[i].reset_stats()
                t = threading.Thread(target=join, args=(i, seat), daemon=True)
                t.start()
                threads.append(t)
        for t in threads:
            t.join(timeout + 30)
        if errors or any(t.is_alive() for t in threads):
            raise EngineError(f"join_table failed: {errors or 'timed out'}")
        self.games += 1
        return table_id, clients

    def _create_table(self, cmd: dict[str, Any], privileged: Path, timeout: float) -> dict[str, Any]:
        """Send the create command and wait for the table, watching the log: a spectator that got no callback port
        never answers, and the wait would last the whole timeout."""
        assert self.spectator is not None and self.spectator.stdin is not None
        self.spectator.stdin.write((json.dumps(cmd, separators=(",", ":")) + "\n").encode("utf-8"))
        self.spectator.stdin.flush()
        answer: dict[str, Any] = {}

        def ask() -> None:
            try:
                answer["res"] = _post_json(f"http://127.0.0.1:{self.health_port}/wait-for-ready",
                                           {"gameDir": str(privileged), "timeout": int(timeout)}, timeout + 10)
            except BaseException as exc:  # noqa: BLE001 - raised below, in the caller's thread
                answer["error"] = exc

        t = threading.Thread(target=ask, daemon=True)
        t.start()
        while t.is_alive():
            t.join(0.2)
            if self._port_watch is not None and not answer.get("res", {}).get("tableId"):
                self._port_watch.check()
        if "error" in answer:
            raise answer["error"]
        return answer["res"]

    def _restart_spectator(self, attempt: int) -> None:
        self.group.stop("spectator", grace=3.0)
        log = self.dir / "spectator.log"
        if log.exists():
            shutil.copyfile(log, self.dir / f"spectator-port-refused-{attempt}.log")
        (self.dir / "spectator-health-port.txt").unlink(missing_ok=True)
        self._start_spectator()

    def wait_game_end(self, game_dir: Path, timeout: float = 30) -> None:
        try:
            _post_json(f"http://127.0.0.1:{self.health_port}/wait-for-game-end",
                       {"gameDir": str(game_dir / "privileged"), "timeout": int(timeout)}, timeout + 10)
        except Exception:  # noqa: BLE001 - logs are complete enough; outcome parsing reports gaps
            pass
