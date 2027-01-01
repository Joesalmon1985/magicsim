"""Run one Commander game: server (optional reuse), spectator, bridges, seat controllers.

Outcome metadata (winner, elimination order) is read from the spectator's
privileged log after the fact. That is game-result bookkeeping, never player input.
"""

from __future__ import annotations

import functools
import json
import os
import re
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from . import __version__
from .bridge import BridgeClient
from .config import BRIDGE_TYPES, LabConfig, PerfConfig, SeatConfig
from .decks import Deck, parse_decklist
from .engine import (PORT_TRIES, REPO_ROOT, Engine, EngineError, PortError, PortWatch, ProcessGroup, bridge_port_base, free_port,
                     release_client_dirs, release_ports, release_server_dir, start_bridge, start_server, start_spectator)
from .engine import players_config, wait_for
from .agents.csi.choice import seed_of
from .players.base import Player, SeatInfo
from .recorder import GameRecorder, read_jsonl
from .replay_mode import deterministic
from .seat import SeatController, SeatLimits

def _spectator_gave_up(log: Path) -> bool:
    try:
        with open(log, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 20000))
            return b"reconnect attempts failed" in f.read()
    except OSError:
        return False


_TABLE_RE = re.compile(r"waiting for (\d+) bridge client\(s\) to join table ([0-9a-f-]{36})")
_LOST_RE = re.compile(r"^(?P<name>\S+) has (?:lost|left) the game")
_WIN_RE = re.compile(r"(?:Player )?(?P<name>[A-Za-z0-9_]+) (?:is the winner|has won|wins|won the game)", re.IGNORECASE)


@functools.lru_cache(maxsize=1)
def app_version() -> str:
    """The lab's version and commit, read once per process (the code a batch runs is the code it loaded)."""
    commit = "unknown"
    try:
        commit = subprocess.run(["git", "-C", str(REPO_ROOT), "rev-parse", "--short", "HEAD"], capture_output=True,
                                text=True, timeout=10).stdout.strip() or "unknown"
        dirty = subprocess.run(["git", "-C", str(REPO_ROOT), "status", "--porcelain", "--untracked-files=no"],
                               capture_output=True, text=True, timeout=10).stdout.strip()
        if dirty:
            commit += "-dirty"
    except OSError:
        pass
    return f"commander-lab {__version__} ({commit})"


@dataclass
class Server:
    """An XMage server owned by one worker; reused across that worker's games."""

    engine: Engine
    run_dir: Path
    port: int = 0
    group: ProcessGroup = field(default_factory=ProcessGroup)
    games: int = 0
    start_s: float | None = None          # how long the last start took (P2 profiling)
    unreported_start_s: float | None = None  # charged to the next game's perf record, then cleared
    perf: PerfConfig = field(default_factory=PerfConfig)

    @property
    def host(self) -> str:
        """Address clients use: 127.0.0.1 with perf.loopback, else "localhost" (which XMage rewrites to the LAN IP)."""
        return "127.0.0.1" if self.perf.loopback else "localhost"

    def start(self, node=None) -> Server:
        """`node(server)`, once the port is known: what else runs in this JVM (session.py, perf.one_process)."""
        t0 = time.monotonic()
        # main port and secondaryBindPort (+8). COMMANDER_LAB_PORT_BASE moves a run's servers off the default
        # range, so labs started by separate processes at the same moment do not both pick 17171 before either
        # server has bound it (free_port only sees ports already bound, and a server binds ~10 s after start)
        base = int(os.environ.get("COMMANDER_LAB_PORT_BASE") or 17171)
        self.port = free_port(base, span=9)
        self.dir = self.run_dir / f"server-{self.port}"
        try:
            start_server(self.engine, self.group, self.port, self.dir, heap_mb=self.perf.server_heap_mb,
                         extra_jvm=perf_jvm_flags(self.perf), bind="127.0.0.1" if self.perf.loopback else None,
                         poll_s=self.perf.ready_poll_s, node=node(self) if node else None)
        except BaseException:
            self.stop()  # nobody else holds this server yet, so nobody else can stop it
            raise
        self.start_s = self.unreported_start_s = round(time.monotonic() - t0, 3)
        return self

    def alive(self) -> bool:
        p = self.group.procs.get("server")
        return p is not None and p.poll() is None

    def stop(self) -> None:
        self.group.stop_all()
        if getattr(self, "dir", None) is not None:
            time.sleep(1.0)  # let Windows release the file handles of the killed JVM
            release_server_dir(self.engine, self.dir)
        if self.port:
            release_ports(self.port, 9)


def perf_jvm_flags(perf: PerfConfig) -> list[str]:
    """Extra flags for the server, spectator and bridge JVMs. COMMANDER_LAB_EXTRA_JVM (space separated) adds
    flags for one run without a config change, e.g. a JFR recording (scripts/profile_jfr.py); unlike
    JAVA_TOOL_OPTIONS it does not reach the deck-check JVMs, whose output the lab parses."""
    flags = list(perf.jvm_flags)
    flags += os.environ.get("COMMANDER_LAB_EXTRA_JVM", "").split()
    if perf.tcp_no_delay:
        flags.append("-Dxmage.remoting.tcpNoDelay=true")
    if perf.no_compress:
        flags.append("-Dxmage.network.nocompress=true")
    if perf.shared_view_copy:
        flags.append("-Dxmage.views.sharedCopy=true")
        if perf.shared_view_copy_playable:
            flags.append("-Dxmage.views.sharedCopy.playable=true")
    for on, name in ((perf.prompt_only_views, "xmage.views.promptOnly"), (perf.lazy_card_copy, "xmage.copy.lazyCards"),
                     (perf.turn_snapshots, "xmage.views.turnSnapshots"),
                     (perf.data_only_spectator, "xmage.observer.dataOnly"),
                     (perf.mana_effects_once, "xmage.playable.manaEffectsOnce")):
        if on:
            flags.append(f"-D{name}=true")
    return flags


def make_server(cfg: LabConfig, engine: Engine, run_dir: Path) -> "Server":
    perf = cfg.perf
    if cfg.has_human:      # a person's client draws every state change, and may reconnect in the middle of a turn
        perf = replace(perf, prompt_only_views=False, turn_snapshots=False)
    if not (engine.root / "Mage" / "target" / "classes" / "mage" / "game" / "LazyCardMap.class").exists():
        # without it the switches above would silently do nothing, and the pilots' skips name a guard it does not know
        raise EngineError("the engine lacks patch 0018: run scripts/setup.ps1 (no game or `lab play` may be running)")
    return Server(engine, run_dir, perf=perf)


@dataclass
class GameOutcome:
    game_id: str
    status: str
    termination_reason: str
    winner: str | None = None
    winner_seat: int | None = None
    elimination_order: list[str] = field(default_factory=list)
    turns: int | None = None
    game_dir: Path | None = None


def deck_for(seat: SeatConfig) -> Deck:
    return parse_decklist(seat.deck.read_text(encoding="utf-8", errors="replace"), name=seat.deck.stem)


def seat_meta(i: int, seat: SeatConfig, deck: Deck, player: Player | None) -> dict[str, Any]:
    return {
        "seat": i, "name": seat.name, "type": seat.type,
        "commander": " + ".join(deck.commanders) or None,
        "deck_name": deck.name, "deck_path": str(seat.deck),
        "decklist": [f"1 {c} (commander)" for c in deck.commanders] + [f"{q} {n}" for q, n in deck.cards],
        "model": seat.model if seat.type == "llm" else None,
        "provider": (player.describe().get("provider") if player else None),
        "provider_config": (player.describe() if player else None),
        "native_ai": seat.native_ai if seat.type == "native" else None,
    }


def parse_privileged_outcome(game_dir: Path, names: list[str]) -> dict[str, Any]:
    events = (read_jsonl(game_dir / "privileged" / "server_game_events.jsonl")
              + [e for e in read_jsonl(game_dir / "privileged" / "game_events.jsonl") if e.get("type") == "game_over"])
    eliminated: list[str] = []
    turns = None
    winner = None
    game_over = False
    for e in events:
        t = e.get("type")
        if t == "turn_change" and e.get("turn") is not None:
            turns = e["turn"]
        elif t == "game_action":
            m = _LOST_RE.match(e.get("message", ""))
            if m and m.group("name") in names and m.group("name") not in eliminated:
                eliminated.append(m.group("name"))
        elif t == "game_over":
            game_over = True
            m = _WIN_RE.search(e.get("message", ""))
            if m and m.group("name") in names:
                winner = m.group("name")
    if game_over and winner is None:
        alive = [n for n in names if n not in eliminated]
        if len(alive) == 1:
            winner = alive[0]
    return {"eliminated": eliminated, "turns": turns, "winner": winner, "game_over": game_over}


def never_played(out: dict[str, Any]) -> bool:
    """No turn began and nobody won: that is no draw but a table that never came to play."""
    return out["turns"] is None and not out["game_over"] and out["winner"] is None and not out["eliminated"]


class OutcomeTracker:
    """Follows the privileged event logs incrementally (only new complete lines), for the monitor loop.

    The final outcome is still taken from a full parse_privileged_outcome() so results are identical.
    """

    def __init__(self, game_dir: Path, names: list[str]):
        self.files = [game_dir / "privileged" / "server_game_events.jsonl", game_dir / "privileged" / "game_events.jsonl"]
        self.offsets = [0, 0]
        self.names = names
        self.turns = None
        self.game_over = False

    def update(self) -> dict[str, Any]:
        for k, path in enumerate(self.files):
            try:
                with open(path, "rb") as f:
                    f.seek(self.offsets[k])
                    chunk = f.read()
            except OSError:
                continue
            end = chunk.rfind(b"\n")
            if end < 0:
                continue
            self.offsets[k] += end + 1
            for line in chunk[:end].splitlines():
                if k == 1 and b'"game_over"' not in line:
                    continue
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                t = e.get("type")
                if k == 0 and t == "turn_change" and e.get("turn") is not None:
                    self.turns = e["turn"]
                elif t == "game_over":
                    self.game_over = True
        return {"turns": self.turns, "game_over": self.game_over}


def run_game(cfg: LabConfig, seats: list[SeatConfig], players: dict[int, Player], run_dir: Path, game_id: str,
             server: Server, run_id: str, game_seed: int | None = None, stop: threading.Event | None = None,
             on_status=None, human_launcher=None, session=None, scenario_file: str | None = None) -> GameOutcome:
    """Play one game to completion (or limit). `players` maps seat index -> Player for bridge seats."""
    stop = stop or threading.Event()  # external: user interrupt for the whole run
    game_stop = threading.Event()     # internal: this game is over, stop its seats
    engine = server.engine
    game_dir = run_dir / game_id
    decks = [deck_for(s) for s in seats]
    names = [s.name for s in seats]
    metas = [seat_meta(i, s, decks[i], players.get(i)) for i, s in enumerate(seats)]
    rec = GameRecorder(game_dir, {
        "game_id": game_id, "run_id": run_id, "app_version": app_version(), "engine": engine.version(),
        "game_type": cfg.game.game_type, "deck_type": cfg.game.deck_type, "run_seed": cfg.sim.seed,
        "game_seed": game_seed,
        "engine_seed": (game_seed or 0) if cfg.game.engine_seed else None, "seats": metas, "status": "running", "termination_reason": None,
        "winner": None, "winner_seat": None, "elimination_order": [], "turns": None, "errors": [],
        "telemetry": {}, "limits": {"max_runtime_minutes": cfg.game.max_runtime_minutes,
                                    "max_decisions_per_seat": cfg.game.max_decisions_per_seat,
                                    "max_requests_per_seat": cfg.llm.max_requests_per_seat},
    }, mode=cfg.perf.recording, buffered=cfg.perf.buffered_recording)
    status = lambda msg: on_status(f"[{game_id}] {msg}") if on_status else None  # noqa: E731

    # Player configuration for the table: bridge and human seats reserve HUMAN slots.
    table_seats = []
    for s in seats:
        if s.type == "native":
            table_seats.append({"type": "cpu", "ai": s.native_ai, "name": s.name, "deck": str(s.deck)})
        else:
            table_seats.append({"type": "bridge", "name": s.name})
    group = ProcessGroup()
    controllers: list[SeatController] = []
    errors: list[dict[str, Any]] = []
    t_start = time.monotonic()
    marks: dict[str, float] = {}  # P2 profiling: monotonic time of each lifecycle step
    mark = lambda name: marks.setdefault(name, time.monotonic())  # noqa: E731
    polls = 0
    if session is not None:
        server_start_s, session.unreported_start_s = session.unreported_start_s, None
    else:
        server_start_s, server.unreported_start_s = server.unreported_start_s, None
    status_final, reason = "failed", "engine_error"
    try:
        rec.event("game_start", seats=names)
        perf = cfg.perf
        jvm_extra = perf_jvm_flags(perf)
        bridge_seats = [i for i, s in enumerate(seats) if s.type in BRIDGE_TYPES]
        waiting_humans = any(s.type == "human" for s in seats)
        # P9: the same per-game seed the agents get, as the engine's RNG seed (0 is "unseeded" to the engine)
        engine_seed = (game_seed or 0) if cfg.game.engine_seed else None
        table_id = None
        clients: dict[int, BridgeClient] = {}
        if session is not None:
            spec = None
            spec_log = session.dir / "spectator.log"
            table_id, clients = session.begin_game(game_dir, seats, players_config(table_seats, cfg.game.game_type,
                                                                                  cfg.game.deck_type, engine_seed,
                                                                                  scenario_file))
            mark("table_ready")
            mark("bridges_launched")
            status(f"table {table_id} joined by {len(clients)} persistent bridges")
        else:
            spec_log = game_dir / "privileged" / "spectator.log"
            for attempt in range(1, PORT_TRIES + 1):
                spec = start_spectator(engine, group, server.port, game_dir, players_config(table_seats, cfg.game.game_type,
                                       cfg.game.deck_type, engine_seed, scenario_file), show_window=cfg.game.show_spectator_window,
                                       heap_mb=perf.spectator_heap_mb, host=server.host, extra_jvm=jvm_extra)
                if not (bridge_seats or waiting_humans):
                    break
                watch_port = PortWatch(spec_log)

                def table_ready() -> bool:
                    nonlocal table_id
                    if spec_log.exists():
                        m = _TABLE_RE.search(spec_log.read_text(errors="replace"))
                        if m:
                            table_id = m.group(2)
                            return True
                    watch_port.check()
                    return False
                try:
                    wait_for(table_ready, 300, "table creation", spec, spec_log, interval=perf.ready_poll_s)
                except PortError as exc:
                    if attempt == PORT_TRIES:
                        raise
                    status(f"{exc}; starting the spectator again ({attempt + 1}/{PORT_TRIES})")
                    group.stop("spectator", grace=3.0)
                    continue
                mark("table_ready")
                status(f"table {table_id} created")
                break
        # Start every bridge JVM at once (each joins the table by id), then attach a controller to each.
        for i in ([] if session is not None else bridge_seats):
            mcp_port = free_port(bridge_port_base(server.port) + i)
            start_bridge(engine, group, server.port, seats[i].name, seats[i].deck, mcp_port,
                         game_dir / "privileged" / f"seat{i}", table_id=table_id,
                         max_interactions_per_turn=cfg.game.bridge_max_interactions_per_turn,
                         heap_mb=perf.bridge_heap_mb, host=server.host, extra_jvm=jvm_extra,
                         bridge_log=perf.recording == "full")
            clients[i] = BridgeClient(mcp_port, keepalive=perf.http_keepalive)
        mark("bridges_launched")
        if scenario_file:
            # a scenario game has no mulligan to wait on: the first priority comes at once, and a quick line can end
            # the game before the spectator watches it, leaving no game_over for the outcome (bench b2: two
            # one-turn Oracle wins waited for the 10-minute stall watchdog). The seats start once it watches.
            watched = game_dir / "privileged" / "game_events.jsonl"
            t_watch = time.monotonic()
            while not watched.exists() and time.monotonic() - t_watch < 30:
                time.sleep(0.1)
            if not watched.exists():
                raise EngineError("the spectator did not start watching the scenario game within 30 s")
        for i in bridge_seats:
            seat = seats[i]
            client = clients[i]
            if session is None:
                client.wait_ready(240)
            info = SeatInfo(game_id=game_id, seat=i, name=seat.name, commander=metas[i]["commander"] or "unknown",
                            decklist=metas[i]["decklist"], deck_name=decks[i].name,
                            opponents=[{"name": m["name"], "commander": m["commander"]} for j, m in enumerate(metas) if j != i], choice_seed=seed_of(game_seed))
            limits = SeatLimits(max_decisions=cfg.game.max_decisions_per_seat,
                                loop_guard_repeats=cfg.game.loop_guard_repeats,
                                llm_budget_requests=cfg.llm.max_requests_per_seat,
                                pause_retry_s=cfg.llm.pause_retry_minutes * 60,
                                max_pause_s=cfg.llm.max_pause_minutes * 60)
            ctl = SeatController(info, metas[i], players[i], client, rec, game_stop, limits,
                                 on_pause=lambda seat, p: status(f"PAUSED seat {seat}: {p.kind} - {p.message[:200]}"))
            controllers.append(ctl)
            ctl.start()
            rec.event("seat_ready", seat=i, mcp_port=client.url)
            status(f"seat {i} {seat.name} ({seat.type}) joined")
        mark("seats_ready")
        if waiting_humans and human_launcher:
            human_launcher(server.port, [s for s in seats if s.type == "human"][0])
        deadline = t_start + cfg.game.max_runtime_minutes * 60
        last_turns, last_progress = None, time.monotonic()
        watch = StallWatch(cfg.game, deterministic())
        watch.progress(controllers)
        tracker = OutcomeTracker(game_dir, names) if perf.incremental_outcome else None
        while True:
            polls += 1
            if stop.is_set():
                status_final, reason = "interrupted", "user_interrupt"
                break
            if spec is not None and spec.poll() is not None:
                mark("game_over_detected")
                status_final, reason = "completed", "game_over"
                break
            if session is not None and not session.alive():
                errors.append({"ts": time.time(), "where": "session", "message": "a persistent process exited"})
                status_final, reason = "failed", "process_exited"
                break
            if not server.alive():
                errors.append({"ts": time.time(), "where": "server", "message": "XMage server exited (see server.log)"})
                status_final, reason = "failed", "server_crashed"
                break
            if _spectator_gave_up(spec_log):
                errors.append({"ts": time.time(), "where": "spectator", "message": "lost the server connection"})
                status_final, reason = "failed", "spectator_disconnected"
                break
            outcome_now = tracker.update() if tracker else parse_privileged_outcome(game_dir, names)
            if outcome_now["turns"] != last_turns:
                last_turns, last_progress = outcome_now["turns"], time.monotonic()
                watch.progress(controllers)
            elif not last_turns and not waiting_humans and time.monotonic() - last_progress > START_STALL_S:
                # (a person has 10 minutes to join and may think over a mulligan: 26 Dec 2026, a game of Joe's ended here)
                # no first turn: a bridge missed the game's start (gate run csi-dev40e g02/g03: two inert seats
                # ignored GAME_ASK 'no currentGameId' and the mulligan waited for ever). The game never started
                # (sim.never_started replays it) instead of waiting stall_minutes
                errors.append({"ts": time.time(), "where": "engine",
                               "message": f"no first turn within {START_STALL_S:.0f} s of the seats joining"})
                rec.event("engine_error", seat=None, where="start_watchdog", message="no first turn")
                status_final, reason = "failed", "start_stall"
                break
            elif watch.stalled(controllers, time.monotonic() - last_progress):
                why = watch.why
                errors.append({"ts": time.time(), "where": "engine", "message": f"{why} (turn {last_turns})"})
                rec.event("engine_error", seat=None, where="stall_watchdog", stall=watch.kind,
                          message=f"{why} at turn {last_turns}")
                status_final, reason = "failed", "engine_stall"
                break
            if cfg.game.max_turns and outcome_now["turns"] and outcome_now["turns"] > cfg.game.max_turns \
                    and not outcome_now["game_over"]:
                rec.event("timeout", seat=None, reason="max_turns", turns=outcome_now["turns"])
                status_final, reason = "timeout", "max_turns"
                break
            if outcome_now["game_over"]:
                mark("game_over_detected")
                time.sleep(perf.game_over_grace_s)
                status_final, reason = "completed", "game_over"
                break
            if controllers and any(c.paused for c in controllers) and cfg.llm.max_pause_minutes <= 0:
                status_final, reason = "paused", "usage_limit_or_auth"
                break
            if perf.stop_on_seat_limit:
                capped = [c for c in controllers if c.finished_reason == "max_decisions"]
                if capped:
                    # the seat has stopped answering (runaway loop guard), so the game cannot finish; end it
                    # now as a timeout instead of waiting stall_minutes for the stall watchdog
                    errors.append({"ts": time.time(), "where": capped[0].name,
                                   "message": f"seat reached max_decisions_per_seat ({cfg.game.max_decisions_per_seat})"})
                    status_final, reason = "timeout", "max_decisions"
                    break
            dead = [c for c in controllers if not c.is_alive() and c.error]
            if dead:
                errors.append({"ts": time.time(), "where": dead[0].name, "message": dead[0].error})
                status_final, reason = "failed", "seat_error"
                break
            if time.monotonic() > deadline:
                status_final, reason = "timeout", "max_runtime"
                rec.event("timeout", seat=None, reason="max_runtime", minutes=cfg.game.max_runtime_minutes)
                break
            time.sleep(perf.monitor_interval_s)
    except EngineError as exc:
        errors.append({"ts": time.time(), "where": "engine", "message": str(exc)[:2000]})
        status_final, reason = "failed", "engine_error"
    except KeyboardInterrupt:
        status_final, reason = "interrupted", "user_interrupt"
        stop.set()
        raise
    finally:
        mark("loop_exit")
        game_stop.set()
        group.stop_all()
        if session is not None:
            if status_final == "completed":
                session.wait_game_end(game_dir)
            else:
                session.broken = True
                session.stop()  # unblocks seat threads waiting on the bridges
        mark("processes_stopped")
        for c in controllers:
            c.join(timeout=10)
        release_client_dirs(game_dir, status_final == "completed")  # this game's own spectator and bridges, if any
        if session is not None and any(c.is_alive() for c in controllers):
            # A seat thread still talking to a persistent bridge could act in the next game: never reuse it.
            errors.append({"ts": time.time(), "where": "session", "message": "a seat thread did not finish"})
            session.broken = True
            session.stop()
        out = parse_privileged_outcome(game_dir, names)
        winner = out["winner"]
        if status_final == "completed" and not out["game_over"] and winner is None:
            alive = [n for n in names if n not in out["eliminated"]]
            winner = alive[0] if len(alive) == 1 else None
        if status_final == "completed" and never_played(out):
            status_final, reason = "failed", "never_played"
            errors.append({"ts": time.time(), "where": "engine", "message": "the game ended before its first turn"})
            if session is not None:
                session.broken = True                   # whatever was wrong with it, the next game gets a new one
                session.stop()
        elif status_final == "completed" and winner is None:
            reason = "draw_or_unknown"
        telemetry = {str(c.info.seat): c.stats.summary() for c in controllers}
        firsts = [c.first_decision_at for c in controllers if c.first_decision_at]
        if firsts:
            marks["first_decision"] = min(firsts)
        rel = {k: round(v - t_start, 3) for k, v in sorted(marks.items(), key=lambda kv: kv[1])}
        perf = {"marks_s": rel, "server_start_s": server_start_s, "monitor_polls": polls,
                "startup_s": rel.get("first_decision"),
                "active_s": (round(marks["game_over_detected"] - marks["first_decision"], 3)
                             if "game_over_detected" in marks and "first_decision" in marks else None),
                "seats": {str(c.info.seat): c.perf_summary() for c in controllers}}
        for c in controllers:
            if c.error and not any(e.get("message") == c.error for e in errors):
                errors.append({"ts": time.time(), "where": c.name, "message": c.error})
        rec.finish(status=status_final, termination_reason=reason, winner=winner,
                   winner_seat=names.index(winner) if winner in names else None,
                   elimination_order=out["eliminated"], turns=out["turns"], errors=errors, telemetry=telemetry,
                   perf=perf)
        agent_stats = {}
        for i, p in players.items():
            try:
                p.on_game_end({"winner": winner, "status": status_final})
                if hasattr(p, "game_stats"):
                    agent_stats[str(i)] = p.game_stats()
            except Exception:  # noqa: BLE001 - never mask the outcome
                pass
        if any(s.build for s in seats):                # old pilots at the table: every seat says which build played it
            for i in players:
                agent_stats.setdefault(str(i), {})["build"] = seats[i].build or f"this tree, {app_version()}"
        if agent_stats:
            (game_dir / "agents.json").write_text(json.dumps(agent_stats, indent=1, default=str), encoding="utf-8")
        try:
            if cfg.perf.recording != "minimal":
                from .report import game_summary
                (game_dir / "summary.md").write_text(game_summary(game_dir), encoding="utf-8")
        except Exception as exc:  # noqa: BLE001
            rec.event("summary_error", message=str(exc)[:500])
        try:
            kept = apply_retention(game_dir, cfg.perf.recording, status_final)
            if kept:
                rec.event("retention_kept", files=kept, message="still open in a running process; not deleted")
        except OSError as exc:
            rec.event("retention_error", message=str(exc)[:500])
        perf["shutdown_s"] = round(time.monotonic() - marks.get("loop_exit", time.monotonic()), 3)
        rec.meta["perf"] = perf
        rec.write_meta()
    return GameOutcome(game_id=game_id, status=status_final, termination_reason=reason, winner=winner,
                       winner_seat=names.index(winner) if winner in names else None,
                       elimination_order=out["eliminated"], turns=out["turns"], game_dir=game_dir)


PRIVILEGED_EVENT_LOGS = ("server_game_events.jsonl", "game_events.jsonl")


def apply_retention(game_dir: Path, mode: str, status: str) -> list[str]:
    """P8: after the outcome is recorded, shrink privileged files for the lighter recording modes.

    Failed, timed-out or interrupted games always keep everything, whatever the mode.
    training: privileged event logs are gzipped (kept for audits); benchmark and minimal: they are
    deleted, and per-process stdout logs are deleted unless they are error logs with content.
    """
    import gzip
    import shutil

    if mode == "full" or status != "completed":
        return []
    kept: list[str] = []  # files a still-running process holds open (Windows refuses to delete them)

    def remove(f: Path) -> None:
        try:
            f.unlink(missing_ok=True)
        except OSError:
            kept.append(str(f.relative_to(game_dir)))

    priv = game_dir / "privileged"
    for name in PRIVILEGED_EVENT_LOGS:
        f = priv / name
        if not f.exists():
            continue
        if mode == "training":
            with open(f, "rb") as src, gzip.open(f.with_suffix(f.suffix + ".gz"), "wb", compresslevel=6) as dst:
                shutil.copyfileobj(src, dst)
        remove(f)
    if mode in ("benchmark", "minimal"):
        for f in list(priv.rglob("*.log")) + list(priv.rglob("bridge.jsonl")):
            if "error" in f.name and f.stat().st_size > 0:
                continue
            remove(f)
    if mode == "minimal":
        for name in ("agents.json", "summary.md"):
            remove(game_dir / name)
    return kept


START_STALL_S = 180.0      # a game that reaches no first turn this long after its seats joined never started


class StallWatch:
    """The stall watchdog: a game whose turn count stops advancing is failed as engine_stall.

    Live and human play: ``stall_minutes`` of wall time without a new turn. Exact-replay mode
    (``COMMANDER_LAB_DETERMINISTIC=1``): counted instead, so machine load cannot decide which slow games fail. The game
    fails when one seat has made ``stall_decisions_per_turn`` decisions since the turn last advanced; the wall-time
    limit stays only as a last-resort safety net (an engine hang makes no decisions), ``stall_minutes_deterministic``
    and never below ``stall_minutes``."""

    def __init__(self, game_cfg, det: bool):
        self.det = det
        self.minutes = float(game_cfg.stall_minutes or 0)
        self.decisions = int(getattr(game_cfg, "stall_decisions_per_turn", 0) or 0) if det else 0
        if det:
            safety = float(getattr(game_cfg, "stall_minutes_deterministic", 0) or 0)
            self.minutes = max(self.minutes, safety) if self.minutes else safety
        self.base: dict[int, int] = {}
        self.kind = ""
        self.why = ""

    def progress(self, controllers) -> None:
        """The turn advanced: decisions are counted from here."""
        self.base = {id(c): c.stats.decisions for c in controllers}

    def stalled(self, controllers, idle_s: float) -> bool:
        if self.decisions:
            for c in controllers:
                n = c.stats.decisions - self.base.get(id(c), 0)
                if n >= self.decisions:
                    self.kind = "decisions"
                    self.why = (f"no new turn in {n} decisions of seat {getattr(c, 'name', '?')} "
                                f"(stall_decisions_per_turn {self.decisions}, exact-replay mode)")
                    return True
        if self.minutes and idle_s > self.minutes * 60:
            self.kind = "wall_time"
            self.why = f"no new turn for {self.minutes:g} minutes" + (" (exact-replay safety net)" if self.det else "")
            return True
        return False


def new_game_id(index: int) -> str:
    return time.strftime("%Y%m%d-%H%M%S") + f"-g{index:02d}-{uuid.uuid4().hex[:4]}"



def prepare_seats(cfg: LabConfig, run_dir: Path, log=print) -> list[SeatConfig]:
    """Validate every distinct deck once (XMage's own Commander validator) and convert text lists to .dck."""
    from dataclasses import replace

    from .decks import prepare_for_engine

    done: dict[Path, Path] = {}
    # a shard of a parallel run converts its own copy (no two processes writing one file: sim.shard_of)
    shard = os.environ.get("COMMANDER_LAB_SHARD")
    out_dir = run_dir / ("decks" if not shard else "decks-" + shard.replace("/", "of"))
    validate = cfg.sim.validate_decks
    for s in cfg.seats:
        if s.deck not in done:
            log(f"checking deck {s.deck.name} ...")
            done[s.deck], _ = prepare_for_engine(s.deck, out_dir, validate=validate)
    return [replace(s, deck=done[s.deck]) for s in cfg.seats]
