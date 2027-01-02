"""Launch and stop the XMage processes (mage-bench fork) on Windows or POSIX.

Processes are started with `java -cp` from the classpaths written by
scripts/setup.ps1 (`mvn dependency:build-classpath`), which avoids a Maven
start-up per process.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ENGINE_ROOT = REPO_ROOT / "upstream" / "mage-bench"
MAGE_BENCH_COMMIT = "cbc30e403a6795b3da2ebca4b250f80774afad1a"

SPECTATOR_USER = "spec"
USERNAME_MAX = 14  # XMage server limit; names must match [a-z0-9_] (case-insensitive)
JVM_OPENS = "--add-opens=java.base/java.io=ALL-UNNAMED"

MAIN_CLASSES = {
    "Mage.Server": "mage.server.Main",
    "Mage.Client": "mage.client.MageFrame",
    "Mage.Client.Bridge": "mage.client.bridge.BridgeClient",
    "Mage.Client.Observer": "mage.client.observer.ObserverMain",
    "node": "mage.client.bridge.LabNode",
}


class EngineError(RuntimeError):
    pass


class PortError(EngineError):
    """The spectator got no callback port (XMage picks a random one, which Windows may have reserved): start again."""


PORT_REFUSED = b"Can not find a free port for use"
PORT_TRIES = 4                    # spectator starts in all, when the callback port is refused
CLIENT_DIR = "xmage-client"       # a client process's own working folder; XMage keeps its card database in ./db
SEED_NOTE = "seed.txt"            # in it: where its database may be kept as the next one's seed


class PortWatch:
    """Raises PortError once the log says the callback port was refused (it reads only what is new)."""

    def __init__(self, log: Path):
        self.log, self.offset = Path(log), 0

    def check(self) -> None:
        try:
            with open(self.log, "rb") as f:
                f.seek(self.offset)
                chunk = f.read()
        except OSError:
            return
        if PORT_REFUSED in chunk:
            raise PortError(f"the spectator got no callback port ({PORT_REFUSED.decode()}; {self.log})")
        self.offset += chunk.rfind(b"\n") + 1


def client_dir(engine: Engine, base: Path, module: str, kind: str) -> Path:
    """A private working folder under `base` for a spectator or bridge process, with its own card database. Sharing
    Mage.Client.*/db between processes damaged it when one of them was stopped, and then no game could start.

    The database starts as a copy of this kind's seed, or else of the module's old shared one; with neither XMage
    fills an empty one as it goes. The seed is a small database that already holds the decks' cards: starting empty
    made a table 20 s slower, and a copy of the server's full one (55 MB each) 10 s. No process ever opens a seed."""
    d = Path(base).resolve() / CLIENT_DIR
    (d / "db").mkdir(parents=True, exist_ok=True)
    seed = engine.root / module / "db-seed" / f"{kind}.mv.db"
    (d / SEED_NOTE).write_text(str(seed.resolve()), encoding="utf-8")
    db = d / "db" / "cards.h2.mv.db"
    for source in (seed, engine.root / module / "db" / "cards.h2.mv.db"):
        if source.is_file() and not db.exists():
            try:
                shutil.copy2(source, db)
            except OSError:  # held by a lab that still shares it: an empty database will do
                db.unlink(missing_ok=True)
    return d


def release_client_dirs(base: Path, ended_well: bool = True) -> None:
    """After the client processes under `base` have stopped. A good end keeps a database as the seed if it has more
    in it than the seed (or the engine was rebuilt since), and removes the folders. After a failure the folders stay
    for the diagnosis, without their databases."""
    for d in list(Path(base).rglob(CLIENT_DIR)):
        db = d / "db" / "cards.h2.mv.db"
        if ended_well:
            _keep_seed(db, d / SEED_NOTE)
            shutil.rmtree(d, ignore_errors=True)
        else:
            db.unlink(missing_ok=True)


def drop_seeds(base: Path) -> None:
    """A start that failed may have been a bad seed: the next one goes without."""
    for note in Path(base).rglob(f"{CLIENT_DIR}/{SEED_NOTE}"):
        Path(note.read_text(encoding="utf-8")).unlink(missing_ok=True)


def _keep_seed(db: Path, note: Path) -> None:
    try:
        seed = Path(note.read_text(encoding="utf-8"))
        built = seed.parents[2] / "Mage/target/classes/mage/cards/repository/CardRepository.class"  # a new build empties it
        if (seed.is_file() and seed.stat().st_size >= db.stat().st_size
                and not (built.is_file() and built.stat().st_mtime > seed.stat().st_mtime)):
            return
        seed.parent.mkdir(parents=True, exist_ok=True)
        tmp = seed.with_suffix(f".{os.getpid()}.tmp")
        shutil.copyfile(db, tmp)
        os.replace(tmp, seed)
    except OSError:  # nothing to keep, or another lab has the seed open this moment
        pass


def copy_card_db(engine: Engine, db_dir: Path) -> None:
    """Put a copy of the shared card database into `db_dir` (left alone if there is one, or nothing to copy)."""
    db_dir.mkdir(parents=True, exist_ok=True)
    canonical = card_db_path(engine)
    if canonical.exists() and not (db_dir / canonical.name).exists():
        # Another process (a deck check, a catalogue build) may hold a byte-range lock for a moment:
        # retry instead of failing the whole run (it once killed a 20-game benchmark at game 18).
        for attempt in range(12):
            try:
                shutil.copy2(canonical, db_dir / canonical.name)
                break
            except PermissionError:
                if attempt == 11:
                    raise
                time.sleep(5)


def find_java(explicit: str | None = None) -> Path:
    """Locate a JDK 21+ java executable."""
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    if os.environ.get("COMMANDER_LAB_JAVA"):
        candidates.append(Path(os.environ["COMMANDER_LAB_JAVA"]))
    adoptium = Path("C:/Program Files/Eclipse Adoptium")
    if adoptium.is_dir():
        for d in sorted(adoptium.glob("jdk-2*"), reverse=True):
            candidates.append(d / "bin" / "java.exe")
    if os.environ.get("JAVA_HOME"):
        candidates.append(Path(os.environ["JAVA_HOME"]) / "bin" / ("java.exe" if os.name == "nt" else "java"))
    which = shutil.which("java")
    if which:
        candidates.append(Path(which))
    for c in candidates:
        if c.is_file() and _java_major(c) >= 21:
            return c
    raise EngineError("No JDK 21+ found. Run scripts/setup.ps1 or set COMMANDER_LAB_JAVA to a java.exe.")


def _java_major(java: Path) -> int:
    try:
        out = subprocess.run([str(java), "-version"], capture_output=True, text=True, timeout=30).stderr
    except (OSError, subprocess.TimeoutExpired):
        return 0
    for token in out.split():
        token = token.strip('"')
        if token[:2].isdigit():
            return int(token.split(".")[0])
    return 0


@dataclass
class Engine:
    root: Path = DEFAULT_ENGINE_ROOT
    java: Path | None = None

    def __post_init__(self) -> None:
        self.root = Path(self.root)
        if self.java is None:
            self.java = find_java()

    def classpath(self, module: str) -> str:
        mod = self.root / module
        cp_file = mod / "target" / "classpath.txt"
        classes = mod / "target" / "classes"
        if not cp_file.is_file() or not classes.is_dir():
            raise EngineError(f"{module} is not built ({cp_file} missing). Run scripts/setup.ps1.")
        # test games of an engine patch that is not installed yet: its classes go before the built ones
        first = os.environ.get("COMMANDER_LAB_PATCH_CLASSES", "")
        return os.pathsep.join([*filter(None, [first]), str(classes), cp_file.read_text().strip()])

    def version(self) -> dict[str, str]:
        head = "unknown"
        try:
            head = subprocess.run(
                ["git", "-C", str(self.root), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10
            ).stdout.strip() or "unknown"
        except OSError:
            pass
        return {"engine": "xmage (mage-bench fork)", "engine_commit": head, "xmage_version": "1.4.61"}


@dataclass
class ProcessGroup:
    """Owns every process started for a game, so they can all be stopped together."""

    procs: dict[str, subprocess.Popen] = field(default_factory=dict)
    logs: list[IO] = field(default_factory=list)

    def start(self, name: str, args: list[str], cwd: Path, log_path: Path, env: dict[str, str] | None = None,
              stdin_pipe: bool = False) -> subprocess.Popen:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        fh = open(log_path, "w", encoding="utf-8", errors="replace")
        self.logs.append(fh)
        full_env = os.environ.copy()
        if env:
            full_env.update(env)
        kwargs: dict = {}
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            kwargs["start_new_session"] = True
        proc = subprocess.Popen(
            args, cwd=str(cwd), stdout=fh, stderr=subprocess.STDOUT, env=full_env,
            stdin=subprocess.PIPE if stdin_pipe else subprocess.DEVNULL, **kwargs,
        )
        self.procs[name] = proc
        return proc

    def stop(self, name: str, grace: float = 5.0) -> None:
        proc = self.procs.get(name)
        if proc is None or proc.poll() is not None:
            return
        if proc.stdin:
            try:
                proc.stdin.close()  # bridges shut down on stdin close
            except OSError:
                pass
        try:
            proc.wait(timeout=grace)
            return
        except subprocess.TimeoutExpired:
            pass
        kill_tree(proc)

    def stop_all(self) -> None:
        for name in reversed(list(self.procs)):
            self.stop(name, grace=3.0)
        for fh in self.logs:
            try:
                fh.close()
            except OSError:
                pass
        self.logs.clear()


def kill_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            proc.kill()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        pass


def port_open(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


_CLAIMED_PORTS: dict[int, socket.socket] = {}
_PORT_LOCK = threading.Lock()


def _claim(port: int) -> socket.socket | None:
    """Claim a TCP port number across processes, before its JVM binds it seconds later: hold the UDP port of the same
    number until this process ends (the system frees it then, also after a crash). None: another lab holds it (boards
    r10f: four runs on 41000, 42000, ... shared their bridge ports, and joins failed or games hung for an hour)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        s.bind(("127.0.0.1", port))
    except OSError:
        s.close()
        return None
    return s


def bridge_port_base(server_port: int) -> int:
    """Where a session's bridge MCP ports start: from the server port's last three digits, so parallel shards (each
    server on its own hundred, 17600, 17700, ...) get their own ranges (gate run csi-dev40f: '% 100' gave every
    shard 19540-19543; free_port saw them free before the other shard's bridge bound them, and joins failed)."""
    return 20000 + server_port % 1000 * 5


def health_port_base(server_port: int) -> int:
    """Where the spectator's health port search starts (apart from the bridge ranges, per server port)."""
    return 26000 + server_port % 1000 * 2


def free_port(start: int, span: int = 1) -> int:
    """A port (and the `span - 1` after it) that is free now and not handed out before, by this process or another."""
    with _PORT_LOCK:
        for p in range(start, start + 500):
            block = range(p, p + span)
            if any(q in _CLAIMED_PORTS for q in block):
                continue
            ok = True
            for q in block:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    try:
                        s.bind(("127.0.0.1", q))
                    except OSError:
                        ok = False
                        break
            held: dict[int, socket.socket] = {}
            for q in block if ok else ():
                claim = _claim(q)
                if claim is None:
                    ok = False
                    break
                held[q] = claim
            if ok:
                _CLAIMED_PORTS.update(held)
                return p
            for claim in held.values():
                claim.close()
    raise EngineError(f"no free port from {start}")


def release_ports(start: int, span: int = 1) -> None:
    """Give claimed ports back once their server has stopped (tr-r23: a round's workers ran out of ports after some 55 servers)."""
    with _PORT_LOCK:
        for q in range(start, start + span):
            if (claim := _CLAIMED_PORTS.pop(q, None)) is not None:
                claim.close()


def wait_for(predicate, timeout: float, what: str, proc: subprocess.Popen | None = None, log: Path | None = None,
             interval: float = 0.5) -> None:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return
        if proc is not None and proc.poll() is not None:
            tail = log.read_text(errors="replace")[-3000:] if log and log.exists() else ""
            raise EngineError(f"{what}: process exited with {proc.returncode}\n{tail}")
        time.sleep(interval)
    raise EngineError(f"{what}: timed out after {timeout:.0f}s")


def write_server_config(engine: Engine, dest: Path, port: int, bind: str | None = None) -> Path:
    tree = ET.parse(engine.root / "Mage.Server" / "config" / "config.xml")
    server = tree.getroot().find("server")
    if server is None:
        raise EngineError("server element missing from config.xml")
    if bind:
        server.set("serverAddress", bind)  # stock config binds 0.0.0.0 (every interface)
    server.set("port", str(port))
    server.set("secondaryBindPort", str(port + 8))
    own = os.environ.get("COMMANDER_LAB_NATIVE_PILOT", "")      # a pilot that lives in the engine (native-pilot/) sits where the Monte Carlo player would
    for kind in tree.getroot().iter("playerType") if own else ():
        if "monte carlo" in kind.get("name", ""):
            kind.set("className", own)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tree.write(dest, encoding="UTF-8", xml_declaration=True)
    return dest


def start_server(engine: Engine, group: ProcessGroup, port: int, run_dir: Path, heap_mb: int = 3072,
                 timeout: float = 600, extra_jvm: list[str] | tuple[str, ...] = (), bind: str | None = None,
                 poll_s: float = 0.5, node: dict | None = None) -> subprocess.Popen:
    """`node`: what LabNode needs to run the spectator and the seats in the same JVM: {"jvm": [...], "args": [...], "env": {}}."""
    cfg = write_server_config(engine, run_dir / "server_config.xml", port, bind=bind)
    log = run_dir / "server.log"
    # Exit on OutOfMemoryError so a starved server dies visibly (the runner fails the game and the
    # batch starts a fresh server) instead of hanging the game until the runtime limit.
    args = [str(engine.java), JVM_OPENS, f"-Xmx{heap_mb}m", "-XX:+ExitOnOutOfMemoryError", f"-Dxmage.config.path={cfg}",
            *extra_jvm, *os.environ.get("COMMANDER_LAB_SERVER_JVM", "").split()]
    if node is None:
        args += ["-cp", engine.classpath("Mage.Server"), MAIN_CLASSES["Mage.Server"]]
    else:
        cp: dict[str, None] = dict.fromkeys(filter(None, [os.environ.get("COMMANDER_LAB_PATCH_CLASSES", ""), str(REPO_ROOT / "engine-tools" / "target" / "classes")]))
        for m in ("Mage.Server", "Mage.Client.Bridge", "Mage.Client.Observer"):
            cp.update(dict.fromkeys(engine.classpath(m).split(os.pathsep)))
        arg_file = run_dir / "classpath.args"          # longer than a Windows command line may be
        arg_file.write_text('-cp "' + os.pathsep.join(cp).replace("\\", "/") + '"\n', encoding="utf-8")
        args += [*node["jvm"], f"@{arg_file}", MAIN_CLASSES["node"], *node["args"]]
    # Each server runs in its own folder with a private copy of the card database. XMage opens its
    # H2 databases in AUTO_SERVER mode relative to the working directory; several servers (and deck
    # checks) sharing one file corrupted it when processes were stopped. Developer builds load
    # plugins from the classpath, so the server needs nothing else from Mage.Server/.
    copy_card_db(engine, run_dir / "db")
    proc = group.start("server", args, run_dir, log, *([node["env"]] if node else []), stdin_pipe=node is not None)
    wait_for(lambda: port_open(port, bind if bind and bind != "0.0.0.0" else "127.0.0.1"), timeout,
             "XMage server start", proc, log, interval=poll_s)
    return proc


def card_db_path(engine: Engine) -> Path:
    """The shared card database (built once; copied into each server's private folder)."""
    return engine.root / "Mage.Server" / "db" / "cards.h2.mv.db"


def release_server_dir(engine: Engine, run_dir: Path) -> None:
    """After a server has stopped: seed the shared card database if it is missing, then drop the copy."""
    private = run_dir / "db" / "cards.h2.mv.db"
    canonical = card_db_path(engine)
    if private.exists() and not canonical.exists():
        canonical.parent.mkdir(parents=True, exist_ok=True)
        tmp = canonical.with_suffix(".tmp")
        shutil.copy2(private, tmp)
        os.replace(tmp, canonical)
    for f in (run_dir / "db").glob("cards.h2*"):
        try:
            f.unlink()
        except OSError:
            pass


def players_config(seats: list[dict], game_type: str, deck_type: str, random_seed: int | None = None,
                   scenario_file: str | None = None) -> dict:
    """The observer's table config. `random_seed` (engine patch 0004) seeds XMage's RandomUtil when the game
    starts: opening shuffles, the starting player and later random events. Agents never see it."""
    cfg = {"gameType": game_type, "deckType": deck_type, "players": seats}
    if random_seed:
        cfg["randomSeed"] = int(random_seed)
    if scenario_file:
        cfg["scenarioFile"] = str(scenario_file)   # engine patch 0011: start from a chosen position (line bench)
    return cfg


def start_spectator(engine: Engine, group: ProcessGroup, port: int, game_dir: Path, config: dict,
                    show_window: bool = False, heap_mb: int = 1536, name: str = "spectator",
                    host: str = "localhost", extra_jvm: list[str] | tuple[str, ...] = ()) -> subprocess.Popen:
    """Start the fork's observer client: it creates the table and writes the privileged log.

    The observer asks to see every hand, so its window must never be shown to a
    human player. It runs with xmage.observer.noWindow unless show_window is set.
    """
    privileged = game_dir / "privileged"
    privileged.mkdir(parents=True, exist_ok=True)
    user = f"{SPECTATOR_USER}{port % 1000}_{int(time.time()) % 10000}"[:USERNAME_MAX]
    jvm = [JVM_OPENS, f"-Xmx{heap_mb}m",
           "-Dxmage.aiPuppeteer.autoConnect=true", "-Dxmage.aiPuppeteer.autoStart=true",
           "-Dxmage.aiPuppeteer.disableWhatsNew=true",
           f"-Dxmage.aiPuppeteer.server={host}", f"-Dxmage.aiPuppeteer.port={port}",
           f"-Dxmage.aiPuppeteer.user={user}", "-Dxmage.aiPuppeteer.password=",
           f"-Dxmage.observer.gameDir={privileged}", *extra_jvm]
    if not show_window:
        jvm.append("-Dxmage.observer.noWindow=true")
    env = {
        "XMAGE_AI_PUPPETEER": "1",
        "XMAGE_AI_PUPPETEER_USER": user,
        "XMAGE_AI_PUPPETEER_PASSWORD": "",
        "XMAGE_AI_PUPPETEER_SERVER": host,
        "XMAGE_AI_PUPPETEER_PORT": str(port),
        "XMAGE_AI_PUPPETEER_DISABLE_WHATS_NEW": "1",
        "XMAGE_AI_PUPPETEER_PLAYERS_CONFIG": json.dumps(config),
    }
    # Private in-memory preferences: XMage clients otherwise share server/port/user settings in the
    # registry and concurrent spectators connect to each other's servers (see MemoryPreferencesFactory).
    tools = REPO_ROOT / "engine-tools" / "target" / "classes"
    if not (tools / "commanderlab" / "MemoryPreferencesFactory.class").exists():
        raise EngineError(f"{tools} is missing MemoryPreferencesFactory; run scripts\\setup.ps1 "
                          "(or: cd engine-tools; mvn -q package)")
    jvm.append("-Djava.util.prefs.PreferencesFactory=commanderlab.MemoryPreferencesFactory")
    cp = str(tools) + os.pathsep + engine.classpath("Mage.Client.Observer")
    args = [str(engine.java), *jvm, "-cp", cp, MAIN_CLASSES["Mage.Client.Observer"]]
    return group.start(name, args, client_dir(engine, privileged, "Mage.Client.Observer", "spectator"), privileged / "spectator.log", env)


def start_bridge(engine: Engine, group: ProcessGroup, port: int, username: str, deck: Path, mcp_port: int,
                 seat_dir: Path, heap_mb: int = 1024, table_id: str | None = None,
                 max_interactions_per_turn: int = 500, host: str = "localhost",
                 extra_jvm: list[str] | tuple[str, ...] = (), bridge_log: bool = True) -> subprocess.Popen:
    seat_dir.mkdir(parents=True, exist_ok=True)
    jvm = [JVM_OPENS, f"-Xmx{heap_mb}m", *extra_jvm,
           f"-Dxmage.bridge.server={host}", f"-Dxmage.bridge.port={port}",
           f"-Dxmage.bridge.username={username}", f"-Dxmage.bridge.deck={deck}",
           f"-Dxmage.bridge.mcpPort={mcp_port}",
           f"-Dxmage.bridge.errorlog={seat_dir / 'bridge_errors.log'}",
           *([f"-Dxmage.bridge.bridgelog={seat_dir / 'bridge.jsonl'}"] if bridge_log else []),
           # The bridge silently auto-answers everything once a seat passes this many interactions in a
           # turn (default 25, easily reached in four-player Commander). Our seat controller has its own
           # loop guard and the runner a stall watchdog, so keep the bridge's cut-off as a last resort only.
           f"-Dxmage.bridge.maxInteractionsPerTurn={max_interactions_per_turn}"]
    if table_id:
        jvm.append(f"-Dxmage.bridge.tableId={table_id}")
    if sys.platform == "darwin":
        jvm.append("-Dapple.awt.UIElement=true")
    args = [str(engine.java), *jvm, "-cp", engine.classpath("Mage.Client.Bridge"), MAIN_CLASSES["Mage.Client.Bridge"]]
    return group.start(f"bridge:{username}", args, client_dir(engine, seat_dir, "Mage.Client.Bridge", f"bridge-{username}"), seat_dir / "bridge.log", stdin_pipe=True)


def start_multi_bridge(engine: Engine, group: ProcessGroup, port: int, seats: dict[str, int], work_dir: Path,
                       heap_mb: int = 2048, max_interactions_per_turn: int = 500, host: str = "localhost",
                       extra_jvm: list[str] | tuple[str, ...] = ()) -> subprocess.Popen:
    """P5: every seat's bridge in one JVM (engine-tools `MultiSeatBridge`, keepAlive mode). Each seat keeps
    its own server session and MCP port; `seats` maps seat user name to MCP port."""
    tools = REPO_ROOT / "engine-tools" / "target" / "classes"
    if not (tools / "mage" / "client" / "bridge" / "MultiSeatBridge.class").exists():
        raise EngineError("engine-tools is not built (MultiSeatBridge missing): cd engine-tools; mvn -q package")
    work_dir.mkdir(parents=True, exist_ok=True)
    jvm = [JVM_OPENS, f"-Xmx{heap_mb}m", *extra_jvm,
           f"-Dxmage.bridge.errorlogDir={work_dir}",
           f"-Dxmage.bridge.maxInteractionsPerTurn={max_interactions_per_turn}"]
    if sys.platform == "darwin":
        jvm.append("-Dapple.awt.UIElement=true")
    seat_args = [a for name, mcp in seats.items() for a in ("--seat", f"{name}={mcp}")]
    first = os.environ.get("COMMANDER_LAB_PATCH_CLASSES", "")     # it may bring its own MultiSeatBridge (scripts/engine_overlay.py)
    cp = os.pathsep.join([*filter(None, [first]), str(tools), engine.classpath("Mage.Client.Bridge")])
    args = [str(engine.java), *jvm, "-cp", cp, "mage.client.bridge.MultiSeatBridge",
            "--server", host, "--port", str(port), *seat_args]
    return group.start("bridges", args, client_dir(engine, work_dir, "Mage.Client.Bridge", "bridges"), work_dir / "bridges.log", stdin_pipe=True)


def start_gui_client(engine: Engine, group: ProcessGroup, port: int, username: str, log: Path,
                     jvm_properties: dict[str, str] | None = None, host: str = "localhost") -> subprocess.Popen:
    """The XMage Swing client (mage-bench build) for the human seat, auto-connected to the local server.

    Only autoConnect is set (never autoStart), so the client opens the normal lobby;
    the human joins the waiting Commander table with their own deck.

    jvm_properties (from xmage_local.prepare_client_profile) give the client private seeded
    preferences and the owner's card images as a read-only fallback. Without them the client
    falls back to the JVM's default preferences (the shared registry node), as before.
    """
    jvm = [JVM_OPENS, "-Xmx2048m",
           "-Dxmage.aiPuppeteer.autoConnect=true", "-Dxmage.aiPuppeteer.disableWhatsNew=true",
           f"-Dxmage.aiPuppeteer.server={host}", f"-Dxmage.aiPuppeteer.port={port}",
           f"-Dxmage.aiPuppeteer.user={username}", "-Dxmage.aiPuppeteer.password="]
    cp = engine.classpath("Mage.Client")
    if jvm_properties:
        tools = REPO_ROOT / "engine-tools" / "target" / "classes"
        if not (tools / "commanderlab" / "SeededPreferencesFactory.class").exists():
            raise EngineError(f"{tools} is missing SeededPreferencesFactory; run: cd engine-tools; mvn -q package")
        cp = str(tools) + os.pathsep + cp
        jvm += [f"-D{k}={v}" for k, v in jvm_properties.items()]
    args = [str(engine.java), *jvm, "-cp", cp, MAIN_CLASSES["Mage.Client"]]
    return group.start("gui", args, engine.root / "Mage.Client", log)
