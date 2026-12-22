"""Casts and activations the engine undid because the payment failed: a fault of the payer whatever the game's result.

    python scripts/undone_casts.py "runs/tr-r11-gf24-*" [--rows]

Counts, per deck and card, the engine's "cancelled" notices in the seats' decision logs. Exit code 0; the report is the output.
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import re
from pathlib import Path

NOTICE = re.compile(rb"((?:no mana source left|Spell cancelled|cancel+ed)[^\"\\\\]{0,170})", re.I)


def _own(line: bytes) -> bytes:
    """The row without what the pilot said and without the next prompt's copy of the notice."""
    return line.split(b'"next_observation"')[0].split(b'"rationale"')[0]


def undone(path: Path) -> list[dict]:
    """[{row, turn, player, card, plan, notice}]: ``row`` is the line index of the decision that was undone."""
    out, last = [], None                            # last: (row, its line) of the latest priority decision
    with open(path, "rb") as fh:
        for i, line in enumerate(fh):
            if b'"decision_type":"GAME_SELECT"' not in line.replace(b'": ', b'":')[:4000]:
                continue
            hit = NOTICE.search(_own(line))
            if hit and last is not None:
                r = json.loads(last[1])
                c = next((c for c in (r.get("legal") or {}).get("choices") or []
                          if r["decision"].get("choice") is not None and str(c.get("id")) == str(r["decision"]["choice"])), None)
                if c is not None and not r.get("is_pass"):
                    out.append(dict(row=last[0], turn=r["turn"], player=r["player"], card=c.get("name"),
                                    plan=r["decision"].get("mana_plan"), notice=hit[1].decode("utf-8", "replace").strip()))
            last = (i, line)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("games", nargs="+")
    ap.add_argument("--rows", action="store_true")
    a = ap.parse_args()
    n, first = collections.Counter(), {}
    for g in a.games:
        for f in sorted(glob.glob(f"{g}/20[0-9][0-9]*/decisions/seat*.jsonl")):
            for u in undone(Path(f)):
                k = (u["player"], u["card"])
                n[k] += 1
                first.setdefault(k, []).append((Path(f).parts[-4], u))
    print(f"{sum(n.values())} undone:", dict(collections.Counter(p for (p, _c), k in n.items() for _ in range(k))))
    for k, v in n.most_common():
        for g, u in first[k] if a.rows else first[k][:1]:
            print(f"{v:3} {k[0]:9} {k[1]:32} {g} row {u['row']} T{u['turn']} plan={u['plan']} | {u['notice'][:170]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
