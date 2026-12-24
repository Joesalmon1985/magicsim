"""Louisoix's Sacrifice: {U}, and a legendary creature or {2} (csi/interact/answers.py)."""

import copy
import json

import pytest

from commander_lab.agents.csi.interact.answers import fodder, full_cost
from tests.test_answer_mode import ROOT, _catalogue, _replay, ask, pilot, seat

ROWS = json.loads((ROOT / "tests/fixtures/sacrifice-or-pay.json").read_text(encoding="utf-8"))
SAC, ROG, THRAS = "Louisoix's Sacrifice", "Rograkh, Son of Rohgahh", "Thrasios, Triton Hero"


@pytest.mark.parametrize("row", ["talisman", "dack", "oracle"])
def test_a_commander_pays_for_it(row):
    """tr-r17 ia-seen-06 RogThras rows 55, 58 and 60: one Island and two commanders in play. Wishclaw Talisman found Dack Fayden, he brought
    Leveler and Thassa's Oracle, and Hashaton won on turn 2 with the answer in our hand."""
    assert ask(pilot("rogthras"), ROWS[row]) == SAC


def no_legends(row):
    me = seat(row, "RogThras")
    me["battlefield"] = [p for p in me["battlefield"] if p["name"] not in (ROG, THRAS)]


def tapped(row):
    for p in seat(row, "RogThras")["battlefield"]:
        p["tapped"] = True


@pytest.mark.parametrize("change", [no_legends, tapped], ids=["nothing to sacrifice", "no blue mana"])
def test_not_without_the_cost(change):
    assert ask(pilot("rogthras"), ROWS["oracle"], change) != SAC


def test_the_prompts_that_follow():
    p = pilot("rogthras")
    ask(p, ROWS["oracle"])

    def paying(row):
        row.update(decision_type="GAME_ASK", message="Sacrifice a legendary creature or {2}?")
        row["observation"]["stack"].insert(0, {"owner": "RogThras", "name": SAC})
        row["legal"] = {"response_type": "boolean", "required": True, "choices": []}
    row = copy.deepcopy(ROWS["oracle"])
    paying(row)
    req = _replay(row)
    req.player_name = row["player"]
    assert p.decide(req).params["choice"] == "yes"

    def which(row):
        me = seat(row, "RogThras")
        row.update(decision_type="GAME_TARGET", message="Select a legendary creature to sacrifice")
        row["observation"]["stack"].insert(0, {"owner": "RogThras", "name": SAC})
        row["legal"] = {"response_type": "index", "required": True, "choices": [
            {"id": c["id"], "name": c["name"], "index": i, "target_type": "permanent", "controller": "RogThras"}
            for i, c in enumerate(sorted((c for c in me["battlefield"] if c["name"] in (ROG, THRAS)), key=lambda c: c["name"], reverse=True))]}
    assert ask(p, ROWS["oracle"], which) == ROG


def test_what_it_costs_without_a_legendary_creature():
    from tests.test_aim import position
    _part, ctx = position({"Kinnan": []}, mine=["Bloom Tender"])
    cat = ctx.catalogue
    assert fodder(ctx.view, SAC, cat) == [] and full_cost(ctx.view, SAC, cat) == "{U}{2}"
    assert fodder(ctx.view, "Swan Song", cat) is None and full_cost(ctx.view, "Swan Song", cat) == "{U}"
    _part, ctx = position({"Kinnan": []}, mine=[ROG])
    assert [p.name for p in fodder(ctx.view, SAC, cat)] == [ROG] and full_cost(ctx.view, SAC, cat) == "{U}"


def test_a_fetch_land_is_no_tutor():
    """tr-r17 ia-fresh-01 row 45: Bloodstained Mire's ability read as a search for any card, "Hashaton from 2.0 to -1.0 turns"."""
    from commander_lab.agents.csi.interact.resolve import read_spell
    assert ask(pilot("rogthras"), ROWS["mire"]) == "pass"
    cat = _catalogue()
    found = lambda n: read_spell(tuple(cat.get(n)["rules"]), False).found
    assert not any(found(n) for n in ("Bloodstained Mire", "Marsh Flats", "Polluted Delta", "Misty Rainforest", "Entomb"))
    assert all(found(n) for n in ("Vampiric Tutor", "Demonic Tutor", "Gamble", "Mystical Tutor", "Eladamri's Call", "Intuition", "Gifts Ungiven"))


def test_a_card_put_into_the_graveyard_is_not_in_the_hand():
    """tr-r17 ia-fresh-01 row 22: Force of Negation, for Intuition, at a turn-1 Entomb "that wins now"."""
    assert ask(pilot("bluefarm"), ROWS["entomb"]) == "pass"


def test_what_the_sacrifice_costs_us():
    from tests.test_aim import KINNAN, position
    part, ctx = position({"Sisay": []}, mine=[ROG, "Command Tower"])
    cheap = part.given_up(ctx, SAC)
    part, ctx = position({"Sisay": []}, mine=[KINNAN, "Basalt Monolith", "Command Tower"])
    assert cheap < 0.1 and part.given_up(ctx, SAC) > cheap and part.given_up(ctx, "Swan Song") == 0


def test_removal_paid_with_an_answer_has_to_be_worth_both():
    """tr-r17 ia-seen-05 rows 71 to 73: Snapback announced for Thrasios went to Sisay, and Force of Negation paid for it."""
    p = pilot("bluefarm")
    assert ask(p, ROWS["snapback"]) == "pass"

    def spare(row):
        seat(row, "BlueFarm")["hand"].append({"id": "p990", "name": "Mystic Remora", "color_identity": ["U"]})
    assert ask(pilot("bluefarm"), ROWS["snapback"], spare) == "Snapback"
