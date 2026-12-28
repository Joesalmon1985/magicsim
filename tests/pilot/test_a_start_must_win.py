"""A loop that starts and cannot be finished is no way to win, however many such starts are found first."""

import pytest
from test_model import at

from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.decks.recipe import WIN
from commander_lab.pilot.tactics import loops, planner

LOOPS = [(d, r) for d in DECKS for r in d.recipes if r.aim == WIN and r.loop]


@pytest.mark.parametrize("deck, r", LOOPS, ids=lambda x: x.name)
@pytest.mark.parametrize("useless", [0, 7, 20])
def test_starts_that_lead_nowhere_do_not_end_the_search(deck, r, useless: int, monkeypatch: pytest.MonkeyPatch) -> None:
    """The first starts found are made to fail; a later one still wins."""
    s = at("Mox Amber|Lotus Petal|Chrome Mox|Mana Vault|Sol Ring", "|".join([*(g[0] for g in r.pieces), "Underground Sea"]), step="PRECOMBAT_MAIN")
    asked: list[object] = []

    def turned(state, r_, goal):
        asked.append(state)
        return planner.Line((), planner.replace(state, won=True)) if len(asked) > useless else None
    monkeypatch.setattr(loops, "can_start", lambda state, r_: True)
    monkeypatch.setattr(planner, "_turned", turned)
    goal = planner.Goal(done=lambda x: x.won, left=lambda x: 0.0, wishes=planner.Wishes(), pieces=r.pieces)
    assert planner._loop_wins(s, r, goal, planner.NODES, planner.TRIES)
    assert len(asked) > useless
