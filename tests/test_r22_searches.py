"""What round 22's games showed about lands, searches and the cards they bring."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r22-searches.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def without(*names):
    """These cards are not in our hand."""
    def change(row, me):
        ids = {str(h["id"]) for h in me["hand"] if h["name"] in names}
        me["hand"] = [h for h in me["hand"] if h["name"] not in names]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if str(c.get("id")) not in ids]
    return change


def holding(name, **over):
    """This card is in our hand as well."""
    def change(_row, me):
        me["hand"] = me["hand"] + [{**me["hand"][0], "name": name, "id": "p9001", "rules": [], "mana_cost": "", **over}]
    return change


def facing(name, rules, **over):
    """An opponent controls this permanent."""
    def change(row, _me):
        them = next(q for q in row["observation"]["board"] if not q.get("is_you"))
        them["battlefield"] = them["battlefield"] + [{"name": name, "id": "p9002", "tapped": False, "types": ["Creature"], "power": "3", "toughness": "2", "rules": rules, **over}]
    return change


AGENT = facing("Opposition Agent", ["Flash", "You control your opponents while they're searching their libraries."])


def test_a_second_source_for_later_costs_no_search_of_this_turn():
    assert ask("seal's black")[0] == "Underground Sea"                  # F-111, ia-seen-01 s2 row 20: Volcanic Island, and Imperial Seal waited two turns
    assert ask("seal's black", without("Imperial Seal"))[0] == "Volcanic Island"        # then the second red source for Flare of Duplication


def test_the_land_that_casts_something_this_turn_goes_down():
    assert ask("study's blue")[0] == "Steam Vents"                      # F-111, ia-seen-11 s2 row 38: Blood Crypt, with Rhystic Study in hand
    assert ask("study's blue", without("Rhystic Study"))[0] == "Blood Crypt"
    for key, was in (("remora's blue", "Badlands"), ("remora's blue later", "Gemstone Caverns")):      # ia-seen-10 s3 rows 3 and 23
        assert ask(key)[0] == "Watery Grave"
        assert ask(key, without("Mystic Remora"))[0] == was
    assert ask("commander's land")[0] == "Flooded Strand"               # ia-fresh-01 s0 row 30: Ancient Tomb, and Hashaton came a turn later


def test_a_fetch_land_brings_the_colour_of_this_turns_play():
    assert ask("sentinel's white")[0] == "Polluted Delta"               # F-111, ia-seen-14 s2 row 21: Underground Sea, with Esper Sentinel in hand
    assert ask("sentinel's white", AGENT)[0] == "Underground Sea"       # what it finds would be theirs


def test_a_land_for_one_creature_type_casts_the_creature():
    assert ask("a named type's land")[0] == "Cavern of Souls"           # ia-seen-02 s1 row 55: it names the commander's type


def test_no_creature_is_given_up_for_the_mana():
    assert ask("tower")[0] == "Misty Rainforest"                        # ia-seen-12 s3 row 9: Phyrexian Tower pays for Arcane Signet with Rograkh


def test_a_colour_the_hand_waits_for_goes_before_earthcrafts_basic():
    assert ask("a line's basic")[0] == "Volcanic Island"                # F-111, ia-seen-02 s3 row 11: Forest beside Boseiju, two blue cards in hand
    assert ask("a line's basic", holding("Earthcraft", mana_cost="{1}{G}"))[0] == "Forest"


def test_no_permanent_that_comes_searching_under_opposition_agent():
    def alone(row, _me):
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] == "Vibrance"]

    def gone(row, me):
        alone(row, me)
        for q in row["observation"]["board"]:
            q["battlefield"] = [p for p in q["battlefield"] if p["name"] != "Opposition Agent"]
    assert ask("agent and vibrance")[0] != "Vibrance"                   # F-159, ia-seen-04 s2 row 201: evoked, and the Agent's player took the land
    assert ask("agent and vibrance", alone)[0] == "no"
    assert ask("agent and vibrance", gone)[0] == "Vibrance"


def test_a_search_we_may_do_without_is_declined_under_opposition_agent():
    for key in ("may search", "may discard for a search"):              # Trophy Mage, Pia
        assert ask(key)[0] == "yes"
        assert ask(key, AGENT)[0] == "no"
