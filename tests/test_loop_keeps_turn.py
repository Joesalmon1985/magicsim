"""A loop with Underworld Breach that still wins is not given up for a new plan (player.decide, specialist.loop_first)."""
from dataclasses import replace

import pytest

from commander_lab.agents.csi.model import Act
from tests.rogsi_rows import agent, decide
from tests.test_wins_in_hand import ROWS, _asked


def test_the_running_loop_goes_on():
    """tr-r18 gf-fresh-01 seat 1 row 224: Breach had resolved for the Petal loop, and a plan for Tainted Pact took the turn."""
    a, name, d = _asked("01:224", storm=2)
    assert name in ("Lotus Petal", "Brain Freeze"), (name, d.rationale)
    assert a.turn_plan is None


def test_a_loop_that_wins_no_more_leaves_the_turn_to_a_plan():
    a, _name, _d = _asked("01:224", storm=0)            # the count says no: too small a storm
    assert a.turn_plan is not None and a.turn_plan.kind == "victory"


@pytest.mark.parametrize("acts, says, asked", [(True, "", True), (True, "the Breach loop runs", False), (False, "the Breach loop runs", True)])
def test_a_win_that_needs_nothing_more_goes_before_the_loop(monkeypatch, acts, says, asked):
    row = ROWS["01:224"]
    a = agent(row)
    asks = []
    read = a._csi_context

    def found(*args, **kw):
        c = read(*args, **kw)
        if c is not None:
            c = replace(c, base=replace(c.base, win_now=replace(c.base.win_now, won="oracle", acts=c.base.win_now.acts or (Act("cast", "Lotus Petal"),) if acts else ())))
        return c
    monkeypatch.setattr(a, "_csi_context", found)
    monkeypatch.setattr(a, "_plan_start", lambda ctx, csi: asks.append(1) or (None, ""))
    monkeypatch.setattr(a.csi, "loop_first", lambda ctx, s: says)
    decide(a, row)
    assert bool(asks) is asked
