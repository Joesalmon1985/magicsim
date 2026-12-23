"""The win search is asked by what we control as well as by our decklist: RogThras held another player's Kinnan and Basalt Monolith
beside its own Thrasios (tr-r14 ia-fresh-04) and spent real mana on digs."""
from __future__ import annotations

import copy
import json
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import win_search as W
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_win_exec import BASALT, CAT, KINNAN, ROOT, board, deck

ROWS = json.loads((ROOT / "tests/fixtures/kin-borrowed.json").read_text(encoding="utf-8"))
THRASIOS = "Thrasios, Triton Hero"


def pilot(row, deck_name="rogthras", name="RogThras"):
    ag = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic.toml"))
    cmd, dl = deck_lines(deck_name)
    ag.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=name, commander=" + ".join(cmd), decklist=dl))
    q = _replay(row)
    q.player_name = name
    return ag, q


def without(row, card):
    r = copy.deepcopy(row)
    me = next(p for p in r["observation"]["board"] if p.get("is_you"))
    me["battlefield"] = [c for c in me["battlefield"] if c["name"] != card]
    return r


def test_a_borrowed_engine_wins():
    row = ROWS["borrowed"][0]
    ag, q = pilot(row)
    assert not ag.win_exec_on and ag._executes(q)               # nothing in the decklist: it is on the board
    d = ag.decide(q)
    assert "committed: engine Basalt Monolith" in d.rationale and "finish Finale of Devastation" in d.rationale
    assert next(c["name"] for c in row["legal"]["choices"] if str(c["id"]) == str(d.params["choice"])) == BASALT


@pytest.mark.parametrize("card", [BASALT, KINNAN])
def test_half_an_engine_asks_nothing(card):
    ag, q = pilot(without(ROWS["borrowed"][0], card))
    assert not ag._executes(q) and "[win]" not in ag.decide(q).rationale


def test_kinnan_went_home():
    ag, q = pilot(ROWS["gone"][0])                              # Basalt Monolith alone is left
    assert not ag._executes(q)


def test_the_switch_and_a_win_already_begun():
    row = ROWS["borrowed"][0]
    ag, q = pilot(row)
    ag.config.params["csi_win_exec"] = 0
    assert not ag._executes(q)
    ag, q = pilot(without(row, KINNAN))
    ag.memory.__dict__["csi_win"] = SimpleNamespace(turn=q.turn)
    assert ag._executes(q)
    ag.memory.__dict__["csi_win"] = SimpleNamespace(turn=q.turn - 1)
    assert not ag._executes(q)


def test_the_names_on_the_board():
    assert W.board_can([KINNAN, BASALT], deck("rogthras"), CAT)
    assert not W.board_can([KINNAN, "Sol Ring"], deck("rogthras"), CAT)
    assert not W.board_can([KINNAN, BASALT, THRASIOS], deck("bluefarm"), CAT)       # no finisher this search knows


def test_a_borrowed_commander_is_not_our_commander():
    p = board([KINNAN, BASALT, THRASIOS])
    for x in p.bf:
        x.is_commander = x.name in (KINNAN, THRASIOS)
    assert "maker" in W._commander_roles(p)
    p.own = frozenset({THRASIOS})
    assert "maker" not in W._commander_roles(p) and "outlet" in W._commander_roles(p)
