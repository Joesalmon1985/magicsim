"""Offers of the engine that no plan foresaw: what is taken, and what is not."""

import pytest
from test_model import at

from commander_lab.decisions import DecisionRequest, LegalSpec
from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import deck_of
from commander_lab.pilot.execute.unplanned import unplanned
from commander_lab.pilot.model.state import Thing
from commander_lab.pilot.wire import answers as w
from commander_lab.pilot.wire.prompts import Prompt, Topic, parse

DECK = deck_of(("Kinnan, Bonder Prodigy",))


def asked(text: str) -> Prompt:
    return parse(DecisionRequest("t", 0, "me", 1, "GAME_ASK", text, "", 5, "PRECOMBAT_MAIN", "me", {}, LegalSpec(response_type="boolean")))


@pytest.mark.parametrize("text", [
    "Sacrifice two untapped lands? (otherwise Scorched Ruins is put into graveyard)",
    "Sacrifice a Swamp? (otherwise Lake of the Dead is put into graveyard)",
    "Discard land? (Otherwise Mox Diamond goes to graveyard)"])
def test_the_price_of_what_is_on_its_way(text: str) -> None:
    """In four games of tr-w01d4 the land we had played was lost: the question was not known for what it is."""
    p = asked(text)
    assert p.topic is Topic.PAY_TO_ENTER and unplanned(p, at("", "Swamp|Bayou"), DECK) == w.YES


def test_a_card_for_a_card() -> None:
    p = asked("Discard a card and search your library for an enchantment card, reveal it, put it into your hand, then shuffle?")
    many, one = at("Ponder|Brainstorm|Island", "Forest").with_me(library_size=60), at("Ponder", "Forest").with_me(library_size=60)
    assert unplanned(p, many, DECK) == w.YES and unplanned(p, one, DECK) == w.NO
    assert unplanned(asked("Draw, then discard?"), many, DECK) == w.YES
    assert unplanned(asked("Discard a card?"), many, DECK) == w.NO                         # for nothing we know of


@pytest.mark.parametrize("life, keeps", [(40, True), (12, False), (3, False)])
def test_a_card_is_kept_for_life_while_there_is_enough(life: int, keeps: bool) -> None:
    p = asked("Pay 4 life for Ponder [a1b]? (Otherwise it's put on top of your library)")
    assert p.topic is Topic.KEEP_FOR_LIFE and p.names == {"Ponder"} and p.life == 4
    s = at("Ponder|Brainstorm", "Forest|Island").with_me(life=life, library_size=60)
    assert (unplanned(p, s, DECK) == w.YES) == keeps


def test_sylvan_library_offers_cards() -> None:
    card = find("Sylvan Library")
    assert any(t.when == "draw step" for t in card.triggers) and Thing("s", card).card.is_permanent
