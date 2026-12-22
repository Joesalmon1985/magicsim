"""Where a round's decisions go: which prompts, on whose turn, what they cost, and how many sit in repeated loops.

Usage:
    python scripts/decision_audit.py tr-r09si3 [--top 25]

Reads the recorded decisions only. "Loop" prompts are those of a turn in which one seat answered the same prompt (type and
text without numbers and ids) at least --loop times (default 20). Wall time is the gap to the seat's next recorded prompt,
so it is what the prompt cost the game: engine, bridge and agent together.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NUM = re.compile(r"\d+|\[[0-9a-f]{3}\]")


def seat_files(round_id: str):
    man = json.loads((ROOT / "runs" / round_id / "manifest.json").read_text(encoding="utf-8"))
    for run_id in dict.fromkeys(g["run_id"] for g in man["games"]):
        for d in sorted((ROOT / "runs" / run_id).glob("20*")):
            yield from sorted((d / "decisions").glob("seat*.jsonl"))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("round")
    ap.add_argument("--top", type=int, default=25)
    ap.add_argument("--loop", type=int, default=20)
    a = ap.parse_args()
    kinds, wall, agent, passes, src = Counter(), Counter(), Counter(), Counter(), Counter()
    loop_n = loop_wall = total = 0
    total_wall = total_agent = 0.0
    per_game: dict[str, Counter] = defaultdict(Counter)
    slow: list[tuple] = []
    for f in seat_files(a.round):
        rows = []
        with open(f, encoding="utf-8") as fh:
            for line in fh:
                d = json.loads(line)
                rows.append((datetime.fromisoformat(d["ts"]).timestamp(), d["turn"], d["decision_type"],
                             NUM.sub("#", (d.get("message") or ""))[:70], d.get("latency_ms") or 0, bool(d.get("is_pass")),
                             d.get("active_player") == d.get("player"), d.get("source"), d.get("step")))
        by_turn = defaultdict(Counter)
        for r in rows:
            by_turn[r[1]][(r[2], r[3])] += 1
        for i, r in enumerate(rows):
            # ts is written after the answer: the time to the previous record is this prompt's whole cost
            w = min(30.0, max(0.0, r[0] - rows[i - 1][0])) if i and rows[i - 1][1] == r[1] else r[4] / 1000
            k = (r[2], r[3])
            total += 1
            total_wall += w
            total_agent += r[4] / 1000
            kinds[k] += 1
            wall[k] += w
            agent[k] += r[4] / 1000
            passes[(r[2], "own turn" if r[6] else "other's turn", "pass" if r[5] else "act")] += 1
            src[r[7]] += 1
            per_game[f.parent.parent.name]["n"] += 1
            if by_turn[r[1]][k] >= a.loop:
                loop_n += 1
                loop_wall += w
                per_game[f.parent.parent.name]["loop"] += 1
            if r[4] > 2000:
                slow.append((r[4], f.parent.parent.name, f.stem, r[1], r[2], r[3]))
    print(f"{a.round}: {total} decisions, {total_wall:.0f} s between a seat's own prompts, {total_agent:.0f} s of it in the agent")
    print(f"prompts repeated {a.loop}+ times in a turn: {loop_n} ({100 * loop_n / total:.0f}%), {loop_wall:.0f} s "
          f"({100 * loop_wall / total_wall:.0f}%)")
    print("\nby type / turn / answer:")
    for k, n in passes.most_common(16):
        print(f"  {n:6d}  {' | '.join(k)}")
    print("\nsource:", dict(src))
    print(f"\n{'n':>6} {'wall s':>7} {'agent s':>8} {'ms each':>8}  prompt")
    for k, n in kinds.most_common(a.top):
        print(f"{n:6d} {wall[k]:7.0f} {agent[k]:8.1f} {1000 * wall[k] / n:8.0f}  {k[0]}: {k[1]}")
    print("\nbiggest games:", [(g, c["n"], c["loop"]) for g, c in sorted(per_game.items(), key=lambda x: -x[1]["n"])[:6]])
    slow.sort(reverse=True)
    print(f"\ndecisions over 2 s of agent time: {len(slow)}, {sum(s[0] for s in slow) / 1000:.0f} s")
    for s in slow[:8]:
        print("  ", s)


if __name__ == "__main__":
    sys.exit(main())
