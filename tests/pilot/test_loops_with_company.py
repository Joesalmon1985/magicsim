"""A loop that gives up what it casts again, with other things around that could be given up instead; and pieces that lie in the graveyard."""

import pytest
from test_deck_bluefarm import played, seat, win

from commander_lab.pilot.decks import bluefarm
from commander_lab.pilot.tactics import facts
from commander_lab.pilot.cards import find

DECK = bluefarm.DECK
LANDS = "Tundra|Volcanic Island|Underground Sea|Command Tower"
EXTRA = "Arcane Signet|Cavern of Souls|Chrome Mox|Command Tower|Mox Opal"


@pytest.mark.parametrize("mox", ["Chrome Mox", "Mox Opal|Sol Ring", "Chrome Mox|Arcane Signet|Sol Ring"])
def test_any_free_mox_turns_the_station(mox: str) -> None:
    plan = win(seat("bluefarm", "Grinding Station|Swan Song", f"Underworld Breach|{mox}|{LANDS}", "Arid Mesa|Marsh Flats|Dark Ritual|Silence"), DECK)
    assert plan is not None and "Thassa's Oracle" in played(plan)


@pytest.mark.parametrize("field", [f"Chrome Mox|{LANDS}", f"Underworld Breach|{LANDS}"])
def test_not_without_the_breach_or_something_to_give_up(field: str) -> None:
    hand = "Grinding Station" if "Chrome Mox" in field else "Swan Song"
    assert win(seat("bluefarm", hand, field, "Arid Mesa|Marsh Flats"), DECK) is None


def test_the_breach_comes_back_first() -> None:
    """tr-r25 ia-seen-01-b, turn 3: the extra turn of a Final Fortune, at whose end we lose. The new pilot had cast Tymna."""
    plan = win(seat("bluefarm", "Cabal Ritual|Grinding Station|Ranger-Captain of Eos|Thassa's Oracle|Tundra", EXTRA,
                    "City of Traitors|Final Fortune|Intuition|Mystic Remora|Sevinne's Reclamation|Snapback|Underworld Breach"), DECK)
    assert plan is not None and {"Sevinne's Reclamation", "Grinding Station"} <= set(played(plan))


def test_not_if_it_cannot_be_paid() -> None:
    assert win(seat("bluefarm", "Grinding Station|Thassa's Oracle", "Command Tower|Chrome Mox",
                    "City of Traitors|Intuition|Mystic Remora|Sevinne's Reclamation|Snapback|Underworld Breach"), DECK) is None


@pytest.mark.parametrize(("card", "name", "does"), [
    ("Sevinne's Reclamation", "Underworld Breach", True), ("Sevinne's Reclamation", "Thassa's Oracle", True),
    ("Sevinne's Reclamation", "Brain Freeze", False), ("Sevinne's Reclamation", "Smothering Tithe", False),
    ("Eternal Witness", "Brain Freeze", True), ("Shallow Grave", "Thassa's Oracle", True), ("Shallow Grave", "Underworld Breach", False),
    ("Gamble", "Underworld Breach", False)])
def test_what_brings_a_card_back(card: str, name: str, does: bool) -> None:
    assert facts.returns(find(card), name) is does
