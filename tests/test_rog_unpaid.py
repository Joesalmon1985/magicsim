"""What no payment covers is not started (round 13: five casts the engine undid), and a clone that copies what the mana spent on it
reaches is planned with that mana."""
from __future__ import annotations

import copy

import pytest

from commander_lab.agents.csi import win_search as W
from tests import test_rog_rounds as rounds
from tests.test_win_exec import board

BIRD, IMAGE = "Mockingbird", "Phantasmal Image"
SELVALA, NYX, DORK, TRAMPLER = "Selvala, Heart of the Wilds", "Nyxbloom Ancient", "Llanowar Elves", "Quartzwood Crasher"


def chosen(key, monkeypatch, untap=()):
    """The card the recorded decision now takes, with the named permanents of ours untapped."""
    rows = copy.deepcopy(rounds.ROWS[key])
    left = list(untap)
    for p in next(b for b in rows[0]["observation"]["board"] if b.get("is_you"))["battlefield"]:
        if p["name"] in left and p.get("tapped"):
            left.remove(p["name"])
            p["tapped"] = False
    assert not left
    monkeypatch.setitem(rounds.ROWS, key, rows)
    name, d = rounds.play(key)[0]
    return "his own mana" if str(d.params.get("choice")).startswith("mana:") else name          # floated first: no start of the ability


@pytest.mark.parametrize("key, card, more", [
    ("r13b-fresh-03-134", "Thrasios, Triton Hero", ("Emergence Zone",)),        # {2} with Training Grounds: City of Brass, and never Thrasios
    ("r13b-seen-03-63", "Vibrance", ("Forest", "Sokenzan, Crucible of Defiance")),      # Shang-Chi's two are for abilities; evoke asks two
    ("r13b-fresh-01-16", "Elvish Spirit Guide", ("Tropical Island",)),          # Sol Ring and Mox Amber's red make no green
])
def test_what_nothing_pays_is_not_started_and_one_source_more_starts_it(key, card, more, monkeypatch):
    assert chosen(key, monkeypatch) != card
    assert chosen(key, monkeypatch, more) == card


def test_a_card_its_mana_can_cycle_is_left_alone(monkeypatch):
    """No blue for Cloud of Faeries; Forest and Mox Amber's red cycle it."""
    assert chosen("r11-seen-03-14", monkeypatch) == "Cloud of Faeries"


def cast(p, name=BIRD):
    return [(st, q) for st, q in W._permanent(p, name)]


@pytest.mark.parametrize("islands, copies", [(3, None), (4, NYX)])
def test_the_copy_is_what_the_mana_reaches(islands, copies):
    """Nyxbloom Ancient has mana value seven: {X}{U} asks X = 6."""
    p = board(("Island",) * islands + ("Sol Ring",) + ("Forest",), hand=(BIRD,), theirs=(NYX,))
    got = cast(p)
    assert got and all((st.picks[:1] or (None,)) == (copies,) for st, _q in got)
    assert all(st.x == (6 if copies else 0) and q.bf[-1].name == (copies or BIRD) for st, q in got)


def test_another_clone_copies_whatever_it_cost():
    p = board(("Island", "Island"), hand=(IMAGE,), theirs=(NYX,))
    assert [(st.x, st.picks) for st, _q in cast(p, IMAGE)][0] == (0, (NYX,))


def test_a_tax_is_mana_spent():
    p = board(("Island",) * 3, hand=(BIRD,), theirs=(SELVALA,))
    assert W.copy_x(p, BIRD, p.opps[0].battlefield[0]) == 2
    p.hate.spell_tax = 1
    assert W.copy_x(p, BIRD, p.opps[0].battlefield[0]) == 1


def test_put_into_play_it_copies_nothing_that_costs():
    p = board((DORK,), hand=(BIRD,))
    assert W._entered(p.copy(), BIRD).name == BIRD
    assert W._entered(p.copy(), IMAGE).name == DORK


@pytest.mark.parametrize("islands, ok", [(2, False), (3, True)])
def test_a_wanted_role_is_copied_only_when_paid_for(islands, ok):
    p = board(("Island",) * islands, hand=(BIRD,), theirs=(SELVALA,))
    got = W._copies(p, set(), colours=True)
    assert bool(got) == ok and all(st.x == 2 and q.bf[-1].name == SELVALA for st, q in got)


@pytest.mark.parametrize("islands, ok", [(4, False), (5, True)])
def test_the_added_attacker_is_paid_for_what_it_copies(islands, ok):
    p = board(("Island",) * islands + (TRAMPLER,), hand=(BIRD,))
    got = W._next_body(p, "trample", [b for b in p.bf if b.name == TRAMPLER])
    assert (got is not None) == ok
    if ok:
        assert got[0].x == 4 and got[1].name == TRAMPLER
        assert W._affordable(board(("Island",) * 5, hand=(BIRD,)), [got]) and W._affordable(board(("Island",) * 4, hand=(BIRD,)), [got]) is None
