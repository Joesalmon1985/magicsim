"""Answers, protection and combat of round 20, asked again as they were recorded (docs: the ledger ids are data/training/failures.json's)."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_bf_payoff import CAT
from tests.test_competitive import _replay

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((Path(__file__).parent / "fixtures" / "r21-answers.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def ask(key, change=None, only=None):
    """(the card chosen at the last row, the reason, the whole answer). ``change(row, our board, all boards)`` on every row."""
    case = copy.deepcopy(ROWS[key])
    rows = case["rows"] if only is None else [case["rows"][i] for i in only]
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{case['agent']}.toml"), catalogue=CAT)
    a.csi_params.decision_ms = 0
    a.on_game_start(SeatInfo(game_id="t", seat=rows[0]["seat"], name=rows[0]["player"], commander=case["commander"], decklist=case["decklist"],
                             opponents=case["opponents"]))
    for row in rows:
        if change:
            board = row["observation"]["board"]
            change(row, next(q for q in board if q.get("is_you")), board)
        req = _replay(row)
        req.player_name = row["player"]
        a.on_prompt(req)
        d = a.decide(req)
    names = {str(c.get("id")): c.get("name") for c in row["legal"].get("choices") or []}
    return names.get(str(d.params.get("choice")), "pass"), d.rationale or "", d.params


def test_the_pact_guards_a_win_that_the_decks_own_search_plays_out():
    # F-189: Ioreth has resolved, Into the Flood Maw is aimed at the commander who fetches the rest of this turn's win
    name, why, _ = ask("pact")
    assert name == "Pact of Negation" and "protect our win under way" in why


def test_the_pact_stays_refused_while_no_win_is_under_way():
    assert ask("pact", only=[2])[0] != "Pact of Negation"           # the same board: no play of a win was made this turn
