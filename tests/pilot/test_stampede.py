"""One attack with all that have grown: seen in the hand, on the board and in the library, and only if it kills everybody."""

import pytest
from test_model import at

from commander_lab.pilot.decks import deck_of
from commander_lab.pilot.model.state import State, replace
from commander_lab.pilot.tactics import ahead, combat, plans, stampede

DECK = deck_of(("Kinnan, Bonder Prodigy",))
LANDS = "Forest|Taiga|Bayou|Savannah|Tropical Island|Breeding Pool|Stomping Ground|Overgrown Tomb"
ELVES = "Llanowar Elves|Fyndhorn Elves|Elvish Mystic|Birds of Paradise|Delighted Halfling"


def table(hand: str, field: str, life: int, walls: str = "", unseen: str = "") -> State:
    s = replace(at(hand, field, other=walls, unseen=unseen), lands_played=1)
    return replace(s, others=tuple(replace(o, life=life) for o in s.others[:1])).with_me(library_size=max(40, len(s.unseen)))


@pytest.mark.parametrize("name, life", [("Craterhoof Behemoth", 34), ("Overrun", 16), ("Triumph of the Hordes", 9), ("End-Raze Forerunners", 16)])
def test_it_is_a_win(name: str, life: int) -> None:
    s = table(name, f"{LANDS}|{ELVES}", life)
    assert not combat.strike(s)
    won = [p for p in plans(s, DECK) if p.after.won and p.certain]
    assert won and won[0].steps[0].source.name == name


def test_not_if_one_lives() -> None:
    """The counterexample: with much more life it is no win, and nobody says so."""
    s = table("Overrun", f"{LANDS}|{ELVES}", 60)
    assert stampede.pumped(s, frozenset()) is None and not any(p.after.won for p in plans(s, DECK))


def test_not_with_creatures_that_cannot_attack() -> None:
    s = table("Overrun", f"{LANDS}|{ELVES}", 9)
    s = s.with_me(battlefield=tuple(replace(t, sick=t.card.is_creature) for t in s.me.battlefield))
    assert stampede.pumped(s, frozenset()) is None


def test_a_search_brings_it() -> None:
    s = table("Natural Order", f"{LANDS}|{ELVES}", 24, unseen="Craterhoof Behemoth|Forest|Ponder")
    line = stampede.pumped(s, frozenset())
    assert line is not None and line.steps[0].source.name == "Natural Order"


def test_an_ability_on_the_board() -> None:
    s = table("", f"{LANDS}|{ELVES}|Ezuri, Renegade Leader", 14)
    line = stampede.pumped(s, frozenset())
    assert line is not None and line.steps[0].source.name == "Ezuri, Renegade Leader"


def test_it_is_over_with_the_turn() -> None:
    line = stampede.pumped(table("Overrun", f"{LANDS}|{ELVES}", 16), frozenset())
    assert line is not None
    after = replace(line.after, won=False)
    there = ahead.next_turn(after, DECK)
    assert after.swollen and there is not None and not there.swollen and not combat.strike(there)
