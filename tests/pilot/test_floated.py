"""Mana made before it is spent: which ability of a source, what it makes of its colours, and what the engine asks about it.
The words and prompts are those of recorded games of round 24."""

from __future__ import annotations

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.state import Action, Kind, Payment, Pick, Side, Spend, State, Thing

SELVALA = "Selvala, Heart of the Wilds"


def table(name: str, pool: str = "", *others: str) -> State:
    things = tuple(Thing(f"p{n}", find(o), power=find(o).power) for n, o in enumerate((name, *others), 1))
    return State(me=Side("me", battlefield=things), others=(Side("them"),), pool=pool, active="me", step="PRECOMBAT_MAIN", colours="WUBRG")


def floated(name: str, key: str, word: str = "", paid: str = "") -> Action:
    return Action(Kind.MANA, Thing("p1", find(name)).ref, key, payment=Payment(tuple(Spend(c) for c in paid)),
                  picks=(Pick("colour", word=word),) if word else ())


@pytest.mark.parametrize("word", ["WWWWWW", "GGGGGG", "WUBRGG"])
def test_the_mana_that_is_named_is_made(word: str) -> None:
    assert apply(table(SELVALA, "G", "Colossal Skyturtle"), floated(SELVALA, "any", word, "G")).pool == "".join(sorted(word))


@pytest.mark.parametrize("colour", "WUBRG")
def test_one_letter_names_one_colour(colour: str) -> None:
    assert apply(table("City of Brass"), floated("City of Brass", "any", colour)).pool == colour


@pytest.mark.parametrize("name, key, word", [("Savannah", "G", "U"), ("City of Brass", "any", "WW"), ("City of Brass", "any", "C")])
def test_what_a_source_does_not_make_is_an_error(name: str, key: str, word: str) -> None:
    after = apply(table(name), floated(name, key, word))
    assert after.stopped and not after.pool
