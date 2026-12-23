"""Training round 14: a payment keeps the mana a card in hand needs (tests/fixtures/held-mana-rows.json)."""

import copy
import json
from pathlib import Path

from tests.test_pay_legal_mana import _agent, _decide, _me

FIX = Path(__file__).parent / "fixtures"
HELD = json.loads((FIX / "held-mana-rows.json").read_text(encoding="utf-8"))


def _plan(key, change=None, agent=None):
    row = copy.deepcopy(HELD[key])
    if change:
        change(row)
    d = _decide(_agent(row, agent), row)
    assert d.params["choice"] == HELD[key]["decision"]["choice"]        # the same spell is cast
    return d.params.get("mana_plan")


def _more_red(row):
    land = next(p for p in _me(row)["battlefield"] if p["id"] == "p14")
    _me(row)["battlefield"] += [dict(copy.deepcopy(land), id=i) for i in ("p996", "p997", "p998")]
    # the payment is asked for, not the play: with three lands more Kraum is a play of its own, and as good
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["id"] != "p5"]


def test_one_blue_mana_is_named_when_a_held_answer_needs_the_other_land():
    assert _plan("s6-154") == "p472:0"                                  # Volcanic Island; Scrubland is Silence's {W}


def test_two_sources_leave_the_red_for_the_held_redirect():
    plan = _plan("f6-130")
    assert not {"p14", "p16"} <= {e.partition(":")[0] for e in plan.split(",")}     # one red source stays up
    # near miss: with red to spare nothing is stranded, and the payment is the planner's own
    assert _plan("f6-130", _more_red) == HELD["f6-130"]["decision"]["mana_plan"]
