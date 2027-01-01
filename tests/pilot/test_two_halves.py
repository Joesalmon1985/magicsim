"""A card of two halves costs what the half we cast costs, and an odd symbol in a cost breaks nothing."""

from __future__ import annotations

import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.card import cost_of
from commander_lab.pilot.execute.reply import _ability
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.wire.prompts import Ask, Option, Prompt, Topic
from commander_lab.pilot.wire.answers import choose


def test_the_engine_writes_both_costs_and_we_read_the_first() -> None:
    assert cost_of("{2}{G}{*}{3}{G}{G}") == cost_of("{2}{G}")
    assert cost_of("{1}{U}") == cost_of("{1}{U}{*}{4}{R}")


@pytest.mark.parametrize("symbol", ["{S}", "{E}", "{W/U}", "{G/U/P}", "{D}"])
def test_any_symbol_can_be_written_again(symbol: str) -> None:
    assert cost_of(str(cost_of(symbol))) == cost_of(symbol)


@pytest.mark.parametrize(("name", "lands", "castable"), [
    ("Walk-In Closet // Forgotten Cellar", 3, True), ("Walk-In Closet // Forgotten Cellar", 2, False),
    ("Dusk // Dawn", 4, True), ("Boom // Bust", 5, False), ("Boom // Bust", 6, True)])
def test_it_is_cast_for_one_half(name: str, lands: int, castable: bool) -> None:
    colour = {"Walk-In": "G", "Dusk": "W", "Boom": "R"}[name.split()[0]]
    state = at(name, pool=colour * lands)
    assert any(a.source is not None and a.source.name == find(name).name for a in actions(state, Wishes())) is castable


def test_the_half_we_mean_is_the_one_we_name() -> None:
    state = at("Invert // Invent", pool="UUUURR")
    a = next(a for a in actions(state, Wishes()) if a.source is not None and a.source.name == "Invert // Invent")
    halves = Prompt(Ask.ONE_OF, Topic.ABILITY, (Option("0", "Cast Invert"), Option("1", "Cast Invent")))
    assert a.ability == "invent" and _ability(halves, a) == choose("1")


@pytest.mark.parametrize("name", ["Living End", "Inevitable Betrayal"])
def test_no_mana_cost_is_not_a_cost_of_nothing(name: str) -> None:
    assert find(name).cost is None and find("Ornithopter").cost == cost_of("{0}")
    assert not [a for a in actions(at(name, pool="WUBRG" * 2), Wishes()) if a.source is not None and a.source.name == name]


def test_one_half_is_cast_and_not_both() -> None:
    state = at("Wear // Tear", other="Sol Ring", pool="RR")
    a = next(a for a in actions(state, Wishes()) if a.source is not None and a.source.name == "Wear // Tear")
    halves = Prompt(Ask.ONE_OF, Topic.ABILITY, (Option("0", "Cast fused Wear // Tear"), Option("1", "Cast Wear"), Option("2", "Cast Tear")))
    assert _ability(halves, a) == choose("1")
