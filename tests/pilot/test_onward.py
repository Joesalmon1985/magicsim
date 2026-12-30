"""A win behind the first plays of a good turn. After an Ad Nauseam a RogSi held 24 cards, among them all it needed for Breach, Diamond and Freeze;
the search ended at its limit, the pilot built up mana and threw eleven cards away (tr-s10-r25-ia-seen-07-a-w1). One free Mox later the same search
found the win."""

import pytest
from test_carrying_out import cards
from test_deck_hashaton import made

from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.state import State, replace
from commander_lab.pilot.tactics import onward, planner
from commander_lab.pilot.tactics.search import mana_at_hand

DECK = next(d for d in DECKS if d.name == "RogSi")
HAND = ("Badlands", "Beseech the Mirror", "Birgi, God of Storytelling", "Blood Crypt", "Bloodstained Mire", "Brain Freeze", "Chain of Vapor", "Dark Ritual",
        "Deflecting Swat", "Demonic Consultation", "Demonic Counsel", "Demonic Tutor", "Gamble", "Hexing Squelcher", "Mana Vault", "Mental Misstep", "Misdirection",
        "Mox Diamond", "Mox Opal", "Otawara, Soaring City", "Polluted Delta", "Ragavan, Nimble Pilferer", "Scalding Tarn", "Sol Ring")
FIELD = ("Arcane Signet", "Mana Confluence", "Mox Amber", "Rograkh, Son of Rohgahh", "Watery Grave")
GRAVE = ("Ad Nauseam", "Culling the Weak", "Lion's Eye Diamond", "Pact of Negation", "Wheel of Fortune")
FINDERS = ("Beseech the Mirror", "Demonic Counsel", "Demonic Tutor", "Gamble", "Wheel of Fortune")          # without these no Breach and no Oracle comes to hand


def drawn(*without: str) -> State:
    now = made(cards("RogSi"), hand=tuple(n for n in HAND if n not in without), field=FIELD, grave=tuple(n for n in GRAVE if n not in without), tapped=tuple(n for n in FIELD if n != "Rograkh, Son of Rohgahh"), life=5)
    return replace(now, lands_played=1)


def test_a_full_hand_does_not_hide_the_win() -> None:
    state = drawn()
    won = [p for p in planner.plans(state, DECK) if p.after.won]
    assert won and won[0].certain
    for a in won[0].steps:
        state = apply(state, a)
    assert state.won, "the plays are one whole line from here"


def test_nothing_is_claimed_where_no_win_is() -> None:
    assert not any(p.after.won for p in planner.plans(drawn(*FINDERS), DECK))


def test_it_starts_only_where_we_are_richer_and_nothing_waits() -> None:
    state = drawn()
    turn = planner.develop(state, DECK)
    heads = onward.heads(state, turn)
    mana = [mana_at_hand(state), *(mana_at_hand(h.after) for h in heads)]
    assert heads and mana == sorted(set(mana))
    assert all(not h.after.stack and h.steps == turn.steps[:len(h.steps)] for h in heads)


@pytest.mark.parametrize("cut", [(), DECK.recipes[:1]], ids=["no search was cut", "but no good turn"])
def test_nothing_is_looked_for_without_need(cut: tuple) -> None:
    def never(*_: object) -> None:
        raise AssertionError("looked for")
    state = drawn()
    assert onward.won(state, None if cut else planner.develop(state, DECK), cut, never) is None
