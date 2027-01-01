"""A pool worker: one process that plays job after job on the same XMage session (performance register P-01).

``python -m commander_lab.pool --dir <dir>`` reads one JSON job per line on stdin and answers each with one JSON line on
stdout (``{"done": run_id, ...}``); closing stdin ends it and its engine processes. A job is what one ``lab sim`` command
was: its own config, run id, seed, game seeds, records and log file. Only the processes behind it are kept: starting a
server, spectator and bridges costs 40-60 s, and a JVM that has just started plays its first games on uncompiled code.

A game must not be able to tell which games its process played before:

* engine: ids and random numbers are seeded per game (patches 0004, 0013), the bridge builds a new handler per table;
* pilots: a new Player per game, and ``fresh_process_state`` empties the module-level caches whose content could depend on
  an earlier game (a card's role is derived from the first copy seen; two caches are keyed by object address).

``scripts/train_round.py`` drives this. A job that needs other JVM settings or seat names gets a new session.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import traceback
from collections import Counter
from contextlib import nullcontext
from dataclasses import asdict
from pathlib import Path
from typing import Any


def fresh_process_state() -> None:
    """Empty every module-level cache that is filled from game data, as a new process would have them.

    Caches of pure functions (``lru_cache`` on text, tables read from the repository) stay: they give the same answer
    whoever asked first. tests/test_pool.py fails when a module gains an empty module-level dict that is in neither list.
    """
    from .agents.competitive import roles
    from .agents.csi import borrowed, handplan, model, win_enters, win_loops, win_search

    for cache in (roles._CACHE, model._CARD_INFO, model._LAND_RANK, model._OURS, model._PAID, handplan._PLANS,
                  win_loops._ROLES, win_loops._DECKS, win_search._ROLES, win_enters._CACHE, borrowed._TEXTS):
        cache.clear()


WORKER_GB = 3.8        # committed at its peak by one worker: server, spectator, bridges and Python (measured, perf-w5)
NODE_GB = 2.1          # the same for a worker whose engine is one process (perf.one_process); eight took 13 GB (perf-bn8)
RESERVE_GB = 3.0       # left for everything else on the machine


def worker_gb() -> float:
    """What one worker of this run commits. The switch is the whole run's: COMMANDER_LAB_PERF reaches every worker."""
    return NODE_GB if "one_process=true" in os.environ.get("COMMANDER_LAB_PERF", "").replace(" ", "") else WORKER_GB


def commit_gb() -> tuple[float, float] | None:
    """(in use, limit) of the memory Windows can promise, RAM and page file together; None elsewhere."""
    if os.name != "nt":
        return None
    import ctypes

    class Info(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), *((n, ctypes.c_size_t) for n in (
            "total", "limit", "peak", "phys", "avail", "cache", "ktotal", "kpaged", "knonpaged", "page")),
            *((n, ctypes.c_ulong) for n in ("handles", "processes", "threads"))]

    i = Info()
    i.cb = ctypes.sizeof(i)
    if not ctypes.windll.psapi.GetPerformanceInfo(ctypes.byref(i), i.cb):
        return None
    return i.total * i.page / 2**30, i.limit * i.page / 2**30


def workers_that_fit(wanted: int, commit: tuple[float, float] | None = None) -> int:
    """At most `wanted` workers, as many as the machine can promise memory to, at least one. Eight on a 34 GB limit ran it
    out: six of 24 games died with their servers, and any other program could have (round perf-w8)."""
    commit = commit or commit_gb()
    if commit is None:
        return wanted
    return max(1, min(wanted, int((commit[1] - commit[0] - RESERVE_GB) / worker_gb())))


def session_key(cfg: Any) -> str:
    """What a session was started with: a job with the same key can use it."""
    seats: Any = len(cfg.seats) if cfg.perf.reuse_seats else sorted(s.name for s in cfg.seats)
    return json.dumps({"seats": seats, "perf": asdict(cfg.perf),
                       "interactions": cfg.game.bridge_max_interactions_per_turn,
                       "engine_seed": cfg.game.engine_seed}, sort_keys=True, default=str)


class SessionStore:
    """The sessions a worker process keeps between runs (one per key, and only the last key: memory)."""

    def __init__(self, directory: Path, log=print):
        self.dir = directory
        self.log = log
        self._kept: dict[str, Any] = {}

    def take(self, cfg: Any) -> Any | None:
        session = self._kept.pop(session_key(cfg), None)
        self.close()                                       # another key's engine would only hold memory
        if session is not None and not session.alive():
            session.stop()
            session = None
        return session

    def give_back(self, cfg: Any, session: Any) -> None:
        key = session_key(cfg)
        if key in self._kept or not session.alive():
            session.stop()
        else:
            self._kept[key] = session

    def close(self) -> None:
        for s in self._kept.values():
            s.stop()
        self._kept.clear()


class StackSampler:
    """Where the pilots' time goes: every 10 ms the stack of each seat thread, counted per function (each once a sample).

    On with COMMANDER_LAB_PYPROFILE=<folder>; writes <run id>.txt there. Costs a few percent, so not for timing runs."""

    def __init__(self, out: Path):
        self.out, self.total = out, 0
        self.inclusive: Counter = Counter()
        self.leaf: Counter = Counter()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def __enter__(self) -> "StackSampler":
        self._thread.start()
        return self

    def _run(self) -> None:
        while not self._stop.wait(0.01):
            for frame in list(sys._current_frames().values()):
                names = []
                while frame is not None:
                    names.append(f"{Path(frame.f_code.co_filename).name}:{frame.f_code.co_name}")
                    frame = frame.f_back
                if not any(n.startswith("player.py:") for n in names):
                    continue                              # waiting for the engine, or not a seat
                self.total += 1
                self.leaf[names[0]] += 1
                self.inclusive.update(set(names))

    def __exit__(self, *exc: Any) -> None:
        self._stop.set()
        self._thread.join()
        self.out.parent.mkdir(parents=True, exist_ok=True)
        rows = [f"{self.total} samples in a pilot"]
        for title, c in (("inclusive", self.inclusive), ("leaf", self.leaf)):
            rows += ["", title] + [f"{100 * n / max(1, self.total):5.1f}%  {k}" for k, n in c.most_common(70)]
        self.out.write_text("\n".join(rows) + "\n", encoding="utf-8")


def play(job: dict, store: SessionStore, engine: Any) -> dict:
    """One job, as `lab sim --config --games --seed --run-id` would play it."""
    from .config import load_config
    from .report import collect, compute_stats, render_markdown
    from .sim import run_sim

    fresh_process_state()
    cfg = load_config(job["config"])
    cfg.sim.games = int(job["games"])
    cfg.sim.concurrency = 1
    cfg.sim.seed = int(job["seed"])
    if cfg.has_human or cfg.llm_seats:
        raise ValueError("pool workers play engine-only games")
    with open(job["log"], "a", encoding="utf-8") as fh:
        def log(msg: str) -> None:
            fh.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
            fh.flush()

        store.log = log
        summary = run_sim(cfg, run_id=job["run_id"], log=log, engine=engine, sessions=store, game_seeds=job.get("game_seeds"))
        fh.write(json.dumps(summary, indent=2) + "\n")
    run_dir = Path(summary["run_dir"])
    stats = compute_stats(collect([run_dir]))
    (run_dir / "report.md").write_text(render_markdown(stats), encoding="utf-8")
    (run_dir / "report.json").write_text(json.dumps(stats, indent=2, default=str), encoding="utf-8")
    return summary


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dir", type=Path, required=True, help="where the sessions' server, spectator and bridge logs go")
    a = ap.parse_args()
    from .engine import Engine

    a.dir.mkdir(parents=True, exist_ok=True)
    answers = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr                               # a stray print must not look like an answer
    store, engine = SessionStore(a.dir), Engine()
    try:
        for line in sys.stdin:
            if not line.strip():
                continue
            job = json.loads(line)
            try:
                prof = os.environ.get("COMMANDER_LAB_PYPROFILE")
                with StackSampler(Path(prof) / f"{job['run_id']}.txt") if prof else nullcontext():
                    res = {"done": job["run_id"], "ok": True, "completed": play(job, store, engine)["completed"]}
            except Exception as exc:  # noqa: BLE001 - reported to the round, which plays the job again on a new worker
                traceback.print_exc()
                res = {"done": job["run_id"], "ok": False, "error": f"{type(exc).__name__}: {exc}"}
            answers.write(json.dumps(res) + "\n")
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
