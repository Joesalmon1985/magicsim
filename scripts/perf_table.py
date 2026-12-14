"""Markdown table from perf.json files written by scripts/perf_bench.py.

Usage:
    python scripts/perf_table.py runs/perf-b0-c1 runs/perf-b0-c2 ... [--baseline runs/perf-b0-c1] [--out table.md]

Failed, timed-out and interrupted games are counted: throughput is completed games per hour of batch wall
time, and the failure rate is (games - completed) / games. Durations are per completed game. "Active" is
first to last decision; "Overhead s/game" is batch wall time x concurrency / completed games minus mean
active time (start-up, shutdown, deck checks, waits between games); "Active ms/decision" is engine-bound
time per recorded decision, which does not depend on how long a game happens to be.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

COLS = [
    ("label", "Config"), ("concurrency", "Conc."), ("games", "Games"), ("completed", "Done"), ("fail_pct", "Fail %"),
    ("duration_mean_s", "Mean s"), ("duration_median_s", "Median s"), ("duration_p95_s", "p95 s"),
    ("active_mean_s", "Active mean s"), ("active_median_s", "Active median s"), ("startup_mean_s", "Startup s"),
    ("overhead_mean_s", "Overhead s/game"), ("ms_per_decision", "Active ms/decision"),
    ("completed_games_per_hour", "Games/h"),
    ("decisions_per_s_per_game", "Decisions/s"), ("player_turns_per_s_per_game", "Turns/s"),
    ("cpu_s_per_game", "CPU-s/game"), ("rss_mb_per_conc_game", "MB/conc. game"), ("disk_mb_per_game", "Disk MB/game"),
    ("speedup", "Games/h vs base"),
    ("refused_attempts", "Refused answers"), ("unaccepted_decisions", "Unaccepted"), ("engine_errors", "Engine errors"), ("llm_requests", "LLM requests"),
    ("hidden_info", "Hidden-info violations"), ("equivalent", "Same games as ref."),
]


def load(run: Path) -> dict:
    d = json.loads((run / "perf.json").read_text(encoding="utf-8"))
    s = d["stats"]
    row = {"label": d.get("label") or d["run_id"], "concurrency": d["concurrency"], **s}
    row["fail_pct"] = round(100 * (s["games"] - s["completed"]) / s["games"], 1) if s["games"] else None
    row["cpu_s_per_game"] = d.get("cpu_seconds_per_game_attempted")
    audit = run / "audit.json"  # scripts/perf_audit.py
    if audit.exists():
        a = json.loads(audit.read_text(encoding="utf-8"))
        row.update({k: a.get(k) for k in ("refused_attempts", "unaccepted_decisions", "engine_errors", "llm_requests")})
        n = a.get("hidden_info_games_audited") or 0
        row["hidden_info"] = f"{a['hidden_info_violations']} ({n}/{a['games']} games)" if n else "not run"
        if a.get("equivalence_checked"):
            basis = a.get("equivalence_basis") or []
            row["equivalent"] = f"{a['equivalent']}/{a['equivalence_checked']}" + (" (outcome)" if basis and "decisions" not in basis else "")
    # length-normalised: games differ in length, so compare engine latency and fixed cost per game as well
    done = [g for g in d.get("games", []) if g.get("status") == "completed" and g.get("perf", {}).get("active_s")]
    if done:
        active = sum(g["perf"]["active_s"] for g in done)
        decisions = sum(g["decisions"] for g in done)
        row["ms_per_decision"] = round(1000 * active / decisions, 1) if decisions else None
        # batch wall time per completed game not spent in active play (start-up, shutdown, between games)
        if s.get("batch_wall_s") and s.get("completed"):
            row["overhead_mean_s"] = round(s["batch_wall_s"] * d["concurrency"] / s["completed"] - active / len(done), 1)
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
