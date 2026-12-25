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
    name, paid = plan("opal-grasp", without("Force of Negation"))         # (which would want the mana for itself)
    assert name == "Praetor's Grasp" and paid.index("p329") < paid.index("p382")
    assert ask("opal-force")[0] == "Force of Negation"                             # row 152: Ad Nauseam resolved, the three mana not counted


def test_mox_opal_with_two_artifacts_pays_nothing():
    def bare(row, me):
        me["battlefield"] = [c for c in me["battlefield"] if c["name"] != "The Underworld Cookbook"]
    assert ask("opal-force", bare)[0] == "no"


def test_an_untap_spell_is_paid_with_what_it_untaps():
    # ia-seen-09 row 70: with both lands tapped for Dramatic Reversal, Consecrated Sphinx was not offered after it
    assert plan("untap-sphinx") == ("Dramatic Reversal", ["p28"])                  # Mox Opal, and Kinnan's second mana

    def tapped(row, me):
        next(c for c in me["battlefield"] if c["name"] == "Mox Opal")["tapped"] = True
    assert "p28" not in plan("untap-sphinx", tapped)[1]


def test_the_card_engine_in_hand_comes_before_a_look_at_five_cards():
    assert ask("sphinx-dig")[0] == "Consecrated Sphinx"                            # the engine's row 72, once Reversal was paid with the Opal
    assert ask("sphinx-dig", without("Consecrated Sphinx"))[0] == "Kinnan, Bonder Prodigy"


@pytest.mark.parametrize("key,land", [("boseiju-tundra", "Tundra"), ("otawara-vault", "Vault of Champions"), ("otawara-taiga", "Taiga")])
def test_a_land_that_is_an_answer_stays_in_hand(key, land):
    assert ask(key)[0] == land


def test_a_land_that_is_an_answer_goes_down_for_the_colour_only_it_makes():
    def no_blue(row, me):
        me["battlefield"] = [c for c in me["battlefield"] if c["name"] in ("Hashaton, Scarab's Fist", "Rhystic Study")]
        for c in me["hand"] + row["legal"]["choices"]:
            if c["name"] == "Trickbind":
                c["name"] = "Mystic Remora"
    assert ask("otawara-vault", no_blue)[0] == "Otawara, Soaring City"


def test_mox_opal_without_three_artifacts_is_no_unknown_mana():
    assert ask("silas")[0] != "Silas Renn, Seeker Adept"                           # ia-fresh-04 row 61: {1}{U}{B} from two lands, undone on three turns

    def three(row, me):
        me["battlefield"].append({"id": "p900", "name": "Treasure Token", "tapped": True, "rules": ["{T}, Sacrifice this artifact: Add one mana of any color."]})
        opal = next(c for c in me["battlefield"] if c["name"] == "Mox Opal")
        opal["rules"] = [r.replace("ICON_BAD", "ICON_GOOD") for r in opal["rules"]]
    assert ask("silas", three)[0] == "Silas Renn, Seeker Adept"


def test_an_x_spell_at_instant_speed_has_one_payment_and_its_x():
    # ia-fresh-04 row 149: Talon Gates named alone, X = 4 announced, undone twice. The filter goes last: the engine takes its plain {C} while
    # generic mana is owed
    seen = {}
    decide = planning.CsiPlayer.decide

    def watch(self, req):
        d = decide(self, req)
        seen[req.message[:8]] = d.params
        return d
    planning.CsiPlayer.decide = watch
    try:
        ask("wan")
    finally:
        planning.CsiPlayer.decide = decide
    assert seen["Announce"] == {"amount": 6}
    assert seen["Play ins"]["mana_plan"].split(",")[-2:] == ["p426:1", "p27"]


def test_a_filter_land_is_fed_and_pays_the_colour():
    name, paid = plan("image")                                                     # ia-seen-01 row 124: {1}{U}, red and green floating
    assert name == "Phantasmal Image" and paid[1] == "p39:1" and {paid[0], paid[2]} == {"RED", "GREEN"}
