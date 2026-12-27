"""Plain tactical rules that round 24 broke because a plan step, a development part or a land play was not asked (last_look.py). The rows are asked again as
they were recorded; beside each, siblings made from a recorded row, and a near board where the old answer stays."""
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import choice, last_look
from commander_lab.agents.csi.arbiter import level_of
from commander_lab.agents.generalist.core import Recommendation
from commander_lab.players.base import SeatInfo
from tests import test_r21_planning as planning
from tests.test_r23_shared import card, swap

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r24-last-look.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


def ask(key, change=None, policy="explore"):
    """As the seat was asked, with what it drew in that game."""
    with pytest.MonkeyPatch.context() as m:
        m.setenv(choice.VARIABLE, policy)
        m.setattr(planning, "SeatInfo", lambda **k: SeatInfo(**k, choice_seed=ROWS[key]["seed"]))
        return planning.ask(key, change)


def drop(row, me, name):
    """One card out of the hand and out of what is offered."""
    me["hand"] = [c for c in me["hand"] if c["name"] != name]
    row["legal"]["choices"] = [dict(c, index=i) for i, c in enumerate(c for c in row["legal"]["choices"] if c["name"] != name)]


def turn_into(row, me, old, new):
    """A card of the hand becomes another one, where it is offered too."""
    swap(me["hand"], old, new)
    for c in row["legal"]["choices"]:
        if c["name"] == old:
            c["name"] = new


# ---- what goes before every rule ---------------------------------------------------------------------------------------------------------------
KEY = {"name": "Dark Ritual", "action": "cast", "id": "p1"}


def play(level, part="", won=False, land=False):
    r = Recommendation({"choice": "p1"}, 5.0, "asks for it", "csi", {"csi_level": level, "part": part})
    assert level_of(r) == level
    csi = NS(base=NS(win_now=NS(won="oracle" if won else "")))
    return last_look.Play(NS(goldfish=False), NS(csi=csi, memory=NS(), view=NS(turn=3)), KEY, level, [r])


def test_a_proven_win_and_an_answer_go_first():
    assert last_look.exempt(play(2, won=True)) and last_look.exempt(play(3, won=True))
    assert last_look.exempt(play(3, part="interact"))


def test_a_good_level_alone_proves_nothing():
    assert not last_look.exempt(play(2)) and not last_look.exempt(play(3))                  # "victory: it costs nothing" is no win
    assert not last_look.exempt(play(5, won=True)) and not last_look.exempt(play(5, part="interact"))


def test_a_rule_that_speaks_of_answers_is_not_asked_in_goldfish(monkeypatch):
    asked = []

    def rule(p):
        asked.append(p.name)
        return last_look.No("stays")
    monkeypatch.setattr(last_look, "RULES", (rule,))
    monkeypatch.setattr(last_look, "ALWAYS", ())
    p = play(3)
    assert last_look.ask(p.player, p.ctx, p.c, 3, p.recs)[1] == 3 and len(asked) == 1
    monkeypatch.setattr(last_look, "AGAINST_OPPONENTS", frozenset({rule}))
    assert last_look.ask(NS(goldfish=True), p.ctx, p.c, 3, p.recs) is None and len(asked) == 1


def test_a_rule_that_holds_always_is_asked_of_a_win_too(monkeypatch):
    p = play(2, won=True)
    monkeypatch.setattr(last_look, "RULES", (lambda q: last_look.No("later"),))
    monkeypatch.setattr(last_look, "ALWAYS", ())
    assert last_look.ask(p.player, p.ctx, p.c, 2, p.recs) is None
    monkeypatch.setattr(last_look, "ALWAYS", (lambda q: last_look.No("it is countered"),))
    assert last_look.ask(p.player, p.ctx, p.c, 2, p.recs)[0].why == "it is countered"


# ---- F-080: a land that is an answer -----------------------------------------------------------------------------------------------------------
def test_otawara_waits_for_the_win_across_the_table():
    """F-080, tr-r24 ia-seen-05 Blue Farm row 119: "progress: land Otawara" for the fifth mana of Kraum, Kinnan about to win."""
    assert ask("Otawara for Kraum")[0] != "Otawara, Soaring City"


def test_a_commander_that_is_never_cast_is_no_use_for_the_land():
    """F-080, tr-r24 ia-seen-05 RogSi row 159: the land went down because its mana would have paid for Silas Renn."""
    assert ask("Otawara for Silas")[0] != "Otawara, Soaring City"


def test_boseiju_waits_in_the_same_way():
    """F-080, the sibling land in goldfish, where Ancient Tomb is the better land; and a land that is no answer goes down at once."""
    assert ask("Otawara before Ragavan", lambda row, me: turn_into(row, me, "Otawara, Soaring City", "Boseiju, Who Endures"))[0] == "Ancient Tomb"
    assert ask("Otawara for Silas", lambda row, me: turn_into(row, me, "Otawara, Soaring City", "Island"))[0] == "Island"


@pytest.mark.parametrize("key, instead", [("Otawara in a win", "Polluted Delta"), ("Tower or Otawara", "Steam Vents"), ("Otawara before Ragavan", "Ancient Tomb")])
def test_an_equal_land_goes_down_in_its_place(key, instead):
    """F-080: the plan of a win (ia-fresh-18 s3 row 64), the comparison of two lands (ia-fresh-19 s3 row 14), a land before a creature (gf-seen-01 s0 row 60)."""
    assert ask(key)[0] == instead


@pytest.mark.parametrize("key, other", [("Otawara in a win", "Polluted Delta"), ("Otawara before Ragavan", "Ancient Tomb")])
def test_without_another_land_it_is_the_land_of_the_turn(key, other):
    assert ask(key, lambda row, me: drop(row, me, other))[0] == "Otawara, Soaring City"


# ---- F-091: a ritual with no use ---------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("key, ritual", [("ritual before the fetch", "Rite of Flame"), ("ritual over the stack", "Dark Ritual"),
                                         ("rituals in a row", "Cabal Ritual"), ("ritual in the draw step", "Culling the Weak")])
def test_a_ritual_that_the_next_prompt_has_no_use_for_stays(key, ritual):
    """F-091: cracking a fetch land counted as a use (ia-fresh-12 s2 row 39), a stack that is not empty (ia-fresh-13 s3 row 47), a development step and a
    second ritual (ia-fresh-14 s1 row 222), our draw step (gf-fresh-22 s1 row 69)."""
    assert ask(key)[0] != ritual


def test_in_the_main_phase_the_ritual_is_cast():
    def main(row, _me):
        row["step"] = row["observation"]["step"] = "PRECOMBAT_MAIN"
    assert ask("ritual in the draw step", main)[0] in ("Culling the Weak", "Intuition")
