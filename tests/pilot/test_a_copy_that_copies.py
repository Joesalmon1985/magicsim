"""Dualcaster Mage answers a spell of ours that copies a creature: the copy of that spell aims at the Mage, whose copy copies the spell again."""

from __future__ import annotations

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.tactics import endless
from test_unwritten import at

LANDS, OTHER = "|".join(["Mountain"] * 8), "Birgi, God of Storytelling"


def loop(spell: str, other: str = OTHER) -> endless.Endless | None:
    state = at(f"{LANDS}|{other}" if other else LANDS, f"Dualcaster Mage|{spell}")
    return endless.find(state, frozenset({"Dualcaster Mage", spell, other or OTHER}))


@pytest.mark.parametrize("spell", ["Twinflame", "Heat Shimmer", "Molten Duplication", "Electroduplicate"])
def test_it_never_ends(spell: str) -> None:
    found = loop(spell)
    assert found is not None and ("tokens", 1) in found.gives


def test_the_first_copy_may_be_of_a_creature_outside_the_loop() -> None:
    state = at(f"{LANDS}|{OTHER}|Llanowar Elves", "Dualcaster Mage|Twinflame")
    found = endless.find(state, frozenset({"Dualcaster Mage", "Twinflame"}))
    assert found is not None and ("tokens", 1) in found.gives


def test_a_spell_that_copies_nothing_makes_no_loop() -> None:
    assert loop("Lightning Bolt") is None


def test_the_first_copy_needs_a_creature_to_aim_at() -> None:
    """The spell must be cast before the Mage is there."""
    assert loop("Twinflame", "") is None


def test_the_copy_of_a_burn_spell_keeps_its_target() -> None:
    state = at(f"{LANDS}|{OTHER}", "Dualcaster Mage|Lightning Bolt")
    wishes = endless.wishes(state, frozenset({"Dualcaster Mage", "Lightning Bolt", OTHER}))
    bolt = next(a for a in endless.plays(state, wishes) if a.source and a.source.name == "Lightning Bolt" and a.targets)
    state = apply(state, bolt)
    state = apply(state, next(a for a in endless.plays(state, wishes) if a.source and a.source.name == "Dualcaster Mage"))
    while state.stack and not any(i.is_copy for i in state.stack):
        state = apply(state, next(a for a in endless.plays(state, wishes) if str(a) == "pass"))
    assert [i.targets for i in state.stack if i.is_copy] == [bolt.targets] and find("Dualcaster Mage") in [t.card for t in state.me.battlefield]
