"""Final Fortune on another player's turn is held for the end step (tr-r10b fresh-12, tr-r11 seen-12): the same mana and
cards won at instant speed a few draws later, and the player whose turn it was won in it."""
import copy
import json
from dataclasses import replace
from pathlib import Path

import pytest

from commander_lab.agents.csi.planner import search_win
from tests.test_bf_tutors import _play

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-fortune.json").read_text(encoding="utf-8"))


def test_it_is_held_in_the_middle_of_their_turn():
    _name, d, _ag = _play(ROWS["hold"])
    assert d.params.get("choice") == "no", d.rationale


@pytest.mark.parametrize("step", ["END_TURN", "POSTCOMBAT_MAIN"])
def test_it_is_cast_once_their_turn_is_over(step):
    rows = copy.deepcopy(ROWS["hold"])
    rows[0]["step"] = step
    rows[0]["observation"]["stack"] = []
    name, d, ag = _play(rows)
    assert name == "Final Fortune" and "the extra turn wins" in d.rationale, d.rationale


def test_the_cards_held_win_at_instant_speed():
    """Row 167's forty cards with the mana Final Fortune did not spend: found within the ordinary budget."""
    _n, _d, ag = _play(ROWS["hold"])
    before = ag.csi_last.state
    _n, _d, ag = _play(ROWS["forty"])
    s = replace(ag.csi_last.state, sources=before.sources, tapped=before.tapped)
    w = search_win(s, ag.catalogue, ag.csi_valuer.p)
    assert w.won == "oracle_consultation" and w.risk == 0 and w.nodes <= ag.csi_valuer.p.budget
