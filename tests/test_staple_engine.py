"""SCS-001 engine-prompt tests: real XMage requests recorded in diagnostic round 1 (runs/scs-round1), replayed through
a fresh CCA-001 + SCS agent. Prompt wording, choice ids, zones and observations are the engine's and the bridge's,
not hand-built. Regenerate the fixture with ``python scripts/staple_engine_fixtures.py runs/scs-round1``."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from commander_lab.agents.competitive import CompetitivePlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.catalogue import Catalogue
from commander_lab.players.base import SeatInfo
from commander_lab.decisions import validate

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from agent_replay import request_from_row  # noqa: E402

FIX = json.loads((ROOT / "tests/fixtures/scs-round1-engine.json").read_text(encoding="utf-8"))
CAT = Catalogue.load(ROOT / "data/catalogue/lab-decks-v1.json")


def _agent(seat: dict, scs: bool = True) -> CompetitivePlayer:
    cfg = AgentConfig.load(ROOT / "configs/agents/cca-001-scs.toml")
    cfg.params["scs_enabled"] = 1.0 if scs else 0.0
    p = CompetitivePlayer(config=cfg, catalogue=CAT)
    p.on_game_start(SeatInfo(game_id="engine", seat=seat["index"], name=seat["name"], commander=seat["commander"],
                             decklist=seat["decklist"], deck_name=seat["deck_name"], opponents=[]))
    return p


def _chosen(rec: dict, scs: bool = True):
    req = request_from_row(rec["row"])
    d = _agent(rec["seat"], scs).decide(req)
    assert validate(d.params, req.legal) is None, d.params
    if "amount" in d.params:
        return d.params["amount"]
    cid = str(d.params.get("choice"))
    for c in req.legal.choices or []:
        if str(c.get("id", c.get("index"))) == cid:
            return c.get("name") or cid
    return cid


@pytest.mark.parametrize("pid", sorted(FIX))
def test_engine_request(pid):
    """Each case names the staple card it exercises in its fixture (Sol Ring, Mox Diamond, Chord of Calling,
    Polluted Delta, Crop Rotation, Springleaf Drum, Pact of Negation, Mox Amber)."""
    rec = FIX[pid]
    kind, want = rec["expect"]
    got = _chosen(rec)
    if kind == "choose":
        assert str(got) == str(want), f"{pid}: {rec['why']} (chose {got})"
    else:
        assert got != want, f"{pid}: {rec['why']} (chose {got})"
