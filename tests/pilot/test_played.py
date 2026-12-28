"""What games over the bridge showed the model had wrong: each a rule or a description, on cards of its kind."""

from dataclasses import fields
from types import SimpleNamespace

import pytest
from test_floated import one_of, prompt
from test_riches import position

from commander_lab.decisions import LegalSpec
from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.card import TABLE
from commander_lab.pilot.cards.vocabulary import CREATURE, Ability, of
from commander_lab.pilot.decks import kinnan
from commander_lab.pilot.execute.bind import bind
from commander_lab.pilot.execute.memory import Memory
from commander_lab.pilot.execute.reply import reply
from commander_lab.pilot.execute.send import entries, start
from commander_lab.pilot.execute.unplanned import unplanned
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.rules import matches
from commander_lab.pilot.model.state import PASS, Action, Item, Kind, Pick, Ref, Thing, replace
from commander_lab.pilot.tactics import facts
from commander_lab.pilot.wire.prompts import Prompt


def request(kind: str, message: str = "", **me: object) -> SimpleNamespace:
    mine = {"name": "me", "is_you": True, "life": 40, "library_size": 60, "hand_size": 0, **me}
    return SimpleNamespace(observation={"board": [mine]}, turn=1, active_player="me", step="PRECOMBAT_MAIN", player_name="me", message=message,
                           action_type=kind, legal=SimpleNamespace(choices=[]))


def test_a_land_that_is_a_creature_is_both() -> None:
    m = Memory.new("me", ["Mana Confluence", "Forest"], [])
    state = m.see(request("GAME_SELECT", battlefield=[{"id": "p1", "name": "Mana Confluence", "power": "1", "toughness": "1", "counters": {"+1/+1": 1}},
                                                       {"id": "p2", "name": "Forest"}]))
    alive, plain = state.me.battlefield
    assert alive.card.is_land and matches(of(CREATURE), alive.card, thing=alive) and not matches(of(CREATURE), plain.card, thing=plain)
    assert not find("Mana Confluence").is_creature, "the card itself is as it was"
