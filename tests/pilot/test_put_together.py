"""A deck nobody has described gets the recipes that its cards can carry out, and no other."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from commander_lab.pilot.decks import DECKS, WIN, deck_from

ROOT = Path(__file__).resolve().parents[2]
POOL = {d["id"]: d for d in json.loads((ROOT / "data" / "pool" / "decks.json").read_text(encoding="utf-8"))["decks"]}


def names(deck: str) -> set[str]:
    return {m[1] for ln in (ROOT / POOL[deck]["file"]).read_text(encoding="utf-8").splitlines() if (m := re.match(r"\d+ (.+)", ln))}


def test_the_six_keep_their_own() -> None:
    for d in DECKS:
        assert deck_from(tuple(d.commanders), set()) is d


def test_oracle_and_consultation() -> None:
    deck = deck_from(("Tasigur, the Golden Fang",), names("B5-tasigur"))
    wins = [r for r in deck.recipes if r.aim == WIN]
    assert wins and wins[0].pieces[1] == ("Thassa's Oracle",) and set(wins[0].pieces[0]) <= names("B5-tasigur")


@pytest.mark.parametrize("without", ["Thassa's Oracle", "Underworld Breach", "Lion's Eye Diamond", "Brain Freeze"])
def test_one_card_less_and_the_line_is_gone(without: str) -> None:
    line = {"Underworld Breach", "Lion's Eye Diamond", "Brain Freeze", "Thassa's Oracle"}
    assert any(r.name == "Breach, Diamond, Freeze" for r in deck_from(("Nobody",), line).recipes)
    assert not any(r.name == "Breach, Diamond, Freeze" for r in deck_from(("Nobody",), line - {without}).recipes)


@pytest.mark.parametrize("deck", sorted(POOL))
def test_no_recipe_asks_for_a_card_the_deck_does_not_have(deck: str) -> None:
    own = names(deck)
    made = deck_from(tuple(POOL[deck]["commanders"]), own)
    if made not in DECKS:
        assert all(set(g) <= own for r in made.recipes for g in r.pieces) and all(set(r.also) <= own for r in made.recipes)
