"""The pool worker (commander_lab/pool.py) and the round's pool scheduler (scripts/train_round.py run_pool)."""

import ast
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import train_round as tr  # noqa: E402

from commander_lab import pool  # noqa: E402

# module-level dicts that start empty and are filled at import from the repository, never from a game
FILLED_AT_IMPORT = {("competitive/roles.py", "BESPOKE"), ("csi/advisers.py", "ADVISERS"), ("staple/combos.py", "BY_PIECE")}
RESET = {("competitive/roles.py", "_CACHE"), ("csi/model.py", "_CARD_INFO"), ("csi/model.py", "_LAND_RANK"), ("csi/model.py", "_OURS"), ("csi/model.py", "_PAID"),
         ("csi/handplan.py", "_PLANS"), ("csi/win_enters.py", "_CACHE"), ("csi/borrowed.py", "_TEXTS"),
         ("csi/win_loops.py", "_ROLES"), ("csi/win_loops.py", "_DECKS"), ("csi/win_search.py", "_ROLES")}


def test_every_module_level_cache_is_known():
    """A new empty module-level container in the pilots must be reset per game or listed as import-time data."""
    found = set()
    base = ROOT / "commander_lab" / "agents"
    for f in base.rglob("*.py"):
        for node in ast.parse(f.read_text(encoding="utf-8")).body:
            target = node.target if isinstance(node, ast.AnnAssign) else (node.targets[0] if isinstance(node, ast.Assign) else None)
            v = getattr(node, "value", None)
            empty = (isinstance(v, ast.Dict) and not v.keys) or (isinstance(v, ast.List) and not v.elts) or (
                isinstance(v, ast.Call) and getattr(v.func, "id", "") in ("dict", "set", "list", "defaultdict", "OrderedDict") and not v.keywords
                and all(isinstance(a, ast.Name) for a in v.args))
            if isinstance(target, ast.Name) and empty:
                found.add((f.relative_to(base).as_posix(), target.id))
    assert found == FILLED_AT_IMPORT | RESET


def test_fresh_process_state_empties_the_caches():
    from commander_lab.agents.competitive import roles
    from commander_lab.agents.csi import win_enters, win_search

    roles.role_of("Sol Ring", None)
    win_search._ROLES["Sol Ring"] = frozenset({"rock"})
    win_enters.role({"name": "Leveler", "types": ["Artifact", "Creature"], "rules": ["x"]})
    assert roles._CACHE and win_enters._CACHE
    pool.fresh_process_state()
    assert not roles._CACHE and not win_search._ROLES and not win_enters._CACHE


class FakeSession:
    def __init__(self):
        self.up, self.stops = True, 0

    def alive(self):
        return self.up

    def stop(self):
        self.up, self.stops = False, self.stops + 1


def cfg_of(name):
    from commander_lab.config import load_config
    return load_config(ROOT / "configs" / "cedh" / name)


def test_session_store_reuses_only_a_matching_live_session(tmp_path):
    store, cfg, s = pool.SessionStore(tmp_path), cfg_of("pod-csi-v1.toml"), FakeSession()
    assert store.take(cfg) is None
    store.give_back(cfg, s)
    assert store.take(cfg) is s and s.stops == 0
    store.give_back(cfg, s)
    cfg.perf.server_heap_mb += 1                       # other JVM settings: not this session
    assert store.take(cfg) is None and s.stops == 1
    dead = FakeSession()
    store.give_back(cfg, dead)
    dead.up = False
    assert store.take(cfg) is None and dead.stops == 1


def cell(i, **kw):
    return {"id": f"c{i}", "games": 1, "run_seed": i, "game_seed": i, **kw}


def test_longest_first(monkeypatch):
    t = {"c1": 5.0, "c2": 90.0, "c3": None, "c4": 40.0}
    monkeypatch.setattr(tr, "expected_s", lambda c: t[c["id"]])
    assert [c["id"] for c in tr.longest_first([cell(i) for i in (1, 2, 3, 4)])] == ["c2", "c3", "c4", "c1"]


def test_run_pool_plays_every_cell_and_replays_a_lost_one(monkeypatch, tmp_path):
    """A worker that dies mid-job loses no game: the cell is played again on a new worker, once."""
    played = []

    class FakeWorker:
        def __init__(self, idx, port_base, round_dir, answers):
            self.idx, self.job, self.t0, self.answers, self.proc = idx, None, 0.0, answers, SimpleNamespace(pid=0)

        def give(self, c, job):
            self.job = c
            played.append(job["run_id"])
            assert job["game_seeds"] == [c["game_seed"]]
            if c["id"] == "c2" and played.count("r-c2") == 1:
                self.answers.put((self, None))
            else:
                self.answers.put((self, {"done": job["run_id"], "ok": True}))

        def finish(self):
            self.answers.put((self, None))     # its process ends: not a lost game (round perf-p01 crashed on it)

    monkeypatch.setattr(tr, "PoolWorker", FakeWorker)
    monkeypatch.setattr(tr, "config_text", lambda c: "")
    monkeypatch.setattr(tr, "RUNS", tmp_path)
    monkeypatch.setattr(tr, "expected_s", lambda c: None)
    (tmp_path / "cfg").mkdir()
    tr.run_pool("r", [cell(i) for i in range(5)], 2, 46000, tmp_path)
    assert sorted(played) == ["r-c0", "r-c1", "r-c2", "r-c2", "r-c3", "r-c4"]


def test_a_retired_worker_ending_does_not_stop_the_round(monkeypatch, tmp_path):
    """One long game, one short: the idle worker's process ends while the long game is still being played."""
    import threading

    class FakeWorker:
        def __init__(self, idx, port_base, round_dir, answers):
            self.idx, self.job, self.t0, self.answers, self.proc = idx, None, 0.0, answers, SimpleNamespace(pid=0)

        def give(self, c, job):
            self.job = c
            threading.Timer(0.5 if c["id"] == "c0" else 0.0, self.answers.put, [(self, {"done": job["run_id"], "ok": True})]).start()
            ended.append(c["id"]) if c["id"] == "c0" else None

        def finish(self):
            self.answers.put((self, None))

    ended, lines = [], []
    monkeypatch.setattr(tr, "PoolWorker", FakeWorker)
    monkeypatch.setattr(tr, "config_text", lambda c: "")
    monkeypatch.setattr(tr, "RUNS", tmp_path)
    monkeypatch.setattr(tr, "expected_s", lambda c: None)
    monkeypatch.setattr(tr, "stamp", lines.append)
    (tmp_path / "cfg").mkdir()
    tr.run_pool("r", [cell(0), cell(1)], 2, 46000, tmp_path)
    assert sum(x.startswith("END") for x in lines) == 2 and not any("LOST" in x for x in lines)


def test_worker_answers_each_job_and_survives_a_bad_one(tmp_path):
    import subprocess

    job = {"config": str(tmp_path / "missing.toml"), "games": 1, "seed": 1, "run_id": "x", "log": str(tmp_path / "x.log")}
    out = subprocess.run([sys.executable, "-m", "commander_lab.pool", "--dir", str(tmp_path / "w")], cwd=ROOT, text=True,
                         input=json.dumps(job) + "\n" + json.dumps(job | {"run_id": "y"}) + "\n", capture_output=True, timeout=60)
    ans = [json.loads(x) for x in out.stdout.splitlines()]
    assert out.returncode == 0 and [a["done"] for a in ans] == ["x", "y"] and not any(a["ok"] for a in ans)


def test_a_persons_table_keeps_every_view(tmp_path):
    """Engine patch 0018's switches are for headless seats: a person's client draws every state change."""
    from dataclasses import replace

    from commander_lab.runner import make_server, perf_jvm_flags

    (tmp_path / "Mage/target/classes/mage/game").mkdir(parents=True)
    (tmp_path / "Mage/target/classes/mage/game/LazyCardMap.class").write_bytes(b"")
    engine, cfg = SimpleNamespace(root=tmp_path), cfg_of("pod-csi-v1.toml")
    on = " ".join(perf_jvm_flags(make_server(cfg, engine, tmp_path).perf))
    assert "views.promptOnly" in on and "views.turnSnapshots" in on
    cfg.seats[0] = replace(cfg.seats[0], type="human")
    human = " ".join(perf_jvm_flags(make_server(cfg, engine, tmp_path).perf))
    assert "views.promptOnly" not in human and "views.turnSnapshots" not in human and "copy.lazyCards" in human


def test_an_engine_without_the_patch_is_refused(tmp_path):
    from commander_lab.engine import EngineError
    from commander_lab.runner import make_server

    with pytest.raises(EngineError, match="0018"):
        make_server(cfg_of("pod-csi-v1.toml"), SimpleNamespace(root=tmp_path), tmp_path)


def test_no_more_workers_than_the_memory_holds():
    assert pool.workers_that_fit(8, (10.8, 33.9)) == 5          # the machine round perf-w8 ran out on
    assert pool.workers_that_fit(4, (10.8, 33.9)) == 4
    assert pool.workers_that_fit(4, (33.0, 33.9)) == 1          # never none: one game is what a round needs to go on
    if sys.platform == "win32":
        used, limit = pool.commit_gb()
        assert 0 < used < limit


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__]))
