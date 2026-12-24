"""Casts and activations the engine undid because the payment failed: a fault of the payer whatever the game's result.

    python scripts/undone_casts.py "runs/tr-r11-gf24-*" [--rows]

Counts, per deck and card, the engine's "cancelled" notices in the seats' decision logs. An argument is a cell folder or a game folder,
or a pattern of either. The report is the output; when an argument leads to no decision log that is said, and the exit code is 2.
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


def logs(arg: str) -> list[Path]:
    """The decision logs of a cell folder, or of a game folder; `arg` may be a pattern."""
    return sorted({Path(f) for d in ("", "20[0-9][0-9]*/") for f in glob.glob(f"{arg.rstrip('/')}/{d}decisions/seat*.jsonl")})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("games", nargs="+")
    ap.add_argument("--rows", action="store_true")
    a = ap.parse_args(argv)
    read = {g: logs(g) for g in a.games}
    empty = [g for g, fs in read.items() if not fs]
    n, first = collections.Counter(), {}
    files = sorted({f for fs in read.values() for f in fs})
    for f in files:
        for u in undone(f):
            k = (u["player"], u["card"])
            n[k] += 1
            first.setdefault(k, []).append((f.resolve().parts[-4], u))
    for g in empty:
        print(f"no decision log read under {g}")
    if not files:
        return 2
    print(f"{sum(n.values())} undone in {len(files)} logs:", dict(collections.Counter(p for (p, _c), k in n.items() for _ in range(k))))
    for k, v in n.most_common():
        for g, u in first[k] if a.rows else first[k][:1]:
            print(f"{v:3} {k[0]:9} {k[1]:32} {g} row {u['row']} T{u['turn']} plan={u['plan']} | {u['notice'][:170]}")
    return 2 if empty else 0


if __name__ == "__main__":
    raise SystemExit(main())
