"""A planeswalker comes with the loyalty printed in its corner, which its rules text does not say: without it no ability with a minus could ever be
planned in the turn it is cast (Sorin, Imperious Bloodlord stayed in the hand for six turns, 1 January 2027)."""

import pytest
from test_from_grave import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.text import catalogue
from commander_lab.pilot.decks import deck_from
from commander_lab.pilot.model.enter import enter
from commander_lab.pilot.model.state import State, Thing
from commander_lab.pilot.tactics.goodturn import develop

WALKERS = sorted(n for n, c in catalogue().items() if "Planeswalker" in (c.get("types") or ()) and str(c.get("loyalty") or "").isdigit())
DECK = deck_from(("Edgar Markov",), ["Sorin, Imperious Bloodlord", "Bloodline Keeper", "Elenda, the Dusk Rose", "Serra Angel", "Swamp", "Plains"])
LANDS = "Swamp|Swamp|Plains"


def put(name: str) -> Thing:
    s = enter(at("", "Island"), Thing("w", find(name)), None)
    return next(t for t in s.me.battlefield if t.id == "w")


def steps(s: State) -> str:
    p = develop(s, DECK)
    return "" if p is None else "; ".join(map(str, p.steps))


@pytest.mark.parametrize("name", WALKERS)
def test_it_comes_with_what_is_printed(name: str) -> None:
    assert put(name).counter("loyalty") == int(catalogue()[name]["loyalty"])


def test_other_cards_come_with_none() -> None:
    assert not put("Serra Angel").counter("loyalty")


@pytest.mark.parametrize("vampire", ["Bloodline Keeper", "Elenda, the Dusk Rose"])
def test_sorin_brings_a_vampire_we_could_not_pay_for(vampire: str) -> None:
    done = steps(at("", LANDS, f"Sorin, Imperious Bloodlord|{vampire}"))
    assert "cast Sorin" in done and f"put: {vampire}" in done


def test_no_other_creature_comes_that_way() -> None:
    assert "put: Serra Angel" not in steps(at("", LANDS, "Sorin, Imperious Bloodlord|Serra Angel"))


def test_what_is_left_does_not_pay_twice() -> None:
    """Four loyalty and one ability a turn: one Vampire, not two."""
    assert steps(at("", LANDS, "Sorin, Imperious Bloodlord|Bloodline Keeper|Elenda, the Dusk Rose")).count("put: ") == 1
