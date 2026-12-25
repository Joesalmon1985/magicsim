"""What round 21's games showed about mana, lands and development."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r21-develop.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def hand(*names):
    """Only these cards of our hand, on the table and among the choices."""
    def change(row, me):
        gone = {c["name"] for c in me["hand"]} - set(names)
        me["hand"] = [c for c in me["hand"] if c["name"] in names]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") not in gone]
    return change


def without(*names):
    def change(row, me):
        hand(*({c["name"] for c in me["hand"]} - set(names)))(row, me)
    return change


def test_a_land_search_brings_the_second_black_source():
    assert ask("volcanic-badlands")[0] == "Badlands"                               # ia-seen-01 row 64: Necropotence in hand, one black source in play
    # without a card that asks for black twice either land pays for the hand, and the planner's stays
    assert ask("volcanic-badlands", without("Necropotence"))[0] == "Volcanic Island"


def test_mana_that_waits_for_the_attack_is_not_spent_by_a_lesser_play():
    assert ask("kraum")[0] == "no"                                                     # held for Tymna's cards, then Kraum took all of it


def test_a_creature_with_haste_attacks_when_nothing_better_waits():
    assert ask("kraum-agent", hand("Simian Spirit Guide"))[0] == "Kraum, Ludevic's Opus"


def plan(key, change=None, monkeypatch=None):
    """(card, the ids that pay for it)"""
    seen = {}
    decide = planning.CsiPlayer.decide

    def watch(self, req):
        seen["d"] = decide(self, req)
        return seen["d"]
    planning.CsiPlayer.decide = watch
    try:
        name = ask(key, change)[0]
    finally:
        planning.CsiPlayer.decide = decide
    return name, str(seen["d"].params.get("mana_plan") or "").split(",")


def test_a_treasure_is_an_artifact_for_mox_opal():
    # ia-seen-09 row 139: Opal p329, City of Brass p255, Treasure p382. The Treasure went first, and the Opal was off
    name, paid = plan("opal-grasp")
    assert name == "Praetor's Grasp" and paid.index("p329") < paid.index("p382")
    assert ask("opal-force")[0] == "Force of Negation"                             # row 152: Ad Nauseam resolved, the three mana not counted


def test_mox_opal_with_two_artifacts_pays_nothing():
    def bare(row, me):
        me["battlefield"] = [c for c in me["battlefield"] if c["name"] != "The Underworld Cookbook"]
    assert ask("opal-force", bare)[0] == "no"
