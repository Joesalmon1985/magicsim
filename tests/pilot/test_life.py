"""Life is one fact: what is left of it after our own permanents have taken theirs, and what it still has to pay for. Laws over all
cards of the kind, not over a deal."""

import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.card import TABLE
from commander_lab.pilot.cards.vocabulary import Unsaid
from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.model.state import State, Thing, replace
from commander_lab.pilot.tactics.features import _sting, _toll, life_that_lasts
from commander_lab.pilot.tactics.planner import plans
from commander_lab.pilot.tactics.value import value

STINGS = sorted(n for n, c in TABLE.items() if c.mana_abilities and _sting(c))
TOLLS = sorted(n for n, c in TABLE.items() if _toll(c))
DECK = next(d for d in DECKS if d.name == "RogSi")


def with_life(s: State, life: int) -> State:
    return s.with_me(life=life, library_size=60)


def loses(s: State, life: int, price: int) -> float:
    return value(with_life(s, life), DECK) - value(with_life(s, life - price), DECK)


def test_the_kinds_are_not_empty() -> None:
    assert len(STINGS) >= 4 and len(TOLLS) >= 10


@pytest.mark.parametrize("name", STINGS)
def test_a_source_that_hurts_is_worth_less_the_less_life_there_is(name: str) -> None:
    worth = [value(with_life(at("", f"Swamp|{name}"), n), DECK) - value(with_life(at("", "Swamp"), n), DECK) for n in (1, 2, 3, 5, 20, 40)]
    assert all(b >= a - 1e-9 for a, b in zip(worth, worth[1:])) and worth[0] < worth[-1] - 0.1
    assert worth[-1] == pytest.approx(worth[-2]), "with much life nothing changes"


@pytest.mark.parametrize("name", STINGS)
def test_the_same_life_is_dearer_when_our_mana_needs_it(name: str) -> None:
    assert loses(at("", f"Swamp|{name}"), 3, 2) > loses(at("", "Swamp|Swamp"), 3, 2)
    assert loses(at("", f"Swamp|{name}"), 40, 2) == pytest.approx(loses(at("", "Swamp|Swamp"), 40, 2))


@pytest.mark.parametrize("name", TOLLS)
def test_what_we_can_no_longer_pay_for_is_a_card_like_any_other(name: str) -> None:
    price = _toll(find(name))
    def held(life: int) -> float:
        return value(with_life(at(name, "Swamp|Island|Mountain"), life), DECK) - value(with_life(at("", "Swamp|Island|Mountain"), life), DECK)
    if not find(name).is_land:
        assert held(price) <= held(price + 1) + 1e-9 and held(price + 1) == pytest.approx(held(40))
        if not any(isinstance(e, Unsaid) and not e.trifle for e in find(name).cast):       # half read, it is worth no more than any card to begin with
            assert held(price) < held(price + 1)


@pytest.mark.parametrize("life", [4, 6, 9])
@pytest.mark.parametrize("counters", [1, 2, 3])
def test_what_takes_life_every_turn_leaves_less_than_the_life_we_see(life: int, counters: int) -> None:
    ring = Thing("r", find("The One Ring"), counters=(("burden", counters),))
    s = with_life(at("", "Swamp"), life)
    bled = replace(s, me=replace(s.me, battlefield=(*s.me.battlefield, ring)))
    assert life_that_lasts(s) == life and life_that_lasts(bled) < life - counters or life_that_lasts(bled) == 1 or life <= counters


@pytest.mark.parametrize("counters", [1, 2, 3])
def test_a_death_we_see_coming_is_a_loss(counters: int) -> None:
    """The turn after next kills us: that is no matter of weights. One point more and it is; a Vault can still be untapped."""
    ring = Thing("r", find("The One Ring"), counters=(("burden", counters),))
    s = at("Sol Ring", "Swamp")
    bled = replace(s, me=replace(s.me, battlefield=(*s.me.battlefield, ring)))
    assert value(with_life(bled, 2 * counters), DECK) < -900 < 0 < value(with_life(bled, 2 * counters + 1), DECK) + 10
    richer = replace(bled, hand=(*bled.hand, Thing("x", find("Mox Amber"))))
    assert value(with_life(richer, 2 * counters), DECK) > value(with_life(bled, 2 * counters), DECK) or counters == 0
    assert value(with_life(at("", "Swamp|Mana Vault*"), 2), DECK) > -100


@pytest.mark.parametrize("life", [1])
def test_we_do_not_wait_for_a_death_that_comes_anyway(life: int) -> None:
    """The Ring kills us next turn whatever we do: then its cards are worth having."""
    ring = Thing("r", find("The One Ring"), counters=(("burden", 1),))
    s = at("", "Swamp|Island", unseen="Ponder|Gamble|Snap|Island|Swamp|Sol Ring", step="PRECOMBAT_MAIN")
    s = with_life(replace(s, me=replace(s.me, battlefield=(*s.me.battlefield, ring))), life)
    best = max(plans(s, DECK), key=lambda p: p.features.gain)
    assert any(a.source is not None and a.source.name == "The One Ring" for a in best.steps)
