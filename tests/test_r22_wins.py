"""What round 22's games showed about our own wins and the turns before them."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r22-round.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def test_no_life_is_paid_for_a_land_that_pays_for_nothing():
    assert ask("idle shock")[0] == "no"                                            # gf-fresh-03 row 25: the turn before Necropotence
    assert ask("useful shock")[0] == "yes"                                         # gf-seen-06 row 16: Arcane Signet is cast with it

    def cheap(row, me):
        me["hand"] = [*me["hand"], {**me["hand"][-1], "name": "Demonic Tutor", "mana_cost": "{1}{B}", "is_land": False, "rules": []}]
    assert ask("idle shock", cheap)[0] == "yes"
