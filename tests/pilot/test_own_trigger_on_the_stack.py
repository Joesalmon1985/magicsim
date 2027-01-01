"""A card's own trigger on the stack is known by the card's text, whatever words say when it happens: else a plan stops at the card that it is about."""

from __future__ import annotations

import pytest

from commander_lab.pilot.cards import find, vocabulary as v
from commander_lab.pilot.cards.text import effects_said

TRAWLER = ("Whenever Scrap Trawler or another artifact you control is put into a graveyard from the battlefield, return to your hand target artifact card "
           "in your graveyard with lesser mana value.")


def test_words_for_dying_that_do_not_say_dies() -> None:
    card = find("Scrap Trawler")
    assert effects_said(card, TRAWLER) == card.triggers[0].effects


@pytest.mark.parametrize("name, text", [
    ("Ajani's Pridemate", "Whenever you gain life, put a +1/+1 counter on Ajani's Pridemate."),
    ("Chromatic Star", "When Chromatic Star is put into a graveyard from the battlefield, draw a card."),
    ("Dina, Soul Steeper", "Whenever you gain life, each opponent loses 1 life."),
])
def test_the_one_trigger_of_the_card(name: str, text: str) -> None:
    card = find(name)
    assert effects_said(card, text) in [t.effects for t in card.triggers]


def test_each_of_several_triggers_is_told_apart() -> None:
    card = find("Aragorn, the Uniter")
    scry = effects_said(card, "Whenever you cast a blue spell, scry 2.")
    hurt = effects_said(card, "Whenever you cast a red spell, Aragorn, the Uniter deals 3 damage to target opponent.")
    assert scry and hurt and scry != hurt


def test_what_nobody_can_read_stays_unread() -> None:
    assert effects_said(find("Dreadhorde Invasion"), "Whenever the moon is full, every player sings.") is None
    assert not any(isinstance(e, v.Unsaid) for e in effects_said(find("Scrap Trawler"), TRAWLER) or ())
