"""The Breach + Grinding Station loop while an opponent's Rhystic Study asks {1} for each spell.

A loop of twenty-six casts dealt the Study's owner a card for nearly every one: the first {1} was paid with the Treasure that was Mox
Opal's third artifact, and from then on the loop made no mana at all. The recorded rows are one of our own games (no tax in it); an
opponent is given Rhystic Study here, and the graveyard Brain Freeze, where a test says so."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import bf_station as B
from commander_lab.agents.csi.model import FREEZE, LED, ORACLE, AState
from commander_lab.agents.csi.specialist import _cast_tax
from tests.test_bf_payoff import CAT, interactive

ROWS = json.loads((Path(__file__).parent / "fixtures" / "bf-tax.json").read_text(encoding="utf-8"))["loop"]
OPAL = B.OPAL


def pos(tax=1, tre=1, **kw):
    """The loop on Mox Opal with a Treasure: 79 cards left, two spells cast, Brain Freeze in the graveyard."""
    d = dict(size=79, lib=frozenset({ORACLE, LED, B.PETAL, B.RING, B.VAULT, B.SIGNET, B.CHROME, B.STONE}),
             grave=frozenset({FREEZE}) if tax else frozenset(), fuel=9 if tax else 10, hand=frozenset(), spare=2, field={OPAL: False},
             others=1, tax=tax, storm=2 if tax else 0, tre=tre if tax else 0, u=0 if tax else 1)
    return B.Pos(**{**d, **kw})


def played(p, seed):
    """The policy over one order of the library: won, casts, taxes not paid."""
    _, order = B._order(sorted(p.lib), 0, p.size, seed)
    top = casts = unpaid = 0
    while True:
        st = B.step(p)
        if st is None:
            return False, casts, unpaid
        how, a = st
        if how == "oracle":
            return True, casts + 1, unpaid
        n = min(3 * (p.storm + 1), p.size) if how == "freeze" else min(3, p.size)
        milled = {x for x in p.lib if top <= order[x] < top + n}
        if how == "mill":
            p, top = B._mill(p, a, milled, n), top + n
        elif how in ("tap", "crack"):
            p = B._use(p, a)
        else:
            q = B._froze(p, milled, n) if how == "freeze" else B._enter(p, a)
            cost = 2 if how == "freeze" else B.ARTS[a][0]
            casts += 1
            unpaid += p.u + p.c + p.tre - q.u - q.c - q.tre == cost
            top += n if how == "freeze" else 0
            p = q


def test_the_loop_wins_as_surely_with_half_the_casts_and_pays_for_most():
    assert B._chance(pos(0).key(), ()) == B._chance(pos().key(), ()) == 1.0
    plain, taxed = [[played(pos(t), i * 7919 + 5) for i in range(20)] for t in (0, 1)]
    assert all(w for w, _, _ in plain + taxed)
    assert min(c for _, c, _ in plain) >= 26 and max(c for _, c, _ in taxed) <= 17
    assert max(u for _, _, u in taxed) <= 6


def test_without_the_third_artifact_mox_opal_pays_nothing():
    """The Treasure spent: the loop's casts are nearly all unpaid, which is what the recorded loop did."""
    kept, spent = played(pos(), 5), played(pos(tre=0, others=0), 5)
    assert spent[2] > kept[2] + 5


def state(**kw):
    s = AState(hand=(), battlefield=frozenset({"Underworld Breach", "Grinding Station"}), sources=(), breach=True, main=True)
    return B.replace(s, **{**dict(graveyard=frozenset({ORACLE, FREEZE, "Tundra", "Plateau", "Scrubland", "Silence"}), artifacts=3,
                                  library=frozenset({LED, B.PETAL, "Swan Song"}), library_size=40, storm=9), **kw})


def treasure():
    from commander_lab.agents.csi.model import ANY, Src
    return (Src(B.TREASURE, ANY),)


def test_a_tax_is_paid_from_the_pool_and_never_with_the_treasure():
    assert not B.pay_tax(state(sources=treasure()), OPAL, 1)
    assert B.pay_tax(state(sources=treasure(), pool=(("U", 4),)), OPAL, 1)
    assert not B.pay_tax(state(sources=treasure(), pool=(("U", 1), )), OPAL, 4)      # Mystic Remora's {4}


def test_the_tax_is_read_from_the_card_and_goldfish_has_none():
    ctx = NS(catalogue=CAT, view=NS(opponents=[NS(alive=True, battlefield=[NS(name="Rhystic Study"), NS(name="Smothering Tithe")])]))
    assert _cast_tax(ctx) == 1
    ctx.view.opponents[0].alive = False
    assert _cast_tax(ctx) == 0
    ctx.view.opponents[0].alive, ctx.csi_goldfish = True, True
    assert _cast_tax(ctx) == 0


def with_study(row, freeze=False):
    r = copy.deepcopy(row)
    board = r["observation"]["board"]
    opp = next(p for p in board if not p["is_you"])
    opp["battlefield"] = [*opp["battlefield"], {**copy.deepcopy(opp["battlefield"][0]), "name": "Rhystic Study", "id": "p9001"}]
    if freeze:
        me = next(p for p in board if p["is_you"])
        me["graveyard"] = [*me["graveyard"], {**copy.deepcopy(me["graveyard"][0]), "name": FREEZE, "id": "p9002"}]
        r["legal"]["choices"] = [*r["legal"]["choices"], {"name": FREEZE, "action": "activate", "id": "p9002", "index": 90,
                                                          "playable_abilities": ["Cast Brain Freeze with Escape"]}]
    return r


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def test_recorded_loop_goes_on_as_before_without_a_tax():
    assert interactive(ROWS)[0] == LED


def test_recorded_loop_ends_with_brain_freeze_under_a_tax():
    """36 cards left and nine blue mana: after a few casts three Brain Freezes running mill them all, at once they do not."""
    mill, escape = with_study(ROWS[0]), with_study(ROWS[1], freeze=True)
    me = next(p for p in escape["observation"]["board"] if p["is_you"])
    me["graveyard"] = [c for c in me["graveyard"] if c["name"] != B.CHROME]
    assert interactive([mill, escape])[0] == LED
    got, d, _ = interactive([mill, escape] * 4)
    assert got == FREEZE and "Brain Freeze" in d.rationale, d.rationale
    untaxed = copy.deepcopy(escape)
    for p in untaxed["observation"]["board"]:
        p["battlefield"] = [c for c in p["battlefield"] if c["name"] != "Rhystic Study"]
    assert interactive([ROWS[0], untaxed] * 4)[0] == LED
