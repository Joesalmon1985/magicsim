"""Kinnan's own mana (Enduring Vitality lets our creatures tap for any colour) and his own look: the engine takes no mana from a permanent
while its own ability is being paid, so that mana is floated first (tr-r16 ia-seen-05: two looks were undone, 9 mana under two Nyxbloom Ancients)."""
from __future__ import annotations

import json

import pytest

from tests.test_kin_r16ia import ask, pilot
from tests.test_win_exec import ROOT

ROWS = json.loads((ROOT / "tests/fixtures/kin-own-mana.json").read_text(encoding="utf-8"))
KINNAN = "p8"


@pytest.mark.parametrize("config", ["csi-001", "csi-001-goldfish"])
@pytest.mark.parametrize("row", [0, 1])
def test_his_mana_is_floated_before_his_look(row, config):
    d = ask(pilot(config), ROWS["own-mana"][row])
    assert d.params["choice"] == "mana:" + KINNAN and "any color" in d.params["text"], d.rationale


def test_with_the_mana_in_the_pool_the_look_follows():
    def floated(me):
        me["mana_pool"] = {"G": 10, "U": 1, "W": 1}
        me["hand"] = [c for c in me["hand"] if c["name"] != "Green Sun's Zenith"]          # (with it the set-up finds an elf first, then looks)
        next(p for p in me["battlefield"] if p["id"] == KINNAN)["tapped"] = True
    d = ask(pilot(), ROWS["own-mana"][0], floated)
    assert d.params["choice"] == KINNAN and KINNAN not in d.params["mana_plan"].split(",") and len(d.params["mana_plan"].split(",")) == 7


def test_other_mana_that_pays_leaves_him_untapped():
    def rested(me):
        for p in me["battlefield"]:
            if p["name"] in ("Birds of Paradise", "Fyndhorn Elves"):
                p["summoning_sick"] = False
    d = ask(pilot(), ROWS["own-mana"][0], rested)
    assert d.params["choice"] == KINNAN and KINNAN not in d.params["mana_plan"].split(",")


def test_without_a_payment_there_is_no_look():
    def sick(me):
        next(p for p in me["battlefield"] if p["id"] == KINNAN)["summoning_sick"] = True
    assert ask(pilot(), ROWS["own-mana"][0], sick).params["choice"] not in (KINNAN, "mana:" + KINNAN)


def test_the_colour_named_is_the_one_the_look_needs():
    ag = pilot()
    ask(ag, ROWS["own-mana"][0])
    row = json.loads(json.dumps(ROWS["colour"][0]))
    row["turn"], row["observation"] = ROWS["own-mana"][0]["turn"], ROWS["own-mana"][0]["observation"]
    d = ask(ag, row)
    picked = next(c["description"] for c in row["legal"]["choices"] if str(c["index"]) == str(d.params["choice"]))
    assert picked == "Green" and ("kinnan dev: colour G" in d.rationale or "committed set-up: colour G" in d.rationale)


def test_a_colour_asked_for_another_source_is_not_his():
    d = ask(pilot(), ROWS["colour"][0])
    assert "kinnan dev: colour" not in d.rationale
