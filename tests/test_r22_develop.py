"""What round 22's games showed about mana, reserves and development."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import unpayable
from commander_lab.agents.csi.interact.keep import Keeping
from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r22-develop.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def more(me, name, n, **over):
    """`n` more copies of a permanent of ours."""
    p = next(x for x in me["battlefield"] if x["name"] == name)
    me["battlefield"] = me["battlefield"] + [{**p, "id": f"{p['id']}x{i}", "tapped": False, **over} for i in range(n)]


def test_no_tax_is_paid_with_the_mana_of_a_verified_win():
    assert ask("tax and Breach")[0] == "no"                 # F-004, ia-seen-09 row 252: City of Brass paid it, not the floating mana
    assert ask("tax and Consultation")[0] == "no"           # F-004, ia-seen-16 row 135: Tainted Pact resolved without the Oracle it was cast for
    assert ask("taxes in a fight")[0] == "no"               # F-004, ia-fresh-13 row 132: answers of both sides on the stack

    def rich(row, me):
        more(me, "Badlands", 1)
        more(me, "City of Brass", 2)
    assert ask("tax and Breach", rich)[0] == "yes"          # the win is whole whichever source pays


def test_the_commander_still_to_be_cast_is_a_play_the_tax_waits_for():
    assert ask("tax before Kinnan")[0] == "no"              # F-004, ia-seen-18 row 163

    def late(row, me):
        more(me, "Ancient Tomb", 2)
    assert ask("tax before Kinnan", late)[0] == "yes"


def test_what_the_mana_does_not_pay_is_not_chosen():
    assert "Exile a blue card" in ROWS["Snapback under Ouphe"]["rows"][-1]["legal"]["choices"][0]["description"]
    assert ask("Snapback under Ouphe")[0] == "0"                                    # F-011: Chrome Mox was counted under Collector Ouphe
    assert ask("ritual without its colour")[0] != "Culling the Weak"                # F-011: "Add {B}{B}{B}{B}." was read as another way to pay
    assert "Beseech" not in ask("Treasure pays or is given up")[0]                  # F-011: the Treasure was both a payment and the bargain

    def unlocked(row, me):
        for seat in row["observation"]["board"]:
            seat["battlefield"] = [p for p in seat["battlefield"] if p["name"] != "Collector Ouphe"]
        for p in me["battlefield"]:
            p["rules"] = [r for r in p.get("rules") or [] if "RESTRICT" not in str(r)]
            if p["name"] == "Tundra":
                p["tapped"] = False
    assert ask("Snapback under Ouphe", unlocked)[0] == "1"                          # with the mana there no card is given up

    assert unpayable.KEYWORD.match("Evoke {1}{W}") and unpayable.KEYWORD.match("Overload {6}{U}")

    def second(row, me):
        more(me, "Treasure Token", 1)
    assert "Beseech" in ask("Treasure pays or is given up", second)[0]              # one pays, the other is the bargain


def test_no_mana_untaps_a_vault_that_may_not_be_used():
    assert ask("Vault under Ouphe")[0] == "no"                                      # F-242

    def free(row, me):
        for seat in row["observation"]["board"]:
            seat["battlefield"] = [p for p in seat["battlefield"] if p["name"] != "Collector Ouphe"]
        for p in me["battlefield"]:
            p["rules"] = [r for r in p.get("rules") or [] if "RESTRICT" not in str(r)]
    assert "cannot be activated" not in ask("Vault under Ouphe", free)[1]           # then it is a question of what the mana is for


def test_a_commander_that_costs_only_its_tax_leaves_the_mana_to_better_cards(monkeypatch):
    held, plain = [], Keeping.keep_mana

    def watch(self, ctx, recs):
        out = plain(self, ctx, recs)
        held.extend(r.reason for r in out)
        return out
    monkeypatch.setattr(Keeping, "keep_mana", watch)
    assert "Rograkh" not in ask("taxed Rograkh")[0]
    assert any("Springheart Nantuko and Snap need that mana" in x for x in held)    # F-074: they are both paid without him
    held.clear()

    def rich(row, me):
        if any(p["name"] == "Island" for p in me["battlefield"]):
            more(me, "Island", 4)
    ask("taxed Rograkh", rich)
    assert not any("tax alone" in x for x in held)                                  # enough for all three

    assert "Rograkh" not in ask("Rograkh countered")[0]                             # F-074: his second cast costs {2}, it is not free


def test_a_rising_upkeep_does_not_take_the_turn():
    assert ask("Remora at two")[0] == "no"                                          # F-218: eight cards in hand, and nothing could be cast
    assert ask("Remora at three")[0] == "no"

    def rich(row, me):
        for name in ("Tropical Island", "Tundra"):
            if any(p["name"] == name for p in me["battlefield"]):
                more(me, name, 5)
    assert ask("Remora at two", rich)[0] == "yes"                                   # every play stays payable
    assert ask("Remora at three", rich)[0] == "yes"
