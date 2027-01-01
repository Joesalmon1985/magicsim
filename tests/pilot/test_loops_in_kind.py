"""A loop is known to a deck that holds another card of the kind a piece is of (any that drains for Blood Artist), not only the first one named."""

from __future__ import annotations

from commander_lab.pilot.cards import find, vocabulary as v
from commander_lab.pilot.decks import made

LOOP = {"Gravecrawler", "Phyrexian Altar"}


def of(*names: str) -> list[set[str]]:
    return [set().union(*t.groups) for t in made.loops_of(names)]


def test_with_another_that_drains() -> None:
    assert {*LOOP, "Syr Konrad, the Grim"} in of(*LOOP, "Syr Konrad, the Grim", "Swamp")
    assert {*LOOP, "Blood Artist"} in of(*LOOP, "Blood Artist")


def test_not_with_one_that_does_not() -> None:
    assert not any(LOOP <= s for s in of(*LOOP, "Llanowar Elves"))


def test_syr_konrad_sees_ours_die() -> None:
    [t] = find("Syr Konrad, the Grim").triggers
    assert t.when == v.DIES and t.what.other and any(isinstance(e, v.Damage) for e in t.effects)
