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


@pytest.mark.parametrize("ability, action, n", [("Harmonize {X}{G}{G}{G}{G}...", "activate", 1), ("Flashback {4}{W}...", "activate", 1),
                                                ("{T}: Add {G}.", "activate", 0), ("Channel - {1}{G}", "activate", 0), ("", "cast", 1)])
def test_a_cast_from_the_graveyard_is_a_cast(ability, action, n):
    from commander_lab.agents.csi.player import _casts
    assert _casts({"action": action, "playable_abilities": [ability] if ability else None}) == bool(n)


def test_a_harmonized_spell_is_counted_once(monkeypatch):
    from commander_lab.agents.csi.player import CsiPlayer
    counted, count = [], CsiPlayer._count_cast
    monkeypatch.setattr(CsiPlayer, "_count_cast", lambda self, ctx, name: (count(self, ctx, name), counted.append(
        (name, self.memory.csi_casts[1], self.memory.csi_noncreature[1])))[0])
    play("r15-seen-06-228-249", "csi-001-basic")
    assert counted[0] == ("Nature's Rhythm", 1, 1) and [c[0] for c in counted].count("Nature's Rhythm") == 1


TOWN = "This Town Ain't Big Enough"


def test_a_spell_cheaper_at_ours_is_aimed_at_ours_when_the_rest_is_out_of_reach():
    got = play("r15-seen-04-188", "csi-001-basic")
    # the cast itself had no purpose ("ramp"): validate.py refuses it, and a creature is developed; the target is what this row is about
    assert got[0][0] != TOWN and got[1][0] == rog.ROGRAKH
    assert "{1}{U} instead of {4}{U}" in got[1][1].rationale


@pytest.mark.parametrize("full, less, aimed", [(True, True, False), (False, True, True), (False, False, False)])
def test_ours_is_a_target_only_for_the_cheaper_cost(monkeypatch, full, less, aimed):
    monkeypatch.setattr(rog, "_payable", lambda ctx, b, cost, card, payer=None: less if cost == "{1}{U}" else full)
    name, d = play("r15-seen-04-188", "csi-001-basic")[1]
    assert (name == rog.ROGRAKH and "instead of" in d.rationale) == aimed


def test_it_is_not_cast_when_neither_cost_is_paid(monkeypatch):
    monkeypatch.setattr(rog, "_payable", lambda ctx, b, cost, card, payer=None: False)
    assert play("r15-seen-04-188", "csi-001-basic")[0][0] != TOWN


def test_the_cheaper_cost_is_read_from_the_card():
    ctx = SimpleNamespace(catalogue=CAT)
    assert rog.own_target_cost(ctx, TOWN) == ("{4}{U}", "{1}{U}")
    assert rog.own_target_cost(ctx, rog.SNAP) == ("", "")
