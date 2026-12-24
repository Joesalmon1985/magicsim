"""Kinnan's faults of round 16's interactive games: Mana Vault's upkeep paid with the colours of the engine's looks, a commander's fourth
cast planned for the third's cost and without the filter it needs, and the creatures of a paid look declined."""
from __future__ import annotations

import json

import pytest

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.deterministic import try_resolve
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_win_exec import ROOT

ROWS = json.loads((ROOT / "tests/fixtures/kin-r16ia.json").read_text(encoding="utf-8"))
CONFIGS = ("csi-001", "csi-001-goldfish")


def pilot(config="csi-001"):
    ag = CsiPlayer(config=AgentConfig.load(ROOT / f"configs/agents/{config}.toml"))
    cmd, dl = deck_lines("kinnan")
    ag.on_game_start(SeatInfo(game_id="t", seat=0, name="Kinnan", commander=" + ".join(cmd), decklist=dl))
    return ag


def ask(ag, row, change=None):
    """The prompt as the seat gets it: noted, then answered by the deterministic layer or by the pilot."""
    r = json.loads(json.dumps(row))
    if change is not None:
        change(next(p for p in r["observation"]["board"] if p.get("is_you")))
    q = _replay(r)
    q.player_name = "Kinnan"
    ag.on_prompt(q)
    return try_resolve(q) or ag.decide(q)


def ids(row):
    return {p["name"]: p["id"] for b in row["observation"]["board"] if b.get("is_you") for p in b["battlefield"]}


# ---- the creatures of a paid look -----------------------------------------------------------------------------------------------

def test_the_ninth_look_takes_its_creature_too():
    ag = pilot()
    got = [ask(ag, ROWS["ninth"][0]).params["choice"] for _ in range(12)]
    assert got == ["yes"] * 12


def test_a_question_nobody_paid_for_is_still_declined_in_the_end():
    row = json.loads(json.dumps(ROWS["ninth"][0]))
    row["observation"]["stack"][-1]["ability_text"] = "Whenever a creature enters, you may put a creature card onto the battlefield."
    ag = pilot()
    assert [ask(ag, row).params["choice"] for _ in range(12)][-1] == "no"
