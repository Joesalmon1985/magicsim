"""What round 22's games showed about our answers to the opponents: recorded positions, asked again, and beside each one where the old play is right."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r22-interact.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def seat(row, name):
    return next(b for b in row["observation"]["board"] if b["name"] == name)


# F-142: a bounce goes on the turn of whose permanent it returns
@pytest.mark.parametrize("key,card", [
    ("maw at Sisay", "Into the Flood Maw"),                            # our own Mirage Mirror on the stack
    ("chain for the plan", "Chain of Vapor"),                          # a plan's step for 0.01 more chance to win next turn
    ("town over a creature", "This Town Ain't Big Enough"),
    ("channel at basalt", "Otawara, Soaring City"),                    # the general adviser's level for a danger
    ("rift in the draw step", "Cyclonic Rift"),
    ("snapback in an upkeep", "Snapback"),                             # another player's turn, their own ability on the stack
    ("snapback behind the commander", "Snapback"),
])
def test_a_bounce_waits_for_its_owners_turn(key, card):
    assert ask(key)[0] != card


def test_a_bounce_still_goes_at_what_stops_our_plays():
    def locked(row, me):
        seat(row, "Sisay")["battlefield"].append({"name": "Drannith Magistrate", "id": "dm1", "is_creature": True, "power": 1, "toughness": 3, "tapped": False,
                                                  "types": ["Creature"], "mana_cost": "{1}{W}", "mana_value": 2,
                                                  "rules": ["Your opponents can't cast spells from anywhere other than their hands."]})
    assert ask("maw at Sisay", locked)[0] == "Into the Flood Maw"


# F-142, F-074: and its mana is there on that turn
def test_a_weak_free_answer_does_not_release_the_mana_of_a_strong_one():
    assert ask("snap mana")[0] == "no"                                 # Mental Misstep does not stop Kinnan's monolith, Snap does

    def calm(row, me):
        for b in row["observation"]["board"]:
            if not b.get("is_you"):
                b["battlefield"] = [p for p in b["battlefield"] if p["name"] in ("Breeding Pool", "Llanowar Elves", "City of Brass")]
    assert ask("snap mana", calm)[0] == "Silas Renn, Seeker Adept"     # nobody is near a win
