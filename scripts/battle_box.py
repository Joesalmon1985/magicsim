"""Play the battle-box pods with the general pilot and tabulate them.

    python scripts/battle_box.py play --label bb1 --games 2 --workers 2 [--only upper]   every pod of configs/mono-b2-battle-box
    python scripts/battle_box.py report --label bb1

Each worker is one pool process (commander_lab/pool.py), so an engine is reused from pod to pod. Only processes started here
are ever stopped. Seats rotate within a pod: with 4 games every deck has sat in every seat.
"""
from __future__ import annotations

import argparse
import json
import queue
import statistics as st
import subprocess
import sys
import threading
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
RUNS = ROOT / "runs"


def play(a) -> int:
    from commander_lab.pool import workers_that_fit
    out = RUNS / a.label
    out.mkdir(parents=True, exist_ok=True)
    jobs: queue.Queue = queue.Queue()
    for i, c in enumerate(sorted((Path(a.dir) if a.dir else ROOT / "configs" / a.set).resolve().glob("*.toml"))):
        if a.only in c.stem and not (RUNS / f"{a.label}-{c.stem}").exists():
            jobs.put({"config": str(c), "games": a.games, "seed": a.seed + i, "run_id": f"{a.label}-{c.stem}",
                      "log": str(out / f"{c.stem}.log"), "concurrency": 1})
    n = workers_that_fit(a.workers)
    print(f"{jobs.qsize()} pods, {a.games} games each, {n} workers", flush=True)

    stop_at = time.monotonic() + a.minutes * 60 if a.minutes else float("inf")      # no pod starts after this

    def work(k: int) -> None:
        with open(out / f"worker{k}.err", "ab") as err:
            p = subprocess.Popen([sys.executable, "-m", "commander_lab.pool", "--dir", str(out / f"w{k}")], cwd=ROOT,
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, text=True, encoding="utf-8")
            while p.poll() is None and time.monotonic() < stop_at:
                try:
                    job = jobs.get_nowait()
                except queue.Empty:
                    break
                p.stdin.write(json.dumps(job) + "\n")
                p.stdin.flush()
                print(p.stdout.readline().strip() or f"worker {k} died on {job['run_id']}", flush=True)
            p.stdin.close()
            p.wait(120)

    ts = [threading.Thread(target=work, args=(k,)) for k in range(n)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    return 0


def report(a) -> int:
    games = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(RUNS.glob(f"{a.label}-*/*/game.json"))]
    done = [g for g in games if g["status"] == "completed" and g.get("winner")]
    print(f"{len(games)} games, {len(done)} with a winner; the rest: "
          f"{[(g['run_id'], g['status'], g['termination_reason']) for g in games if g not in done] or 'none'}")
    print(f"errors {sum(len(g['errors']) for g in games)}, engine rejections "
          f"{sum(t['engine_rejections'] for g in games for t in g['telemetry'].values())}")
    d: dict = defaultdict(lambda: defaultdict(list))
    tiers: dict = defaultdict(list)
    for g in done:
        deck = {s["name"]: s["deck_name"].removesuffix(".resolved") for s in g["seats"]}
        names = list(deck.values())
        g["winner"], g["elimination_order"] = deck[g["winner"]], [deck.get(n, n) for n in g["elimination_order"]]
        tier = g["run_id"][len(a.label) + 1:].lstrip("0123456789-").split("-")[0]
        tiers[tier].append(g["turns"])
        out = [n for n in g["elimination_order"] if n in names]
        for n in names:
            d[n]["win"].append(n == g["winner"])
            d[n]["win-" + tier].append(n == g["winner"])
            d[n]["first"].append(bool(out) and out[0] == n)
            if n == g["winner"]:
                d[n]["turns"].append(g["turns"])
    pct = lambda x: f"{sum(x)}/{len(x)}" if x else "-"
    kinds = sorted(tiers)
    print("| Deck | Wins | " + " | ".join(kinds) + " | Out first | Median game length when winning (turns, whole table) |")
    print("|" + "---|" * (4 + len(kinds)))
    for n, r in sorted(d.items(), key=lambda x: -sum(x[1]["win"]) / len(x[1]["win"])):
        print(f"| {n} | {pct(r['win'])} | " + " | ".join(pct(r["win-" + t]) for t in kinds)
              + f" | {pct(r['first'])} | {st.median(r['turns']) if r['turns'] else '-'} |")
    for t in kinds:
        print(f"{t}: {len(tiers[t])} games, turns median {st.median(tiers[t])}, {min(tiers[t])} to {max(tiers[t])}")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["play", "report"])
    ap.add_argument("--label", required=True)
    ap.add_argument("--set", default="mono-b2-battle-box")
    ap.add_argument("--dir", default="", help="a folder of configs in place of --set")
    ap.add_argument("--minutes", type=float, default=0, help="start no pod after so many minutes")
    ap.add_argument("--games", type=int, default=2)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--seed", type=int, default=20261228)
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    sys.exit(play(a) if a.cmd == "play" else report(a))
