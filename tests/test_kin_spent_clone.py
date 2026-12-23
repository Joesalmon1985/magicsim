"""A clone that copies what the mana spent on it reaches (Mockingbird), carried out: planned with no X it copies nothing worth having,
and the engine's question about its effect is answered as the step has it."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import win_exec as E
from commander_lab.agents.csi import win_search as W
from tests.test_win_exec import BASALT, KINNAN, NYX, board

BIRD, CLONE = "Mockingbird", "Phyrexian Metamorph"


def asked(name, picks, message):
    ctx = SimpleNamespace(kind="ask", choices=[], req=SimpleNamespace(message=message))
    got = E.answer(ctx, E.Act({}, "", W.Step("cast", name, picks=picks)), board([KINNAN, BASALT]), [])
    return got and got[0]["choice"]


@pytest.mark.parametrize("message", ["Use effect of Mockingbird?", "Have Mockingbird enter as a copy of a creature?"])
def test_it_enters_as_the_step_has_it(message):
    assert asked(BIRD, (NYX,), message) == "yes"
    assert asked(BIRD, (), message) == "no"


def test_other_questions_are_answered_as_before():
    assert asked("Clone", (), "Have Clone enter as a copy of a creature?") == "yes"
    assert asked("Clone", (), "Use effect of Clone?") is None
    assert asked(BIRD, (), "Use effect of Sol Ring?") is None


def faster_with(hand):
    p = board([KINNAN, BASALT, NYX, "Chromatic Orrery", "Island", "Island", "Breeding Pool"], [hand], pool={"C": 8, "U": 3})
    p.rock = next(str(x.id) for x in p.bf if x.name == BASALT)
    return p


def test_no_multiplier_is_planned_that_its_mana_does_not_reach(monkeypatch):
    monkeypatch.setattr(W.Pos, "converter", lambda s: next(p for p in s.bf if p.name == "Chromatic Orrery"))
    monkeypatch.setattr(E.M, "converter", lambda _r: SimpleNamespace(cost=0))
    got = E.faster(faster_with(CLONE), 400)
    assert got is not None and got.name == CLONE and got.picks == (NYX,)        # one that copies whatever it cost
    assert E.faster(faster_with(BIRD), 400) is None
