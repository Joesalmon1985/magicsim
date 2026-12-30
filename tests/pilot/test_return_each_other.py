"""Hullbreaker Horror gives a permanent back with every spell: two artifacts that make more than both cost return each other for ever. The old
pilot won with it, the new one had never heard of it (the closed half of the missed wins)."""

import pytest
from test_model import at as made

from commander_lab.pilot.decks import kinnan
from commander_lab.pilot.model.state import State, replace
from commander_lab.pilot.tactics import loops, plans, riches

DECK = kinnan.DECK
KINNAN, HORROR = "Kinnan, Bonder Prodigy", "Hullbreaker Horror"
LOOP = next(r for r in DECK.recipes if r.name == "two artifacts that return each other")
LIBRARY = "Ponder|Island|Forest|Trophy Mage|Llanowar Elves"


def at(hand: str, field: str) -> State:
    return replace(made(hand, field, unseen=LIBRARY), colours="GU")


@pytest.mark.parametrize("hand, field", [("Arcane Signet", "Sol Ring"), ("Arcane Signet", "Ancient Tomb|Basalt Monolith*"), ("Sol Ring", "Arcane Signet*")])
def test_it_turns_and_feeds_kinnan(hand: str, field: str) -> None:
    state = at(hand, f"{HORROR}|{KINNAN}|{field}|Island|Forest")
    rich = loops.run(state, LOOP, lambda s: len(s.pool) >= 20)
    assert rich is not None and {t.card.name for t in rich.after.others[0].battlefield} == {t.card.name for t in state.others[0].battlefield}
    assert riches.prospect(state, DECK, LOOP) > 0
    assert any(p.features.wins > 0 for p in plans(state, DECK))


@pytest.mark.parametrize("hand, field", [
    ("Arcane Signet", f"{HORROR}|Sol Ring|Island|Forest"),                       # without Kinnan it makes no more than it costs
    ("Arcane Signet", f"{KINNAN}|Sol Ring|Island|Forest"),                       # and without the Horror nothing comes back
    ("Pongify", f"{HORROR}|{KINNAN}|Sol Ring|Island|Forest")])                   # one artifact alone
def test_it_does_not_turn(hand: str, field: str) -> None:
    state = at(hand, field)
    assert not loops.can_start(state, LOOP) or loops.run(state, LOOP, lambda s: len(s.pool) >= 20) is None
    assert riches.prospect(state, DECK, LOOP) == 0


def test_a_loop_goes_on_with_the_cards_of_its_first_turn() -> None:
    state, known = at("Arcane Signet", f"{HORROR}|{KINNAN}|Sol Ring|Simic Signet|Island|Forest"), loops.Known()
    assert loops.run(state, LOOP, lambda s: len(s.pool) >= 20, known=known) is not None
    (few,) = known.same.values()
    assert all(len(d.cards) <= 3 for d in few.loop)
