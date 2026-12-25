"""What round 22's games showed about mana, reserves and development."""
import json
from pathlib import Path

import pytest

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
