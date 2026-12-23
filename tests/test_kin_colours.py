"""A committed win names the colour of its own mana whatever lies on the stack, for every deck; what an opponent's object asks as it
resolves is left to the general rule. The recorded row (tr-r15 ia-fresh-01) is in test_kin_turns.py."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import coordinator as C
from commander_lab.agents.csi import resources as R
from commander_lab.agents.csi import win_exec as E
from commander_lab.agents.csi import win_search as W

PICK, SELECT, TYPE = "Pick a mana color", "Select a color of mana to add 1 of it", "Pick the type of mana to produce"
IORETH = {"owner": "Sisay", "name": "Ioreth of the Healing House", "ability_text": "{T}: Untap another target permanent."}
RHYSTIC = {"owner": "Sisay", "name": "Rhystic Study", "ability_text": "Whenever an opponent casts a spell, you may draw a card unless that player pays {1}."}
OURS = {"owner": "Me", "name": "Mox Amber"}


def tap(colour="U"):
    return E.Act({}, "engine: float", W.Step("loop", "Mox Amber", act=W.win_loops.LoopAct("tap", "p1", "Mox Amber", colour=colour)))


def step(message, act, stack, over, colours=(), choices=("Red", "Blue", "Green")):
    """win_step's answer to a prompt of a deck that wins neither by entering creatures nor at instant speed."""
    view = SimpleNamespace(turn=3, my_turn=True, stack=list(stack), me=SimpleNamespace(name="Me"), step="PRECOMBAT_MAIN", opponents=[])
    plan = C.WinPlan(3, W.Route([W.Step("draw", "Thrasios, Triton Hero")]))
    plan.act, plan.colours, plan.over = act, list(colours), over
    ctx = SimpleNamespace(view=view, kind="choose_choice", memory=SimpleNamespace(**{C.WIN: plan}), p=lambda *_a: 1,
                          req=SimpleNamespace(message=message, legal=None), choices=[{"index": i, "description": c} for i, c in enumerate(choices)])
    player = SimpleNamespace(_csi_enters_deck=False, _csi_instant_deck=False, goldfish=False, deck_cards=(), commander_names=(), catalogue=None)
    got, why, _r = C.win_step(player, ctx, "choose_choice")
    return choices[int(got["choice"])] if got is not None else None


def top(*stack):
    return C.stack_top(SimpleNamespace(stack=list(stack)))


@pytest.mark.parametrize("message", [PICK, SELECT, TYPE])
@pytest.mark.parametrize("theirs", [IORETH, RHYSTIC])
def test_our_tap_over_their_ability_names_the_plans_colour(message, theirs):
    assert step(message, tap(), [theirs], top(theirs)) == "Blue"
    assert step(message, tap("G"), [theirs], top(theirs)) == "Green"


def test_the_payment_of_a_step_over_their_ability():
    assert step(SELECT, E.Act({}, "cast", W.Step("cast", "Sol Ring")), [IORETH], top(IORETH), colours=["R"]) == "Red"


@pytest.mark.parametrize("theirs", [IORETH, RHYSTIC])
def test_what_their_object_asks_is_not_the_plans(theirs):
    assert step(PICK, tap(), [theirs], None) is None                             # we passed since: it resolves
    assert step(PICK, tap(), [OURS, theirs], ()) is None                         # it came after our step
    assert step(PICK, tap(), [theirs, theirs], top(theirs)) is None              # another one like it
    assert step("Choose a color", tap(), [IORETH], top(IORETH)) is None          # its own question, not mana
    assert step(PICK, E.Act({}, "cast", W.Step("cast", "Sol Ring")), [theirs], top(theirs)) is None      # the plan has no colour to name


def test_a_priority_since_the_step_ends_its_claim():
    view = SimpleNamespace(turn=3, my_turn=False, stack=[IORETH], me=SimpleNamespace(name="Me"), step="UPKEEP", opponents=[])
    plan = C.WinPlan(3, W.Route([W.Step("draw", "Thrasios, Triton Hero")]))
    plan.act, plan.over = tap(), top(IORETH)
    ctx = SimpleNamespace(view=view, kind="priority", memory=SimpleNamespace(**{C.WIN: plan}), p=lambda *_a: 1, choices=[],
                          req=SimpleNamespace(message="Play instants and activated abilities", legal=None))
    player = SimpleNamespace(_csi_enters_deck=False, _csi_instant_deck=False, goldfish=False, deck_cards=(), commander_names=(), catalogue=None)
    C.win_step(player, ctx, "priority")
    assert plan.over is None


# ---- Kinnan's extra mana ------------------------------------------------------------------------------------------------

G, U = frozenset("G"), frozenset("U")
SIGNET = R.Source("s", "Simic Signet", "s", (G, U), cost=R.Cost((), 1), extra=True, artifact=True)


def extra(cost, message=TYPE, times=1, taps=((SIGNET, ""),), words=()):
    pay = R.Payment(list(words), ["s"], [], {"s"}, None, taps=list(taps))
    act = E.Act({}, "cast", W.Step("cast", "x", cost=cost, pay=pay))
    ctx = SimpleNamespace(req=SimpleNamespace(message=message), choices=[{"index": 0, "description": "Blue"}, {"index": 1, "description": "Green"}])
    colours = ["R"]
    got = [E.mana_colour(ctx, act, colours) for _ in range(times)]
    assert colours == ["R"]                                                      # the colours of the sources that ask stay theirs
    return [g and g[1] for g in got]


def test_the_extra_mana_is_the_colour_the_cost_lacks():
    assert extra("{U}{U}") == ["colour blue"] and extra("{G}{G}{U}") == ["colour green"]
    assert extra("{G}{G}{U}{U}", times=2) == ["colour green", "colour blue"]     # two sources, one each


def test_the_general_rule_chooses_when_the_cost_is_met():
    assert extra("{1}{U}") == [None] and extra("{G}{U}") == [None]
    assert extra("{U}{U}", words=("BLUE",)) == [None]
