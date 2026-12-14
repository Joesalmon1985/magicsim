"""Markdown table from perf.json files written by scripts/perf_bench.py.

Usage:
    python scripts/perf_table.py runs/perf-b0-c1 runs/perf-b0-c2 ... [--baseline runs/perf-b0-c1] [--out table.md]

Failed, timed-out and interrupted games are counted: throughput is completed games per hour of batch wall
time, and the failure rate is (games - completed) / games. Durations are per completed game.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

COLS = [
    ("label", "Config"), ("concurrency", "Conc."), ("games", "Games"), ("completed", "Done"), ("fail_pct", "Fail %"),
    ("duration_mean_s", "Mean s"), ("duration_median_s", "Median s"), ("duration_p95_s", "p95 s"),
    ("active_mean_s", "Active mean s"), ("startup_mean_s", "Startup s"), ("completed_games_per_hour", "Games/h"),
    ("decisions_per_s_per_game", "Decisions/s"), ("player_turns_per_s_per_game", "Turns/s"),
    ("cpu_s_per_game", "CPU-s/game"), ("rss_mb_per_conc_game", "MB/conc. game"), ("disk_mb_per_game", "Disk MB/game"),
    ("speedup", "Games/h vs base"),
]


def load(run: Path) -> dict:
    d = json.loads((run / "perf.json").read_text(encoding="utf-8"))
    s = d["stats"]
    row = {"label": d.get("label") or d["run_id"], "concurrency": d["concurrency"], **s}
    row["fail_pct"] = round(100 * (s["games"] - s["completed"]) / s["games"], 1) if s["games"] else None
    row["cpu_s_per_game"] = d.get("cpu_seconds_per_game_attempted")
    row["rss_mb_per_conc_game"] = d.get("aggregate_rss_mb_per_concurrent_game_peak")
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--baseline")
    ap.add_argument("--out")
    a = ap.parse_args()
    rows = [load(Path(r)) for r in a.runs]
    base = load(Path(a.baseline)) if a.baseline else None
    for r in rows:
        if base and base.get("completed_games_per_hour") and r.get("completed_games_per_hour") is not None:
            r["speedup"] = f"{r['completed_games_per_hour'] / base['completed_games_per_hour']:.2f}x"
    lines = ["| " + " | ".join(h for _k, h in COLS) + " |", "|" + "---|" * len(COLS)]
    for r in rows:
        lines.append("| " + " | ".join("" if r.get(k) is None else str(r.get(k)) for k, _h in COLS) + " |")
    text = "\n".join(lines) + "\n"
    print(text)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
