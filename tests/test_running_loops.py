"""A running loop keeps what its next cycle needs. Rows of the scenario boards bp02, bp03, rp07, rp09, rp10, rp13 and rp15
(bench-r10d), each the decision that ended a loop or never started it."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/running-loops.json").read_text(encoding="utf-8"))
CFG = {"RogThras": ("rogthras", "csi-001-basic-goldfish"), "BlueFarm": ("bluefarm", "csi-001-goldfish")}


@pytest.mark.parametrize("key,want", [
    ("rp07", "Oboro Breezecaller"),       # not Eternal Witness with the last mana: Snap could not follow
    ("rp09", "Eternal Witness"),          # not a Thrasios draw with the mana Witness is paid from
    ("rp10", "Eternal Witness"),
    ("rp13", "Earthcraft"),               # Squirrel Girl is not offered before the mana is there
    ("rp15", "Earthcraft"),
    ("bp02", "Lotus Petal"),              # five cards left: the Diamond among them still pays the Oracle
    ("bp03", "Lotus Petal"),              # Demonic Tutor and Breach are storm already
])
def test_the_loop_goes_on(key, want):
    rows = ROWS[key]
    seat = rows[0]["player"]
    deck, cfg = CFG[seat]
    ag = CsiPlayer(config=AgentConfig.load(ROOT / f"configs/agents/{cfg}.toml"))
    cmd, dl = deck_lines(deck)
    ag.on_game_start(SeatInfo(game_id="t", seat=rows[0]["seat"], name=seat, commander=" + ".join(cmd), decklist=dl))
    for k, r in enumerate(rows):
        q = _replay(r)
        q.player_name, q.seq = seat, k
        d = ag.decide(q)
    names = {str(c.get("id")): c.get("name") for c in rows[-1]["legal"]["choices"]}
    assert names.get(str(d.params.get("choice"))) == want, d.rationale
    if key == "bp03":
        assert "Petal loop" in d.rationale


def test_a_mulligan_trial_answers_only_its_own_hand(tmp_path, monkeypatch):
    from commander_lab.agents.csi.player import FORCED_HANDS, forced_mulligan
    f = tmp_path / "hands.json"
    f.write_text(json.dumps([{"player": "Kinnan", "hand": ["Forest", "Sol Ring"], "answer": "yes"}]), encoding="utf-8")
    monkeypatch.setenv(FORCED_HANDS, str(f))
    assert forced_mulligan("Kinnan", ["Sol Ring", "Forest"]) == "yes"
    assert forced_mulligan("Sisay", ["Sol Ring", "Forest"]) is None
    assert forced_mulligan("Kinnan", ["Sol Ring", "Island"]) is None
