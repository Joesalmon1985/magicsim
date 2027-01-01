"""What everybody draws helps nobody: three opponents get three cards for our one. The pilot paid all its mana for that, turn after turn, while
one of them built a board of 267 power. Measured: a card of theirs is a third of ours."""

from __future__ import annotations

from test_unwritten import at

from commander_lab.pilot.decks.recipe import Deck
from commander_lab.pilot.model.state import replace
from commander_lab.pilot.tactics.value import value

DECK = Deck("plain", frozenset(), ())


def test_a_card_for_each_player_is_no_gain() -> None:
    s = at("Swamp", hand="Murder")
    before = value(replace(s, others=tuple(replace(o, hand_size=4) for o in s.others)), DECK)
    both = value(replace(at("Swamp", hand="Murder|Swamp"), others=tuple(replace(o, hand_size=5) for o in s.others)), DECK)
    ours = value(replace(at("Swamp", hand="Murder|Swamp"), others=tuple(replace(o, hand_size=4) for o in s.others)), DECK)
    assert ours > before + 0.4
    assert both < before + 0.2


def test_nor_with_full_hands() -> None:
    """They play from eight cards before they give one up."""
    s = at("Swamp", hand="Murder")
    full, more = (value(replace(s, others=tuple(replace(o, hand_size=n) for o in s.others)), DECK) for n in (7, 8))
    assert more < full - 0.5
