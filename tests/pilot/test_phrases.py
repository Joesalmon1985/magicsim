"""The engine's rules text read into our words: whole lines or nothing."""

from __future__ import annotations

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.nouns import how_many, things, token, token_card
from commander_lab.pilot.cards.phrases import condition, effects, extra_cost, trigger
from commander_lab.pilot.cards.vocabulary import (ATTACKS, DIES, ENTERS, SPELL_CAST, UPKEEP, AddMana, Boost, Count, Counter, Destroy, Draw, EntersTapped, ExileObject, Filter, GainLife, LoseGame, LoseLife,
                                                  MakeToken, May, NextUpkeep, Sacrifice, Search, TAP, Unsaid)
from commander_lab.pilot.cards.words import ARTIFACT, CREATURE, ENCHANTMENT, GRAVEYARD, HAND, INSTANT, LAND, OPPONENT, OPPONENTS, SELF, SORCERY, YOU, AtLeast, of


@pytest.mark.parametrize("text, what", [
    ("creature", of(CREATURE)), ("target artifact or enchantment", of(ARTIFACT, ENCHANTMENT)), ("nontoken creature you control", of(CREATURE, token=False, whose=YOU)),
    ("creature with power 2 or less", of(CREATURE, max_power=2)), ("nonland permanent an opponent controls", Filter(without=(LAND,), whose=OPPONENT)),
    ("Elves you control", Filter(subtypes=("Elf",), whose=YOU)), ("Plains, Island, Swamp, or Mountain card", Filter(subtypes=("Plains", "Island", "Swamp", "Mountain"))),
    ("instant or sorcery card", of(INSTANT, SORCERY)), ("another creature you control", of(CREATURE, other=True, whose=YOU)),
])
def test_nouns(text: str, what: Filter) -> None:
    assert things(text) == what


@pytest.mark.parametrize("text", ["creature that dealt damage this turn", "creature with flying", "attacking creature", "artifact dream", "creature with power four or so",
                                  "wibble", "creature of your choice", "player", "face-down creature", ""])
def test_a_noun_that_is_not_understood_is_no_noun(text: str) -> None:
    assert things(text) is None


def test_counts() -> None:
    assert how_many("creatures you control") == Count(of(CREATURE)) and how_many("creature card in your graveyard") == Count(of(CREATURE), zone=GRAVEYARD)
    assert how_many("card in your hand") == Count(Filter(), zone=HAND)
    assert how_many("cards in your opponents' graveyards") is None and how_many("creatures on the battlefield") is None


def test_effects_one_after_the_other() -> None:
    assert effects("Destroy target creature. You lose 2 life.") == (Destroy(of(CREATURE)), LoseLife(2))
    assert effects("You draw three cards, gain 6 life, and lose 1 life") == (Draw(3), GainLife(6), LoseLife(1))
    assert effects("Exile up to two target creatures") == (ExileObject(of(CREATURE), 2, up_to=True),)
    assert effects("Each opponent loses 1 life and you gain 1 life") == (LoseLife(1, who=OPPONENTS), GainLife(1))
    assert effects("Counter target noncreature spell unless its controller pays {3}") == (Counter(Filter(without=(CREATURE,)), unless="{3}"),)
    assert effects("Search your library for a Plains, Island, Swamp, or Mountain card, put it onto the battlefield tapped, then shuffle.") == (
        Search(Filter(subtypes=("Plains", "Island", "Swamp", "Mountain")), to="battlefield", tapped=True),)


@pytest.mark.parametrize("text", ["Draw a card for each opponent who lost life this turn",
                                  "Target creature gets +1/+1 until end of turn for each phase of the moon", "Exile target creature, then return it at the next end step",
                                  "Search your library for a creature card, put it onto the battlefield, then sacrifice it if it has flying",
                                  "Flip a coin", "You may pay {X}. When you do, draw a card"])
def test_half_a_sentence_is_no_sentence(text: str) -> None:
    assert effects(text) is None


def test_so_much_for_each() -> None:
    (boost,) = effects("Target creature gets +1/+1 until end of turn for each Forest you control")             # type: ignore[misc]
    forests = Count(Filter(subtypes=("Forest",)))
    assert (boost.power, boost.toughness, boost.what, boost.target) == (forests, forests, of(CREATURE), True)


def test_triggers() -> None:
    t, = trigger("Whenever another creature you control dies, each opponent loses 1 life and you gain 1 life.") or []
    assert (t.when, t.what, t.who) == (DIES, of(CREATURE, whose=YOU, other=True), YOU)
    enters, attacks = trigger("Whenever {this} enters or attacks, draw a card.") or []
    assert (enters.when, attacks.when, enters.what) == (ENTERS, ATTACKS, SELF)
    t, = trigger("Whenever you cast an instant or sorcery spell, create a 2/2 blue Drake creature token with flying.") or []
    assert t.when == SPELL_CAST and t.what == of(INSTANT, SORCERY) and isinstance(t.effects[0], MakeToken)
    t, = trigger("At the beginning of your upkeep, if you control three or more artifacts, draw a card.") or []
    assert t.when == UPKEEP and t.condition == AtLeast(Count(of(ARTIFACT)), 3)
    t, = trigger("Whenever a creature you control enters, you may destroy target artifact or enchantment.") or []
    assert t.may and t.effects == (Destroy(of(ARTIFACT, ENCHANTMENT)),)


@pytest.mark.parametrize("line", ["Whenever a creature an opponent controls enters, draw a card.", "At the beginning of your upkeep, if no spells were cast last turn, draw a card.",
                                  "Whenever you scry, draw a card."])
def test_a_trigger_with_an_unknown_occasion_is_refused(line: str) -> None:
    assert trigger(line) is None


def test_costs() -> None:
    assert extra_cost("{1}{B}, {T}, Sacrifice another creature") == ("{1}{B}", (TAP, Sacrifice(of(CREATURE, other=True))))
    assert extra_cost("{T}, Put a stun counter on {this}") is None


def test_tokens_are_cards() -> None:
    name = token("1/1 white Soldier creature tokens with vigilance and lifelink")
    assert name is not None
    c = token_card(name)
    assert (c.name, c.power, c.toughness, c.colours, c.keywords) == ("Soldier", 1, 1, frozenset("W"), frozenset({"vigilance", "lifelink"})) and c is find(name)
    assert token("X/X green Ooze creature token") is None and token("Treasure tokens") == "Treasure"


def test_a_land_that_needs_a_swamp_says_so() -> None:
    """Tainted Isle was read as an unconditional dual land: a spell was planned that could not be paid."""
    free, *rest = find("Tainted Isle").abilities
    assert free.condition is None and all(a.condition == AtLeast(Count(Filter(subtypes=("Swamp",))), 1) for a in rest) and len(rest) == 2
    assert condition("you control a Plains or a Swamp") is not None and condition("you attacked this turn") is None


def test_a_line_that_is_not_understood_is_said() -> None:
    assert any(isinstance(s, Unsaid) and not s.trifle and "gain control of them" in s.text for s in find("Insurrection").static)


def test_what_does_not_change_what_we_can_do_is_a_trifle() -> None:
    """The opponent's consolation and a price that may be lower than printed: said, but the rest of the card is still usable."""
    path, act = find("Path to Exile"), find("Blasphemous Act")
    assert path.cast == (ExileObject(of(CREATURE)), Unsaid("its controller's share", trifle=True)) and isinstance(act.cast[0], Boost)
    assert all(s.trifle for s in act.static if isinstance(s, Unsaid))


def test_lands_that_may_enter_untapped() -> None:
    fortress, garden = find("Glacial Fortress").enters[0], find("Spire Garden").enters[0]
    assert fortress == EntersTapped(unless=AtLeast(Count(Filter(subtypes=("Plains", "Island"))), 1))
    assert garden == EntersTapped(unless=AtLeast(Count(zone="players", whose=OPPONENT), 2))


def test_two_searches_and_a_pact() -> None:
    first, second = find("Cultivate").cast
    assert isinstance(first, Search) and isinstance(second, Search) and (first.to, first.tapped, second.to) == ("battlefield", True, "hand")
    assert find("Summoner's Pact").cast[1] == NextUpkeep((LoseGame(unless_paid="{2}{G}{G}"),))


def test_what_somebody_has_described_stays_as_described() -> None:
    assert find("Sol Ring").known and find("Dark Ritual").cast == (AddMana("BBB"),) and not find("Farseek").known


def test_may() -> None:
    assert effects("You may pay {2}. If you do, draw a card") == (May((Draw(),), cost="{2}"),)


def test_a_trigger_that_also_speaks_of_others_is_read_for_ours() -> None:
    t, = trigger("Whenever another creature enters, you gain 1 life.") or []
    assert t.what == of(CREATURE, other=True, whose=YOU)


@pytest.mark.parametrize("name, safe", [("Yasharn, Implacable Earth", False), ("Sylvan Library", True), ("Sensei's Divining Top", True), ("Plaguecrafter", True), ("Karmic Guide", True), ("Tangle Wire", False)])
def test_only_what_may_harm_us_keeps_a_card_out_of_a_proof(name: str, safe: bool) -> None:
    """An ability nobody has to use and a trigger that names no harm may stay unread on a permanent of ours."""
    assert all(s.trifle or s.helps for s in find(name).static if isinstance(s, Unsaid)) is safe
