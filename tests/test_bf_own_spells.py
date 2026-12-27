"""The prompts of our own spell follow its cast (tr-r11 Kinnan fresh-01, fresh-02, fresh-07): its cost is paid, its search
takes the card it was cast for."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import specialist as S
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_win_exec import CAT

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/bf-kinnan.json").read_text(encoding="utf-8"))


@pytest.fixture
def pilot(monkeypatch):
    # the committed win now takes another way at fresh-07 row 46: the ordinary path under test is the one that cast Reshape
    monkeypatch.setattr(CsiPlayer, "win_exec_on", property(lambda self: False))
    ag = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-goldfish.toml"))
    cmd, dl = deck_lines("kinnan")

    def play(rows, change=None):
        ag.on_game_start(SeatInfo(game_id="t", seat=rows[0]["seat"], name="Kinnan", commander=" + ".join(cmd), decklist=dl))
        for k, r in enumerate(rows):
            q = _replay(r)
            q.player_name, q.seq = "Kinnan", k
            if change and k == len(rows) - 1:
                change(ag)
            d = ag.decide(q)
        names = {str(c.get("id")): c.get("name") for c in rows[-1]["legal"].get("choices") or []}
        got = str(d.params.get("choice"))
        return names.get(got, got), d
    return play


@pytest.mark.parametrize("key", ["crop-cost", "crop-cost-two-lands"])
def test_a_sacrifice_that_is_the_cost_is_paid(pilot, key):
    name, d = pilot(ROWS[key])
    assert "Land" in S.card_types(name, CAT) and "the cost of Crop Rotation" in d.rationale
    assert name != "Gaea's Cradle"              # among lands the plan values alike, the one that makes least


def test_only_a_cost_is_a_cost():
    assert S._sacrifice_cost("Crop Rotation", CAT) and S._sacrifice_cost("Diabolic Intent", CAT)
    # Chain of Vapor's land buys a copy: an option, still weighed
    assert not S._sacrifice_cost("Chain of Vapor", CAT) and not S._sacrifice_cost(None, CAT)


def test_the_search_takes_the_card_the_tutor_was_cast_for(pilot):
    seen = {}
    name, d = pilot(ROWS["reshape"], lambda ag: seen.update(ag.memory.__dict__["csi_tutor_for"]))
    # Delighted Halfling's colours are for legendary spells alone, which the part ``sources`` reads: no Finale for Thrasios is paid there, and Reshape is for Sol Ring
    assert name == seen["Reshape"][1] and name in ("Sol Ring", "Grim Monolith"), d.rationale            # both pay Trophy Mage; which one is no matter here


def test_after_a_change_the_search_chooses_afresh(pilot):
    def draw(ag):
        where, card = ag.memory.__dict__["csi_tutor_for"]["Reshape"]
        ag.memory.__dict__["csi_tutor_for"]["Reshape"] = ((where[0], where[1], where[2] + 1), card)
        ag.memory.__dict__.get("csi_pending", {}).clear()
    name, d = pilot(ROWS["reshape"], draw)
    assert name != "Grim Monolith", d.rationale
