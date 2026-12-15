"""One round of the watch-and-fix loop: play several fully recorded cEDH games at once, then print a summary per game
(winner, how, length) and decision latency per seat (mean, p95) for the iteration notes.

    .venv\\Scripts\\python scripts\\cedh_iterate.py --round 01                       # four goldfish games, one per deck
    .venv\\Scripts\\python scripts\\cedh_iterate.py --round 05 --mode pod --games 4  # four-pilot CCA-001 pods
    .venv\\Scripts\\python scripts\\cedh_iterate.py --round 05 --summary-only

Games go to runs/iter-<round>-<name>/. The configs are the committed cEDH configs with recording switched to "full"
(decisions, plan state, events), written to runs/iter-<round>-configs/ (gitignored). No LLM seat is involved.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = ROOT / ".venv" / "Scripts" / "python.exe"
DECKS = ("bluefarm", "kinnan", "sisay", "rogthras")


def full_config(src: Path, dst: Path) -> Path:
    text = src.read_text(encoding="utf-8")
    assert 'recording = "benchmark"' in text, f"{src} has no benchmark recording line"
    text = text.replace('recording = "benchmark"', 'recording = "full"')
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(text, encoding="utf-8")
    return dst


def plan(round_id: str, mode: str, games: int, seed: int, decks: tuple[str, ...] = DECKS) -> list[tuple[str, Path, int]]:
    cfg_dir = ROOT / "runs" / f"iter-{round_id}-configs"
    jobs = []
    if mode == "goldfish":
        for i, deck in enumerate(DECKS):
            if deck not in decks:
                continue
            cfg = full_config(ROOT / "configs" / "cedh" / f"goldfish-{deck}.toml", cfg_dir / f"goldfish-{deck}.toml")
            jobs.append((f"goldfish-{deck}", cfg, seed + i))
    else:
        cfg = full_config(ROOT / "configs" / "cedh" / "cedh-pod-v1.toml", cfg_dir / "pod.toml")
        for i in range(games):
            jobs.append((f"pod-{i + 1}", cfg, seed + i))
    return jobs


PORT_BASE = 17400        # this driver's servers: 17400, 17420, ... (lab sims elsewhere start at 17171)
START_TIMEOUT_S = 300    # deck checks (~30 s) + server start (~10-20 s) + session; more than this is a stuck start


def _kill_tree(pid: int) -> None:
    """Stop one run's own process tree (its sim, bridges and server JVM), nothing else."""
    subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)


def _start(round_id: str, name: str, cfg: Path, seed: int, slot: int):
    run_id = f"iter-{round_id}-{name}"
    log_path = ROOT / "runs" / f"{run_id}.log"
    log = log_path.open("w", encoding="utf-8")
    env = dict(os.environ, COMMANDER_LAB_PORT_BASE=str(PORT_BASE + 20 * slot))
    p = subprocess.Popen([str(PY), "-m", "commander_lab", "sim", "--config", str(cfg), "--games", "1",
                          "--seed", str(seed), "--run-id", run_id],
                         cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, env=env)
    t0 = time.monotonic()
    while p.poll() is None and time.monotonic() - t0 < START_TIMEOUT_S:
        if "session ready" in log_path.read_text(encoding="utf-8", errors="replace"):
            print(f"{time.strftime('%H:%M:%S')} {name}: session ready after {time.monotonic() - t0:.0f} s "
                  f"(ports from {PORT_BASE + 20 * slot})", flush=True)
            return p, log, True
        time.sleep(2)
    ready = "session ready" in log_path.read_text(encoding="utf-8", errors="replace")
    return p, log, ready or p.poll() is not None


def play(round_id: str, jobs: list[tuple[str, Path, int]], _retried: bool = False) -> None:
    """Start the runs one after another, each on its own port range: a sim picks the first free server port when
    it starts, so two sims started together bind the same port and stall (seen in round 01). The next run starts
    once the previous one reports its session ready. A run that is not ready within START_TIMEOUT_S is a stuck
    start (iteration 04 sat at 'Loading cards...'): its own process tree is stopped and it is played again once."""
    procs = []
    stuck = []
    for slot, (name, cfg, seed) in enumerate(jobs):
        p, log, ok = _start(round_id, name, cfg, seed, slot)
        if not ok:
            print(f"{time.strftime('%H:%M:%S')} {name}: not ready after {START_TIMEOUT_S} s, stopping its own "
                  f"processes (pid {p.pid})", flush=True)
            _kill_tree(p.pid)
            p.wait()
            log.close()
            stuck.append((name, cfg, seed))
            continue
        procs.append((name, p, log, (name, cfg, seed)))
    retry = list(stuck)
    for name, p, log, job in procs:
        p.wait()
        log.close()
        print(f"{time.strftime('%H:%M:%S')} {name}: exit {p.returncode}", flush=True)
        if "join_table failed" in json.dumps(_games(ROOT / "runs" / f"iter-{round_id}-{name}")):
            print(f"{name}: harness start-up failure (card database)", flush=True)
            retry.append(job)
    if retry and not _retried:
        # a start-up failure (stuck server start, or a bridge that could not open the card database: "cardsDao is
        # null"); the game never began, so it is played again once
        import shutil
        for name, _cfg, _seed in retry:
            print(f"{name}: playing it again", flush=True)
            shutil.rmtree(ROOT / "runs" / f"iter-{round_id}-{name}", ignore_errors=True)
        play(round_id, retry, _retried=True)


def _games(run: Path) -> list[dict]:
    return [json.loads(g.read_text(encoding="utf-8")) for g in run.glob("*/game.json")]


def latency(game_dir: Path) -> dict[str, tuple[int, float, float]]:
    out = {}
    for f in sorted((game_dir / "decisions").glob("seat*.jsonl")):
        rows = [json.loads(line) for line in f.read_text(encoding="utf-8").splitlines() if line.strip()]
        if not rows or rows[0].get("player_type") == "inert":
            continue
        lat = sorted(float(r.get("latency_ms") or 0.0) for r in rows)
        p95 = lat[min(len(lat) - 1, int(0.95 * len(lat)))]
        out[rows[0]["player"]] = (len(lat), statistics.fmean(lat), p95)
    return out


def summary(round_id: str) -> None:
    for run in sorted((ROOT / "runs").glob(f"iter-{round_id}-*")):
        if not run.is_dir() or run.name.endswith("-configs"):
            continue
        for g in sorted(d for d in run.iterdir() if d.is_dir() and (d / "game.json").exists()):
            game = json.loads((g / "game.json").read_text(encoding="utf-8"))
            agents = json.loads((g / "agents.json").read_text(encoding="utf-8")) if (g / "agents.json").exists() else {}
            print(f"== {run.name} ({g.name}): {game.get('status')}/{game.get('termination_reason')}, "
                  f"winner {game.get('winner')}, {game.get('turns')} player-turns, "
                  f"elimination order {game.get('elimination_order')}")
            for seat, a in sorted(agents.items()):
                st = a.get("cedh") or {}
                if st:
                    print(f"   seat {seat}: plans {st.get('plan_selected')}, attempts {st.get('plan_attempts')}, "
                          f"last step {st.get('last_attempt')}, mulligans {st.get('mulligans')}")
            for player, (n, mean, p95) in latency(g).items():
                print(f"   {player}: {n} decisions, latency mean {mean:.1f} ms, p95 {p95:.1f} ms")
            print(f"   dir: {g.relative_to(ROOT)}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", required=True)
    ap.add_argument("--mode", choices=("goldfish", "pod"), default="goldfish")
    ap.add_argument("--games", type=int, default=4, help="pod mode: games in parallel")
    ap.add_argument("--seed", type=int, default=3000)
    ap.add_argument("--decks", default=",".join(DECKS), help="goldfish mode: which decks")
    ap.add_argument("--summary-only", action="store_true")
    a = ap.parse_args()
    if not a.summary_only:
        play(a.round, plan(a.round, a.mode, a.games, a.seed, tuple(a.decks.split(","))))
    summary(a.round)


if __name__ == "__main__":
    sys.exit(main())
