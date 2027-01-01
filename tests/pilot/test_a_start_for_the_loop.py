"""Warren Soultrader feeds itself once it turns: a Squirrel comes for each creature given up. The first one has to be another creature, and
the pilot gave up Blood Artist for it, turned the loop 32 times and hurt nobody."""

from __future__ import annotations

from commander_lab.pilot.decks import deck_from
from commander_lab.pilot.tactics import unwritten
from test_unwritten import at

LOOP = ("Warren Soultrader", "Blood Artist", "Chatterfang, Squirrel General")


def first(*others: str):
    names = [*LOOP, *others]
    deck = deck_from(("Chatterfang, Squirrel General",), [*names, "Swamp", "Zulaport Cutthroat"])
    return unwritten.line(at("|".join(names)), deck)


def test_a_cheap_creature_begins_it() -> None:
    line = first("Llanowar Elves", "Wurmcoil Engine")
    assert line is not None and line.after.won
    assert [r.name for r in line.steps[0].payment.sacrificed] == ["Llanowar Elves"]


def test_nothing_to_begin_with_is_no_win() -> None:
    line = first()
    assert line is None or not line.after.won


def test_a_dear_creature_goes_before_a_card_that_ends_games() -> None:
    deck = deck_from(("Chatterfang, Squirrel General",), [*LOOP, "Zulaport Cutthroat", "Wurmcoil Engine"])
    there = at("|".join([*LOOP, "Zulaport Cutthroat", "Wurmcoil Engine"]))
    assert unwritten._to_begin_with(there, frozenset(LOOP), deck) == "Wurmcoil Engine"
    assert not unwritten._to_begin_with(at("|".join([*LOOP, "Zulaport Cutthroat"])), frozenset(LOOP), deck)
