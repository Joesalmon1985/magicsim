"""Gaea's Cradle makes one {G} for each creature we control, none with none (state.build_state read it as one mana)."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import deck_lines
from tests.test_goldfish_m3 import _ctx

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("creatures", [0, 1, 3])
def test_cradle_counts_our_creatures(creatures):
    row = json.loads((ROOT / "tests/fixtures/kin-setup.json").read_text(encoding="utf-8"))
    row = next(iter(row.values()))
    row = json.loads(json.dumps(row[-1] if isinstance(row, list) else row))
    me = next(b for b in row["observation"]["board"] if b.get("is_you"))
    me["battlefield"] = [{"id": "c", "name": "Gaea's Cradle", "tapped": False, "rules": ["{T}: Add {G} for each creature you control."]}] + [
        {"id": f"e{i}", "name": "Llanowar Elves", "tapped": True, "power": "1", "toughness": "1", "rules": ["{T}: Add {G}."]} for i in range(creatures)]
    ag = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-goldfish.toml"))
    cmd, dl = deck_lines("kinnan")
    ag.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name="Kinnan", commander=" + ".join(cmd), decklist=dl))
    s = ag._plan_state(_ctx(ag, dict(row, name="Kinnan")))
    assert [x.amount for x in s.sources if x.name == "Gaea's Cradle"] == ([creatures] if creatures else [])
