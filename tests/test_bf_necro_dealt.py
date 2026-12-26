"""Necropotence is worth what the hands it buys win, dealt from the names left in the library: every route counts, not Thassa's Oracle's
alone. tr-r19 ia-fresh-05 row 44, turn 2, 39 life: thirteen cards win next turn in a third of the hands (the formula said 18%), and the
mana went into Tymna the Weaver."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.model import NECRO, AState
from commander_lab.agents.csi.planner import Params, SearchResult, Valuation, Valuer
from tests.test_bf_payoff import CAT, interactive

ROWS = json.loads((Path(__file__).parent / "fixtures" / "bf-necro-dealt.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def test_necropotence_goes_first():
    got, d, _ = interactive(ROWS["tymna"])
    assert got == NECRO, d.rationale


def test_necropotence_goes_first_but_for_the_land_that_pays_for_its_guard():
    """Three sources pay for Necropotence, and Volcanic Island then pays for Flusterstorm while it is on the stack. Its cards come at the end step, so
    the land drop could be no better after it (F-144). Dark Ritual stays in hand either way."""
    got, d, _ = interactive(ROWS["ritual"])
    assert got == "Volcanic Island", d.rationale
    rows = copy.deepcopy(ROWS["ritual"])
    row = rows[-1]
    me = next(q for q in row["observation"]["board"] if q.get("is_you"))
    land = next(h for h in me["hand"] if h["name"] == "Volcanic Island")
    me["hand"].remove(land)
    me["battlefield"].append({**land, "tapped": False})
    row["observation"]["land_drops_used"] = 1
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("action") != "land"]
    got, d, _ = interactive(rows)
    assert got == NECRO and land["id"] not in d.params["mana_plan"], d.rationale


def test_with_no_life_to_pay_it_is_worth_no_more():
    """tr-r16 ia-fresh-01 row 193: 15 life buys too few cards, and the turn is passed as before."""
    got, d, _ = interactive(ROWS["spent"])
    assert got != NECRO, d.rationale


def valued(monkeypatch, dealt, p=0.18, cards=13, won=""):
    V = Valuer(CAT, Params())
    asked = []
    monkeypatch.setattr(V, "_end_of_turn", lambda s: s)
    monkeypatch.setattr(V, "_bought", lambda s: cards)
    monkeypatch.setattr(V, "_dealt", lambda s, n: asked.append(n) or dealt)
    x = AState(hand=(), battlefield=frozenset({NECRO}), sources=())
    val = Valuation(20.0, SearchResult(won=won), p, 0.0, {})
    got = V.necro_value(x, val)
    V.necro_value(x, val)
    return got, asked, V


def test_only_a_better_answer_counts_and_it_is_asked_once(monkeypatch):
    got, asked, V = valued(monkeypatch, 0.4)
    assert got.p_next == 0.4 and got.value == pytest.approx(20.0 + V.p.win_next * 0.22) and asked == [13]
    assert valued(monkeypatch, 0.1)[0].value == 20.0
    assert valued(monkeypatch, 0.4, cards=0)[:2] == (Valuation(20.0, SearchResult(won=""), 0.18, 0.0, {}), [])
    assert valued(monkeypatch, 0.4, won="oracle")[1] == []
