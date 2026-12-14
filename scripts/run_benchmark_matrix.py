"""Run the controlled benchmark (P12): each configuration through scripts/perf_bench.py, then the table.

Usage (PowerShell, from the repository root):
    .venv\\Scripts\\python scripts\\run_benchmark_matrix.py --games 10 --prefix bench
    .venv\\Scripts\\python scripts\\run_benchmark_matrix.py --games 10 --only B3,B4      # a subset
    .venv\\Scripts\\python scripts\\run_benchmark_matrix.py --table-only --prefix bench  # rebuild the table

Every level uses the same decks, agents and per-game seeds; levels from B0s on also seed the engine, so they
play the same games and can be compared game by game. Runs go to runs/<prefix>-<level>-c<concurrency>/, the
table to docs/performance/results-<prefix>.md. No LLM is involved (Generalist agents only).
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# level -> (config, description). B5 and B6 need direct headless integration (P7), which is not
# implemented: see docs/performance/p7-direct-integration.md. "B6*" applies B6's optimised logging to B4.
LEVELS = {
    "B0": ("configs/core-combat-pod-v1.toml", "original implementation (unseeded engine)"),
    "B0s": ("configs/perf/b0-seeded.toml", "original implementation, engine seeded (same games as B1+)"),
    "B1": ("configs/perf/b1-reduced-waiting.toml", "reduced polling and waiting"),
    "B2": ("configs/perf/b2-persistent-server.toml", "B1 + persistent server"),
    "B3": ("configs/perf/b3-persistent-clients.toml", "B1 + persistent server, spectator and bridges"),
    "B4": ("configs/perf/b4-communication.toml", "B3 + optimised communication and server views"),
    "B6*": ("configs/perf/b6-logging.toml", "B4 + benchmark recording (optimised logging, no direct integration)"),
    "B7": ("configs/perf/b7-parallel.toml", "B6* + one bridge JVM, serial GC, sized heaps; for parallel workers"),
}
DEFAULT = ["B0s", "B1", "B2", "B3", "B4", "B6*"]


def run_id(prefix: str, level: str, conc: int) -> str:
    return f"{prefix}-{level.lower().replace('*', 'x')}-c{conc}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=10)
    ap.add_argument("--concurrency", type=int, default=1)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--prefix", default="bench")
    ap.add_argument("--only", help="comma-separated levels, e.g. B0s,B4")
    ap.add_argument("--table-only", action="store_true")
    a = ap.parse_args()
    levels = a.only.split(",") if a.only else DEFAULT
    for lv in levels:
        if lv not in LEVELS:
            ap.error(f"unknown level {lv}; known: {', '.join(LEVELS)}")
    py = sys.executable
    if not a.table_only:
        for lv in levels:
            cfg, desc = LEVELS[lv]
            rid = run_id(a.prefix, lv, a.concurrency)
            print(f"== {lv}: {desc} -> runs/{rid}", flush=True)
            rc = subprocess.call([py, str(REPO / "scripts" / "perf_bench.py"), "--config", cfg, "--games", str(a.games),
                                  "--concurrency", str(a.concurrency), "--seed", str(a.seed), "--run-id", rid,
                                  "--label", f"{lv} c{a.concurrency}"], cwd=str(REPO))
            print(f"== {lv} exit code {rc}", flush=True)
    runs = [REPO / "runs" / run_id(a.prefix, lv, a.concurrency) for lv in levels]
    runs = [r for r in runs if (r / "perf.json").exists()]
    if not runs:
        print("no perf.json found")
        return 1
    out = REPO / "docs" / "performance" / f"results-{a.prefix}-c{a.concurrency}.md"
    return subprocess.call([py, str(REPO / "scripts" / "perf_table.py"), "--baseline", str(runs[0]),
                            "--out", str(out), *map(str, runs)], cwd=str(REPO))


if __name__ == "__main__":
    raise SystemExit(main())
