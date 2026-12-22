"""A running Gaea's Cradle loop is never spent to a stop (rogthras.loop_survives).

Three RogThras seats of the round 9 deals (the same three again in round 10) had an unbounded loop running and ended
it themselves: Squirrel Girl's activation, or her own cast, took the mana the loop's next cycle needed. Rows are the
decisions where that happened.
"""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import rogthras as rog
from tests.test_rogthras_lines import _agent, _req

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/rogthras-loop-restart.json").read_text(encoding="utf-8"))


def _step(key, monkeypatch):
    seen = {}
    orig = rog.next_step

    def spy(b, plan):
        seen["b"], seen["plan"], seen["step"] = b, plan, orig(b, plan)
        return seen["step"]

    monkeypatch.setattr(rog, "next_step", spy)
    d = _agent(ROWS[key]).decide(_req(ROWS[key]))
    return d, seen


@pytest.mark.parametrize("key,kind", [("oboro-seen10-437", "talon"), ("oboro-fresh12-400", "talon"),
                                      ("witness-fresh06-562", "witness")])
def test_the_loop_runs_first_when_the_payment_would_end_it(key, kind, monkeypatch):
    d, seen = _step(key, monkeypatch)
    assert seen["step"].kind == kind, seen["step"]
    assert d.params["choice"] != ROWS[key]["decision"]["choice"], d.rationale
    before = rog._next_step(seen["b"], seen["plan"])
    assert not rog.loop_survives(seen["b"], seen["plan"].line, before.payment)


def test_squirrels_are_still_made_from_mana_the_loop_does_not_need(monkeypatch):
    _d, seen = _step("oboro-seen10-433", monkeypatch)
    assert seen["step"].kind == "squirrel", seen["step"]
    assert rog.loop_survives(seen["b"], seen["plan"].line, seen["step"].payment)
