"""What a question is about is told by its words, never by the name of a card that stands in it. The questions are those of
round 24 and of the new pilot's own games, with NAME where a card was named (fixtures/questions.json)."""

import json
from pathlib import Path

import pytest

from commander_lab.decisions import DecisionRequest, LegalSpec
from commander_lab.pilot.cards.card import TABLE
from commander_lab.pilot.wire.prompts import Topic, parse

QUESTIONS = [tuple(q) for q in json.loads((Path(__file__).parent / "fixtures" / "questions.json").read_text(encoding="utf-8"))]
LEGAL = {"GAME_ASK": LegalSpec("boolean"), "GAME_GET_AMOUNT": LegalSpec("amount", min=0, max=9), "GAME_GET_MULTI_AMOUNT": LegalSpec("multi_amount")}
CHOICES = LegalSpec("index", [{"index": 0, "description": "{T}: Add {C}."}, {"index": 1, "description": "{T}, Sacrifice a creature: Add {B}{B}."}])


def topic(kind: str, message: str) -> Topic:
    return parse(DecisionRequest("t", 0, "me", 1, kind, message, "", 5, "PRECOMBAT_MAIN", "me", {}, LEGAL.get(kind, CHOICES))).topic


@pytest.mark.parametrize("kind, words", QUESTIONS)
def test_no_card_name_changes_the_question(kind: str, words: str) -> None:
    plain = topic(kind, words.replace("NAME", "Sol Ring"))
    opens = {"Gemstone Caverns"} if words == "Put NAME onto the battlefield?" else set()         # the one card that may begin in play
    assert {n: t for n in TABLE if n not in opens and (t := topic(kind, words.replace("NAME", n))) is not plain} == {}


def test_life_for_a_symbol() -> None:
    """In the engine's words (AbilityImpl.java): not one of them is "phyrexian"."""
    assert topic("GAME_ASK", "Pay 2 life instead of {U}?") is Topic.PHYREXIAN


def test_which_of_two_mana_abilities() -> None:
    assert topic("GAME_CHOOSE_ABILITY", "Choose which mana to produce from Phyrexian Tower (tapping to pay for a spell)") is Topic.ABILITY
