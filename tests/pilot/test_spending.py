"""Mana for one use is there to be spent, a commander to be played, and a good turn does not hide the win we hold for the next."""

from dataclasses import replace

import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import deck_of
from commander_lab.pilot.model.state import State, Thing, UNNAMED
from commander_lab.pilot.tactics import ahead, goodturn
from commander_lab.pilot.tactics.value import value

DECK = deck_of(("Kinnan, Bonder Prodigy",))


def rich(s: State, n: int) -> State:
    return s.with_me(battlefield=(*s.me.battlefield, *(Thing(f"t{k}", find("Treasure"), token=True) for k in range(n))))


def cast(s: State) -> list[str]:
    plan = goodturn.develop(s, DECK)
    return [a.source.name for a in plan.steps if a.source is not None] if plan is not None else []


def test_treasures_bring_the_commander() -> None:
    s = rich(replace(at("", "Island"), colours="GU"), 5)
    s = replace(s, lands_played=1).with_me(command=(Thing("c", find("Tatyova, Benthic Druid"), commander=True),))
    assert "Tatyova, Benthic Druid" in cast(s)


def test_but_not_for_nothing() -> None:
    """The counterexample: a spell that does nothing here is no reason to spend them."""
    s = rich(replace(at("Vandalblast", "Island"), lands_played=1), 3)
    assert "Vandalblast" not in cast(s) and value(s, DECK) > value(rich(replace(at("Vandalblast", "Island"), lands_played=1), 2), DECK)


@pytest.mark.parametrize("name", ["Genesis Wave", "Animist's Awakening"])
def test_a_wave_is_worth_its_mana(name: str) -> None:
    s = replace(at(name, "Forest|Island|Tropical Island|Breeding Pool|Yavimaya Coast|Sol Ring", unseen="Forest|Island|Llanowar Elves|Reclamation Sage|Ponder"),
                lands_played=1, more=(("Forest", 9), ("Island", 9))).with_me(library_size=40)
    assert name in cast(s)


def test_cards_without_a_name_hide_nothing_else() -> None:
    s = at("Ponder", "Island")
    assert not ahead.hidden(replace(s, stopped=UNNAMED)) and not ahead.hidden(s)
    assert ahead.hidden(replace(s, stopped="what the top cards are"))


def test_a_commander_that_is_a_piece_stays_one_in_play() -> None:
    """Six deck case: to cast the piece must not look like losing it."""
    deck = deck_of(("Hashaton, Scarab's Fist",))
    s = rich(replace(at("", "Island"), colours="WUB", lands_played=1), 6)
    there = s.with_me(battlefield=(*s.me.battlefield, Thing("c", find("Hashaton, Scarab's Fist"), commander=True)))
    waiting = s.with_me(command=(Thing("c", find("Hashaton, Scarab's Fist"), commander=True),))
    assert value(there, deck) > value(waiting, deck) + 0.5
