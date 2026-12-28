"""Mana made before it is spent: which ability of a source, what it makes of its colours, and what the engine asks about it.
The words and prompts are those of recorded games of round 24."""

from __future__ import annotations

import re

import pytest

from commander_lab.decisions import DecisionRequest, LegalSpec
from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.generic import catalogue
from commander_lab.pilot.execute.reply import reply
from commander_lab.pilot.execute.send import mana_words, start
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.mana import sources
from commander_lab.pilot.model.state import Action, Kind, Payment, Pick, Side, Spend, State, Thing
from commander_lab.pilot.wire.prompts import Prompt, parse

SELVALA = "Selvala, Heart of the Wilds"
COLOURS = ("White", "Blue", "Black", "Red", "Green")


def table(name: str, pool: str = "", *others: str) -> State:
    things = tuple(Thing(f"p{n}", find(o), power=find(o).power) for n, o in enumerate((name, *others), 1))
    return State(me=Side("me", battlefield=things), others=(Side("them"),), pool=pool, active="me", step="PRECOMBAT_MAIN", colours="WUBRG")


def floated(name: str, key: str, word: str = "", paid: str = "") -> Action:
    return Action(Kind.MANA, Thing("p1", find(name)).ref, key, payment=Payment(tuple(Spend(c) for c in paid)),
                  picks=(Pick("colour", word=word),) if word else ())


def prompt(kind: str, message: str, legal: LegalSpec) -> Prompt:
    return parse(DecisionRequest("t", 0, "me", 1, kind, message, "", 5, "PRECOMBAT_MAIN", "me", {}, legal))


def one_of(message: str, names: tuple[str, ...]) -> Prompt:
    return prompt("GAME_CHOOSE_CHOICE", message, LegalSpec("select", [{"index": n, "description": c} for n, c in enumerate(names)]))


@pytest.mark.parametrize("word", ["WWWWWW", "GGGGGG", "WUBRGG"])
def test_the_mana_that_is_named_is_made(word: str) -> None:
    assert apply(table(SELVALA, "G", "Colossal Skyturtle"), floated(SELVALA, "any", word, "G")).pool == "".join(sorted(word))


@pytest.mark.parametrize("colour", "WUBRG")
def test_one_letter_names_one_colour(colour: str) -> None:
    assert apply(table("City of Brass"), floated("City of Brass", "any", colour)).pool == colour


@pytest.mark.parametrize("name, key, word", [("Savannah", "G", "U"), ("City of Brass", "any", "WW"), ("City of Brass", "any", "C")])
def test_what_a_source_does_not_make_is_an_error(name: str, key: str, word: str) -> None:
    after = apply(table(name), floated(name, key, word))
    assert after.stopped and not after.pool


@pytest.mark.parametrize("name, key, recorded", [
    ("Savannah", "G", "{t}: add {g}."), ("Savannah", "W", "{t}: add {w}."), ("City of Brass", "any", "{t}: add one mana of any color."),
    (SELVALA, "any", "{g}, {t}: add x mana in any combination of colors, where x is the greatest power")])
def test_the_words_of_the_ability(name: str, key: str, recorded: str) -> None:
    assert mana_words(floated(name, key)).startswith(recorded)


@pytest.mark.parametrize("name", ["Bayou", "Mount Doom", "Relic of Legends", "Cavern of Souls", SELVALA, "Bloom Tender"])
def test_the_words_fit_one_ability_only(name: str) -> None:
    rules = [re.sub(r"<[^>]+>", "", r).lower() for r in catalogue()[name]["rules"]]
    for ability in find(name).mana_abilities:
        words = mana_words(floated(name, ability.key))
        assert words and sum(words in r for r in rules) == 1


def test_its_own_cost_is_paid_from_the_pool() -> None:
    said = start(floated(SELVALA, "any", "GGGGG", "G"), True)
    assert said is not None and said["choice"] == "mana:p1" and said["mana_plan"] == "GREEN"
    assert "mana_plan" not in (start(floated("Savannah", "G"), True) or {})


@pytest.mark.parametrize("word, amounts", [("WUBR", [1, 1, 1, 1, 0]), ("GGGG", [0, 0, 0, 0, 4]), ("BRRG", [0, 0, 1, 2, 1])])
def test_mana_is_distributed_as_planned(word: str, amounts: list[int]) -> None:
    p = prompt("GAME_GET_MULTI_AMOUNT", "Distribute mana among colors",
               LegalSpec("multi_amount", items=[{"description": c, "min": 0, "max": 4} for c in "WUBRG"], total_min=4, total_max=4))
    assert reply(p, floated(SELVALA, "any", word, "G"), table(SELVALA), 0) == {"amounts": amounts}
    assert reply(p, floated(SELVALA, "any", word[1:], "G"), table(SELVALA), 0) is None


@pytest.mark.parametrize("message", ["Select a color of mana to add 1 of it", "Choose color", "Pick a mana color"])
def test_the_one_colour_asked_for(message: str) -> None:
    said = reply(one_of(message, COLOURS), floated("City of Brass", "any", "R"), table("City of Brass"), 0)
    assert said is not None and said["choice"] == "3"


@pytest.mark.parametrize("name, paid, total", [(SELVALA, "G", 6), ("Bloom Tender", "", 0)])
def test_what_another_permanent_adds_is_asked_afterwards(name: str, paid: str, total: int) -> None:
    """Round 24, gf-fresh-09: X is distributed, then "Pick the type of mana to produce" asks for the one more. Together they are what the model made."""
    state = table(name, paid, "Colossal Skyturtle", "Kinnan, Bonder Prodigy")
    made = next(s for s in sources(state) if s.ref.name == name)
    for word in made.makes:
        a, got = floated(name, "any", word, paid), ""
        if total:
            p = prompt("GAME_GET_MULTI_AMOUNT", "Distribute mana among colors",
                       LegalSpec("multi_amount", items=[{"description": c} for c in "WUBRG"], total_min=total, total_max=total))
            said = reply(p, a, state, 0)
            assert said is not None
            got = "".join(c * n for c, n in zip("WUBRG", said["amounts"]))
        else:
            got = "".join(dict.fromkeys(word))
        produced = tuple(n for c, n in zip("WUBRG", COLOURS) if c in got)
        for asked in range(len(word) - len(got)):
            said = reply(one_of("Pick the type of mana to produce", produced), a, state, asked)
            assert said is not None
            got += "WUBRG"[COLOURS.index(produced[int(said["choice"])])]
        assert len(word) > max(total, 1) and "".join(sorted(got)) == apply(state, a).pool
