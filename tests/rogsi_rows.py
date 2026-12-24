"""RogSi's pilot at a recorded decision, for tests."""
from __future__ import annotations

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay
from tests.test_turbo import CAT, DECK, ROG, ROOT, SILAS


def agent(row):
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{row['agent']}.toml"), catalogue=CAT)
    a.csi_params.decision_ms = 0
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=f"{ROG} + {SILAS}", decklist=DECK))
    return a


def decide(a, row):
    req = _replay(row)
    req.player_name = row["player"]
    return a.decide(req)


def me(row):
    return next(q for q in row["observation"]["board"] if q.get("is_you"))
