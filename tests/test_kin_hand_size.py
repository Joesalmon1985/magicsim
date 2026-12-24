"""The discard to the hand size is no question of the committed win's last step (coordinator.win_step)."""
from __future__ import annotations

import json

import pytest

from commander_lab.agents.csi.coordinator import WIN, WinPlan
from commander_lab.agents.csi.win_exec import Act
from commander_lab.agents.csi.win_search import Route, Step
from tests.test_kin_r16ia import ask, pilot
from tests.test_win_exec import ROOT

ROW = json.loads((ROOT / "tests/fixtures/kin-hand-size.json").read_text(encoding="utf-8"))       # tr-r17 ia-fresh-01 seat 1 row 1263
NAMES = {str(c.get("id")): c.get("name") for c in ROW["legal"]["choices"]}


def after(last, **change):
    """The pilot's answer to this prompt while ``last`` is the last one its committed win issued."""
    ag = pilot()
    plan = WinPlan(ROW["turn"], Route([last], 0, "a look", 0))
    plan.act = Act({"choice": "p8"}, "dig", last)
    ag.memory.__dict__[WIN] = plan
    return ask(ag, ROW | change)


@pytest.mark.parametrize("step", [Step("dig", "Kinnan, Bonder Prodigy", picks=("Nyxbloom Ancient",)), Step("cast", "Fabricate", picks=("Mox Opal",))])
def test_no_step_answers_the_hand_size(step):
    got = after(step)
    assert "committed" not in got.rationale
    assert NAMES[str(got.params["choice"])] != step.picks[0]


def test_in_the_main_phase_the_dig_takes_its_card():
    got = after(Step("dig", "Kinnan, Bonder Prodigy", picks=("Nyxbloom Ancient",)), step="PRECOMBAT_MAIN", message="Select a creature card")
    assert NAMES[str(got.params["choice"])] == "Nyxbloom Ancient"
