"""Mana that is made again within one turn: a filter that does not tap pays for several colours at once, and what untaps our sources counts as mana."""

import pytest
import test_riches as kinnan
from test_deck_sisay import SISAY

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.card import cost_of
from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.pay import payments
from commander_lab.pilot.model.state import Tap, Thing, replace
from commander_lab.pilot.tactics import facts
from commander_lab.pilot.tactics.planner import in_order, of_recipe

KINNAN, FILTER = "Kinnan, Bonder Prodigy", "Stonework Packbeast"


def digs(pool: str, *field: str) -> bool:
    state = replace(kinnan.position((), (KINNAN, *field))[0], pool=pool)
    return any(a.source and a.source.name == KINNAN for a in actions(state, Wishes()))


def test_a_filter_that_does_not_tap_pays_for_both_colours() -> None:
    """Five colourless, two for green and two for blue."""
    assert digs("C" * 9, FILTER)


@pytest.mark.parametrize("pool, field", [("C" * 8, (FILTER,)), ("C" * 30, ()), ("C" * 30, ("Arcane Signet",)), ("C" * 30, ("Birds of Paradise",))])
def test_what_it_costs_is_still_paid_and_what_taps_is_used_once(pool: str, field: tuple[str, ...]) -> None:
    assert not digs(pool, *field)


def test_each_use_is_a_step_of_the_payment() -> None:
    state = replace(kinnan.position((), (KINNAN, FILTER))[0], pool="C" * 9)
    dig = find(KINNAN).ability("dig")
    (way, *_) = payments(state, cost_of(dig.cost), ability_of=find(KINNAN))
    assert [s.makes for s in way.steps if isinstance(s, Tap)] == ["G", "U"]


@pytest.mark.parametrize("name, does", [("Teferi, Who Slows the Sunset", True), ("Derevi, Empyrial Tactician", True), ("Ioreth of the Healing House", True), ("Snap", True),
                                        ("Basalt Monolith", False), ("Seedborn Muse", False), ("Sol Ring", False), (SISAY, False)])
def test_what_untaps_others(name: str, does: bool) -> None:
    assert facts.untaps(find(name)) is does


NYXBLOOM = next(r for r in next(d for d in DECKS if d.name == "Kinnan").recipes if r.name == "three times the mana, Grim Monolith")


@pytest.mark.parametrize("field, there", [(("Nyxbloom Ancient",), True), ((), False)])
def test_three_times_the_mana_is_an_engine(field: tuple[str, ...], there: bool) -> None:
    state = in_order(kinnan.position(("Grim Monolith",), (*field, "Island", "Forest", "Island", "Forest"))[0])
    deck = next(d for d in DECKS if d.name == "Kinnan")
    assert (of_recipe(state, deck, NYXBLOOM) is not None) is there


@pytest.mark.parametrize("field, there", [(("Forest", "Island"), True), (("Birds of Paradise",), False)])
def test_an_aura_that_helps_goes_on_what_is_ours(field: tuple[str, ...], there: bool) -> None:
    state, _ = kinnan.position(("Wild Growth",), field)
    first, *rest = state.others
    theirs = replace(first, battlefield=(Thing("their", find("Gaea's Cradle")),))
    on = {t.id for a in actions(replace(state, others=(theirs, *rest)), Wishes()) if a.source and a.source.name == "Wild Growth" for t in a.targets}
    assert "their" not in on and bool(on) is there
