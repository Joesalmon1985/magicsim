"""Tactical mistakes of round 23's goldfish games, asked again as they were recorded (tests/fixtures/r23-goldfish.json)."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r23-goldfish.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def chosen(key, change=None, monkeypatch=None):
    """The id of what the last row takes: two cards of one name are told apart."""
    got = []
    from commander_lab.agents.csi.player import CsiPlayer
    plain = CsiPlayer.decide

    def watch(self, req):
        got.append(plain(self, req))
        return got[-1]
    monkeypatch.setattr(CsiPlayer, "decide", watch)
    ask(key, change)
    return str(got[-1].params.get("choice"))


def test_an_untap_for_our_own_land_does_not_go_to_an_opponents_of_that_name(monkeypatch):
    key = "Oboro untaps a Cradle"                       # gf-seen-24 s0 row 98: Kinnan's Gaea's Cradle was untapped, and a won game was lost
    mine = next(q for q in ROWS[key]["rows"][-1]["observation"]["board"] if q.get("is_you"))
    assert chosen(key, monkeypatch=monkeypatch) == next(p["id"] for p in mine["battlefield"] if p["name"] == "Gaea's Cradle")


def test_a_spirit_guide_that_is_cast_is_no_mana_for_the_loops_next_step():
    assert ask("guide in the dig")[0] == "Oboro Breezecaller"            # gf-fresh-19 s3 row 103: its own {G} was counted for Oboro's {1}

    def rich(_row, me):
        me["mana_pool"] = {"G": 6}
    assert ask("guide in the dig", rich)[0] == "Elvish Spirit Guide"     # with the mana for both it makes Gaea's Cradle one better
