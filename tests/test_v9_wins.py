"""What round tr-v9's games showed about our own wins: what a failed attempt costs, searches the opponents take, forbid or limit, conditions a
cost undoes, and tutors that stayed in hand."""
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import attempt, planner, turbo
from commander_lab.agents.csi.model import Act, AState, replace
from tests import test_r21_planning as planning
from tests.test_bf_payoff import CAT

ROWS = json.loads((Path(__file__).parent / "fixtures" / "v9-wins.json").read_text(encoding="utf-8"))
ORACLE, CONSULT = "Thassa's Oracle", "Demonic Consultation"


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


# ---- a failed attempt spends what a later win is made of
def test_an_attempt_that_spends_the_deck_waits(monkeypatch):
    assert ask("pact spends the deck")[0] != "Tainted Pact"                        # ia-fresh-11 s3 row 50: 82% to fail, no win left after it
    monkeypatch.setattr(turbo.Table, "read", lambda self: (0.9, 0.0, 1.0))
    assert ask("pact spends the deck")[0] == "Tainted Pact"                        # an opponent wins first: waiting surely loses


def test_a_step_towards_a_long_shot_counts_the_win_it_gives_up():
    name, why = ask("mox for a long shot")                                         # ia-fresh-18 s1 row 24: Chrome Mox, then Gamble for a ritual
    assert name == "Gamble" and ORACLE in why, why                                 # Consultation is in hand: the Oracle wins next turn
    assert "sooner on average" not in ask("gamble for a long shot")[1]


def test_what_a_failure_leaves():
    lib = frozenset({ORACLE, CONSULT, "Island", "Swamp"})
    s = AState(hand=("Tainted Pact", "Ponder"), library=lib, library_size=4, sources=())
    assert attempt.open_route(s) and attempt.open_route(replace(s, library=lib - {CONSULT}))
    assert not attempt.open_route(replace(s, library=lib - {ORACLE}, exile=frozenset({ORACLE})))
    assert not attempt.open_route(replace(s, library=frozenset(), library_size=0))            # the next draw loses
    grave = replace(s, library=lib - {ORACLE}, graveyard=frozenset({ORACLE}))
    assert not attempt.open_route(grave)
    assert attempt.open_route(replace(grave, library=grave.library | {"Underworld Breach", "Brain Freeze"}))


def test_against_opponents_a_lost_library_is_no_slower_win(monkeypatch):
    s = AState(hand=("Tainted Pact",), library=frozenset({ORACLE, "Island"}), library_size=2, sources=())
    w = planner.SearchResult(won="breach_grinding_station", risk=0.6, acts=(Act("cast", "Ponder"),))
    for routes, goldfish, holds in ((1.0, False, False), (0.0, False, True), (0.0, True, False)):
        V = planner.Valuer(CAT, planner.Params(goldfish=goldfish))
        monkeypatch.setattr(V, "p_next", lambda _s: (0.1, {}))
        monkeypatch.setattr(attempt, "left", lambda *a: (routes, 1.0))
        assert V._better_later(s, w) is holds


def test_the_hand_and_the_mana_a_failure_costs():
    t = turbo.Table(NS(view=NS(opponents=[]), memory=NS()))
    even = (40, 0.85, 0.1, 0.1, False)
    assert not t.waits(*even) and t.waits(*even, left=0.0)
