"""P4 memory and speed stability over a long batch (perf.json from scripts/perf_bench.py).

Usage (PowerShell, repository root):
    .venv\\Scripts\\python scripts\\perf_stability.py runs\\bench-b7-sustained-c4

Memory: median resident memory per role (server, spectator, bridge JVMs, Python) over the first and the last
fifth of the busy part of the batch: from two minutes in (start-up, JIT warm-up) until the last game starts,
while every worker is playing (the tail, where workers finish one by one, would understate memory). Speed:
active time per decision, mean duration and failures over the first and the last quarter of the games, in
start order.
"""

from __future__ import annotations

import json
import statistics
import sys
from datetime import datetime
from pathlib import Path

ROLES = ("server", "spectator", "bridge", "java_other", "python", "rss_mb")


def busy_until(run: Path, d: dict, series: list[dict]) -> float:
    """Seconds after sampling began when the last game started (all workers busy until then)."""
    starts = []
    for g in d["games"]:
        meta = run / g["game_id"] / "game.json"
        if meta.exists():
            m = json.loads(meta.read_text(encoding="utf-8"))
            if m.get("started_at"):
                starts.append(datetime.fromisoformat(m["started_at"]).timestamp())
    if not starts:
        return series[-1]["t"]
    # the first game starts when the first session is ready: the first sample with all servers up, plus the
    # session start-up; offset the game-start span from there (conservative: earlier end, never the tail)
    first_server = next((s["t"] for s in series if s.get("server")), 0.0)
    return first_server + (max(starts) - min(starts))


def main() -> int:
    run = Path(sys.argv[1])
    d = json.loads((run / "perf.json").read_text(encoding="utf-8"))
    raw = d.get("rss_series", [])
    out: dict = {"run_id": d["run_id"], "games": d["stats"]["games"], "completed": d["stats"]["completed"]}
    if raw:
        end = busy_until(run, d, raw)
        series = [s for s in raw if 120 <= s["t"] <= end]
        if len(series) >= 10:
            k = max(1, len(series) // 5)
            first, last = series[:k], series[-k:]
            out["memory_mb"] = {r: {"first_fifth": round(statistics.median(s.get(r, 0) for s in first)),
                                    "last_fifth": round(statistics.median(s.get(r, 0) for s in last))}
                                for r in ROLES if any(r in s for s in series)}
            out["memory_window_s"] = {"first": [first[0]["t"], first[-1]["t"]], "last": [last[0]["t"], last[-1]["t"]],
                                      "busy_until": round(end, 1)}
    games = sorted(d["games"], key=lambda g: int(g["game_id"].split("-g")[1].split("-")[0]))
    q = max(1, len(games) // 4)

    def speed(gs):
        done = [g for g in gs if g["status"] == "completed" and g.get("perf", {}).get("active_s") and g["decisions"]]
        ms = 1000 * sum(g["perf"]["active_s"] for g in done) / sum(g["decisions"] for g in done) if done else None
        return {"games": len(gs), "completed": len(done), "active_ms_per_decision": round(ms, 1) if ms else None,
                "mean_duration_s": round(statistics.mean(g["duration_s"] for g in done), 1) if done else None}

    out["first_quarter"], out["last_quarter"] = speed(games[:q]), speed(games[-q:])
    print(json.dumps(out, indent=2))
    (run / "stability.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
