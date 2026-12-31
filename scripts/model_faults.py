"""Where a play of the new pilot did something else than its model foresaw, over all games of some rounds, by card.

    python scripts/model_faults.py tr-w01d [more rounds] [--runs ../CommanderAILab-rounds/runs] [--most 60] [--card "Flickering Ward"]

Every record of the pilot says how its last play turned out (``seen``). What differs without an opponent's doing is a card described wrongly
or a rule the model lacks, and it is found here without reading a single game. Each line: in how many games, how often, whose play, what was
different, and one place to look at (game folder, seat, row)."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path


def rows(game: Path):
    for f in sorted((game / "decisions").glob("seat*.jsonl")):
        with f.open(encoding="utf-8") as lines:
            for k, line in enumerate(lines):
                if "seen" in line and '\\"differs\\"' in line:
                    plan = json.loads(line).get("plan")
                    seen = (json.loads(plan) if isinstance(plan, str) else plan or {}).get("seen") or {}
                    if seen.get("word") == "differs":
                        yield f.stem, k, seen


def card(step: str) -> str:
    """The card of a step: "pass Sol Ring" resolved it, "cast X -> Y" and "activate X equip" announced it."""
    kind, _, rest = step.partition(" ")
    return f"{kind} {re.split(r' -> | ability | [(]', rest)[0]}"


def what(differs: list[str]) -> str:
    """Kinds of difference, and which way: "battlefield -" lacks what was foreseen, "battlefield +" has more."""
    out = []
    for d in differs:
        head, _, rest = d.partition(":")
        m = re.match(r" missing \[(.*?)\], unforeseen \[(.*?)\]$", rest)
        out.append(f"{head} {'-' if m[1] else ''}{'+' if m[2] else ''}" if m else head)
    return ", ".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("rounds", nargs="+")
    ap.add_argument("--runs", type=Path, default=Path("../CommanderAILab-rounds/runs"))
    ap.add_argument("--most", type=int, default=60)
    ap.add_argument("--card", default="")
    a = ap.parse_args()
    count, games, place, causes = Counter(), defaultdict(set), {}, Counter()
    for r in a.rounds:
        for g in sorted(p for d in a.runs.glob(f"{r}-p*") for p in d.glob("20[0-9]*")):
            for seat, k, seen in rows(g):
                causes[str(seen.get("cause")).split(":")[0]] += 1
                key = card(str(seen.get("step"))), str(seen.get("cause")).split(":")[0], what(seen.get("what") or [])
                if a.card and a.card not in key[0]:
                    continue
                count[key] += 1
                games[key].add(g)
                place.setdefault(key, (g.parent.name, seat, k, seen.get("what")))
    print(dict(causes))
    for key in sorted(count, key=lambda k: (-len(games[k]), -count[k], k))[:a.most]:
        where = place[key]
        print(f"{len(games[key])} games, {count[key]} times | {' | '.join(key)} | {where[0]} {where[1]} row {where[2]}: {' ; '.join(where[3] or ())[:220]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
