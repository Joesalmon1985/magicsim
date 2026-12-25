"""A win under way is given up only when it can no longer be carried out, never for a set-up (player._win_goes_on; F-003)."""
import copy

import pytest

from commander_lab.agents.csi import coordinator
from tests.rogsi_rows import decide
from tests.test_wins_in_hand import ROWS, _asked


def _set_up(monkeypatch, a, word="committed set-up"):
    """From now on the search has something of this kind to do at every priority decision."""
    def step(player, ctx, kind):
        c = next((c for c in ctx.choices if c.get("name") == "Lotus Petal"), ctx.choices[0]) if kind == "priority" else None
        return ({"choice": str(c.get("id"))}, f"{word}: a look, not a win", {}) if c else (None, "", None)
    monkeypatch.setattr(coordinator, "win_step", step)
    monkeypatch.setattr(a, "_executes", lambda req: True)
    ask, seen = a._committed_win, []
    monkeypatch.setattr(a, "_committed_win", lambda *args: seen.append((ask(*args), a.turn_plan)) or seen[-1][0])
    return seen


def _running():
    a, _name, _d = _asked("01:224", storm=0)
    assert a.turn_plan is not None and a.turn_plan.kind == "victory" and a.turn_plan.idx < len(a.turn_plan.steps)
    a.turn_plan.idx = 0                    # the same board is asked again: the first step has not been taken
    return a


@pytest.mark.parametrize("spoil,word,goes_on", [
    ("", "committed set-up", True),
    ("", "committed win", False),                  # a proved win of the search is no set-up: it takes the turn as before
    ("mana", "committed set-up", False),           # the steps left cannot be paid
    ("turn", "committed set-up", False),           # last turn's plan
    ("kind", "committed set-up", False)])          # a turn of development is no win
def test_the_win_under_way_goes_on(monkeypatch, spoil, word, goes_on):
    a, row = _running(), copy.deepcopy(ROWS["01:224"])
    plan = a.turn_plan
    if spoil == "mana":
        for b in row["observation"]["board"]:
            if b.get("is_you"):
                b["battlefield"], b["hand"] = [c for c in b["battlefield"] if c["name"] == "Underworld Breach"], []
    if spoil == "turn":
        plan.turn -= 1
    if spoil == "kind":
        plan.kind = "development"
    seen = _set_up(monkeypatch, a, word)
    decide(a, row)
    taken, left = seen[0]
    if goes_on:
        assert taken is None and left is plan
    else:
        assert word in taken.rationale and left is None
