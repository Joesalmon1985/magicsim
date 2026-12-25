"""What round 21's games showed about our own wins and the turns before them."""
import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import win_search as W
from commander_lab.agents.csi.model import LED, Act, AState, apply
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


def test_nothing_more_is_cast_while_our_win_waits_on_the_stack():
    assert ask("oracle waits")[0] == "no"                                          # ia-seen-07 row 335: Mental Misstep, and Kraum drew from the empty library


def test_mana_that_enters_tapped_pays_for_nothing_this_turn():
    # ia-fresh-16 rows 164 to 185: Lotus Petal and a Treasure under Spider-Woman, and Thassa's Oracle stayed in hand
    s = AState(hand=("Lotus Petal", LED), sources=(), slow=True, sorcery=True, main=True, library=frozenset({"Snap"}), library_size=50)
    petal = apply(s, Act("cast", "Lotus Petal"), CAT)
    assert not petal.sources and [x.name for x in petal.tapped] == ["Lotus Petal"]
    # Lion's Eye Diamond is sacrificed and not tapped: it pays all the same
    assert dict(apply(apply(replace(s, hand=(LED,)), Act("cast", LED), CAT), Act("crack", LED, "U"), CAT).pool) == {"U": 3}
    awake = AState(hand=("Lotus Petal",), sources=(), sorcery=True, main=True, library=frozenset({"Snap"}), library_size=50)
    assert [x.name for x in apply(awake, Act("cast", "Lotus Petal"), CAT).sources] == ["Lotus Petal"]


def test_the_win_under_spider_woman_uses_the_mana_that_is_there():
    assert "verified win" in ask("slow petal")[1]                                  # played in the engine: branch-v13-spider, won that turn


def test_an_answer_is_given_up_last_against_opponents_that_play():
    why = ask("speaker keeps the answer")[1]                                       # ia-fresh-13 row 66: Formidable Speaker's cost took Force of Negation
    assert "giving Force of Negation" not in why and "giving" in why


def test_a_held_answer_costs_what_defense_grid_asks_on_their_turn():
    # ia-fresh-08 row 86: two lands were kept for An Offer You Can't Refuse, which cost four under our own Grid
    from types import SimpleNamespace as NS
    from commander_lab.agents.csi.interact.keep import mana_of
    offer = "An Offer You Can't Refuse"
    rules = ["Each spell costs {3} more to cast except during its controller's turn."]
    empty = NS(me=NS(battlefield=[], graveyard=[], name="us"), opponents=[], hand=[])
    ours = NS(me=NS(battlefield=[NS(name="Defense Grid", rules=rules)], graveyard=[], name="us"), opponents=[], hand=[])
    assert mana_of(empty, offer, CAT).total == 1 and mana_of(ours, offer, CAT).total == 4
