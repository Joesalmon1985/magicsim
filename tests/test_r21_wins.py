"""What round 21's games showed about our own wins and the turns before them."""
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import win_search as W
from tests import test_r21_planning as planning
from tests.test_aim import CAT

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r21-round.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def _pos(size, *board):
    return NS(card=lambda n: CAT.get(n) or {}, bf=board, rules=lambda n: (CAT.get(n) or {}).get("rules") or [], lib_size=size)


def test_a_draw_we_are_made_to_make_keeps_cards_in_the_library():
    # gf-fresh-02: all 48 cards drawn with Wan Shi Tong, an opponent searched before the attack and we drew from an empty library
    assert W.spare(_pos(48), "Wan Shi Tong, Librarian") == W.SPARE >= 4
    assert W.spare(_pos(48, "Faerie Mastermind"), "Stroke of Genius") == W.SPARE
    assert W.spare(_pos(3), "Wan Shi Tong, Librarian") == 2                       # something is drawn in any case


def test_a_draw_we_may_refuse_empties_it():
    assert W.spare(_pos(48, "Consecrated Sphinx", "Rhystic Study"), "Stroke of Genius") == 0


def test_the_land_and_the_commander_come_before_a_discard_outlet():
    assert ask("cookbook")[0] == "Scrubland"                                       # gf-fresh-05 row 22: Tundra paid for The Underworld Cookbook

    def no_land(row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] in ("The Underworld Cookbook", "Commandeer")]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["action"] == "cast"]
    assert ask("cookbook", no_land)[0] == "The Underworld Cookbook"


def test_an_untap_with_nothing_to_cast_stays_in_hand():
    assert ask("reversal")[0] != "Dramatic Reversal"                               # gf-fresh-05 row 43: Grim Monolith's three mana, unused


def test_a_draw_we_may_decline_does_not_take_our_last_cards():
    assert ask("tymna")[0] == "no"                                                 # ia-fresh-18 row 484: two cards of Tymna's, one left

    def more(row, me):
        me["library_size"] = 30
    assert ask("tymna", more)[0] == "yes"
