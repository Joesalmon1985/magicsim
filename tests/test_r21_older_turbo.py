"""Older mistakes of RogSi, Blue Farm and Hashaton, asked again as they were recorded (rounds 16 to 20)."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import planner, work
from commander_lab.agents.csi.model import Act, AState, Src
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_bf_payoff import CAT
from tests.test_competitive import _replay

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((Path(__file__).parent / "fixtures" / "r21-older-turbo.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def ask(key, change=None):
    """What the pilot answers at the last recorded row of a case: the name of its choice, the answer, its reason."""
    case = copy.deepcopy(ROWS[key])
    rows = case["rows"]
    if change:
        for r in rows:
            change(r, next(q for q in r["observation"]["board"] if q.get("is_you")))
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{case['agent']}.toml"), catalogue=CAT)
    a.csi_params.decision_ms = 0
    a.on_game_start(SeatInfo(game_id="t", seat=rows[0]["seat"], name=rows[0]["player"], commander=case["commander"], decklist=case["decklist"],
                             opponents=case["opponents"]))
    for row in rows:
        req = _replay(row)
        req.player_name = row["player"]
        a.on_prompt(req)
        d = a.decide(req)
    pick = str(d.params.get("choice"))
    return next((c["name"] for c in row["legal"].get("choices") or [] if str(c.get("id")) == pick), pick), d, d.rationale or ""


# ---- the search of a random discard ----------------------------------------------------------------------------------
UB, UB2, RED = Src("Underground Sea", "UB", land=True), Src("Watery Grave", "UB", land=True), Src("Mountain", "R", land=True)
ORACLE, CONSULT = "Thassa's Oracle", "Demonic Consultation"


def test_two_gambles_in_every_line_do_not_take_minutes():
    # 64000 positions were opened for one deal of Ad Nauseam's cards, and each was read again for every line: 300 seconds
    ask("slow")
    assert work.NOW.spent < work.LIMIT


def test_the_rest_of_a_line_is_played_once_after_each_discard(monkeypatch):
    s = AState(hand=("Gamble", ORACLE, "Lotus Petal", "Force of Will"), sources=(RED, UB, UB2), library=frozenset({CONSULT, "Sol Ring"}),
               library_size=60, life=30)
    line = (Act("cast", "Gamble", CONSULT), Act("cast", "Lotus Petal"), Act("cast", ORACLE), Act("cast", CONSULT))
    ch = planner._Chances(CAT, planner.Params(), {CONSULT}, None, True)
    asked, plain = [0], planner._Chances.line

    def count(self, *a, **k):
        asked[0] += 1
        return plain(self, *a, **k)
    monkeypatch.setattr(planner._Chances, "line", count)
    assert ch.line(s, line, 6) == pytest.approx(1 / 4) and asked[0] == 5          # the line, and its rest after four discards
    assert ch.line(s, line, 6) == pytest.approx(1 / 4) and asked[0] == 6
