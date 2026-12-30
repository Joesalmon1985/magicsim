"""The spectator and bridges have their own working folders, and a failed start leaves no process behind.

All fakes: no engine and no game. The processes that must be stopped are small Python sleepers, started as the lab starts its JVMs."""

import json
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]

from commander_lab import engine as eng  # noqa: E402
from commander_lab import runner, session as ses, sim  # noqa: E402
from commander_lab.config import load_config  # noqa: E402

REFUSED = "java.io.IOException: Can not find a free port for use.\n"
TABLE = "AI Puppeteer: waiting for 3 bridge client(s) to join table 00000000-0000-0000-0000-000000000001\n"
SLEEP = [sys.executable, "-c", "import time; time.sleep(120)"]


def cfg_of():
    return load_config(ROOT / "configs" / "cedh" / "pod-csi-v1.toml")


class Group:
    """A ProcessGroup that only notes where each process would run."""

    def __init__(self):
        self.cwds = {}

    def start(self, name, args, cwd, log_path, env=None, stdin_pipe=False):
        self.cwds[name] = Path(cwd)


def fake_engine(tmp_path, monkeypatch):
    mark = tmp_path / "engine-tools/target/classes"
    for f in ("commanderlab/MemoryPreferencesFactory.class", "mage/client/bridge/MultiSeatBridge.class"):
        (mark / f).parent.mkdir(parents=True, exist_ok=True)
        (mark / f).write_bytes(b"")
    monkeypatch.setattr(eng, "REPO_ROOT", tmp_path)
    for module, cards in (("Mage.Client.Observer", b"watched cards"), ("Mage.Client.Bridge", b"played cards")):
        (tmp_path / module / "db").mkdir(parents=True)
        (tmp_path / module / "db" / "cards.h2.mv.db").write_bytes(cards)
    return SimpleNamespace(java="java", root=tmp_path, classpath=lambda m: "x")


def test_every_client_process_runs_in_its_own_folder_with_a_db(tmp_path, monkeypatch):
    engine, g = fake_engine(tmp_path, monkeypatch), Group()
    a, b = tmp_path / "s1", tmp_path / "s2"
    eng.start_spectator(engine, g, 1, a, {}, name="spec-a")
    eng.start_spectator(engine, g, 1, b, {}, name="spec-b")
    eng.start_bridge(engine, g, 1, "A", Path("d"), 2, a / "seat0")
    eng.start_bridge(engine, g, 1, "B", Path("d"), 3, a / "seat1")
    eng.start_multi_bridge(engine, g, 1, {"C": 4}, b / "bridges")
    assert len(set(g.cwds.values())) == 5
    for d in g.cwds.values():
        assert (d / "db" / "cards.h2.mv.db").read_bytes().endswith(b" cards") and d.name == eng.CLIENT_DIR
        assert d.is_relative_to(tmp_path)
    eng.release_client_dirs(a)
    assert not g.cwds["spec-a"].exists() and not g.cwds["bridge:A"].exists() and g.cwds["spec-b"].exists()


def test_a_good_end_leaves_a_seed_for_the_next_client(tmp_path):
    engine, shared = SimpleNamespace(root=tmp_path / "e"), tmp_path / "e/Mage.Client.Bridge/db/cards.h2.mv.db"
    seed = tmp_path / "e/Mage.Client.Bridge/db-seed/bridges.mv.db"

    def play(run, wrote, ended_well=True):
        db = eng.client_dir(engine, tmp_path / run, "Mage.Client.Bridge", "bridges") / "db" / "cards.h2.mv.db"
        began = db.read_bytes() if db.exists() else None
        if wrote:
            db.write_bytes(wrote)
        eng.release_client_dirs(tmp_path / run, ended_well)
        return began

    assert play("a", b"cold", ended_well=False) is None and not seed.exists()     # nothing to start from: XMage fills it
    assert play("b", b"warm cards") is None and seed.read_bytes() == b"warm cards"
    assert play("c", b"less") == b"warm cards" and seed.read_bytes() == b"warm cards"
    assert play("d", b"warm cards and more") == b"warm cards" and seed.read_bytes() == b"warm cards and more"
    shared.parent.mkdir(parents=True)
    shared.write_bytes(b"old shared")
    assert play("e", None) == b"warm cards and more"                                # the seed goes before the shared one
    eng.client_dir(engine, tmp_path / "f", "Mage.Client.Bridge", "bridges")
    eng.drop_seeds(tmp_path / "f")
    assert not seed.exists() and play("g", None) == b"old shared"


def started_session(tmp_path):
    s = ses.WorkerSession(cfg_of(), None, tmp_path, 0, log=lambda m: None)
    s.start_s = 1.0
    db = eng.client_dir(SimpleNamespace(root=tmp_path), s.dir, "Mage.Client.Observer", "spectator") / "db"
    (db / "cards.h2.mv.db").write_bytes(b"x")
    (db / "cards.h2.trace.db").write_bytes(b"trace")
    s.group.start("spectator", SLEEP, s.dir, s.dir / "spectator.log")
    return s


def test_the_folder_goes_when_the_session_ends_well_and_stays_after_a_failure(tmp_path):
    good = started_session(tmp_path / "good")
    good.stop()
    assert not (good.dir / eng.CLIENT_DIR).exists() and (good.dir / "spectator.log").exists()
    assert good.group.procs["spectator"].poll() is not None
    bad = started_session(tmp_path / "bad")
    bad.broken = True
    bad.stop()
    kept = bad.dir / eng.CLIENT_DIR / "db"
    assert (kept / "cards.h2.trace.db").exists() and not (kept / "cards.h2.mv.db").exists()
    never = started_session(tmp_path / "never")
    never.start_s = None
    never.stop()
    assert (never.dir / eng.CLIENT_DIR).exists()


def test_a_server_that_fails_to_start_is_stopped(tmp_path, monkeypatch):
    seen = {}

    def fail(engine, group, port, run_dir, **kw):
        seen["p"] = group.start("server", SLEEP, run_dir, run_dir / "server.log")
        raise eng.EngineError("XMage server start: timed out")

    monkeypatch.setattr(runner, "start_server", fail)
    monkeypatch.setattr(runner, "release_server_dir", lambda e, d: None)
    with pytest.raises(eng.EngineError):
        runner.Server(None, tmp_path).start()
    assert seen["p"].poll() is not None


def test_sim_stops_what_a_failed_session_start_launched(tmp_path, monkeypatch):
    launched = []

    def start(self, names):
        self.dir.mkdir(parents=True, exist_ok=True)
        launched.append(self.group.start("server", SLEEP, self.dir, self.dir / "server.log"))
        launched.append(self.group.start("spectator", SLEEP, self.dir, self.dir / "spectator.log"))
        raise eng.EngineError("spectator health server: timed out")

    monkeypatch.setattr(ses.WorkerSession, "start", start)
    monkeypatch.setattr(sim, "prepare_seats", lambda cfg, run_dir, log=print: cfg.seats)
    cfg = cfg_of()
    cfg.sim.output_dir, cfg.sim.games, cfg.sim.concurrency, cfg.perf.persistent_session = tmp_path, 1, 1, True
    out = sim.run_sim(cfg, run_id="r", log=lambda m: None, engine=SimpleNamespace())
    assert out["statuses"] == {"failed": 1} and len(launched) == 6
    assert all(p.poll() is not None for p in launched)


def test_the_port_watch_reads_only_what_is_new(tmp_path):
    log = tmp_path / "spectator.log"
    watch = eng.PortWatch(log)
    watch.check()                       # no log yet
    log.write_text("starting\n")
    watch.check()
    with open(log, "a") as f:
        f.write("java.io.IOException: Can not find a free ")
    watch.check()                       # half a line: read again next time
    with open(log, "a") as f:
        f.write("port for use.\n")
    with pytest.raises(eng.PortError):
        watch.check()


def waiting_session(tmp_path, monkeypatch, refusals):
    """A session whose spectator is refused a port `refusals` times: then /wait-for-ready never answers."""
    s = ses.WorkerSession(cfg_of(), None, tmp_path, 0, log=lambda m: None)
    s.dir.mkdir(parents=True)
    starts, never = [], threading.Event()

    def start_spectator():
        log = s.dir / "spectator.log"
        log.write_text(REFUSED if len(starts) < refusals else "keepAlive: ready for commands\n")
        starts.append(1)
        s.spectator = SimpleNamespace(stdin=SimpleNamespace(write=lambda b: None, flush=lambda: None))
        s._port_watch = eng.PortWatch(log)

    def post(url, body, timeout):
        if len(starts) <= refusals:
            never.wait(20)
        return {"ready": True, "tableId": "t"}

    monkeypatch.setattr(s, "_start_spectator", start_spectator)
    monkeypatch.setattr(ses, "_post_json", post)
    start_spectator()
    return s, starts


def test_a_refused_port_starts_the_spectator_again_at_once(tmp_path, monkeypatch):
    s, starts = waiting_session(tmp_path, monkeypatch, refusals=2)
    t0 = time.monotonic()
    table, _ = s.begin_game(tmp_path / "g", [], {})
    assert table == "t" and len(starts) == 3 and time.monotonic() - t0 < 5
    assert (s.dir / "spectator-port-refused-2.log").read_text() == REFUSED


def test_a_refused_port_is_tried_only_a_few_times(tmp_path, monkeypatch):
    s, starts = waiting_session(tmp_path, monkeypatch, refusals=99)
    with pytest.raises(eng.PortError):
        s.begin_game(tmp_path / "g", [], {})
    assert len(starts) == eng.PORT_TRIES


def test_a_game_with_its_own_spectator_retries_too(tmp_path, monkeypatch):
    """run_game without a session (race.py, `lab play`): the first spectator is refused, the second makes the table."""
    cfg = cfg_of()
    seats = [type(cfg.seats[0])(**{**cfg.seats[0].__dict__, "type": "human"})]
    seats[0].deck.read_text(encoding="utf-8")
    starts, stopped, released = [], [], []

    def spectator(engine, group, port, game_dir, config, **kw):
        (game_dir / "privileged").mkdir(parents=True, exist_ok=True)
        (game_dir / "privileged" / "spectator.log").write_text(REFUSED if not starts else TABLE)
        starts.append(1)
        done = len(starts) > 1
        return SimpleNamespace(poll=lambda: 0 if done else None, returncode=0)

    monkeypatch.setattr(runner, "start_spectator", spectator)
    monkeypatch.setattr(runner.ProcessGroup, "stop", lambda self, name, grace=5.0: stopped.append(name))
    monkeypatch.setattr(runner, "release_client_dirs", lambda d, well: released.append((d, well)))
    monkeypatch.setattr(runner, "never_played", lambda out: False)                 # nothing is played here
    server = SimpleNamespace(engine=SimpleNamespace(version=lambda: {}), port=1, host="127.0.0.1", unreported_start_s=None,
                             alive=lambda: True)
    t0 = time.monotonic()
    out = runner.run_game(cfg, seats, {}, tmp_path, "g", server, "r")
    assert out.status == "completed" and len(starts) == 2 and "spectator" in stopped and time.monotonic() - t0 < 10
    assert released == [(tmp_path / "g", True)]
    assert not json.loads((tmp_path / "g" / "game.json").read_text(encoding="utf-8"))["errors"]
