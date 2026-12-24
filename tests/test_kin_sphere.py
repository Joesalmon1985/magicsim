"""Damping Sphere in the win search: each spell of ours costs {1} more for every other we cast this turn, and a land that would make two
or more mana makes {C} (rules texts read by spelltax; tr-r16 ia-seen-05 had one in play for the whole game)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import resources as R
from commander_lab.agents.csi import win_exec, win_search as W
from tests.test_win_exec import BASALT, CAT, ENGINE, FINALE, KINNAN, PROPHET, board, context, perms

SPHERE = "Damping Sphere"
HORROR = "Hullbreaker Horror"


def reread(p, my_turn=True):
    p.hate = W.read_hate(SimpleNamespace(me=SimpleNamespace(battlefield=p.bf), opponents=p.opps, my_turn=my_turn))
    return p


def lands(n):
    return ("Forest", "Island", "Breeding Pool", "Tropical Island", "Yavimaya Coast", "Command Tower", "City of Brass", "Mana Confluence")[:n]


# ---- the reading ----------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("ours", [False, True])
def test_the_price_grows_with_our_casts_whoever_has_the_sphere(ours):
    p = board(ENGINE + ((SPHERE,) if ours else ()), theirs=() if ours else (SPHERE,))
    assert (p.hate.per_spell, p.hate.spell_tax, p.hate.unknown) == (1, 0, "")
    p.casts_now = 0
    assert W.cost_of(p, "Sol Ring") == "{1}"
    p.casts_now = 2
    assert W.cost_of(p, "Sol Ring") == "{2}{1}" and W.cost_of(p, "Sol Ring", 1) == "{3}{1}"


def test_defense_grid_asks_only_off_our_turn():
    p = board(ENGINE, theirs=("Defense Grid",))
    assert reread(p, True).hate.spell_tax == 0 and reread(p, False).hate.spell_tax == 3


def test_thalia_of_our_own_taxes_us_too():
    taxed = ["Noncreature spells cost {1} more to cast."]
    p = board(ENGINE)
    p.bf[0].rules = list(p.bf[0].rules) + taxed
    assert reread(p).hate.noncreature_tax == 1
    p.bf[0].rules = p.bf[0].rules[:-1] + ["Noncreature spells your opponents cast cost {1} more to cast."]
    assert reread(p).hate.noncreature_tax == 0


# ---- along a line ---------------------------------------------------------------------------------------------------------------

def least(theirs, casts=0):
    """The lands with which Kinnan from the command zone and Basalt Monolith from hand still win through Prophet of Distortion."""
    for n in range(1, 9):
        p = board((PROPHET,) + lands(n), (BASALT,), theirs=theirs, land_drop=False)
        p.casts_now = casts
        if W.prove(p) is not None:
            return n


def test_the_second_spell_of_a_line_is_dearer():
    free = least(())
    assert free is not None and least((SPHERE,)) == free + 1 and least((SPHERE,), casts=1) == free + 3
    assert least((), casts=1) == free


def test_the_finisher_is_priced_after_the_attackers_before_it():
    price = []
    for theirs in ((SPHERE,), ()):
        p = board(ENGINE + ("Mana Confluence", "City of Brass", "Llanowar Elves"), (FINALE, "Birds of Paradise"), theirs=theirs, lib=[])
        p.inf, p.net, p.casts_now, p.rock = True, 1, 0, next(str(q.id) for q in p.bf if q.name == BASALT)
        got = W.finish(p)
        assert got is not None and [s.kind for s in got[0]] == ["cast", "finish"]
        price.append(R.parse(got[0][-1].cost).total - R.parse(CAT.get(FINALE)["mana_cost"]).total)
    assert price == [1, 0]


def test_no_loop_of_casts_goes_round():
    bf = (HORROR, KINNAN, "Sol Ring") + lands(3)
    assert W.bounce_pair(board(bf, ("Mana Vault",))) is not None
    q = board(bf, ("Mana Vault",), theirs=(SPHERE,))
    assert W.bounce_pair(q) is None and W.rock_loop(q) is None


def test_a_counter_cast_in_between_makes_the_step_dearer():
    p = board(ENGINE, (PROPHET,), theirs=(SPHERE,))
    p.casts_now = 1
    st = W.Step("cast", PROPHET, cost=W.cost_of(p, PROPHET))
    p.casts_now = 2
    assert W.as_of_now(p, st).cost == W.cost_of(p, PROPHET) == "{2}" + CAT.get(PROPHET)["mana_cost"]
    q = board(ENGINE, (PROPHET,))
    assert W.as_of_now(q, st) is st


def test_the_plan_is_carried_out_at_the_live_price():
    p = board(ENGINE, (PROPHET,), theirs=(SPHERE,))
    p.casts_now = 0
    r = W.prove(p)
    assert r is not None
    p.casts_now = 3
    act, why = win_exec._next_action(context(p), p, r)
    assert act is not None, why


# ---- the lands ------------------------------------------------------------------------------------------------------------------

def made(p, name):
    return [s.units for s in p.sources() if s.name == name]


def test_a_land_that_makes_two_makes_one_colourless():
    names = ("Ancient Tomb", "Gaea's Cradle", "Forest", "Sol Ring", "Llanowar Elves", "Birds of Paradise")
    p, q = board(names, theirs=(SPHERE,)), board(names)
    for n in ("Ancient Tomb", "Gaea's Cradle"):
        assert made(p, n) == [(R.COLOURLESS,)] and len(made(q, n)[0]) == 2
    for n in ("Forest", "Sol Ring", "Llanowar Elves"):
        assert made(p, n) == made(q, n)


def test_a_multiplied_land_makes_one_colourless():
    p = board(("Nyxbloom Ancient", "Forest", "Sol Ring"), theirs=(SPHERE,))
    assert made(p, "Forest") == [(R.COLOURLESS,)] and len(made(p, "Sol Ring")[0]) == 6


def test_the_sphere_gone_the_lands_are_read_again():
    p = board(("Ancient Tomb",), theirs=(SPHERE,))
    assert len(made(p, "Ancient Tomb")[0]) == 1
    q = p.copy()
    q.opps, q._src = tuple(SimpleNamespace(**{**vars(o), "battlefield": []}) for o in q.opps), None
    assert len(made(q, "Ancient Tomb")[0]) == 2
