"""Equipment is there to be worn: on a creature it is worth more than beside it, and on a strong one more than on a weak one."""

from dataclasses import replace

import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.vocabulary import HasAbility
from commander_lab.pilot.decks import deck_of
from commander_lab.pilot.model.actions import actions
from commander_lab.pilot.model.apply import apply, settle
from commander_lab.pilot.model.guard import attached
from commander_lab.pilot.model.mana import sources
from commander_lab.pilot.model.state import Kind, State, Thing
from commander_lab.pilot.tactics import goodturn
from commander_lab.pilot.tactics.value import value

DECK = deck_of(("Kinnan, Bonder Prodigy",))


def bearer(s: State, name: str) -> str:
    return next(t.attached for t in s.me.battlefield if t.card.name == name)


@pytest.mark.parametrize("name", ["Skullclamp", "Swiftfoot Boots", "Sword of Feast and Famine", "Loxodon Warhammer"])
def test_with_mana_to_spare_it_is_put_on(name: str) -> None:
    s = replace(at("", f"Island|Tropical Island|Breeding Pool|Yavimaya Coast|{name}|Reclamation Sage"), lands_played=1)
    plan = goodturn.develop(s, DECK)
    assert plan is not None and bearer(plan.after, name) == "Reclamation Sage"


def test_it_stays_where_it_is_good_and_goes_to_the_strongest() -> None:
    s = replace(at("", "Island|Tropical Island|Breeding Pool|Swiftfoot Boots|Llanowar Elves|Consecrated Sphinx"), lands_played=1)
    worth = {bearer(z, "Swiftfoot Boots"): value(z, DECK) for z in (settle(apply(s, a)) for a in actions(s) if a.kind is Kind.ACTIVATE and a.targets)}
    assert worth["Consecrated Sphinx"] > worth["Llanowar Elves"] > value(s, DECK)
    best = next(z for z in (settle(apply(s, a)) for a in actions(s) if a.kind is Kind.ACTIVATE and a.targets) if bearer(z, "Swiftfoot Boots") == "Consecrated Sphinx")
    plan = goodturn.develop(replace(best, lands_played=1), DECK)
    assert plan is None or bearer(plan.after, "Swiftfoot Boots") == "Consecrated Sphinx"


def test_an_aura_of_ours_on_theirs_gives_us_nothing_there() -> None:
    s = at("", "Island|Skullclamp|Reclamation Sage")
    off = s.with_me(battlefield=tuple(replace(t, attached="nobody of ours") if t.card.name == "Skullclamp" else t for t in s.me.battlefield))
    assert value(off, DECK) == value(s, DECK)


def test_who_wears_it_no_longer_makes_no_mana_by_it() -> None:
    """The board shows the bearer's ability among its rules, and says nothing of who gives it."""
    mantle = find("Paradise Mantle")
    tap = next(s.ability for s in mantle.static if isinstance(s, HasAbility))
    for known in ("a", ""):
        s = at().with_me(battlefield=(Thing("a", find("Runeclaw Bear"), given=(tap,)), Thing("b", find("Runeclaw Bear")), Thing("m", mantle, attached=known)))
        assert "a" in {x.ref.id for x in sources(s)}
        moved = attached(s, s.me.battlefield[2], "b")
        moved = moved.with_me(battlefield=tuple(replace(t, attached="b") if t.id == "m" else t for t in moved.me.battlefield))
        assert {x.ref.id for x in sources(moved)} == {"b"}
