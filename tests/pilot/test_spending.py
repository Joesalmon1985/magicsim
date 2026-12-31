"""Mana for one use is there to be spent, a commander to be played, and a good turn does not hide the win we hold for the next."""

from dataclasses import replace

import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import deck_of
from commander_lab.pilot.model.actions import actions
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.state import State, Thing, UNNAMED
from commander_lab.pilot.tactics import ahead, goodturn, loops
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


LANDS = ("Swamp", "Badlands", "Bayou", "Underground Sea", "Watery Grave", "Blood Crypt", "Overgrown Tomb", "Sunken Hollow", "Godless Shrine", "Scrubland", "Prairie Stream")


@pytest.mark.parametrize("lands, now", [(11, True), (3, False)])
def test_a_search_is_not_held_back_with_mana_for_what_it_finds(lands: int, now: bool) -> None:
    """And the counterexample: with three lands it may wait for the piece that wins."""
    deck = deck_of(("Rograkh, Son of Rohgahh", "Silas Renn, Seeker Adept"))
    s = replace(at("Demonic Tutor", "|".join(LANDS[:lands]), unseen="An Offer You Can't Refuse|Ponder"), lands_played=1, colours="UBR")
    s = replace(s, hand=tuple(t for t in s.hand if not t.card.is_land)).with_me(library_size=60)
    gave = replace(s, hand=(Thing("found", find("An Offer You Can't Refuse")),))
    assert (value(gave, deck) - value(s, deck) > 0.05) == now


def test_what_opponents_lose_is_foreseen() -> None:
    """Discard and sacrifice: they give up what they miss least, and we give up something too if it says each player."""
    s = at("Plaguecrafter", "Swamp|Badlands|Bayou|Llanowar Elves", other="Llanowar Elves|Craterhoof Behemoth|Sol Ring")
    a = next(a for a in actions(s) if a.source is not None and a.source.name == "Plaguecrafter")
    end = loops.settled(apply(s, a), (a,)).after
    assert sorted(t.card.name for t in end.others[0].battlefield) == ["Craterhoof Behemoth", "Sol Ring"]
    assert sum(t.card.is_creature for t in end.me.battlefield) == 1
    s = at("Syphon Mind", "Swamp|Badlands|Bayou|Watery Grave").with_me(library_size=40)
    s = replace(s, others=(replace(s.others[0], hand_size=3),))
    a = next(a for a in actions(s) if a.source is not None and a.source.name == "Syphon Mind")
    end = loops.settled(apply(s, a), (a,)).after
    assert end.others[0].hand_size == 2 and value(end, DECK) > value(s, DECK) - 1


def test_a_trigger_finds_something_even_if_nothing_is_wanted() -> None:
    s = at("Sowing Mycospawn", "Forest|Taiga|Bayou|Savannah", unseen="Forest|Gaea's Cradle|Ponder")
    ends = [loops.settled(apply(s, a), (a,)).after for a in actions(s) if a.source is not None and a.source.name == "Sowing Mycospawn"]
    assert ends and not any(e.stopped for e in ends) and any(t.card.name in ("Forest", "Gaea's Cradle") for t in ends[0].me.battlefield[4:])
