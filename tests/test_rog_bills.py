"""RogThras: what is started can be finished. Each bill of a loop, a spell's limit and a cheaper cost checked before the first step."""
from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import rogthras as rog
from tests.test_rog_finishers import boards
from tests.test_rog_rounds import ROWS, play
from tests.test_win_exec import CAT


@pytest.fixture
def both_held(monkeypatch):
    """tr-r15 ia-fresh-02 row 115: Eternal Witness and Snap in hand, three mana from Otawara and Lotus Petal, Cradle tapped."""
    return boards("r15-fresh-02-115", monkeypatch)


def witness(b):
    return next(e for e in rog.engines(b) if e.id == "witness_snap_cradle")


def test_snap_goes_first_when_witness_would_leave_it_unpaid():
    """Snap on Rograkh untaps Gaea's Cradle and Otawara; Witness then returns it and the loop runs."""
    (name, d), = play("r15-fresh-02-115", "csi-001-basic")
    assert name == "Snap" and "giving Rograkh" in d.rationale


def test_the_loop_from_the_hand_needs_both_bills(both_held):
    b = both_held
    assert not witness(b).ready and "unpaid" in witness(b).why
    assert witness(replace(b, pool=type(b.pool)(G=3))).ready                                       # both can be paid
    assert not witness(replace(b, pool=type(b.pool)(G=1))).ready                                   # one mana short


def test_a_loop_under_way_is_not_asked_again(both_held):
    """Snap in the graveyard, or Witness in play: as before."""
    b = both_held
    assert witness(replace(b, hand=set(b.hand) - {rog.SNAP}, gy=set(b.gy) | {rog.SNAP})).ready


def test_a_harmonized_spell_is_deafening_silences_one():
    """Nature's Rhythm was cast from the graveyard: no mana floats for a Chord of Calling that may not be cast this turn."""
    got = play("r15-seen-06-228-249", "csi-001-basic")
    assert got[0][0] == "Nature's Rhythm" and "harmonize" in got[0][1].rationale
    assert "Chord of Calling" not in got[1][1].rationale, got[1][1].rationale


def test_without_it_chord_is_still_to_be_cast(monkeypatch):
    monkeypatch.setitem(ROWS, "r15-seen-06-249", ROWS["r15-seen-06-228-249"][1:])
    (_n, d), = play("r15-seen-06-249", "csi-001-basic")
    assert "Chord of Calling" in d.rationale


@pytest.mark.parametrize("name, noncreature", [("Nature's Rhythm", 1), (rog.WITNESS, 0)])
def test_the_count_is_the_turns(name, noncreature):
    ctx = SimpleNamespace(catalogue=CAT, view=SimpleNamespace(turn=4), memory=SimpleNamespace(csi_casts=(3, 5)))
    rog.count_spell(ctx, name)
    assert ctx.memory.csi_casts == (4, 1) and getattr(ctx.memory, "csi_noncreature", (4, 0)) == (4, noncreature)
