"""With mana without end, an ability that takes a card out of the first few of the library is used again until it has found all it can."""

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import deck_of
from commander_lab.pilot.model.state import Side, State, Thing, replace
from commander_lab.pilot.strategy import inclined, worth
from commander_lab.pilot.tactics import Aim, Plan, plans

DECK = deck_of(("Kinnan, Bonder Prodigy",))
ENGINE = ("Kinnan, Bonder Prodigy", "Basalt Monolith", "Stonework Packbeast")
TAKEN, LEFT = ("Hullbreaker Horror", "Consecrated Sphinx", "Birds of Paradise"), ("Island", "Forest", "Ponder", "Misty Rainforest")


def table(*library: str, field: tuple[str, ...] = ENGINE) -> State:
    me = Side("me", 40, 2, len(library), tuple(Thing(f"b{k}", find(n)) for k, n in enumerate(field)), id="me")
    return State(me, (Thing("h0", find("Rhystic Study")), Thing("h1", find("Arcane Signet"))), (Side("o", 40, 5, 80, id="o"),),
                 active="me", colours="GU", unseen=frozenset(library))


def best(state: State) -> Plan:
    return max(plans(state, DECK), key=lambda p: worth(p, inclined(DECK.style)))


def test_it_is_used_until_nothing_is_left_to_take() -> None:
    """Each time one creature comes into play, the others go below; the plan is made anew from what was seen."""
    state = table(*TAKEN, *LEFT)
    for k, n in enumerate(TAKEN):
        plan = next(p for p in plans(state, DECK) if p.aim is Aim.DRAW)
        assert best(state) == plan or k == len(TAKEN) - 1               # for the last one alone something else may come first
        assert plan.steps[-2].ability == "dig" and not plan.certain and not plan.after.won
        state = replace(state, unseen=state.unseen - {n}).with_me(
            library_size=state.me.library_size - 1, battlefield=(*state.me.battlefield, Thing(f"new {n}", find(n), sick=True)))
    assert all(p.aim is not Aim.DRAW for p in plans(state, DECK))


@pytest.mark.parametrize("less", range(3))
def test_more_to_find_is_never_worth_less(less: int) -> None:
    assert worth(best(table(*TAKEN, *LEFT)), inclined(DECK.style)) >= worth(best(table(*TAKEN[:less], *LEFT, *("Swamp", "Plains", "Mountain")[less:])), inclined(DECK.style))


@pytest.mark.parametrize("field", [(*ENGINE[::2], "Island"), (*ENGINE[:2], "Island", "Forest")], ids=["no engine", "its colours from lands"])
def test_without_mana_for_a_second_use_it_is_one_use(field: tuple[str, ...]) -> None:
    assert all(p.name != "all it can find" for p in plans(table(*TAKEN, *LEFT, field=field), DECK))
