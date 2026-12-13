"""Headless batch simulation: seat rotation, limits, interruption and per-game recovery."""

from __future__ import annotations

import json
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from .config import LabConfig, SeatConfig
from .engine import Engine
from .factory import make_player
from .runner import GameOutcome, Server, new_game_id, prepare_seats, run_game


def seating_for(seats: list[SeatConfig], game_index: int, rotate: bool) -> list[SeatConfig]:
    """Rotate seat order each game so every configuration sits in every position equally often."""
    if not rotate:
        return list(seats)
    k = game_index % len(seats)
    return list(seats[k:]) + list(seats[:k])


def run_sim(cfg: LabConfig, run_id: str | None = None, log=print, engine: Engine | None = None) -> dict[str, Any]:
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
    results: list[GameOutcome] = []
    lock = threading.Lock()
    llm_requests = {"n": 0}
    started = time.monotonic()
    queue = list(range(cfg.sim.games))

    def worker(wid: int) -> None:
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
                    server = Server(engine, run_dir).start()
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
                    out = run_game(cfg, seats, players, run_dir, game_id, server, run_id, seeds[idx], stop=stop,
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
    (run_dir / "run_result.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary

