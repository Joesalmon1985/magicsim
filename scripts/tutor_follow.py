"""How often a card a seat searched for is then used, for new and old pilots. Read only.

    python scripts/tutor_follow.py <runs folder> <round> [--show new]

A search = a card (no basic, no land) chosen at a prompt that takes a card from the own library. Used = the seat casts, plays or activates it later (own decision naming it).
Seats that have no further own turn after the search are counted apart: they had no chance.
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import statistics as st
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from scripts.pair_digest import choice, clean

SEARCH = re.compile(r"(\w+) searches their library \(source: (.+?)\)")


def one(job: tuple) -> list[dict]:
    d, cell, seat = job
    rows = [json.loads(x) for x in (d / "decisions" / f"seat{seat}.jsonl").open(encoding="utf-8")]
    name, kind = cell["seat_names"][seat], cell["pilots"][seat]
    out, own, last = [], 0, None
    turns = []
    for r in rows:
        if r["active_player"] == name and r["turn"] != last:
            own, last = own + 1, r["turn"]
        turns.append(own)
    for i, r in enumerate(rows):
        opts = [o for o in ((r["legal"] or {}).get("choices") or []) if isinstance(o, dict)]
        if not r["message"].startswith(("Select a", "Select card")) or "exile" in r["message"] or "bottom" in r["message"] or "discard" in r["message"].lower() or not opts:
            continue
        me = next((p for p in r["observation"].get("board", []) if p.get("is_you")), None)
        if me is None:
            continue
        known = {c["id"] for z in ("hand", "battlefield", "graveyard", "exile") for p in r["observation"]["board"] for c in p.get(z, []) if "id" in c}
        ch = choice(r).strip()
        if any(str(o.get("id")) in known for o in opts) or "," in ch and len(ch) > 60 or not re.search(r"card", r["message"]) or re.search(r"land|Island|Swamp|Forest|Mountain|Plains", r["message"]):
            continue
        used = next((j for j in range(i + 1, len(rows)) if re.fullmatch(r"(cast|activate|land|play|mana) " + re.escape(ch), choice(rows[j]))), None)
        out.append(dict(kind=kind, name=name, cell=cell["id"], row=r["decision_id"][-5:], turn=turns[i], card=ch, used=None if used is None else turns[used] - turns[i], left=turns[-1] - turns[i]))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", type=Path)
    ap.add_argument("round")
    ap.add_argument("--show", default="")
    a = ap.parse_args()
    cells = [c for c in json.loads((a.runs / a.round / "manifest.json").read_text(encoding="utf-8"))["cells"] if c["mode"] == "ia"]
    jobs = [(next((a.runs / f"{a.round}-{c['id']}").glob("20*")), c, s) for c in cells for s in range(4)]
    with ProcessPoolExecutor(3) as ex:
        rows = [x for y in ex.map(one, jobs, chunksize=6) for x in y]
    for k in ("new", "old"):
        w = [r for r in rows if r["kind"] == k]
        c = [r for r in w if r["left"] >= 1 or r["used"] is not None]
        print(f"{k}: {len(w)} searches; with a later own turn or used at once {len(c)}: used the same turn {sum(r['used'] == 0 for r in c)}, next own turn {sum(r['used'] == 1 for r in c)}, "
              f"later {sum((r['used'] or 0) > 1 for r in c)}, never {sum(r['used'] is None for r in c)} ({100 * sum(r['used'] is None for r in c) / max(1, len(c)):.0f}%)")
        print("   never used, had two or more own turns left:", sum(r["used"] is None and r["left"] >= 2 for r in c), "of", sum(r["left"] >= 2 for r in c))
        print("   found most:", collections.Counter(r["card"] for r in w).most_common(14))
        if a.show == k:
            for r in c:
                if r["used"] is None and r["left"] >= 2:
                    print("    ", r["cell"], r["name"], "#" + r["row"], "own turn", r["turn"], r["card"], "own turns left", r["left"])


if __name__ == "__main__":
    main()
