"""No finisher is a finisher while an opponent's permanent stops its cast, the one spell a turn is kept for it, and an engine stops at
what the turn can use (round 13 ia-fresh-01: Deafening Silence, 220 passes towards a Finale of Devastation that was never offered)."""
from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import rogthras as rog
from commander_lab.agents.csi import win_search as W
from commander_lab.agents.generalist.view import PlayerView
from tests.test_rog_finishers import boards
from tests.test_rog_rounds import play
from tests.test_win_exec import CAT, board, perms

SILENCE = {"deafening": ("x", "Sisay"), "noncreature_left": 0}


@pytest.fixture
def drawn(monkeypatch):
    """The deck drawn, 49 Insects without haste, 31 green, the engine running, Finale and Samut in hand; no lock here."""
    b = boards("r13b-fresh-01-3001", monkeypatch)
    b.pool["G"] = 31
    return replace(b, locks={}, choices=[c for c in b.choices if c.get("name") != "Boseiju, Who Endures"])


def finale(b):
    p = rog.simulate(b)
    return "finale" in p.finisher + p.then


def test_the_spell_spent_on_a_land_leaves_the_creature_that_wins():
    """Sylvan Scrying took Deafening Silence's one spell, Samut is a creature: she is the haste."""
    got = play("r13b-fresh-01-275", "csi-001-basic")
    assert [n for n, _d in got] == ["Sylvan Scrying", rog.SAMUT]
    assert "haste_attack" in got[1][1].rationale


def test_an_engine_stops_at_what_the_turn_can_use():
    """30,963 green and a finisher the engine does not offer: whatever the reason, no more passes."""
    name, d = play("r13b-fresh-01-3001", "csi-001-basic")[0]
    assert name not in (rog.CRADLE, rog.TALON, rog.OBORO), d.rationale


def test_the_engine_runs_while_the_finisher_is_unpaid_and_no_longer(drawn):
    plan, step = rog.Plan("win", "oboro_talon_cradle", "finale_haste", "", x=28), rog.Step("oboro", None, None, "")
    use = 28 + 4 * 3 + 2 + 4 * drawn.library_size
    drawn.cushion = {"off": True}
    for n, stops in ((use, False), (use + 1, True)):
        drawn.pool = type(drawn.pool)(G=n)
        assert bool(rog._glut({}, drawn, plan, step)) == stops
    assert not rog._glut({}, drawn, plan, replace(step, kind="witness"))       # a pass half done is finished


def test_attackers_still_short_are_made_as_long_as_they_come(drawn):
    drawn.pool, drawn.cushion = type(drawn.pool)(G=5000), {"off": True}
    few = replace(drawn, bf={n: ps for n, ps in drawn.bf.items() if "Insect" not in n}, creatures=5)
    plan, step, mem = rog.Plan("win", "oboro_talon_cradle", rog.HASTE_ATTACK, ""), rog.Step("oboro", None, None, ""), {}
    assert not any(rog._glut(mem, replace(few, creatures=5 + i), plan, step) for i in range(60))
    assert rog._glut({}, drawn, plan, step)                                     # lethal with haste: nothing more to make
    mem = {}
    assert any(rog._glut(mem, few, plan, step) for _ in range(30))              # none comes


@pytest.mark.parametrize("locks, ok", [
    ({}, True), (SILENCE, False), ({**SILENCE, "noncreature_left": 1}, True), ({"spells_left": 0}, False), ({"spells_left": 1}, True),
    ({"lavinia": 41}, False), ({"lavinia": 42}, True),                          # mana value 2 + X, X = 40
])
def test_finale_is_the_finisher_only_when_it_may_be_cast(drawn, locks, ok):
    b = replace(drawn, locks=locks, lives=[40] * len(drawn.lives))
    assert finale(b) == ok and (rog.FINALE in rog.finisher_in_library(replace(b, hand={}, library=b.library | {rog.FINALE}))) == ok


def test_x_stays_under_lavinias_cap(drawn):
    drawn.pool["G"] = 200
    assert rog.finale_payment(drawn, 10)[0] > 30
    assert rog.finale_payment(replace(drawn, locks={"lavinia": 32}), 10)[0] == 30
    assert rog.finale_payment(replace(drawn, locks={"lavinia": 11}), 10) is None


def test_the_one_spell_is_kept_for_the_finisher(drawn):
    kept = {**SILENCE, "noncreature_left": 1, "kept": (rog.FINALE,)}
    b = replace(drawn, locks=kept)
    assert rog.noncreature_ok(b, "Training Grounds") and not rog.noncreature_ok(b, rog.FINALE) and not rog.noncreature_ok(b, rog.SAMUT)
    assert not rog.noncreature_ok(replace(b, locks={**kept, "noncreature_left": 99}), "Training Grounds")


def test_the_tutors_that_find_haste_obey_the_locks(drawn):
    b = replace(drawn, hand={rog.RHYTHM: "r"}, library={rog.SAMUT})
    assert rog.ways(b, rog.SAMUT) and not rog.ways(replace(b, locks=SILENCE), rog.SAMUT)
    b = replace(drawn, hand={}, library={rog.RHYTHM, rog.CHORD, rog.SAMUT}, bf={n: p for n, p in drawn.bf.items() if n != rog.NANTUKO})
    assert rog.finisher_in_library(b) and not rog.finisher_in_library(replace(b, locks=SILENCE, perms={}))


@pytest.mark.parametrize("card", ["Teferi, Time Raveler", "Grand Abolisher", "Voice of Victory"])
def test_what_acts_on_other_turns_or_the_stack_stops_nothing(card, drawn):
    opp = PlayerView(name="Sisay", life=40, is_you=False, is_active=False, hand_size=7, library_size=90, commanders=[],
                     battlefield=perms([card], "Sisay"), graveyard=[])
    ctx = SimpleNamespace(view=SimpleNamespace(me=SimpleNamespace(battlefield=[]), opponents=[opp], turn=3), memory=SimpleNamespace())
    locks = rog.read_locks(ctx)
    assert finale(replace(drawn, locks=locks)) and not locks["free_off"]


@pytest.mark.parametrize("theirs, ok", [((), True), (("Lavinia, Azorius Renegade",), False)])
def test_a_free_spell_is_countered_by_lavinia(theirs, ok, drawn):
    p = board(("Island", "Island"), hand=("Mox Amber", "Sol Ring"), theirs=theirs)
    assert W.castable_now(p, "Mox Amber") == ok and W.castable_now(p, "Sol Ring")
    b = replace(drawn, locks={"free_off": not ok, "lavinia": 2}, catalogue=CAT, command={rog.ROGRAKH}, tax={})
    assert (not rog.noncreature_ok(b, "Mox Amber")) == ok and not rog.noncreature_ok(b, "Sol Ring")
    assert (not rog.noncreature_ok(b, rog.ROGRAKH)) == ok and not rog.noncreature_ok(replace(b, tax={rog.ROGRAKH: 1}), rog.ROGRAKH)


def test_only_a_real_limit_stops_the_two_spell_loop(drawn):
    """The search counts its own casts down from 99 where nothing limits them."""
    why = lambda n: next(e.why for e in rog.engines(replace(  # noqa: E731
        drawn, locks={"spells_left": n}, bf={**drawn.bf, rog.WITNESS: drawn.bf[rog.OBORO]}, hand={rog.SNAP: "s"})) if e.id == "witness_snap_cradle")
    assert "one spell a turn" not in why(98) and "one spell a turn" in why(1)


def test_a_channel_names_the_ability_to_the_engine():
    """With a land drop open the card is offered as a land: without the word the bridge played Otawara and Boseiju (positions totem-otawara, silence-boseiju)."""
    from commander_lab.agents.csi import rogthras as rog
    card = {"id": "p28", "name": "Otawara, Soaring City", "action": "land", "playable_abilities": ["Channel - {3}{U}, Discard this card:..."]}
    assert rog.Step("channel", card, None, "", ability="return target artifact").action() == {"choice": "p28", "text": "channel"}
    assert "text" not in rog.Step("land", card, None, "").action()
