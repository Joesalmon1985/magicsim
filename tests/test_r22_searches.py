"""What round 22's games showed about lands, searches and the cards they bring."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning
from tests.test_r21_develop import _end_step_before_ours as end_step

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


def both(*changes):
    def change(row, me):
        for c in changes:
            c(row, me)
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


def test_a_search_for_the_top_waits_for_the_end_of_the_turn_before_ours():
    for key, card in (("tutor for the Talisman", "Enlightened Tutor"),              # F-115: ia-fresh-05 s2 row 5, ia-fresh-18 s3 row 10,
                      ("tutor for the Diamond", "Enlightened Tutor"),               # ia-seen-02 s2 row 71 and ia-seen-17 s2 row 26
                      ("tutor for next turn's win", "Enlightened Tutor"), ("tutor with one land", "Vampiric Tutor")):
        assert ask(key)[0] == "no"
        assert ask(key, end_step)[0] == card


def test_it_is_cast_at_once_where_the_card_is_drawn_today():
    assert ask("tutor and a Tymna attack")[0] == "Vampiric Tutor"                   # r22 ia-seen-18 s3 row 213: she draws after combat
    assert ask("tutor for next turn's win", holding("Gitaxian Probe", mana_cost="{U/P}"))[0] == "Enlightened Tutor"
    assert ask("eight cards")[0] == "Worldly Tutor"                                 # one of them would be discarded


def test_it_is_cast_at_once_where_their_turn_is_closed_to_it():
    grid = facing("Defense Grid", ["Each spell costs {3} more to cast except during its controller's turn."], types=["Artifact"])
    assert ask("tutor for next turn's win", grid)[0] == "Enlightened Tutor"
    quiet = "During your turn, your opponents can't cast spells or activate abilities of artifacts, creatures, or enchantments."
    assert ask("tutor for next turn's win", both(facing("Grand Abolisher", [quiet]), without("Chain of Vapor")))[0] == "Enlightened Tutor"
    assert ask("tutor for next turn's win", without("Chain of Vapor"))[0] == "no"


def test_mana_that_floats_is_used_only_where_it_pays_for_the_search():
    assert ask("floating green")[0] == "Worldly Tutor"                              # r21 ia-fresh-10 s1 row 234: {G}{G}{G} would be gone
    assert ask("floating colourless")[0] == "Strike It Rich"                        # r21 ia-seen-06 s2 row 37: Mystical Tutor waits, a Treasure pays for it


def test_what_waited_in_our_turn_is_cast_when_its_time_comes():
    said, rows = [], []

    def later(row, me):
        rows.append(row)
        if len(rows) > 1:
            end_step(row, me)
            row["turn"] += 3
    said.append(ask("Sisay's tutor, then the end step", later))
    assert said[0][0] == "Bloom Tender"                                             # the search still takes the piece the plan was made for
    rows.clear()
    case = ROWS["Sisay's tutor, then the end step"]
    ROWS["two moments"] = {**case, "rows": case["rows"][:2]}
    card, why = ask("two moments", later)
    assert card == "Vampiric Tutor" and "at the end of the turn before ours" in why
