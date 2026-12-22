"""A spell or ability that is payable only with what Kinnan adds to a tap is not in the engine's list: the seat asks the pilot
instead of passing (player.wants_empty), once a position, and the pilot floats the mana before the spell."""
from __future__ import annotations

import copy
from pathlib import Path

from commander_lab.agents.csi.player import ADDS_MANA, CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_rog_rounds import ROWS

ROOT = Path(__file__).resolve().parents[1]
SEEN10, KINNAN = "r10f-seen-10-97", "r10f-fresh-07-kinnan-31"


def seat(key, change=None):
    row = copy.deepcopy(ROWS[key][0])
    me = next(p for p in row["observation"]["board"] if p.get("is_you"))
    if change is not None:
        change(row, me)
    deck = "kinnan" if row["player"].startswith("Kinnan") else "rogthras"
    ag = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic-goldfish.toml"))
    cmd, dl = deck_lines(deck)
    ag.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=" + ".join(cmd), decklist=dl))
    req = _replay(row)
    req.player_name = row["player"]
    return ag, req


def test_spellseeker_pays_for_snap_with_kinnans_mana():
    ag, req = seat(SEEN10)
    assert ag.wants_empty(req)
    d = ag.decide(req)
    assert d.params == {"choice": "mana:p137", "auto_tap": True}, d.rationale
    assert "Snap" in d.rationale
    assert ag.memory.__dict__["rog_lines"]["step"]["colours"] == ["U"]
    assert not ag.wants_empty(req)                  # the same position is not asked again


def test_not_asked_when_nothing_more_is_payable():
    def used(_r, me):
        next(c for c in me["battlefield"] if c["name"] == "Spellseeker")["tapped"] = True

    def alone(_r, me):
        me["battlefield"] = [c for c in me["battlefield"] if "Kinnan" not in c["name"]]

    def no_haste(_r, me):
        me["battlefield"] = [c for c in me["battlefield"] if "Shang-Chi" not in c["name"]]

    def poor(_r, me):
        me["hand"] = [c for c in me["hand"] if c["name"] != "Snap"]

    def listed_later(r, _me):
        r["step"] = "DECLARE_ATTACKERS"
    for change in (used, alone, no_haste, poor, listed_later):
        ag, req = seat(SEEN10, change)
        assert not ag.wants_empty(req), change.__name__


def test_the_bonus_is_found_by_its_text():
    assert ADDS_MANA.search("Whenever you tap a nonland permanent for mana, add one mana of any type that permanent produced.")
    assert ADDS_MANA.search("Whenever you tap a creature for mana, add an additional {G}.")
    assert ADDS_MANA.search("Whenever enchanted land is tapped for mana, its controller adds an additional {G}.")
    assert ADDS_MANA.search("If you tap a permanent for mana, it produces three times as much of that mana instead.")
    assert not ADDS_MANA.search("Whenever you tap {this} for mana, target opponent creates a 1/1 colorless Spirit creature token.")

    def renamed(_r, me):
        c = next(c for c in me["battlefield"] if "Kinnan" in c["name"])
        assert c["original_card"] == "Mockingbird"              # a copy counts as well
    ag, req = seat(SEEN10, renamed)
    assert ag.wants_empty(req)


def test_a_kinnan_seat_is_asked_and_passes():
    ag, req = seat(KINNAN)
    assert ag.wants_empty(req)
    assert ag.decide(req).params == {"choice": "no"}
    assert not ag.wants_empty(req)
