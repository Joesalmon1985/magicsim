"""Deafening Silence costs the turn's one noncreature spell, not mana (csi/interact/locks.py)."""

from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi.interact.locks import one_a_turn
from commander_lab.agents.generalist.core import Recommendation
from tests.test_aim import CAT, KINNAN, LANDS, position

MINE = [KINNAN, *LANDS[:3], "Birds of Paradise"]


def pos(board, hand, goldfish=False, mine=MINE):
    part, ctx = position({"Sisay": board}, kind="priority", hand=[(h, "cast") for h in hand], mine=mine, goldfish=goldfish)
    ctx.view.active_player, ctx.view.stack = ctx.view.me.name, []
    ctx.view.hand = [NS(name=h) for h in hand]
    return part, ctx


def held(part, ctx):
    return [c["name"] for c in ctx.choices for r in part.one_spell(ctx) if r.action["choice"] == c["id"]]


def test_the_one_spell_is_the_one_that_wins():
    assert held(*pos(["Deafening Silence"], ["Basalt Monolith", "Simic Signet", "Llanowar Elves"])) == ["Simic Signet"]     # creatures are free of it


@pytest.mark.parametrize("board, hand, goldfish", [
    ([], ["Basalt Monolith", "Simic Signet"], False), (["Rhystic Study"], ["Basalt Monolith", "Simic Signet"], False),
    (["Deafening Silence"], ["Simic Signet"], False), (["Deafening Silence"], ["Basalt Monolith", "Simic Signet"], True)])
def test_no_lock_no_choice_or_a_goldfish_game_holds_nothing(board, hand, goldfish):
    assert held(*pos(board, hand, goldfish)) == []


def test_on_another_players_turn_it_is_their_place():
    part, ctx = pos(["Deafening Silence"], ["Basalt Monolith", "Simic Signet"])
    ctx.view.active_player = "Sisay"
    ctx.view.me.is_active = False
    assert held(part, ctx) == []


@pytest.mark.parametrize("card, dropped", [("Deafening Silence", True), ("Rhystic Study", False)])
def test_the_false_tax_is_left_out_and_a_true_one_kept(card, dropped):
    part, ctx = pos(["Deafening Silence", "Rhystic Study"], ["Simic Signet"])
    r = Recommendation({"choice": "p90"}, -3.0, "cannot pay the {1} tax", "staple", features={"restricted_by": card})
    assert (part.misread(ctx, [r]) == [r]) is dropped
    assert one_a_turn(ctx.view) == "Deafening Silence" and CAT.get(card)


def running(part, ctx, stack=(), recs=(), active=True):
    """What the lock keeps while RogThras's line runs, with these opposing spells (name, target of ours) on the stack."""
    ctx.memory.__dict__["rog_lines"] = {"active": active, "step": {"kind": "squirrel"}}
    ctx.view.stack = [{"name": n, "controller": "Sisay", "id": f"s{i}", "targets": t} for i, (n, t) in enumerate(stack)]
    return [c["name"] for c in ctx.choices for r in part.one_spell(ctx, list(recs)) if r.action["choice"] == c["id"]]


def test_a_running_line_keeps_the_place_from_an_answer():
    board = ["Deafening Silence"]
    assert running(*pos(board, ["Swan Song"])) == ["Swan Song"]                                   # nothing to answer, nothing else castable
    assert running(*pos(board, ["Swan Song"]), stack=[("Rhystic Study", [])]) == ["Swan Song"]     # a good spell, but no win
    assert running(*pos(board, ["Swan Song"]), stack=[("Rhystic Study", [])], active=False) == []  # no line: the clock decides
    assert running(*pos(["Rhystic Study"], ["Swan Song"]), stack=[("Rhystic Study", [])]) == []    # no lock


def test_an_answer_takes_the_place_to_save_the_line_or_to_stop_a_win():
    part, ctx = pos(["Deafening Silence"], ["Swan Song"])
    mine = next(p for p in ctx.view.me.battlefield if p.name == KINNAN)
    assert running(part, ctx, stack=[("Swords to Plowshares", [{"id": str(mine.id), "name": KINNAN}])]) == []
    ctx.memory.__dict__["csi_defend"] = (ctx.view.turn, KINNAN, {}, [])
    assert running(part, ctx, stack=[("Rhystic Study", [])]) == []


def test_an_answer_takes_the_place_when_the_spell_wins_as_it_resolves():
    wins = [("Demonic Consultation", [])]
    assert running(*pos(["Deafening Silence", "Thassa's Oracle"], ["Swan Song"]), stack=wins) == []
    assert running(*pos(["Deafening Silence"], ["Swan Song"]), stack=[("Demonic Tutor", [])]) == ["Swan Song"]


def test_the_lines_own_step_is_not_held():
    part, ctx = pos(["Deafening Silence"], ["Finale of Devastation", "Swan Song"])
    step = Recommendation({"choice": ctx.choices[0]["id"]}, 500.0, "rog lines: Finale", "csi", features={"csi_level": 3})
    assert running(part, ctx, recs=[step]) == ["Swan Song"]
