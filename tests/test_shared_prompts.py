"""Prompts whose rule every deck shares, for the decks without the card model too (Sisay, RogThras): they returned before the rules were
asked, and in round 16 a bounced commander went to the command zone 7 times of 7 (the other decks: 0 of 5)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.test_pay_legal_mana import _agent, _decide

ROWS = json.loads((Path(__file__).parent / "fixtures" / "shared-prompts.json").read_text(encoding="utf-8"))
DECKS = [("sisay", "csi-001-basic"), ("sisay", "csi-001-basic-goldfish"), ("rogthras", "csi-001-basic"), ("rogthras", "csi-001-basic-goldfish")]


def _ask(key, cfg="csi-001-basic", **change):
    row = json.loads(json.dumps(ROWS[key]))
    if "message" in change:
        row["message"] = change["message"](row["message"])
    if "lands" in change:
        me = next(p for p in row["observation"]["board"] if p.get("is_you"))
        me["battlefield"] += [{"name": "Plains", "id": f"p99{i}", "tapped": False, "types": ["Land"], "rules": ["{T}: Add {W}."]}
                              for i in range(change["lands"])]
    return _decide(_agent(row, cfg), row)


@pytest.mark.parametrize("key,cfg", DECKS)
def test_a_bounced_commander_stays_in_hand(key, cfg):
    got = _ask(key, cfg)
    assert got.params["choice"] == "no" and "a cast from hand pays no commander tax" in got.rationale


@pytest.mark.parametrize("key", ["sisay", "rogthras"])
@pytest.mark.parametrize("zone", ["GRAVEYARD", "EXILED"])
def test_from_the_graveyard_or_exile_she_goes_to_the_command_zone(key, zone):
    got = _ask(key, message=lambda m: m.replace("to command zone instead of your hand?", f"to the command zone or leave it in current zone ({zone})?"))
    assert got.params["choice"] == "yes"


@pytest.mark.parametrize("key", ["sisay", "rogthras"])
def test_a_loop_is_no_draw(key):
    got = _ask(key, message=lambda _m: "Draw game because of infinite looping?")
    assert got.params["choice"] == "no" and "refuse the loop draw" in got.rationale


def test_our_only_black_source_is_not_given_for_a_copy():
    """Chain of Vapor's copy cost Sisay Mana Confluence on four lands."""
    got = _ask("land")
    assert got.params["choice"] == "no" and "keep our lands" in got.rationale
    assert "keep our lands" not in _ask("land", lands=2).rationale                                          # near misses: six lands
    assert "keep our lands" not in _ask("land", message=lambda _m: "Select a land (to sacrifice)").rationale     # not an option
