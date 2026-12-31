"""What we give up is what we need least, and what we pay for is worth its mana: from the lost games of tr-f01, each with its counter-example."""

import pytest
from test_model import at

from commander_lab.pilot.decks import DECKS, deck_of
from commander_lab.pilot.execute.unplanned import unplanned
from commander_lab.pilot.model.state import State, replace
from commander_lab.pilot.tactics.small import least, pays
from commander_lab.pilot.wire.prompts import Ask, Option, Prompt, Topic

ROGSI = deck_of(("Rograkh, Son of Rohgahh", "Silas Renn, Seeker Adept"))
SISAY = deck_of(("Sisay, Weatherlight Captain",))
FARM = deck_of(("Kraum, Ludevic's Opus", "Tymna the Weaver"))
HAND = ("Arcane Signet", "Chain of Vapor", "Mystical Tutor", "Rite of Flame", "Thassa's Oracle", "Wooded Foothills")


def one_of(state: State, names: tuple[str, ...], text: str) -> Prompt:
    ids = {t.card.name: t.id for t in state.hand}
    return Prompt(Ask.ONE_OF, Topic.FIND, tuple(Option(ids.get(n, n), n) for n in names), text=text)


@pytest.mark.parametrize("order", [1, -1])
def test_a_card_asked_from_our_hand_is_given_up_not_found(order: int) -> None:
    """Gemstone Caverns: "Select a card", and the seven cards of our hand."""
    s = at("|".join(HAND), "")
    said = unplanned(one_of(s, HAND[::order], "Select a card"), s, ROGSI)["choice"]
    assert s.thing(said).card.name not in ("Thassa's Oracle", "Mystical Tutor", "Arcane Signet")


def test_the_only_tutor_is_not_given_up_for_the_caverns() -> None:
    names = ("Agatha's Soul Cauldron", "Flooded Strand", "Pact of Negation", "Rhystic Study", "Tataru Taru", "Tropical Island", "Vampiric Tutor")
    s = at("|".join(names), "")
    assert s.thing(unplanned(one_of(s, names, "Select a card"), s, SISAY)["choice"]).card.name != "Vampiric Tutor"


def test_what_comes_from_the_library_or_goes_into_play_is_the_best() -> None:
    s = at("|".join(HAND), "")
    found = ("Thassa's Oracle", "Rite of Flame", "Island")
    assert unplanned(Prompt(Ask.ONE_OF, Topic.FIND, tuple(Option(f"lib {n}", n) for n in found), text="Select a card"), s, ROGSI)["choice"] == "lib Thassa's Oracle"
    said = unplanned(one_of(s, ("Rite of Flame", "Thassa's Oracle"), "Select a card (to put onto the battlefield)"), s, ROGSI)["choice"]
    assert s.thing(said).card.name == "Thassa's Oracle"


@pytest.mark.parametrize("deck", [d for d in DECKS if any(r.also for r in d.recipes)], ids=lambda d: d.name)
def test_what_the_plan_ends_with_is_kept(deck) -> None:
    """Sisay discarded Mount Doom to a recruit; next turn she had endless mana and no use for it."""
    for card in {n for r in deck.recipes for n in r.also}:
        s = at(f"{card}|Tundra|Polluted Delta|Mockingbird", "Tundra|Savannah|Underground Sea")
        assert least(s.hand, deck, s)[0].card.name != card and deck.weight_of(card) > 0
        assert deck.weight_of("Tundra") == 0


TITHE = 2.0


@pytest.mark.parametrize("hand, table, step, paid", [
    ("Wheel of Fortune|Underworld Breach", "City of Brass|Mistrise Village|Scrubland", "DRAW", False),          # it needs all three
    ("Force of Will", "City of Brass|Mistrise Village|Scrubland", "DRAW", True),                                # nothing we could cast anyway
    ("Underworld Breach", "City of Brass|Mistrise Village|Scrubland|Island", "DRAW", True),                     # two are to spare
    ("Wheel of Fortune", "City of Brass|Mistrise Village", "DRAW", True),                                       # not this turn, paid or not
    ("Wheel of Fortune|Underworld Breach", "City of Brass|Mistrise Village|Scrubland", "CLEANUP", True),        # the turn is over
])
def test_a_tax_that_only_spares_them_a_treasure_is_paid_with_idle_mana(hand: str, table: str, step: str, paid: bool) -> None:
    s = replace(at(hand, table), step=step)
    assert pays(2, s, TITHE) is paid


def test_an_answer_is_kept_ready_in_their_turn_and_a_pact_is_always_paid() -> None:
    s = at("Counterspell|Wheel of Fortune", "Island|Tundra|Scrubland")
    theirs = replace(s, active="you")
    assert not pays(2, theirs, TITHE) and pays(2, replace(at("Wheel of Fortune", "Island|Tundra|Scrubland"), active="you"), TITHE)
    assert pays(3, s, 100.0)




def test_cheap_mana_is_kept_while_there_is_little() -> None:
    early, late = at("Arcane Signet|Rite of Flame", "Island"), at("Arcane Signet|Rite of Flame", "Island|Tundra|Scrubland|Sol Ring|Badlands")
    assert least(early.hand, ROGSI, early)[0].card.name == "Rite of Flame"
    assert least(late.hand, ROGSI, late)[0].card.name == "Arcane Signet"
