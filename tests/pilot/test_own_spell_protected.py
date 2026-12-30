"""A spell of ours that somebody aims at is known for ours, and is worth what it was cast for: the first spell of a win is protected like the last.

tr-s05 s03-ia-fresh-14-a: Transmute Artifact, for endless mana, met Flare of Denial with Dispel in hand, and the pilot passed."""

import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import deck_of
from commander_lab.pilot.execute.memory import _aimed_at_the_stack
from commander_lab.pilot.model.state import Item, Ref, State, replace
from commander_lab.pilot.strategy import choose, inclined
from commander_lab.pilot.tactics import Aim, plans

DECK = deck_of(("Kinnan, Bonder Prodigy",))
SPELL, FLARE = "Transmute Artifact", "Flare of Denial"


def fight(aimed: str = "p477", mine: bool = True, hand: str = "Dispel") -> State:
    """Our spell, somebody's counterspell on it, as the engine tells it: by the id of the card."""
    below = Item("p20" if mine else f"stack:1:{SPELL}", find(SPELL), mine, "me" if mine else "third", is_spell=True)
    top = Item(f"stack:2:{FLARE}", find(FLARE), False, "you", is_spell=True, targets=(Ref(aimed, SPELL),))
    state = at(hand, "Island|Island")
    return replace(state, stack=_aimed_at_the_stack((top, below), state))


def answer(state: State, meant: dict[str, float]) -> Aim:
    offered = plans(state, DECK, frozenset(), meant)
    return offered[choose(offered, inclined("even"), 0.0)].aim


def test_the_target_is_our_spell() -> None:
    top = fight().stack[0]
    assert top.targets == (Ref("p20", SPELL),) and top.named == ("p477",)


def test_a_permanent_keeps_its_id() -> None:
    state = at("", "Mox Opal")
    opal = state.me.battlefield[0]
    ours, bolt = Item("p20", find("Mox Opal"), True, "me"), Item("stack:2:Chain of Vapor", find("Chain of Vapor"), False, "you", targets=(opal.ref,))
    assert _aimed_at_the_stack((bolt, ours), state)[0].targets == (opal.ref,)


def test_the_first_spell_of_a_win_is_protected() -> None:
    assert answer(fight(), {SPELL: 14.0}) is Aim.PROTECT


@pytest.mark.parametrize("meant", [{}, {"Mana Vault": 14.0}])
def test_an_ordinary_spell_is_not_worth_the_card(meant: dict[str, float]) -> None:
    assert answer(fight(), meant) is Aim.HOLD


def test_not_a_spell_of_somebody_else() -> None:
    """The same name, but theirs: what ours was meant for says nothing about it."""
    assert answer(fight(mine=False), {SPELL: 14.0}) is not Aim.PROTECT


def test_nothing_to_protect_it_with() -> None:
    assert answer(fight(hand="Llanowar Elves"), {SPELL: 14.0}) is Aim.HOLD


def test_the_oracle_itself() -> None:
    """It ends the game, whatever it was cast for."""
    state = fight()
    oracle = Item("p20", find("Thassa's Oracle"), True, "me")
    counter = Item(f"stack:2:{FLARE}", find(FLARE), False, "you", targets=(Ref("p477", "Thassa's Oracle"),))
    assert answer(replace(state, stack=_aimed_at_the_stack((counter, oracle), state)), {}) is Aim.PROTECT
