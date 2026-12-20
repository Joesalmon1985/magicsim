"""Rolled-back casts and hidden abilities per deck (M0 counters, agents.json csi.m0) over run folders (M1 evidence).

    python scripts/m1_rollbacks.py runs/<round>-*        # folders holding game folders
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path


def main() -> int:
    rb, hid, games = Counter(), Counter(), Counter()
    cards: dict[str, Counter] = {}
    for run in sys.argv[1:]:
        for f in sorted(Path(run).glob("*/agents.json")):
            agents = json.loads(f.read_text(encoding="utf-8"))
            for _seat, a in agents.items():
                if not isinstance(a, dict):
                    continue
                deck = (a.get("agent") or {}).get("deck") or "?"
                m = (a.get("csi") or {}).get("m0") or {}
                games[deck] += 1
                r = m.get("rolled_back") or {}
                rb[deck] += int(r.get("count", 0))
                cards.setdefault(deck, Counter()).update(r.get("cards") or {})
                hid[deck] += int((m.get("hidden") or {}).get("count", 0))
    for d in sorted(games):
        top = ", ".join(f"{k} x{v}" for k, v in cards[d].most_common(5))
        print(f"{d:9} seats {games[d]:3}  rolled back {rb[d]:3}  hidden {hid[d]:3}  {top}")
    print(f"{'total':9} seats {sum(games.values()):3}  rolled back {sum(rb.values()):3}  hidden {sum(hid.values()):3}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
