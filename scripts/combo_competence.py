"""What the pilot can do with each combination of each deck: python scripts/combo_competence.py [--md]

  described   it is in the deck's list
  recognised  the pilot values its cards together, or has a recipe for it
  executed    with the cards in hand and mana to spare, the planner's own line puts them down and it turns, or wins
  acquired    the same with one of the cards still in the library and a tutor in hand: for how many of its cards
  exploited   with the engine standing, the deck's commander turns it into a win or digs for one, or another card of the deck in hand does:
              "outlets" names the cards (at most OUTLETS); a combination that wins by itself needs nothing more
A combination without a recipe is one the planner looks for on the board as it is (tactics/unwritten.py).
All of it in the pilot's model. What XMage confirmed is kept in verified.json under "engine"."""

from __future__ import annotations

import json
import sys
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from combo_base import COMBOS, lists  # noqa: E402
from combo_proof import PLAIN  # noqa: E402
from commander_lab.pilot.budget import Spent, purse  # noqa: E402
from commander_lab.pilot.cards import find as card  # noqa: E402
from commander_lab.pilot.decks import deck_from  # noqa: E402
from commander_lab.pilot.decks.outlets import is_outlet  # noqa: E402
from commander_lab.pilot.decks.recipe import Deck, ENGINE, Recipe  # noqa: E402
from commander_lab.pilot.model.state import Side, State, Thing, replace  # noqa: E402
from commander_lab.pilot.tactics import endless, planner, riches, unwritten  # noqa: E402

UNITS = 15_000
LOOK = 12_000                                         # for one card that might end the game with the engine
OUTLETS = 3
TUTOR = "Demonic Tutor"


def place(field: list[str], hand: list[str], heads: list[str], unseen: frozenset[str]) -> State:
    def zone(names: list[str], p: str, commander: bool = False) -> tuple[Thing, ...]:
        return tuple(Thing(f"{p}{k}", card(n), commander=commander) for k, n in enumerate(names))
    others = tuple(Side(n, 40, 4, 80, (Thing(f"{n}-1", PLAIN["G"]),), id=n) for n in "abc")
    return State(Side("me", 40, 0, 60, zone(field, "f"), id="me", command=zone(heads, "k", True)), zone(hand, "h"), others, round=6, active="me",
                 step="PRECOMBAT_MAIN", colours="WUBRG", pool="".join(sorted("WUBRG" * 5)), unseen=unseen)


@lru_cache(maxsize=4096)
def _tried(field: tuple[str, ...], hand: tuple[str, ...], heads: tuple[str, ...], unseen: frozenset[str], r: Recipe) -> bool:
    """Many combinations come to the same recipe: each question once."""
    return _works(place([*field], [*hand], [*heads], unseen), Deck("one", frozenset(heads), (r,)), r)


def _works(state: State, deck: Deck, r: Recipe) -> bool:
    try:
        with purse(UNITS):
            plan = planner.of_recipe(state, deck, r)
            return plan is not None and (plan.after.won or r.aim == ENGINE and next(riches._turning(Deck("", frozenset(), (r,)), plan.after), None) is not None)
    except Spent:
        return False


def _within[T](units: int, ask: Callable[[], T]) -> T | None:
    try:
        with purse(units):
            return ask()
    except Spent:
        return None


def _wins(state: State, deck: Deck) -> bool:
    return (x := unwritten.line(state, deck)) is not None and x.after.won


def outlets(d: dict, heads: list[str], pieces: list[str], ends: Callable[[State], bool]) -> list[str]:
    """What ends the game with the engine that stands: the commander alone, else cards of the deck in hand."""
    rest = sorted(n for n in frozenset(d["names"].values()) - set(pieces) - set(heads) if not card(n).is_land)
    field, hand, lead = [p for p in pieces if card(p).is_permanent], [p for p in pieces if not card(p).is_permanent], [h for h in heads if h not in pieces]
    if _within(UNITS, lambda: ends(place(field, hand, lead, frozenset(rest)))):
        return ["the commander"] if lead else ["the pieces"]
    good: list[str] = []
    for n in (n for n in rest if is_outlet(card(n)) or card(n).cost is not None and card(n).cost.xs):
        if len(good) < OUTLETS and _within(LOOK, lambda n=n: ends(place(field, [*hand, n], lead, frozenset()))):
            good.append(n)
    return good


def of_deck(job: tuple[str, dict, list[dict]]) -> tuple[str, list[dict]]:
    name, d, rows = job
    heads = [n for k, n in d["names"].items() if k in d["heads"]]
    deck, out = deck_from(tuple(heads), d["names"].values()), []
    for row in rows:
        pieces = [g[0] for g in row["groups"]]
        one = replace(deck, loops=(frozenset(pieces),))
        r = next((r for r in deck.recipes if all(any(p in g for p in pieces) for g in r.pieces) and len(r.pieces) >= len(pieces) - 1), None)
        said = {"id": row["id"], "recognised": r is not None or any(all(g & set(pieces) for g in t.groups) for t in deck.together)}
        if r is not None:
            lead, hand = [p for p in pieces if p in heads], [p for p in pieces if p not in heads]
            also = frozenset(r.also)
            said["executed"] = _tried((), tuple(sorted(hand)), tuple(lead), also, r)
            said["acquired"] = sum(_tried((), (*sorted(h for h in hand if h != p), TUTOR), tuple(lead), also | {p}, r) for p in hand)
            said["of"] = len(hand)
            if r.aim == ENGINE and said["executed"]:
                said["outlets"] = outlets(d, heads, pieces, lambda s: riches.prospect(s, deck, r) > 0 or _wins(s, one))
                said["exploited"] = bool(said["outlets"])
        elif (names := frozenset(pieces)) in deck.loops:
            state = place([], [p for p in pieces if p not in heads], [p for p in pieces if p in heads], frozenset())
            said["recognised"], found = True, _within(UNITS, lambda: endless.find(state, names))
            said["executed"] = found is not None
            if found is not None and not found.wins and not {"damage", "mill"} & {k for k, _ in found.gives}:
                said["outlets"] = outlets(d, heads, pieces, lambda s: _wins(s, one))
                said["exploited"] = bool(said["outlets"])
        out.append(said)
    return name, out


def main() -> int:
    base = {c["id"]: c for c in json.loads((COMBOS / "base.json").read_text(encoding="utf-8"))["combinations"]}
    present, every = json.loads((COMBOS / "present.json").read_text(encoding="utf-8"))["decks"], lists()
    jobs = [(i, every[i], [base[r["id"]] for r in d["combinations"]]) for i, d in present.items() if d["combinations"]]
    with ProcessPoolExecutor(4) as pool:
        done = dict(pool.map(of_deck, jobs, chunksize=1))
    (COMBOS / "competence.json").write_text(json.dumps({"schema": 1, "decks": done}, indent=0, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    rows = [r for d in done.values() for r in d]
    n = Counter({"described": len(rows), **{k: sum(bool(r.get(k)) for r in rows) for k in ("recognised", "executed", "acquired", "exploited")}})
    print(dict(n), "| decks that carry out one:", sum(any(r.get("executed") for r in d) for d in done.values()), "of", len(done))
    if "--md" in sys.argv:
        said = ["# What the pilot can do with its decks' combinations", "", "Made by `scripts/combo_competence.py`; the words are explained there. In the pilot's model, not in games.", "",
                "| Deck | Described | Recognised | Executed | Acquired by a tutor | Exploited |", "|---|---|---|---|---|---|"]
        said += [f"| {i} | {len(d)} | " + " | ".join(str(sum(bool(r.get(k)) for r in d)) for k in ("recognised", "executed", "acquired", "exploited")) + " |" for i, d in done.items()]
        (ROOT / "docs" / "pool" / "COMPETENCE.md").write_text("\n".join([*said, "", f"In all: {dict(n)}"]) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
