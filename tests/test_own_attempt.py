"""A win attempt of ours is worth an answer like one of theirs: mana that floats pays for it, a copy of the counterspell stops it."""

from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.competitive.mana import _symbols_to_units
from commander_lab.agents.csi.cardfacts import COPIES
from commander_lab.agents.csi.interact.answers import answer_options, copy_stops
from commander_lab.agents.generalist.core import choice_key
from tests.test_aim import CAT, LANDS, position
from tests.test_one_answer import item

FLARE = "Flare of Duplication"


def table(hand, stack, pool=None, lands="", turn="Us", goldfish=False):
    part, ctx = position({"BlueFarm": LANDS[:2]}, kind="priority", hand=[(h, "cast") for h in hand], mine=LANDS[:1], goldfish=goldfish)
    ctx.view.stack = list(stack)
    ctx.view.active_player = turn
    ctx.view.hand = [NS(name=h, is_land=False, mana_cost=CAT.get(h)["mana_cost"], card=CAT.get(h)) for h in hand]
    ctx.req.observation = {"board": [{"name": "Us", "is_you": True, "mana_pool": pool or {}}, {"name": "BlueFarm", "mana_pool": {"U": 3}}]}
    units = _symbols_to_units("land", lands)
    ctx.cedh = NS(mana=NS(units=lambda: list(units), can_pay=lambda cost: False), statuses=[])
    return part, ctx


def step(part, ctx, name, level=3):
    ctx.choices = [{"id": "s", "name": name, "action": "cast"}, *ctx.choices]
    part.note_step(ctx, NS(action={"choice": choice_key(ctx.choices[0])}, lead="csi", reason=f"L{level} execution: x"))
    ctx.choices = ctx.choices[1:]


@pytest.mark.parametrize("pool, lands, how", [({"U": 1}, "", ["mana"]), ({"U": 2}, "", ["mana"]), ({}, "", []), ({"G": 2}, "", []), ({"G": 1}, "{U}", ["mana"])])
def test_mana_that_floats_pays(pool, lands, how):
    """tr-r15b ia-fresh-04 Blue Farm 45: {U}{U} in the pool, every land tapped, Force of Negation on its Vampiric Tutor."""
    it = item("BlueFarm", "Force of Negation", ("Vampiric Tutor", "p1"))
    _p, ctx = table(["Flusterstorm"], [item("Us", "Vampiric Tutor"), it], pool, lands)
    assert [h for _c, _n, h in answer_options(ctx, it, False)] == how


@pytest.mark.parametrize("name, stops", [("Force of Will", True), ("Swan Song", True), ("Dispel", True), ("Mindbreak Trap", True), ("Pact of Negation", True),
                                         ("Flusterstorm", False), ("Red Elemental Blast", False), ("Spell Snare", False), ("Vampiric Tutor", False),
                                         ("Deflecting Swat", False), ("Subtlety", False)])
def test_which_counterspell_a_copy_of_itself_stops(name, stops):
    """Red Elemental Blast hits blue spells and is red; a tax of {1} is paid; Subtlety is no instant."""
    _p, ctx = table([], [])
    assert copy_stops(ctx, item("BlueFarm", name)) is stops
    assert not copy_stops(ctx, item("BlueFarm", name, ability=True))


def test_the_copies_say_so():
    assert COPIES == {n for n in (FLARE, "Twincast") if "Copy target instant or sorcery spell. You may choose new targets" in " ".join(CAT.get(n)["rules"])}


def flare(over, level=3, by="BlueFarm", name="Force of Will", goldfish=False, turn="Us"):
    it = item(by, name, (over, "p1"))
    part, ctx = table([FLARE], [item("Us", over), it], turn=turn, goldfish=goldfish)
    if level:
        step(part, ctx, over, level)
    return part, ctx, part.counter_by_clock(ctx)


def test_a_copy_defends_a_step_of_our_line():
    """tr-r15b ia-seen-02 RogThras 202: Snap was the step of a dig that would have found the finisher."""
    part, ctx, out = flare("Snap")
    assert [r.score > 0 for r in out] == [True] and out[0].features["csi_level"] == 3 and "Force of Will" in out[0].reason
    part.note_answer(ctx, NS(action=out[0].action, lead="csi", reason="L3 execution", contributions=[{"features": {"target": "Force of Will"}}]))
    ctx.view.stack.append(item("Us", FLARE))
    ctx.kind, ctx.choices = "target", [{"id": "a", "name": "Snap"}, {"id": "b", "name": "Force of Will"}, {"id": "c", "name": FLARE}]
    first = part.answer_target(ctx)
    ctx.view.stack[-1]["targets"] = [{"name": "Force of Will", "id": "b"}]
    second = part.answer_target(ctx)                                                 # the copy's own target: the spell it was copied from
    assert [r.action["choice"] for r in (*first, *second)] == ["b", "b"]


@pytest.mark.parametrize("more", [{"level": 0}, {"level": 6}, {"name": "Flusterstorm"}, {"goldfish": True}, {"turn": "BlueFarm"}])
def test_near_misses(more):
    """No step of a line, a counterspell a copy does not stop, a goldfish game, another player's turn: nothing, and no veto on the Flare."""
    assert flare("Snap", **more)[2] == []
