"""Headless batch simulation: seat rotation, limits, interruption and per-game recovery."""

from __future__ import annotations

import json
import os
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from .config import LabConfig, SeatConfig
from .engine import Engine
from .factory import make_player
from .runner import GameOutcome, Server, make_server, new_game_id, prepare_seats, run_game


def _scenario(cfg, idx: int) -> str | None:
    """Engine patch 0011: the position file game `idx` starts from, if the run lists any."""
    files = cfg.game.scenario_files
    if not files:
        return None
    assert len(files) == cfg.sim.games, "scenario_files needs one file per game"
    return str(files[idx])


def seating_for(seats: list[SeatConfig], game_index: int, rotate: bool) -> list[SeatConfig]:
    """Rotate seat order each game so every configuration sits in every position equally often."""
    if not rotate:
        return list(seats)
    k = game_index % len(seats)
    return list(seats[k:]) + list(seats[:k])


def shard_of(text: str | None) -> tuple[int, int] | None:
    """"k/n" -> (k, n) with 0 <= k < n; None when unset."""
    if not text:
        return None
    k, n = (int(x) for x in text.split("/"))
    if not 0 <= k < n:
        raise ValueError(f"bad shard {text!r}")
    return k, n


def never_started(out: GameOutcome) -> bool:
    """A game the engine failed before its first turn: an infrastructure failure, not a result."""
    return out.status == "failed" and out.termination_reason in ("engine_error", "session_start_failed", "start_stall") \
        and not out.turns


def set_aside(out: GameOutcome) -> None:
    """Move a game that never started out of the run's game records (to aborted-<game id>), keeping it."""
    d = out.game_dir
    if d is not None and d.exists():
        try:
            d.rename(d.with_name("aborted-" + d.name))
        except OSError:
            pass          # a file still open (Windows): the gate then reads it as a failed game


def run_sim(cfg: LabConfig, run_id: str | None = None, log=print, engine: Engine | None = None, sessions: Any = None,
            game_seeds: list[int] | None = None) -> dict[str, Any]:
    """``sessions`` (pool.SessionStore): take the worker's session from it and give it back, instead of starting and
    stopping one for this run. ``game_seeds``: the game seeds themselves (COMMANDER_LAB_GAME_SEEDS as an argument)."""
    run_id = run_id or time.strftime("sim-%Y%m%d-%H%M%S")
    run_dir = Path(cfg.sim.output_dir) / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "run.json").write_text(json.dumps({
        "run_id": run_id, "config": str(cfg.source) if cfg.source else None, "games": cfg.sim.games,
        "concurrency": cfg.sim.concurrency, "seed": cfg.sim.seed, "started": time.time(),
        "seats": [{"name": s.name, "type": s.type, "deck": str(s.deck), "model": s.model} for s in cfg.seats],
    }, indent=2), encoding="utf-8")
    engine = engine or Engine()
    cfg.seats = prepare_seats(cfg, run_dir, log=log)
    stop = threading.Event()
    rng = random.Random(cfg.sim.seed)
    seeds = [rng.randrange(2**31) for _ in range(cfg.sim.games)]
    # COMMANDER_LAB_GAME_SEEDS="s1,s2,...": the game seeds themselves (one per game), replacing those derived from the
    # run seed; lets a round replay or play chosen deals (scripts/train_round.py --layout gf24 / --replay-of)
    forced = os.environ.get("COMMANDER_LAB_GAME_SEEDS")
    if game_seeds:
        forced = ",".join(str(int(x)) for x in game_seeds)
    if forced:
        seeds = [int(x) for x in forced.split(",") if x.strip()]
        assert len(seeds) == cfg.sim.games, "COMMANDER_LAB_GAME_SEEDS needs one seed per game"
    results: list[GameOutcome] = []
    lock = threading.Lock()
    llm_requests = {"n": 0}
    started = time.monotonic()
    queue = list(range(cfg.sim.games))
    # COMMANDER_LAB_SHARD="k/n": this process plays games k, k+n, k+2n, ... of the run, with the run's own seeds, so
    # n processes (each on its own port range) play one batch in parallel (scripts/goldfish_gate.py --shards)
    shard = shard_of(os.environ.get("COMMANDER_LAB_SHARD"))
    if shard is not None:
        queue = [i for i in queue if i % shard[1] == shard[0]]
    # COMMANDER_LAB_GAMES="2,5,6": only these game numbers (1-based) of the run, e.g. to replay games that never started
    only = os.environ.get("COMMANDER_LAB_GAMES")
    if only:
        wanted = {int(x) - 1 for x in only.split(",") if x.strip()}
        queue = [i for i in queue if i in wanted]
    attempts: dict[int, int] = {}

    def worker(wid: int) -> None:
        if cfg.perf.persistent_session:
            return session_worker(wid)
        server: Server | None = None
        try:
            while not stop.is_set():
                with lock:
                    if not queue:
                        return
                    if cfg.sim.max_total_minutes and time.monotonic() - started > cfg.sim.max_total_minutes * 60:
                        log("run time limit reached; not starting more games")
                        return
                    if cfg.sim.max_total_llm_requests is not None and llm_requests["n"] >= cfg.sim.max_total_llm_requests:
                        log("LLM request budget for the run is used up; not starting more games")
                        return
                    idx = queue.pop(0)
                recycle = server is not None and server.games >= cfg.sim.games_per_server
                if server is None or not server.alive() or recycle:
                    if server:
                        server.stop()
                    log(f"worker {wid}: starting XMage server" + (" (recycling after "
                        f"{cfg.sim.games_per_server} games)" if recycle else ""))
                    server = make_server(cfg, engine, run_dir).start()
                server.games += 1
                seats = seating_for(cfg.seats, idx, cfg.sim.rotate_seats)
                game_id = new_game_id(idx + 1)
                game_dir = run_dir / game_id
                players = {}
                for i, s in enumerate(seats):
                    p = make_player(cfg, s, i, game_dir, seeds[idx] + i)
                    if p is not None:
                        players[i] = p
                log(f"game {idx + 1}/{cfg.sim.games} {game_id}: " + ", ".join(f"{s.name}({s.type})" for s in seats))
                try:
                    out = run_game(cfg, seats, players, run_dir, game_id, server, run_id, seeds[idx], scenario_file=_scenario(cfg, idx), stop=stop,
                                   on_status=log)
                except Exception as exc:  # recover: record and continue with the next game
                    log(f"game {game_id} crashed: {type(exc).__name__}: {exc}")
                    out = GameOutcome(game_id=game_id, status="failed", termination_reason="crash", game_dir=game_dir)
                    server.stop()
                    server = None
                if out.status != "completed" and server is not None:
                    server.stop()  # a failed or timed-out game may leave the server in a bad state
                    server = None
                with lock:
                    results.append(out)
                    try:
                        meta = json.loads((game_dir / "game.json").read_text(encoding="utf-8"))
                        llm_requests["n"] += sum((t.get("llm_requests") or 0) for t in meta.get("telemetry", {}).values())
                    except (OSError, ValueError):
                        pass
                log(f"game {game_id}: {out.status} ({out.termination_reason}) winner={out.winner} turns={out.turns}")
        finally:
            if server:
                server.stop()

    def next_index() -> int | None:
        with lock:
            if not queue:
                return None
            if cfg.sim.max_total_minutes and time.monotonic() - started > cfg.sim.max_total_minutes * 60:
                log("run time limit reached; not starting more games")
                return None
            return queue.pop(0)

    def session_worker(wid: int) -> None:
        """P4+P5: one persistent server, spectator and set of bridges per worker (see session.py)."""
        from .session import WorkerSession

        session: WorkerSession | None = sessions.take(cfg) if sessions is not None else None
        names = [s.name for s in cfg.seats]
        try:
            while not stop.is_set():
                idx = next_index()
                if idx is None:
                    return
                perf = cfg.perf
                rss = session.server_rss_mb() if session is not None else None
                recycle = session is not None and (
                    (perf.session_max_games and session.games >= perf.session_max_games)
                    or (perf.session_max_server_rss_mb and rss and rss > perf.session_max_server_rss_mb))
                if session is None or not session.alive() or recycle:
                    if session:
                        log(f"worker {wid}: recycling session after {session.games} games"
                            + (f" (server RSS {rss:.0f} MB)" if rss else ""))
                        session.stop()
                    session = None
                    starting = None
                    try:
                        starting = WorkerSession(cfg, engine, sessions.dir if sessions is not None else run_dir, wid, log=log)
                        session = starting.start(names)
                    except BaseException as exc:
                        if starting is not None:
                            starting.stop()  # the server, spectator and bridges the failed start had already launched
                        if not isinstance(exc, Exception):
                            raise
                        # count the game as failed, try again next game
                        log(f"worker {wid}: session start failed: {type(exc).__name__}: {exc}")
                        if attempts.get(idx, 0) < 2:
                            # no game was played: try this game again on a new session
                            attempts[idx] = attempts.get(idx, 0) + 1
                            with lock:
                                queue.insert(0, idx)
                            continue
                        game_id = new_game_id(idx + 1)
                        with lock:
                            results.append(GameOutcome(game_id=game_id, status="failed",
                                                       termination_reason="session_start_failed",
                                                       game_dir=run_dir / game_id))
                        continue
                seats = seating_for(cfg.seats, idx, cfg.sim.rotate_seats)
                game_id = new_game_id(idx + 1)
                game_dir = run_dir / game_id
                players = {}
                for i, s in enumerate(seats):
                    p = make_player(cfg, s, i, game_dir, seeds[idx] + i)
                    if p is not None:
                        players[i] = p
                log(f"game {idx + 1}/{cfg.sim.games} {game_id}: " + ", ".join(f"{s.name}({s.type})" for s in seats))
                try:
                    out = run_game(cfg, seats, players, run_dir, game_id, session.server, run_id, seeds[idx], scenario_file=_scenario(cfg, idx),
                                   stop=stop, on_status=log, session=session)
                except Exception as exc:  # recover: record and continue with the next game
                    log(f"game {game_id} crashed: {type(exc).__name__}: {exc}")
                    out = GameOutcome(game_id=game_id, status="failed", termination_reason="crash", game_dir=game_dir)
                    session.broken = True
                if out.status != "completed" or session.broken:
                    session.stop()
                    session = None
                if never_started(out) and attempts.get(idx, 0) < 2:
                    # the game failed before its first turn (gate run csi-dev40e: 'Bridge processor is shut down' at
                    # join_table while eight shards started at once): set its record aside and play it again
                    attempts[idx] = attempts.get(idx, 0) + 1
                    set_aside(out)
                    log(f"game {game_id}: never started; playing game {idx + 1} again")
                    with lock:
                        queue.insert(0, idx)
                    continue
                with lock:
                    results.append(out)
                log(f"game {game_id}: {out.status} ({out.termination_reason}) winner={out.winner} turns={out.turns}")
        finally:
            if session and sessions is not None and not stop.is_set():
                sessions.give_back(cfg, session)
            elif session:
                session.stop()

    try:
        with ThreadPoolExecutor(max_workers=cfg.sim.concurrency) as ex:
            futures = [ex.submit(worker, w) for w in range(cfg.sim.concurrency)]
            while any(not f.done() for f in futures):
                time.sleep(0.5)
            for f in futures:
                f.result()
    except KeyboardInterrupt:
        log("interrupted: stopping after current games are recorded")
        stop.set()
    summary = {"run_id": run_id, "run_dir": str(run_dir), "games": len(results),
               "completed": sum(1 for r in results if r.status == "completed"),
               "statuses": {s: sum(1 for r in results if r.status == s) for s in {r.status for r in results}},
               "llm_requests": llm_requests["n"], "interrupted": stop.is_set()}
    name = "run_result.json" if shard is None else f"run_result-{shard[0]}of{shard[1]}.json"
    (run_dir / name).write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary

