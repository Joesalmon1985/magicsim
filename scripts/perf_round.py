"""Time a whole training round: wall time, games per hour, CPU, memory and where each slot's time went.

Usage:
    python scripts/perf_round.py --out runs/perf-base/perf_round.json -- --round perf-base --replay-of tr-r09si3 --port-base 46000
    python scripts/perf_round.py --summarise perf-base [perf-new ...]        # a table from finished rounds, no games played

Everything after ``--`` goes to scripts/train_round.py unchanged (``--checkout DIR`` runs another checkout's copy, for a
baseline from a frozen commit). The round and every process under it are sampled with psutil. Games are counted from their
own records, so failed games are reported, never dropped: games_per_hour counts completed games only.
"""

from __future__ import annotations

import argparse
import json
import statistics as st
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))


def round_games(round_id: str, runs: Path = REPO / "runs") -> list[dict]:
    """Every recorded game of a round (finished or not), one dict each."""
    man = json.loads((runs / round_id / "manifest.json").read_text(encoding="utf-8"))
    out = []
    for run_id in dict.fromkeys(g["run_id"] for g in man["games"]):
        for d in sorted((runs / run_id).glob("20*")):
            try:
                g = json.loads((d / "game.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            p = g.get("perf") or {}
            seats = (p.get("seats") or {}).values()
            tools: dict[str, int] = {}
            for s in seats:
                for k, v in ((s.get("bridge") or {}).get("tools") or {}).items():
                    tools[k] = tools.get(k, 0) + v["n"]
            out.append({"run_id": run_id, "game_id": d.name, "status": g.get("status"), "winner": g.get("winner"),
                        "turns": g.get("turns"), "active_s": p.get("active_s") or 0.0, "startup_s": p.get("startup_s") or 0.0,
                        "session_start_s": p.get("server_start_s") or 0.0, "agent_s": sum(s.get("agent_s") or 0 for s in seats),
                        "bridge_calls": sum(tools.values()), "tools": tools})
    return out


def summarise(round_id: str, wall_s: float | None = None) -> dict:
    games = round_games(round_id)
    done = [g for g in games if g["status"] == "completed"]
    act = [g["active_s"] for g in done] or [0.0]
    res = {"round": round_id, "games": len(games), "completed": len(done),
           "not_completed": [f"{g['run_id']}: {g['status']}" for g in games if g["status"] != "completed"],
           "play_s_sum": round(sum(act), 1), "play_s_median": round(st.median(act), 1), "play_s_max": round(max(act), 1),
           "agent_s_sum": round(sum(g["agent_s"] for g in done), 1),
           "bridge_calls": sum(g["bridge_calls"] for g in done),
           "ms_per_bridge_call": round(1000 * sum(act) / max(1, sum(g["bridge_calls"] for g in done)), 1),
           "session_start_s_sum": round(sum(g["session_start_s"] for g in games), 1),
           "table_start_s_sum": round(sum(g["startup_s"] for g in games), 1)}
    if wall_s:
        res |= {"wall_s": round(wall_s, 1), "games_per_hour": round(3600 * len(done) / wall_s, 1)}
    return res


def main() -> None:
    if "--" in sys.argv:
        cut = sys.argv.index("--")
        mine, rest = sys.argv[1:cut], sys.argv[cut + 1:]
    else:
        mine, rest = sys.argv[1:], []
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--summarise", nargs="+", metavar="ROUND")
    ap.add_argument("--checkout", type=Path, default=REPO, help="the checkout whose train_round.py plays the round")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--interval", type=float, default=2.0)
    a = ap.parse_args(mine)
    if a.summarise:
        for r in a.summarise:
            f = REPO / "runs" / r / "perf_round.json"
            wall = json.loads(f.read_text(encoding="utf-8")).get("wall_s") if f.exists() else None
            print(json.dumps(summarise(r, wall), indent=1))
        return
    from perf_bench import Sampler

    round_id = rest[rest.index("--round") + 1]
    t0 = time.monotonic()
    proc = subprocess.Popen([sys.executable, str(a.checkout / "scripts" / "train_round.py"), *rest], cwd=a.checkout)
    sampler = Sampler(proc.pid, a.interval)
    sampler.start()
    rc = proc.wait()
    wall = time.monotonic() - t0
    sampler.stop_evt.set()
    sampler.join(10)
    roles: dict[str, float] = {}
    for r in sampler.procs.values():
        roles[r["role"]] = roles.get(r["role"], 0.0) + r["cpu_s"]
    cpu = sampler.sys_cpu[1:] or [0.0]
    res = summarise(round_id, wall) | {
        "exit": rc, "checkout": str(a.checkout), "args": rest,
        "cpu_s_by_role": {k: round(v) for k, v in sorted(roles.items(), key=lambda kv: -kv[1])},
        "machine_cpu_mean_pct": round(st.mean(cpu), 1), "tree_rss_mb_peak": round(max(sampler.agg_rss)),
        "tree_rss_mb_mean": round(st.mean(sampler.agg_rss))}
    out = a.out or REPO / "runs" / round_id / "perf_round.json"
    out.write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
