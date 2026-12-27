"""Mistakes of round 23 in how the pilots read the opponents' clock and keep the mana of an answer. The rows are asked again as they were recorded; beside
each, a near board where the old answer stays, and the same cause at another deck's table."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import last_turn
from tests import test_r21_planning as planning
from tests.test_bf_payoff import CAT

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r23-clock.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def seat(row, name):
    return next(p for p in row["observation"]["board"] if p["name"] == name)


def without(name, *cards):
    """The board without these permanents of that player: that win is far away."""
    def change(row, _me):
        p = seat(row, name)
        p["battlefield"] = [c for c in p["battlefield"] if c["name"] not in cards]
    return change


# ---- do we get another turn? ------------------------------------------------------------------------------------------------------------------

def test_a_tutor_finds_the_permanent_that_forbids_the_win_that_comes_first():
    """F-089, tr-r23 ia-fresh-13 Hashaton: Enlightened Tutor for Wishclaw Talisman, "a win next turn", with Sisay winning before it."""
    got, why = ask("Enlightened Tutor under a win")
    assert got == "Cursed Totem", why


def test_with_that_win_far_away_the_tutor_serves_our_own():
    got, why = ask("Enlightened Tutor under a win", without("Sisay", "Sisay, Weatherlight Captain"))
    assert got != "Cursed Totem", why


def test_an_answer_that_stops_their_win_is_not_spent_for_our_next_turn():
    """F-270, tr-r23 ia-fresh-13 RogThras: Samut for a win next turn took the mana of Louisoix's Sacrifice, which stops the ability that wins before it."""
    got, why = ask("Samut beside an answer")
    assert got == "no", why


def test_with_that_win_far_away_samut_is_cast():
    got, why = ask("Samut beside an answer", without("Sisay", "Sisay, Weatherlight Captain"))
    assert got == "Samut, Hazoret's Champion", why


def table(clocks, *, mine=False, tonight=False, active="A"):
    port = SimpleNamespace(read_clock=lambda ctx: [{"seat": s, "turns": t} for s, t in clocks], wins_this_turn=lambda ctx: tonight)
    return SimpleNamespace(memory=SimpleNamespace(csi_spec=SimpleNamespace(interact=port)), p=lambda k, d: d, req=SimpleNamespace(active_player=active),
                           view=SimpleNamespace(my_turn=mine, step="PRECOMBAT_MAIN"), kind="priority", choices=[{"id": "p1", "name": "Force of Will"}, {"id": "p2", "name": "Sol Ring"}])


def test_the_one_question():
    assert last_turn.won_by(table([("A", 1.4), ("B", 0.0)], mine=True, active="Us")) == "B"
    assert last_turn.won_by(table([("A", 0.4), ("B", 0.2)], mine=True, active="Us")) == ""
    assert last_turn.won_by(table([("A", 1.4)], tonight=True)) == "A"            # the stack says it, whatever the clock counts
    assert last_turn.won_by(table([("A", 0.0)], active="A")) == "A"              # its turn is still under way


@pytest.mark.parametrize("why", ["reserved (Force of Will is held to protect oracle_pact)", "Force of Will: held: needed by breach_station (develop)"])
def test_what_is_kept_for_our_line_is_weighed_again_when_somebody_wins_first(why):
    """F-160, F-256: the shared layers' reservations, whichever deck's line they name."""
    recs = [SimpleNamespace(score=-30.0, action={"choice": "p1"}, reason=why), SimpleNamespace(score=-30.0, action={"choice": "p2"}, reason=why)]
    assert last_turn.misread(table([("A", 0.0)]), recs) == recs[:1]
    assert last_turn.misread(table([("A", 0.6)]), recs) == []
