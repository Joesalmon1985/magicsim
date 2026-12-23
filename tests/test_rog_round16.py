"""RogThras's lost mana, cards and draws of round 16's goldfish games, as rules: Earthcraft's {G}, a clone with nothing to copy, a creature
that returns nothing, an Aura that makes its cost again."""
from __future__ import annotations

from collections import Counter
from dataclasses import replace
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import rogthras as rog
from tests.test_rog_finishers import boards
from tests.test_rog_rounds import play
from tests.test_win_exec import CAT, perms


# ---- Earthcraft --------------------------------------------------------------------------------------------------------------

@pytest.fixture
def earth(monkeypatch):
    """An untapped Forest, Earthcraft, Rograkh, Thrasios and Sowing Mycospawn: {4}."""
    return boards("r16-fresh-04-61", monkeypatch)


def test_idle_creatures_pay_for_a_draw():
    (name, d), = play("r16-fresh-04-61")
    assert name == "Forest" and "Thrasios' draw" in d.rationale


def test_the_draw_is_paid_to_the_end(earth):
    """Forest, then a creature and Forest three times: the pool holds {4} and nobody is asked for more."""
    b, steps = earth, []
    for _ in range(9):
        s = rog.earth_dig(b)
        if s is None:
            break
        steps.append(s.kind)
        if s.kind == "float":
            b = replace(b, pool=b.pool + Counter("G"), taps={})
            tapped = {s.choice["id"].split(":")[1]: True}
        else:
            tapped = {s.targets[0]: False, s.targets[1]: True}
        ps = {i: replace(p, tapped=tapped.get(i, p.tapped)) for i, p in b.perms.items()}
        b = replace(b, perms=ps, bf={n: [ps[str(p.id)] for p in q] for n, q in b.bf.items()})
        if s.kind == "earth":
            b = replace(b, taps={s.targets[0]: earth.taps[s.targets[0]]})
    assert steps == ["float", "earth"] * 3 or steps == ["float", "earth", "float", "earth", "float", "earth", "float"]
    assert rog.pay(b, "{4}", creature_ability=True, by=rog.THRASIOS) is not None


@pytest.mark.parametrize("lost", ["Sowing Mycospawn", rog.EARTHCRAFT, "Forest"])
def test_a_mana_short_nothing_is_tapped(earth, lost):
    gone = {str(p.id) for p in earth.bf[lost]}
    b = replace(earth, bf={n: q for n, q in earth.bf.items() if n != lost}, perms={i: p for i, p in earth.perms.items() if i not in gone},
                taps={i: t for i, t in earth.taps.items() if i not in gone})
    assert rog.earth_dig(b) is None


# ---- clones ------------------------------------------------------------------------------------------------------------------

def test_a_clone_of_our_only_legend_waits():
    (name, d), = play("r16-seen-06-8")
    assert name not in rog.COPIERS, d.rationale


@pytest.mark.parametrize("ours, theirs, worth", [((rog.ROGRAKH,), (), False), ((), (), False), ((rog.ROGRAKH, rog.THRASIOS), (rog.ROGRAKH,), False),
                                                 ((rog.ROGRAKH, "Birds of Paradise"), (), True), ((rog.ROGRAKH,), (rog.THRASIOS,), True)])
def test_what_a_clone_may_copy(ours, theirs, worth):
    assert rog.copy_worth(perms(ours, "RogThras"), [SimpleNamespace(battlefield=perms(theirs, "Kinnan"))], CAT) == worth


# ---- a creature with nothing to return ---------------------------------------------------------------------------------------

def test_the_draw_comes_before_a_witness_that_returns_nothing():
    (name, d), = play("r16-seen-03-29")
    assert name == rog.THRASIOS, d.rationale


@pytest.mark.parametrize("card, returns", [(rog.WITNESS, True), ("Badgermole Cub", False), (rog.SNAP, False)])
def test_which_creatures_return_a_card(card, returns):
    assert bool(rog.RETURNS.search(" ".join(CAT.get(card)["rules"]).lower())) == returns


# ---- an Aura that makes its cost again ---------------------------------------------------------------------------------------

def test_wild_growth_goes_down_before_the_land_it_goes_on_is_spent():
    (name, d), = play("r16-fresh-05-12")
    assert name == "Wild Growth" and d.params["mana_plan"] == "p27", d.rationale       # Dryad Arbor pays, Minamo is still to tap


def test_wild_growth_waits_when_no_land_is_left_to_tap(monkeypatch):
    got = []
    monkeypatch.setattr(rog, "growth", lambda b, f=rog.growth: (got.append(b), f(b))[1])
    play("r16-fresh-05-12")
    b = got[0]
    assert rog.growth(b)[0] == "Wild Growth"
    one = {i: t for i, t in b.taps.items() if i == "p28"}
    assert rog.growth(replace(b, taps=one)) is None                                    # its own land would pay for it
    assert rog.growth(replace(b, locks={"noncreature_left": 1})) is None               # the turn's one noncreature spell


def test_gemstone_caverns_from_the_hand_makes_no_colour(earth):
    assert rog.land_colours(earth, "Gemstone Caverns") == {"C"}
    assert rog.land_colours(earth, "City of Brass") == set("WUBRG")


def test_the_aura_goes_on_the_land_left_untapped():
    """A basic already tapped would not make the {G} again this turn: the land the plan left untapped is the one."""
    lands = perms(("Forest", "Minamo, School at Water's Edge", "Dryad Arbor"), "RogThras")
    lands[0] = replace(lands[0], tapped=True)
    taps = {str(p.id): [] for p in lands if not p.tapped}
    assert rog.growth_host(lands, taps).name == "Minamo, School at Water's Edge"
    assert rog.growth_host(lands[:1], taps) is None


@pytest.mark.parametrize("planned, host", [(None, "Tropical Island"), ("Sokenzan, Crucible of Defiance", "Sokenzan, Crucible of Defiance")])
def test_the_prompt_takes_the_planned_land(monkeypatch, planned, host):
    aim = rog._aim

    def told(spec, ctx, mem):
        mem["grows"] = next((str(p.id) for p in ctx.view.me.battlefield if p.name == planned), None)
        return aim(spec, ctx, mem)
    monkeypatch.setattr(rog, "_aim", told)
    (name, d), = play("r15-ia-fresh-06-96")
    assert name == host, d.rationale
