"""A tutor takes the missing land where that wins clearly sooner than another piece.

tr-r19 gf-seen-01 row 13: two lands in play, none in hand, and Demonic Tutor took Thassa's Oracle; the third land came on turn 5. Over
sixty draw orders a land wins on turn 7.1 on average, the Oracle on 7.9."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import bf_mana as B
from commander_lab.agents.csi.model import AState, Src, card_types
from tests.test_bf_payoff import CAT, interactive

ROWS = json.loads((Path(__file__).parent / "fixtures" / "bf-mana.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


@pytest.mark.parametrize("key, land", [("third land", True), ("ad nauseam", True), ("a land in hand", False)])
def test_the_recorded_searches(key, land):
    got, d, _ = interactive(ROWS[key])
    assert ("Land" in card_types(got, CAT)) is land, (got, d.rationale)


def state(**kw):
    return AState(**{**dict(hand=("Silence",), battlefield=frozenset({"Tundra", "Badlands"}), sources=(Src("Tundra", "WU", land=True), Src("Badlands", "BR", land=True))), **kw})


def test_the_mana_of_the_next_turn():
    assert B.makes(state(), CAT) == 2
    assert B.makes(state(hand=("Silence", "Scrubland", "Bayou")), CAT) == 3          # one land a turn
    assert B.makes(state(fetches=("Marsh Flats",)), CAT) == 3


def test_one_of_each_kind():
    got = B.kinds(["Silence", "Tundra", "Command Tower", "Marsh Flats", "Ancient Tomb", "Sol Ring", "Fellwar Stone", "Thassa's Oracle"], CAT)
    assert sorted(got) == ["Ancient Tomb", "Command Tower", "Marsh Flats", "Sol Ring"]


def rolled(monkeypatch, wins, mana=2):
    """`wins`: the turn each target wins on, over every draw order."""
    from commander_lab.agents.csi import planner as P
    asked = []

    def rollout(V, s, library, deals, turns, seed=0):
        n = next(h for h in s.hand if h in wins)
        asked.append((n, deals))
        return [wins[n]] * deals
    monkeypatch.setattr(P, "rollout_turns", rollout)

    class V:
        catalogue = CAT

        @staticmethod
        def _end_of_turn(s):
            return s
    src = tuple(Src(f"Tundra{i}", "WU", land=True) for i in range(mana))
    after = {n: state(hand=(n,), sources=src, library=frozenset(set(wins) - {n})) for n in wins}
    return B.sooner(V, after, ["Thassa's Oracle"]), asked


def test_mana_is_taken_when_it_wins_clearly_sooner(monkeypatch):
    assert rolled(monkeypatch, {"Thassa's Oracle": 6, "Tundra": 4})[0] == "Tundra"
    assert rolled(monkeypatch, {"Thassa's Oracle": 4, "Tundra": 4})[0] is None
    got, asked = rolled(monkeypatch, {"Thassa's Oracle": 6, "Tundra": 4}, mana=3)
    assert got is None and not asked                    # with three mana the pieces go on as before
