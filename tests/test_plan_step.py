"""A step of the deck's own proved plan is no interaction in goldfish mode (tr-r20 gf-fresh-01, Sisay: Lavinia, Azorius Renegade was vetoed on
two turns with her white and blue already made, and the win came a turn cycle later)."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import goldfish as G
from commander_lab.agents.generalist.core import Recommendation
from tests.test_sisay_r11_chains import ask, pilot

ROWS = json.loads((Path(__file__).parent / "fixtures" / "sis-plan-step-rows.json").read_text(encoding="utf-8"))
LAVINIA = "Lavinia, Azorius Renegade"
CARD = {"id": "p1", "name": LAVINIA, "action": "cast"}


class _Csi:
    @staticmethod
    def rec(action, score, reason, **features):
        return Recommendation(action=action, score=score, reason=reason, specialist="csi", features=features)


def _turn(*keys):
    agent = pilot(ROWS[keys[0]], "csi-001-basic-goldfish")
    for k in keys:
        got = ask(copy.deepcopy(ROWS[k]), agent)
    return got


def _name(key, got):
    return next((c["name"] for c in ROWS[key]["legal"]["choices"] if str(c.get("id")) == got.params["choice"]), got.params["choice"])


@pytest.mark.parametrize("keys", [("22", "23", "25", "28"), ("36", "38", "41")])
def test_the_plans_lavinia_is_cast(keys):
    got = _turn(*keys)
    assert _name(keys[-1], got) == LAVINIA and "wins in 1 turn" in got.rationale


def _vetoes(*recs):
    return [r for r in G.goldfish_vetoes([CARD], list(recs), _Csi, "priority") if r.score < 0]


def test_only_the_planners_own_step_is_spared():
    step = _Csi.rec({"choice": "p1", "mana_plan": "WHITE,BLUE"}, 62.0, "sisay dev: cast Lavinia", csi_level=5, **{G.PLAN_STEP: True})
    creature = Recommendation(action={"choice": "p1"}, score=5.0, reason="develop Lavinia", specialist="creature")
    assert not _vetoes(step)
    assert [r.action for r in _vetoes(step, creature)] == [creature.action]          # near miss: the general adviser's cast of the same card


def test_a_plan_without_a_proof_spares_nothing():
    assert _vetoes(_Csi.rec({"choice": "p1"}, 62.0, "sisay dev: cast Lavinia", csi_level=5))
    assert _vetoes(_Csi.rec({"choice": "p1"}, -100.0, "waits", csi_level=4, **{G.PLAN_STEP: True}), _Csi.rec({"choice": "p1"}, 3.0, "develop", csi_level=6))
