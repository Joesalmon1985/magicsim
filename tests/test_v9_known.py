"""Failures that round tr-v9 showed again although a repair was in: where that repair stopped short, and where the old play stays right."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning
from tests.test_r22_searches import holding, without

ROWS = json.loads((Path(__file__).parent / "fixtures" / "v9-known.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def at(life):
    def change(_row, me):
        me["life"] = life
    return change


def beside(name, rules, n=1, **over):
    """We control this permanent as well."""
    def change(_row, me):
        me["battlefield"] = me["battlefield"] + [{"name": name, "id": f"p91{i:02d}", "tapped": False, "types": ["Land"], "rules": rules, **over} for i in range(n)]
    return change


TAPPED = "Blind Obedience", ["Extort", "Artifacts and creatures your opponents control enter tapped."]


def facing(name, rules):
    """An opponent controls this enchantment."""
    def change(row, _me):
        them = next(q for q in row["observation"]["board"] if not q.get("is_you"))
        them["battlefield"] = (them.get("battlefield") or []) + [{"name": name, "id": "p9002", "tapped": False, "types": ["Enchantment"], "rules": rules}]
    return change


def unanswered(row, _me):
    """Our Force of Will is not on the stack."""
    row["observation"]["stack"] = [s for s in row["observation"]["stack"] if s["name"] != "Force of Will"]


def busy(_row, me):
    """No creature of ours is untapped."""
    me["battlefield"] = [{**p, "tapped": p.get("tapped") or p["name"].startswith("Rograkh")} for p in me["battlefield"]]


def gone(name):
    """No player controls this permanent."""
    def change(row, _me):
        for q in row["observation"]["board"]:
            q["battlefield"] = [p for p in q.get("battlefield") or [] if p["name"] != name]
    return change


def test_with_every_colour_tapped_the_land_that_leaves_an_answer_payable_comes_first():
    assert ask("an answer's land")[0] == "Breeding Pool"                # F-111, ia-seen-06 s0 row 47: Forest, with Flusterstorm in hand and Tropical Island tapped
    assert ask("an answer's land", holding("Earthcraft", mana_cost="{1}{G}"))[0] == "Forest"
    assert ask("an answer's land", without("Flusterstorm", "Cyclonic Rift", "Mindbreak Trap"))[0] == "Forest"


def test_a_shock_land_without_a_use_for_its_mana_enters_tapped():
    assert ask("a land for later")[0] == "no"                           # F-275, ia-seen-16 s2 row 116: two life for one mana beside Kinnan's {5}{G}{U}
    assert ask("a land for later", holding("Llanowar Elves", mana_cost="{G}"))[0] == "yes"


def test_the_next_land_is_kept_while_few_sources_are_in_play():
    assert ask("the next land")[0] == "Red Elemental Blast"             # F-130, ia-seen-16 s1 row 200: Windswept Heath, the only land drop to come
    assert ask("the next land", beside("Island", ["{T}: Add {U}."], 4))[0] == "Chrome Mox"


def test_chrome_mox_keeps_the_free_answer_among_positions_that_are_alike():
    for life in (30, 36, 38):                                           # F-103, ia-fresh-17 s3 row 84: hundredths of a turn, rounded, sent Mental Misstep away
        assert ask("a mox's card", at(life))[0] == "Dramatic Reversal"


def test_a_guarded_spell_that_our_counter_already_stops_costs_no_second_answer():
    assert ask("one force")[0] == "Force of Will"                       # F-263, ia-seen-02 s3 row 55
    assert ask("flare's rite")[0] == "no"                               # row 58: Rograkh and Flare of Duplication at the Fierce Guardianship above it
    assert ask("flare's rite", unanswered)[0] == "Flare of Duplication"


def test_the_land_goes_down_first_where_it_leaves_an_answer_payable():
    assert ask("a shield's land")[0] == "Otawara, Soaring City"         # F-144, ia-seen-02 s2 row 104: Intuition took the blue of Swan Song
    assert ask("a shield's land", without("Swan Song"))[0] == "Intuition"


def test_the_rock_that_gives_its_price_back_goes_before_the_one_that_does_not_untap():
    assert ask("a drum first")[0] == "Springleaf Drum"                  # F-182, ia-seen-06 s3 row 9: Grim Monolith, and row 11 spent its three mana on the Drum
    assert ask("a drum first", busy)[0] == "Grim Monolith"
    assert ask("a burst alone")[0] == "no"
    assert ask("a burst alone", beside("Island", ["{T}: Add {U}."]))[0] == "Springleaf Drum"


def test_a_clone_among_endless_mana_is_the_rock_whose_colour_pays_for_more_looks():
    assert ask("a copy's colour")[0] == "Talisman of Curiosity"         # F-028, ia-seen-03 s3 row 180: a second Faerie Mastermind, and no blue for another look
    assert ask("a copy's colour", facing(*TAPPED))[0] == "Faerie Mastermind"


def test_a_shield_of_theirs_is_answered_by_what_a_card_says_before_a_setup():
    assert ask("their shield")[0] == "Into the Flood Maw"               # F-270, ia-seen-03 s3 row 211: a look took the mana, and Grand Abolisher stayed
    assert ask("their shield", gone("Grand Abolisher"))[0] == "Kinnan, Bonder Prodigy"
    assert ask("their shield", without("Into the Flood Maw"))[0] == "Kinnan, Bonder Prodigy"
    assert ask("their shield", without("Mental Misstep"))[0] == "Kinnan, Bonder Prodigy"      # it comes back, and nothing of ours would stop a spell till then
