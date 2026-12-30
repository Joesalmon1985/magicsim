"""An engine is judged by what it brings this turn: one that turns and has a finish wins, one that pays for an ability that digs wins often,
one that stands without its first turn does neither. The new pilots passed up endless mana for "a good turn" where the old ones won."""

import pytest
from test_model import at

from commander_lab.pilot.decks import kinnan, sisay
from commander_lab.pilot.model.state import State
from commander_lab.pilot.strategy import choose, inclined
from commander_lab.pilot.tactics import ahead, plans, riches
from commander_lab.pilot.tactics.features import measure
from commander_lab.pilot.tactics.planner import _Then
from commander_lab.pilot.weights import WEIGHTS

DECK = kinnan.DECK
KINNAN, MONOLITH, PACKBEAST = "Kinnan, Bonder Prodigy", "Basalt Monolith", "Stonework Packbeast"
LANDS = "Tropical Island|Breeding Pool|Ancient Tomb"
LIBRARY = "Hullbreaker Horror|Seedborn Muse|Llanowar Elves|Island|Forest|Ponder|Mystic Remora|Trophy Mage"
DIG = WEIGHTS.rates["win_by_dig"]


def seat(hand: str, field: str, unseen: str = LIBRARY, **more: object) -> State:
    return at(hand, field, unseen=unseen, **more)


def picked(state: State):
    offered = plans(state, DECK)
    return offered[choose(offered, inclined("even"), 0.0)]


@pytest.mark.parametrize("hand", [MONOLITH, f"{MONOLITH}|Rhystic Study", f"{MONOLITH}|Trophy Mage|Mystic Remora"])
def test_endless_mana_and_a_dig_go_before_a_good_turn(hand: str) -> None:
    plan = picked(seat(hand, f"{KINNAN}|{PACKBEAST}|{LANDS}"))
    assert MONOLITH in str(plan.steps) and plan.features.wins == pytest.approx(DIG)


def test_nothing_to_dig_for_is_no_win() -> None:
    state = seat(MONOLITH, f"{KINNAN}|{PACKBEAST}|{LANDS}", unseen="Island|Ponder|Mystic Remora|Forest")
    assert all(p.features.wins == 0 for p in plans(state, DECK) if p.name.startswith("endless"))


def test_an_engine_without_its_first_turn_is_no_win() -> None:
    """The Monolith tapped, and nothing to untap it with."""
    engine = DECK.recipes[0]
    assert riches.prospect(seat("", f"{KINNAN}|{MONOLITH}*|{PACKBEAST}|Island*"), DECK, engine) == 0.0
    assert riches.prospect(seat("", f"{KINNAN}|{MONOLITH}|{PACKBEAST}|{LANDS}"), DECK, engine) > 0.0


def test_two_engines_are_not_twice_as_good() -> None:
    one, two = (measure(seat("", f"{KINNAN}|{MONOLITH}|{more}"), DECK)["engine_stands"] for more in ("Island", PACKBEAST))
    assert one == two == 1.0


def test_a_tutor_finds_the_engine_next_turn_though_a_card_is_drawn_before() -> None:
    """That the one card looked for is just the one we draw is no reason to give the turn up."""
    state = seat("Fabricate", f"{KINNAN}|{PACKBEAST}|{LANDS}|Forest*|Sol Ring", unseen=f"{LIBRARY}|{MONOLITH}|" + "|".join(
        ["Swan Song", "Dispel", "Fierce Guardianship", "Misdirection", "Force of Will", "Mental Misstep", "Pongify", "Veil of Summer", "Gilded Drake",
         "Elvish Mystic", "Fyndhorn Elves", "Birds of Paradise", "Bloom Tender", "Delighted Halfling"]))
    assert 0.0 < ahead.chance(state, DECK, _Then()) < DIG


def test_a_promised_finish_is_found_when_the_pieces_stand() -> None:
    """Sisay, Derevi, Emiel and a source, all lands tapped for them: the red mana for Mount Doom's search comes from a land that Derevi
    wakes, and stays while the other colours are made."""
    state = at("", "Bayou*|Command Tower*|Plateau*|Savannah*|Tundra*|Sol Ring|Bloom Tender*|Derevi, Empyrial Tactician|Sisay, Weatherlight Captain|"
               "Tyvar, Jubilant Brawler|Emiel the Blessed", unseen="Mount Doom|Island|Ponder|Silence", pool="G")
    end = riches.finish(state, riches.endless(sisay.DECK, state), sisay.DECK)
    assert end is not None and end.after.won


def test_without_a_red_source_there_is_no_such_finish() -> None:
    state = at("", "Bayou*|Savannah*|Tundra*|Sol Ring|Bloom Tender*|Derevi, Empyrial Tactician|Sisay, Weatherlight Captain|"
               "Tyvar, Jubilant Brawler|Emiel the Blessed", unseen="Mount Doom|Island|Ponder|Silence", pool="G")
    assert riches.finish(state, riches.endless(sisay.DECK, state), sisay.DECK) is None


def test_a_win_that_is_proved_comes_before_an_engine_that_ought_to_win() -> None:
    """Both count as a sure win; one is played to its end already, the other still has to be, and everybody may answer in between."""
    state = at("", "Bayou*|Command Tower*|Plateau*|Savannah*|Tundra*|Sol Ring|Bloom Tender*|Derevi, Empyrial Tactician|Sisay, Weatherlight Captain|"
               "Tyvar, Jubilant Brawler|Emiel the Blessed", unseen="Mount Doom|Island|Ponder|Silence", pool="G")
    found = plans(state, sisay.DECK)
    assert any(p.after.won for p in found)
    assert found[choose(found, inclined("even"), 0.0)].after.won
