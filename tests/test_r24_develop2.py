"""Which mana and which cheap plays come first (round 24): is a card payable through a rock, a copy or a free artifact in between, and what the table forbids.
The recorded rows are asked again as they were; siblings and near boards are made from them."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning
from tests import test_r24_last_look as rows
from tests.test_r24_last_look import drop, turn_into

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r24-develop2.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)
    monkeypatch.setattr(rows, "ROWS", ROWS)


def ask(key, change=None):
    return rows.ask(key, change)


def on_table(row, name):
    """The opponents' permanents of that name."""
    return [p for q in row["observation"]["board"] if not q.get("is_you") for p in q.get("battlefield") or [] if p["name"] == name]


# ---- land_choice.py ----------------------------------------------------------------------------------------------------------------------------
def test_a_land_is_not_played_for_what_the_table_forbids():
    """tr-r24 ia-fresh-01 s1 row 8: City of Traitors for an Arcane Signet that Lavinia does not allow with one land."""
    assert ask("Lavinia")[0] in ("Command Tower", "Tundra")
    assert ask("Lavinia", lambda row, me: turn_into(row, me, "Arcane Signet", "Talisman of Dominance"))[0] in ("Command Tower", "Tundra")


def test_nor_for_a_spell_that_the_table_makes_too_dear():
    def thalia(row, me):
        for p in on_table(row, "Lavinia, Azorius Renegade"):
            p.update(name="Thalia, Guardian of Thraben", rules=["First strike", "Noncreature spells cost {1} more to cast."])
    assert ask("Lavinia", thalia)[0] in ("Command Tower", "Tundra")


def test_without_the_ban_the_land_that_makes_two_goes_down():
    def free(row, me):
        for p in on_table(row, "Lavinia, Azorius Renegade"):
            p.update(name="Bear Cub", rules=[])
    name, why = ask("Lavinia", free)
    assert name == "City of Traitors" and "two turns" in why or name == "Chrome Mox"


def test_the_land_that_pays_for_the_new_hand_goes_down():
    """tr-r24 gf-seen-01 s0 row 38 (F-128): Ancient Tomb pays for Grim Monolith or Timetwister; Bloodstained Mire for the Monolith alone, whose mana was counted this turn and next."""
    assert ask("Monolith, then Twister")[0] == "Ancient Tomb"
    assert ask("Monolith, then Twister", lambda row, me: turn_into(row, me, "Timetwister", "Windfall"))[0] == "Ancient Tomb"


def test_the_land_that_pays_through_the_rock_goes_down():
    """The One Ring: {C}{C} for the Monolith, its three and the blue."""
    assert ask("Monolith, then Twister", lambda row, me: turn_into(row, me, "Timetwister", "The One Ring"))[0] == "Ancient Tomb"


def test_with_nothing_for_the_two_colourless_the_fetch_land_stays_first():
    def plain(row, me):
        for n in ("Timetwister", "Grim Monolith", "Defense Grid"):
            drop(row, me, n)
    assert ask("Monolith, then Twister", plain)[0] == "Bloodstained Mire"


# ---- interact/keep.py: what floats now pays for a play, and the answer keeps its land ---------------------------------------------------------------
def test_a_play_that_floating_mana_pays_for_does_not_wait_for_the_answers_mana():
    """tr-r24 ia-seen-12 s0 row 72 (F-376): {G} floats, Delighted Halfling makes the blue, Tropical Island stays for Swan Song."""
    assert ask("green floats")[0] == "Thrasios, Triton Hero"


def test_so_does_a_card_of_the_hand():
    def held(name, cost, floats):
        def change(row, me):
            me["hand"].append({"name": name, "id": "p990"})
            me["mana_pool"] = {"G": floats}
            row["legal"]["choices"] = [{"id": "p990", "index": 0, "name": name, "action": "cast", "mana_cost": cost}]
            for p in me["battlefield"]:
                if p["name"] == "Delighted Halfling":
                    p.update(name="Llanowar Elves", rules=["{T}: Add {G}."])
        return change
    for name, cost, floats, cast in (("Bloom Tender", "{1}{G}", 1, True), ("Endurance", "{1}{G}{G}", 1, False)):
        got, why = ask("green floats", held(name, cost, floats))
        assert (got == name) == cast, (name, got, why)                                  # the last one takes the land too


def test_the_play_waits_where_the_answer_would_lose_its_land():
    def tapped(_row, me):
        for p in me["battlefield"]:
            if p["name"] == "Delighted Halfling":
                p["tapped"] = True
    assert ask("green floats", tapped)[0] == "no"
