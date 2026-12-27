"""How often a round asked each strategy question, what it offered, what was drawn, and whether the drawn way was carried out, by question and by deck.

    python scripts/choice_coverage.py tr-r24 [--runs runs] [--out report.json] [--examples 2]

Reads the ``choices`` that a pilot writes into the plan of each decision under COMMANDER_LAB_CHOICE=explore (commander_lab/agents/csi/choice.py), in the game
folders ``<round>*/20*/``. A question that is asked again while its answer is held is one occasion. Columns:

  asked     occasions                     two+     of these, with two sound ways or more: the only ones that are a choice
  drawn     the answers of those           other    those that today's rule would have answered otherwise
  done      drawn ways that were seen to be carried out until the end of the turn, of those where it can be seen: a card that is spent was cast, a card
            that is kept was not, a searched card was taken, an attack was declared or not. A `keep` that is not done spent the card on something else,
            which may be right (another spell on the stack is another occasion): read it. ``pace`` and ``reserve`` last a game and are not judged here.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CASTS = {"answer": ("spend",), "removal": ("now",), "new_hand": ("wheel",), "life": ("now",), "build": ("mana", "cards", "commander", "body")}
KEEPS = {"answer": ("keep",), "removal": ("keep",), "new_hand": ("keep",), "life": ("later",)}


def plan_of(row: dict[str, Any]) -> dict[str, Any]:
    p = row.get("plan")
    return (json.loads(p) if isinstance(p, str) else p) or {}


def played(row: dict[str, Any]) -> tuple[str, str]:
    """(action, name) of what the row chose; ("attack", "") for an attack, ("", "") for a pass or anything else."""
    said = row.get("decision") or {}
    if said.get("attackers"):
        return "attack", ""
    c = next((c for c in (row.get("legal") or {}).get("choices") or [] if str(c.get("id", c.get("index"))) == str(said.get("choice"))), None)
    return (str(c.get("action") or "take"), str(c.get("name") or "")) if c else ("", "")


def occasions(lines: Iterable[str]) -> Iterator[dict[str, Any]]:
    """Each answer once, with what was played from its decision to the end of the turn (or to the next answer to the same question about the same thing)."""
    open_: list[dict[str, Any]] = []
    turn = None
    for line in lines:
        if not open_ and "question" not in line:            # most of a round: nothing asked and nothing to follow
            continue
        row = json.loads(line)
        if row.get("turn") != turn:
            yield from open_
            open_, turn = [], row.get("turn")
        for a in plan_of(row).get("choices") or []:
            if a.get("held"):
                continue
            for old in [o for o in open_ if o["question"] == a["question"] and o.get("about") == a.get("about")]:
                open_.remove(old)
                yield old
            open_.append(a | {"turn": turn, "row": str(row.get("decision_id", "")).rsplit(":", 1)[-1], "played": []})
        if (got := played(row)) != ("", ""):
            for o in open_:
                o["played"].append(got)
    yield from open_


def done(o: dict[str, Any]) -> bool | None:
    """Whether the drawn way was carried out; None where the record cannot tell."""
    q, way, about = o["question"], o["chosen"], o.get("about") or {}
    cast = {n for how, n in o["played"] if how not in ("take", "attack")}
    if q == "attack":
        return any(how == "attack" for how, _n in o["played"]) == (way == "attack")
    if q == "find":
        return any(how == "take" and n == about.get(way) for how, n in o["played"])
    if q == "open_mana":
        return (about.get("play") in cast) == (way == "play")
    if way in CASTS.get(q, ()):
        return about.get(way) in cast
    if way in KEEPS.get(q, ()):
        return about.get(way) not in cast
    return None


def of_round(name: str, runs: Path) -> tuple[list[dict[str, Any]], int]:
    """([occasion with deck and game], seats read)."""
    out, seats = [], 0
    for g in sorted(runs.glob(f"{name}*/20*/game.json")):
        decks = {s["seat"]: s["name"].split("#")[0] for s in json.loads(g.read_text(encoding="utf-8"))["seats"]}
        for f in sorted((g.parent / "decisions").glob("seat*.jsonl")):
            seats += 1
            with open(f, encoding="utf-8") as lines:
                out += [o | {"deck": decks[int(f.stem[4:])], "game": g.parent.parent.name} for o in occasions(lines)]
    return out, seats


def table(found: list[dict[str, Any]], by: str = "") -> list[dict[str, Any]]:
    groups = defaultdict(list)
    for o in found:
        groups[(o["question"], o[by]) if by else (o["question"],)].append(o)
    out = []
    for key, os in sorted(groups.items()):
        real = [o for o in os if len(o["offered"]) > 1]
        judged = [d for o in real if (d := done(o)) is not None]
        out.append({"question": key[0], **({by: key[1]} if by else {}), "asked": len(os), "two+": len(real), "offered": dict(Counter(n for o in real for n in o["offered"])),
                    "drawn": dict(Counter(o["chosen"] for o in real)), "other": sum(o["chosen"] != o.get("today") for o in real), "done": sum(judged), "judged": len(judged)})
    return out


def show(rows: list[dict[str, Any]], by: str = "") -> str:
    lines = [f"{'question':10} {by:9} {'asked':>5} {'two+':>5} {'other':>5} {'done':>9}  drawn / offered"]
    lines += [f"{r['question']:10} {r.get(by, ''):9} {r['asked']:5} {r['two+']:5} {r['other']:5} {r['done']:4}/{r['judged']:<4}  "
              + ", ".join(f"{n} {r['drawn'].get(n, 0)}/{k}" for n, k in r["offered"].items()) for r in rows]
    return "\n".join(lines)


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("round")
    a.add_argument("--runs", type=Path, default=ROOT / "runs")
    a.add_argument("--out", type=Path)
    a.add_argument("--examples", type=int, default=0, help="so many drawn ways of each question that were not seen to be carried out")
    got = a.parse_args()
    found, seats = of_round(got.round, got.runs)
    if not seats:
        print(f"no game of {got.round} in {got.runs}", file=sys.stderr)
        return 1
    print(f"{got.round}: {seats} seats, {len(found)} occasions\n\n{show(table(found))}\n\n{show(table(found, 'deck'), 'deck')}")
    for q in sorted({o["question"] for o in found}) if got.examples else ():
        for o in [o for o in found if o["question"] == q and len(o["offered"]) > 1 and done(o) is False][:got.examples]:
            print(f"  {q}: {o['game']} {o['deck']} T{o['turn']} row {o['row']}: {o['chosen']} {o.get('about')}, played {[n for _h, n in o['played']][:6]}")
    if got.out:
        got.out.write_text(json.dumps({"round": got.round, "seats": seats, "by_question": table(found), "by_deck": table(found, "deck")}, indent=1), encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
