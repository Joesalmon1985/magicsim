"""RogThras's whole-turn set-up search (csi/rog_setup.py) on boards and on round 10's recorded decisions."""
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import resources as R
from commander_lab.agents.csi import rog_setup as S
from commander_lab.agents.csi import rogthras as rog
from tests import test_win_exec as T
from tests.test_tr_r10_fixes import play

LIB = T.deck("rogthras")
THR, ROG = "Thrasios, Triton Hero", "Rograkh, Son of Rohgahh"


def position(bf, hand=(), tapped=(), sick=(), gy=(), land_drop=False):
    p = T.board(bf, hand, tapped, gy=gy, land_drop=land_drop, lib=LIB)
    p.command = {n: c for n, c in ((THR, "{G}{U}"), (ROG, "{0}")) if n not in bf}
    p.lib = frozenset(p.lib) - {THR, ROG}
    for q in p.bf:
        q.summoning_sick = q.name in sick
        if "Squirrel" in q.name:
            q.is_creature, q.subtypes = True, {"Squirrel"}
    S._grant(p)
    return p


def base(p):
    return rog.Board(bf={}, hand={}, gy=set(), command=set(), library=set(), library_size=90, creatures=0, squirrels=0,
                     pool=p.pool, taps={}, perms={}, lives=[40] * 3, blockers=[0] * 3, land_drop=p.land_drop, haste_all=False,
                     ability_haste=False, budget=400, choices=[], catalogue=T.CAT)


GIRL_BOARD = [THR, "Shang-Chi, Master of Kung Fu", "Enduring Vitality", rog.GIRL, "Squirrel Token"]


@pytest.mark.parametrize("extra,each", [([], 1), (["Kinnan, Bonder Prodigy"], 2), (["Badgermole Cub"], 2)])
def test_a_squirrel_makes_what_the_board_makes_of_it(extra, each):
    p = position(GIRL_BOARD + extra)
    b = S.board_of(p, base(p))
    assert rog.token_yield(b) == each
    crew = next(s for s in p.sources() if s.name == "Squirrel Token")
    assert crew.amount == each


def test_cubs_mana_is_for_creatures_only():
    p = position(["Badgermole Cub", "Forest", "Birds of Paradise"])
    assert {s.name: s.amount for s in p.sources()} == {"Forest": 1, "Birds of Paradise": 2}


def test_earthcraft_needs_a_forest_and_no_haste():
    names = [THR, rog.GIRL, "Earthcraft", "Squirrel Token", "Squirrel Token", "Birds of Paradise"]
    for land, ok in (("Forest", True), ("Island", False)):
        p = position(names + [land], sick=[rog.GIRL, "Squirrel Token"])
        assert (S.live(p, base(p)) == "squirrel_vitality_shangchi") is ok


def test_no_engine_is_called_running_without_mana_to_start_it():
    p = position(GIRL_BOARD, tapped=GIRL_BOARD)
    assert S.live(p, base(p)) == ""


def test_the_engine_needs_something_to_spend_on():
    p = position([n for n in GIRL_BOARD if n != THR] + ["Forest", "Taiga", "Birds of Paradise"])
    assert S.live(p, base(p))
    p.command = {}
    assert S.live(p, base(p)) == ""


def test_what_crop_rotation_gives_up_was_tapped_first():
    p = position([THR, ROG, "Oboro Breezecaller", "Talon Gates of Madara", "Island", "Forest", "Birds of Paradise", "Fyndhorn Elves"],
                 ["Crop Rotation"])
    got = [(m, q) for m, q in S.moves(p) if m.kind == "tutor"]
    land = {x.name: str(x.id) for x in p.bf}
    assert got and all(land[m.give] in m.pay.used for m, _q in got)


def test_no_plan_is_offered_where_nothing_assembles():
    p = position([THR, "Forest", "Island"], ["Swan Song", "Mental Misstep"], land_drop=True)
    moves, line, _n = S.solve(p, base(p))
    assert moves == [] and line == ""


@pytest.mark.parametrize("key,line,first", [
    ("seen-03:69", "squirrel_vitality_shangchi", "Nature's Rhythm"), ("fresh-04:143", "squirrel_vitality_shangchi", "Earthcraft"),
    ("seen-06:60", "witness_snap_cradle", "Sokenzan, Crucible of Defiance"), ("fresh-07:93", "oboro_talon_cradle", "Crop Rotation")])
def test_round_10s_missed_turns_are_found(key, line, first):
    d, name, _who = play("RogThras " + key)
    assert name == first and f"set-up for {line}" in d.rationale, d.rationale


def test_a_turn_without_an_engine_is_left_to_the_planner():
    d, _name, _who = play("RogThras fresh-11:64")
    assert "set-up" not in d.rationale


@pytest.mark.parametrize("now, then", [((0, 0), (1, 1)), ((99, 0), (99, 1)), ((99, 99), (99, 99))])
def test_a_spell_cast_this_turn_does_not_count_against_the_next(now, then):
    """Under Rule of Law or Deafening Silence the next turn allows its one spell again; without them there is no limit."""
    p = S.SetupPos.of(position([THR, "Forest"]))
    p.hate = S.replace(p.hate, spells_left=now[0], noncreature_left=now[1])
    q = S.next_turn(p, p)
    assert (q.hate.spells_left, q.hate.noncreature_left) == then
