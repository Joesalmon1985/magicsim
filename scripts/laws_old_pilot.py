"""The old pilot (commander_lab/agents/csi) as an adapter for tests/laws/run.py, so that both pilots answer the same cases.

    python tests/laws/run.py --adapter scripts/laws_old_pilot.py:OldPilot"""

from __future__ import annotations

import os
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("COMMANDER_LAB_CHOICE", "explore")
os.environ.setdefault("COMMANDER_LAB_DETERMINISTIC", "1")

from tests.laws.adapter import Case, Reply  # noqa: E402
from tests.laws.adapter_pilot import request, seat_info  # noqa: E402


class OldPilot:
    name = "csi-001"

    def ask(self, case: Case) -> Reply:
        from commander_lab.agents.csi import CsiPlayer
        from commander_lab.agents.generalist.core import AgentConfig
        from commander_lab.deterministic import try_resolve
        from commander_lab.pool import fresh_process_state

        fresh_process_state()
        file = "csi-001-goldfish.toml" if case.seat["goldfish"] else "csi-001.toml"
        player = CsiPlayer(config=AgentConfig.load(str(ROOT / "configs" / "agents" / file)))
        if hasattr(player, "csi_params"):
            player.csi_params.decision_ms = 0                        # no clock: the same answer on every machine
        player.on_game_start(seat_info(case))
        if hasattr(player, "on_engine"):
            player.on_engine(convoke=True)
        for row in case.before:
            self._answer(player, request(row), try_resolve)
        return Reply(dict(self._answer(player, request(case.row), try_resolve)))

    @staticmethod
    def _answer(player, req, try_resolve):
        if hasattr(player, "on_prompt"):
            player.on_prompt(req)
        ready = None if player.wants_empty(req) else try_resolve(req)
        return (ready or player.decide(replace(req))).params
