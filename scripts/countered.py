"""How often a spell is really countered, by what it does and when: python scripts/countered.py tr-f01 [--runs runs] [--procs 6]

From the engine's own logs of finished games, all seats alike. A fact about tables, for the [rates] of the pilot's weights; nothing of one
game is used."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
WORD = re.compile(r"<[^>]*>")
CAST = re.compile(r"(\S+) casts (.+?) \[([0-9a-f]+)\]")
STOPPED = re.compile(r"(.+?) \[([0-9a-f]+)\] is countered by")
OTHERS = 'answer', 'threat >= 6', 'threat 3-6', 'draws', 'searches', 'makes mana', 'creature', 'other'


def kind(name: str) -> tuple[str, float]:
    from commander_lab.pilot.cards import find
    from commander_lab.pilot.tactics import facts
    c = find(name)
    if facts.answers(c):
        return "answer", 0.0
    t = facts.threat(c)
    if t >= 6:
        return "threat >= 6", t
    if facts.makes(c):
        return "makes mana", t
    if facts.draws(c) >= 3:
        return "draws", t
    if t >= 3:
        return "threat 3-6", t
    if facts.searches(c):
        return "searches", t
    return ("creature" if c.is_creature else "other"), t


def game(path: str) -> list[tuple[str, int, int, bool, bool]]:
    casts: dict[str, list] = {}
    out, turn = [], 0
    for line in open(path, encoding="utf-8"):
        e = json.loads(line)
        if isinstance(e.get("state"), dict):
            turn = e["state"].get("turn") or turn
        turn = e.get("turn") or turn
        if e.get("type") != "game_action":
            continue
        said = WORD.sub("", str(e.get("message") or ""))
        if m := STOPPED.match(said):
            if m[2] in casts:
                casts.pop(m[2])[3] = True
        elif m := CAST.match(said):
            row = [m[2], turn, 0, False]
            casts[m[3]] = row
            out.append(row)
    return [(*kind(r[0]), (r[1] + 3) // 4, r[3], r[0]) for r in out]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("round", nargs="+")
    ap.add_argument("--runs", type=Path, default=ROOT / "runs")
    ap.add_argument("--procs", type=int, default=6)
    ap.add_argument("--group", default="", help="only games whose cell contains this")
    a = ap.parse_args()
    logs = [str(p) for r in a.round for p in a.runs.glob(f"{r}-*{a.group}*/20*/privileged/server_game_events.jsonl")]
    n: dict[tuple[str, str], Counter] = defaultdict(Counter)
    names: dict[str, Counter] = defaultdict(Counter)
    with ProcessPoolExecutor(a.procs) as pool:
        for rows in pool.map(game, logs, chunksize=2):
            for k, t, nth, hit, name in rows:
                for key in ((k, "all"), (k, f"round {min(nth, 5)}"), ("every spell", "all"), ("every spell", f"round {min(nth, 5)}")):
                    n[key][hit] += 1
                names[k][name] += hit
    print(len(logs), "games")
    for k in ("every spell", *OTHERS):
        print(f"{k:12s} " + " | ".join(f"{w} {n[k, w][True]}/{sum(n[k, w].values())} = {n[k, w][True] / max(1, sum(n[k, w].values())):.1%}" for w in ("all", *(f"round {i}" for i in range(1, 6)))),
              "| most:", ", ".join(f"{x} {c}" for x, c in names[k].most_common(4)) if k in names else "")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
