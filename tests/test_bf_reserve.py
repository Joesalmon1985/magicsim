"""Mana that cannot pay for a line is not kept for it (tr-r16 ia-seen-01 rows 72 to 186)."""
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import coordinator
from commander_lab.agents.csi.model import Src, replace
from tests.test_bf_payoff import interactive
from tests.test_bluefarm_boards import CAT, state

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-reserve.json").read_text(encoding="utf-8"))
UU = "Rhystic Study would spend mana reserved for oracle_consultation ({U}{U})"
SWAMP, SEA = Src("Swamp", "B", land=True), Src("Underground Sea", "UB", land=True)


@pytest.fixture(autouse=True)
def _exact(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def test_rhystic_study_is_not_held_for_mana_we_cannot_make():
    name, d, _ag = interactive([ROWS["reserve"]])
    assert name == "Rhystic Study", d.rationale[:300]


def void(s, reason=UU, score=-8.0):
    rec = NS(reason=reason, score=score)
    return bool(coordinator.void_reserves(NS(_plan_state=lambda ctx: s), NS(kind="priority", catalogue=CAT), [rec]))


def have(*src, hand=(), **kw):
    return replace(state((), hand=hand), sources=src, tapped=(), **kw)


def test_a_reserve_counts_only_when_something_of_ours_could_pay_it():
    assert void(have(SWAMP, SEA))
    assert not void(have(SEA, SEA))
    assert not void(replace(have(SEA), tapped=(SEA,)))                      # untaps for next turn
    assert not void(have(SEA, hand=("Island",)) if CAT.get("Island") else have(SEA, SEA))
    assert not void(have(SEA, hand=("Volcanic Island",)))
    assert not void(have(SEA, top=("Volcanic Island",)))                    # the card we draw
    assert not void(have(SEA, Src("Treasure Token", "WUBRG", one_shot=True)))
    assert not void(have(SEA, hand=("Lotus Petal",)))
    assert not void(have(SEA, hand=("Demonic Tutor", "Diabolic Intent")))   # one for the piece, one for the source


def test_other_advice_is_left_alone():
    assert not void(have(SWAMP), reason="Rhystic Study: a draw engine", score=-8.0)
    assert not void(have(SWAMP), score=8.0)
