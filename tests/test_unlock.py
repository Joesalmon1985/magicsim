"""An answer in hand takes away the permanent that forbids the line, and the win is proved on what is left (csi/unlock.py). One description of the
step serves the four planners: the recorded shape of each deck, and beside it the boards where the old answer, no win, must stay."""
from __future__ import annotations

import copy
import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import forced_tactics as F  # noqa: E402

from commander_lab.agents.csi import rogthras, unlock  # noqa: E402

CASES = {c["id"][:6]: c for d in ("kinnan", "sisay", "rogthras", "hashaton") for c in F.load(d)}


def ask(name, theirs=(), tapped=()):
    """(whether the deck's own planner wins, what the referee says of its steps) with more on the other side, or less mana on ours."""
    case = copy.deepcopy(CASES[name])
    seat = case["seat"]
    other = next(k for k in case["position"] if k != seat)
    case["position"][other]["battlefield"] += list(theirs)
    case["position"][seat]["tapped"] = list(tapped)
    if name[:2] in ("kn", "si"):
        got = F.routed(case, F.view_of(case)[2])
        return got.done, F.referee_route(case, got) if got.done else ""
    got = F.planned(case)[0]
    return got.done, F.referee_planned(case, got) if got.done else ""


@pytest.mark.parametrize("name, theirs", [
    ("kn-w04", ()), ("si-w03", ()), ("ha-w05", ()), ("rt-w10", ()), ("rt-w04", ()),
    ("kn-w04", ("Spellskite",)), ("si-w03", ("Spellskite",)), ("rt-w04", ("Spellskite", "Cursed Totem")),       # the lock itself switches the shield off
])
def test_the_lock_goes_and_the_win_follows(name, theirs):
    assert ask(name, theirs) == (True, "")


@pytest.mark.parametrize("name, theirs, tapped", [
    ("kn-w04", (), ("Island", "Tropical Island")), ("si-w03", (), ("Bayou", "Underground Sea")), ("ha-w05", (), ("Watery Grave",)),
    ("rt-w10", (), ("Tropical Island", "Talon Gates of Madara")),               # the answer is not paid, or the win after it
    ("rt-w04", ("Spellskite",), ()),                                            # Boseiju's ability is turned on Spellskite
    ("si-w03", ("Cursed Totem",), ()),                                          # a second lock stays
])
def test_no_win_where_the_mana_is_short_or_the_answer_can_be_stopped(name, theirs, tapped):
    assert ask(name, theirs, tapped)[0] is False


def reached(change=None, beside=None):
    """What reaches the Ouphe of kn-w04, the Ouphe changed or a permanent put beside it."""
    pos = F.view_of(CASES["kn-w04"])[2]
    owner = next(o for o in pos.opps if o.battlefield)
    ouphe = owner.battlefield[0]
    board = [change(ouphe) if change else ouphe] + ([beside(ouphe)] if beside else [])
    opps = [replace(o, battlefield=board) if o is owner else o for o in pos.opps]
    return [w.card for w in unlock.ways(pos.hand, pos.card, pos.bf, opps)]


def shield(*rules, **more):
    return lambda p: replace(p, id="shield", name="Shield", card=None, keywords=[], rules=list(rules), is_creature=False, **more)


def test_what_protects_the_lock_is_read_from_the_cards():
    assert reached() == ["Into the Flood Maw"]
    assert reached(lambda p: replace(p, keywords=["hexproof"])) == []
    assert reached(lambda p: replace(p, rules=[*p.rules, "Ward {2}"])) == []
    # an artifact's ability is off under Collector Ouphe, an enchantment's is not
    save = "{1}: Target creature gains hexproof until end of turn."
    assert reached(beside=shield(save)) == []
    assert reached(beside=shield("{T}: Add {G}.")) == ["Into the Flood Maw"]
    assert reached(beside=shield("{T}: Counter target spell.")) == []
    assert reached(beside=shield("{T}: Counter target spell.", tapped=True)) == ["Into the Flood Maw"]


def test_a_lock_with_flash_that_is_only_bounced_comes_back_while_its_owner_has_the_mana():
    """Into the Flood Maw at a Collector Ouphe that could be cast again at once: the lines behind it are no proved win."""
    land = lambda tapped: lambda p: replace(p, id="land", name="Forest", card=None, keywords=[], rules=["{T}: Add {G}."], is_creature=False, is_land=True, tapped=tapped)     # noqa: E731
    flash = lambda price: lambda p: replace(p, rules=["Flash", *p.rules], card={**(p.card or {}), "mana_value": price})     # noqa: E731
    assert reached(flash(1), land(False)) == []
    assert reached(flash(1), land(True)) == ["Into the Flood Maw"]              # nothing pays for it
    assert reached(flash(2), land(False)) == ["Into the Flood Maw"]
    assert reached(None, land(False)) == ["Into the Flood Maw"]                 # without flash it waits for its owner's turn


def test_a_channel_is_no_spell_and_makes_the_finisher_castable(monkeypatch):
    """Deafening Silence's one spell is spent: Boseiju takes it away, and Finale is cast in the same turn (round 13, ia-fresh-01)."""
    case = copy.deepcopy(CASES["rt-w18"])
    mine = case["position"]["RogThras"]
    mine["battlefield"] += ["Forest"]
    case["position"]["Sisay"] = {"battlefield": ["Deafening Silence"]}
    read = rogthras.read_locks
    monkeypatch.setattr(rogthras, "read_locks", lambda ctx: {**(got := read(ctx)), **({"noncreature_left": 0} if got.get("deafening") else {})})
    assert not F.planned(case)[0].done
    mine["hand"] += ["Boseiju, Who Endures"]
    found, said, _board, _own = F.planned(case)
    assert found.done and "Boseiju, Who Endures" in str(said)


# ---- the card model of Blue Farm and RogSi takes the same step (state._locks, model.AState.locks)

def seen(name, **more):
    case = copy.deepcopy({c["id"][:6]: c for c in F.load("bluefarm")}[name])
    for who, zones in more.items():
        p = case["position"].setdefault(who, {})
        for zone, cards in zones.items():
            p[zone] = [*(p.get(zone) or []), *cards]
    return F.ask(case["position"])


@pytest.mark.parametrize("name, answer, lock", [("bf-w24", "Chain of Vapor", "Lavinia, Azorius Renegade"), ("bf-w25", "Snapback", "Opposition Agent")])
def test_the_card_model_takes_the_lock_away_on_its_way(name, answer, lock):
    won, said, state = seen(name)
    assert won.won and (answer, lock) in [(a.card, a.target) for a in won.acts] and said["play"] == won.acts[0].card
    assert [x[:2] for x in state.locks] == [(answer, lock)]


@pytest.mark.parametrize("name, more", [
    ("bf-w24", {"Sisay": {"battlefield": ["Deafening Silence"]}}),                              # a second lock stays
    ("bf-w24", {"BlueFarm": {"battlefield": ["Rhystic Study"]}, "Sisay": {"battlefield": ["Forest"]}}),       # Chain of Vapor's copy would come back at us
    ("bf-w25", {"Sisay": {"battlefield": ["Forest", "Bayou", "Savannah"]}}),                    # Opposition Agent has flash, and three lands bring it back
])
def test_the_card_model_sees_no_win_where_the_step_is_not_safe(name, more):
    assert not seen(name, **more)[0].won
