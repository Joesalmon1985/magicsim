"""A permanent that enters is on the battlefield when its own trigger asks for a target: a land that returns a land may have only itself to
return, and then the turn's land is lost. And what an enchantment exiles for as long as it stays is gone."""

from __future__ import annotations

from dataclasses import replace

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.vocabulary import ExileObject
from commander_lab.pilot.decks.recipe import Deck
from commander_lab.pilot.execute.reply import reply
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.state import Action, Item, Kind, Pick, Ref
from commander_lab.pilot.tactics import endless
from commander_lab.pilot.tactics.goodturn import develop
from commander_lab.pilot.wire.prompts import Ask, Prompt, Topic
from test_unwritten import at

PLAIN = Deck("plain", frozenset(), ())


def lands(field: str, hand: str) -> list[Action]:
    state = at(field, hand)
    return [a for a in endless.plays(state, endless.wishes(state, None)) if a.kind is Kind.LAND]


def test_a_bounce_land_alone_returns_itself() -> None:
    state = at("", "Simic Growth Chamber|Island")
    [chamber] = [a for a in lands("", "Simic Growth Chamber|Island") if a.source and a.source.name == "Simic Growth Chamber"]
    state = apply(state, chamber)
    while state.stack:
        state = apply(state, next(a for a in endless.plays(state, endless.wishes(state, None)) if a.kind is Kind.PASS))
    assert not state.me.battlefield and "Simic Growth Chamber" in {t.card.name for t in state.hand}


def test_with_another_land_it_may_return_that_one() -> None:
    returned = {p.refs[0].name for a in lands("Island", "Simic Growth Chamber") for p in a.picks if p.what == "target"}
    assert returned == {"Island", "Simic Growth Chamber"}


@pytest.mark.parametrize("name", ["Banishing Light", "Grasp of Fate", "Oblivion Ring", "Cast Out"])
def test_what_it_holds_is_removed(name: str) -> None:
    assert any(isinstance(e, ExileObject) for t in find(name).triggers for e in t.effects)


@pytest.mark.parametrize(("mode", "answer"), [("0", True), ("1", False)])
def test_yes_is_the_first_token_named(mode: str, answer: bool) -> None:
    card = find("Tireless Provisioner")
    action = Action(Kind.LAND, Ref("l", "Forest"), picks=(Pick("mode", word=mode, of=card.name),))
    state = at("Tireless Provisioner", "")
    thing = state.me.battlefield[0]
    state = replace(state, stack=(Item("t", card, True, state.me.name, card.triggers[0].effects, False, action, source=thing.id, thing=thing),))
    asked = Prompt(Ask.YES_NO, Topic.MAY, text="Create a Food token or a Treasure token?")
    from commander_lab.pilot.wire import answers as w
    assert reply(asked, action, state, 0, None) == (w.YES if answer else w.NO)


@pytest.mark.parametrize("field", ["", "Ornithopter"])
def test_it_is_not_played_in_place_of_a_land_that_stays(field: str) -> None:
    """A turn with the Island was found, and the other land put in its place looked better for as long as its trigger had not resolved."""
    state = at(field, "Azorius Chancery|Island|Supreme Verdict|Lord of Atlantis")
    plan = develop(state, PLAIN)
    assert plan is not None and [a.source.name for a in plan.steps if a.kind is Kind.LAND] == ["Island"]


def test_with_a_land_already_used_it_is() -> None:
    state = at("Island", "Azorius Chancery")
    state = state.with_me(battlefield=tuple(replace(t, tapped=True) for t in state.me.battlefield))
    plan = develop(state, PLAIN)
    assert plan is not None and "Azorius Chancery" in {t.card.name for t in plan.after.me.battlefield}
