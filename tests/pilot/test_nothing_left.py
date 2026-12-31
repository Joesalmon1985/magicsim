"""A creature that lives by its counters is gone without them, and only such a creature."""

from dataclasses import replace

import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.model.actions import actions
from commander_lab.pilot.model.apply import apply, settle
from commander_lab.pilot.model.state import Kind, State, Thing


def there(s: State) -> set[str]:
    return {t.card.name for t in s.me.battlefield}


@pytest.mark.parametrize("name", ["Walking Ballista", "Hangarback Walker"])
def test_cast_for_nothing_it_dies(name: str) -> None:
    s = replace(at(name, "Island"), pool="CCCC")
    after = {a.x: settle(apply(s, a)) for a in actions(s) if a.kind is Kind.CAST}
    assert 1 in after and all((name in there(z)) == (x > 0) for x, z in after.items())


def test_with_its_last_counter_it_is_gone() -> None:
    def ballista(n: int) -> State:
        return at("", "Island").with_me(battlefield=(Thing("w", find("Walking Ballista"), counters=(("+1/+1", n),), power=n, toughness=n),))
    for n in (1, 2):
        s = ballista(n)
        shot = [settle(apply(s, a)) for a in actions(s) if a.kind is Kind.ACTIVATE and a.targets]
        assert shot and all(("Walking Ballista" in there(z)) == (n > 1) for z in shot)


def test_a_size_that_is_counted_is_not_nothing() -> None:
    """Printed */*: the board says how large it is, and what we hold says nothing."""
    s = replace(at("Consuming Aberration", "Island"), pool="UBCCC")
    after = [settle(apply(s, a)) for a in actions(s) if a.kind is Kind.CAST]
    assert after and all("Consuming Aberration" in there(z) for z in after)


@pytest.mark.parametrize("name, field, goes", [("Lake of the Dead", "Swamp|Island", {"Swamp"}), ("Lotus Vale", "Swamp|Island", {"Swamp", "Island"})])
def test_a_land_that_asks_for_lands_takes_them(name: str, field: str, goes: set[str]) -> None:
    s = at(name, field)
    after = [settle(apply(s, a)) for a in actions(s) if a.kind is Kind.LAND]
    assert after and all(name in there(z) and not goes & there(z) for z in after)


@pytest.mark.parametrize("name, field", [("Lake of the Dead", "Island|Forest"), ("Lotus Vale", "Swamp|Island*"), ("Scorched Ruins", "Swamp")])
def test_and_is_not_played_where_it_would_only_die(name: str, field: str) -> None:
    assert not [a for a in actions(at(name, field)) if a.kind is Kind.LAND]
