"""A line of Sisay's that a search found at its bound is not final: with a play made, the same bound reaches further into the turns
(tr-r19 gf-fresh-02: 1589 positions for a win on turn 3, 592 two plays later)."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import sis_ahead as A
from tests.test_sisay_r11_chains import ask, pilot

ROWS = json.loads((Path(__file__).parent / "fixtures" / "sis-bound-rows.json").read_text(encoding="utf-8"))
CFG = "csi-001-basic-goldfish"


@pytest.fixture
def looks(monkeypatch):
    """How many turns each search of the seat was allowed, in order."""
    out, was = [], A._search
    monkeypatch.setattr(A, "_search", lambda mem, pos, board, turns: out.append(turns) or was(mem, pos, board, turns))
    return out


def _turn(*keys, change=None):
    """The turn asked in order of one pilot: (the last decision, the pilot)."""
    agent = pilot(ROWS[keys[0]], CFG)
    for k in keys:
        row = copy.deepcopy(ROWS[k])
        if change and k == keys[-1]:
            change(row)
        got = ask(row, agent)
    return got, agent


def _line(agent):
    return agent.memory.__dict__[A.MEM]["line"]


def test_the_win_a_turn_sooner_is_found_after_the_next_play(looks):
    _got, agent = _turn("4", "5")
    assert A.turns_of(_line(agent)) == 3
    got, agent = _turn("4", "5", "7")
    assert A.turns_of(_line(agent)) == 2 and "wins in 2 turn(s)" in got.rationale      # by Selvala or by Bloom Tender: as many turns


def test_the_second_hierarch_is_not_kept_for_later():
    """Both Hierarchs on turn 1: the Petal paid for the second one, which the game kept in hand."""
    got, agent = _turn("4", "5", "7", "9")
    assert "cast Ignoble Hierarch" in got.rationale and A.turns_of(_line(agent)) == 2


def test_the_same_board_is_not_searched_again(looks):
    _got, agent = _turn("4", "5", "7")
    n = len(looks)
    agent.memory.__dict__[A.MEM]["act"] = None          # else the play sent counts as undone, and its line is given up
    ask(copy.deepcopy(ROWS["7"]), agent)
    assert len(looks) == n


def test_a_tap_for_mana_is_no_new_board():
    class P:
        def __init__(self, tapped):
            self.bf = [type("B", (), {"id": "p1", "tapped": tapped})()]
            self.hand, self.lib_size, self.command = ("Bayou",), 90, {}
    assert A._board(P(False)) == A._board(P(True))


def test_a_search_that_came_to_its_end_is_final(looks, monkeypatch):
    """Near miss: nothing was cut off, so no play makes the answer another one."""
    monkeypatch.setattr(A, "MAX_STATES", 60000)
    _got, agent = _turn("4")
    assert agent.memory.__dict__[A.MEM]["open"] is None
    n = len(looks)
    ask(copy.deepcopy(ROWS["5"]), agent)
    assert len(looks) == n


def test_the_line_begun_stays_when_no_sooner_one_is_found(monkeypatch):
    _got, agent = _turn("4", "5")
    monkeypatch.setattr(A, "_search", lambda *_a: None)
    ask(copy.deepcopy(ROWS["7"]), agent)
    assert A.turns_of(_line(agent)) == 3
