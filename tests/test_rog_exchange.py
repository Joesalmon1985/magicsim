"""Gilded Drake, clones and Spellseeker as moves of RogThras's set-up search, and the answers their prompts get."""
from collections import Counter
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import rog_setup as S
from commander_lab.agents.csi import rogthras as rog
from tests.test_rog_rounds import _changed, play
from tests.test_rog_setup import ROG, THR, base, position

KINNAN, DRAKE, BIRD = "Kinnan, Bonder Prodigy", "Gilded Drake", "Mockingbird"


def against(names, bf, hand, **kw):
    """``position`` with ``names`` on an opponent's battlefield."""
    p, o = position(bf, hand, **kw), position(names)
    for q in o.bf:
        q.id = "o" + str(q.id)
    p.opps[0].battlefield = list(o.bf)
    return p


def casts(p, name):
    return [(m, q) for m, q in S._casts(p) if m.name == name]


@pytest.mark.parametrize("key,name", [("r11e-fresh-09-41", BIRD), ("r11e-fresh-09-42", DRAKE), ("r10e-seen-02-53", DRAKE)])
def test_a_win_through_an_opponents_creature_is_found(key, name):
    got, d = play(key)[-1]
    assert got == name and "set-up for oboro_talon_cradle" in d.rationale, d.rationale


def test_no_such_win_without_the_creature():
    def change(_row, _me, opps):
        for o in opps:
            o["battlefield"] = []
    name, d = _changed("r11e-fresh-09-42", change)
    assert "set-up for" not in d.rationale and name != DRAKE, d.rationale


def test_the_turn_before_the_win_is_planned():
    name, d = play("r11e-fresh-01-52")[-1]
    assert name == "Ancient Tomb" and "next turn: witness_snap_cradle" in d.rationale, d.rationale


def test_the_drake_takes_kinnan_and_leaves():
    p = against([KINNAN], [ROG, "Island", "Forest", "Sol Ring"], [DRAKE])
    m, q = casts(p, DRAKE)[0]
    assert m.picks == (KINNAN,) and m.targets == ("o" + str(p.opps[0].battlefield[0].id)[1:],)
    assert KINNAN in {x.name for x in q.bf} and DRAKE not in {x.name for x in q.bf}
    assert not q.opps[0].battlefield and p.opps[0].battlefield           # only in the search's own copy


@pytest.mark.parametrize("keyword", ["hexproof", "shroud", "ward {2}"])
def test_the_drake_needs_a_creature_it_can_target(keyword):
    p = against([KINNAN], ["Island", "Forest"], [DRAKE])
    p.opps[0].battlefield[0].keywords = {keyword}
    assert casts(p, DRAKE) == []
    assert casts(against([], ["Island", "Forest"], [DRAKE]), DRAKE) == []


def test_the_drake_is_not_cast_a_mana_short():
    assert casts(against([KINNAN], ["Island"], [DRAKE]), DRAKE) == []


def test_mockingbird_pays_for_what_it_copies():
    p = against([KINNAN], ["Island", "Forest"], [BIRD])
    assert {(m.x, m.picks) for m, _q in casts(p, BIRD)} == {(1, (KINNAN,)), (0, ())}
    p = against([KINNAN], ["Island"], [BIRD])                            # {U} alone: its own body
    (m, q), = casts(p, BIRD)
    assert m.x == 0 and not m.targets and BIRD in {x.name for x in q.bf}


def test_a_legend_of_ours_is_not_copied():
    p = position([KINNAN, "Island", "Forest"], ["Phantasmal Image"])
    assert all(m.picks != (KINNAN,) for m, _q in casts(p, "Phantasmal Image"))


def test_cub_earthbends_one_land_only():
    p = position(["Forest", "Taiga", ROG], ["Badgermole Cub"])
    S.enter(p, "Badgermole Cub")
    assert sum(x.is_land and x.is_creature for x in p.bf) == 1


def test_only_cubs_green_of_shangchis_mana_pays_for_spells():
    p = S.SetupPos.of(position([rog.SHANGCHI, "Badgermole Cub"]))
    (m, q), = [(m, q) for m, q in S._floats(p) if m.name == rog.SHANGCHI]
    assert q.pool == Counter("G") and q.apool == Counter({"G": 2}) and q.bf[0].tapped
    assert not S._floats(S.SetupPos.of(position([rog.SHANGCHI, "Forest"])))


def test_spellseeker_put_onto_the_battlefield_searches():
    p = position([ROG])
    S.enter(p, rog.SPELLSEEKER)
    got = S.returns(p, rog.SPELLSEEKER)
    assert {g for g, _q in got} == {"Snap", "Crop Rotation"} and all(g in q.hand and g not in q.lib for g, q in got)
    p.lib = p.lib - {"Snap", "Crop Rotation"}
    assert [g for g, _q in S.returns(p, rog.SPELLSEEKER)] == [""]


def answer(card, targets, kind, message, choices=()):
    """What the seat's step executor answers while ``card`` enters."""
    top = {"name": card, "source_card": card}
    ctx = SimpleNamespace(kind=kind, choices=list(choices), req=SimpleNamespace(message=message, observation={}, legal=SimpleNamespace(required=True)),
                          view=SimpleNamespace(turn=3, my_turn=True, stack=[top], me=SimpleNamespace(battlefield=[], name="Me")),
                          p=lambda _k, d=None: d)
    spec = SimpleNamespace(rec=lambda action, *_a, **_k: SimpleNamespace(action=action))
    mem = {"active": True, "step": {"kind": "setup", "card": card, "targets": targets, "names": [], "x": 0, "ability": ""}}
    got = rog._step_prompt(spec, ctx, mem)
    return got[0].action if got else None


def test_the_prompts_of_a_copy_are_answered_as_planned(monkeypatch):
    monkeypatch.setattr(rog, "_ours", lambda _ctx, _mem: True)
    assert answer(BIRD, ["o1"], "ask", "Use effect of Mockingbird?")["choice"] == "yes"
    assert answer(BIRD, [], "ask", "Use effect of Mockingbird?")["choice"] == "no"
    two = [{"id": "o2", "name": "Birds of Paradise"}, {"id": "o1", "name": KINNAN}]
    assert "o1" in str(answer(BIRD, ["o1"], "target", "Select a creature on the battlefield", two))
    assert "o1" in str(answer(DRAKE, ["o1"], "target", "Select up to one creature an opponent controls", two))


def test_colourless_mana_is_tapped_first():
    """tr-tryrog-17 fresh-09: Gaea's Cradle paid all of Eternal Witness, Sol Ring behind it was never tapped, and a {G} was missing."""
    name, d = play("tryrog-17-fresh-09-55")[-1]
    assert name == "Eternal Witness" and "set-up for oboro_talon_cradle" in d.rationale, d.rationale
    first, second = d.params["mana_plan"].split(",")
    p = position(["Sol Ring", rog.CRADLE, ROG, THR, "Forest"], [rog.WITNESS])
    ring, cradle = (next(str(x.id) for x in p.bf if x.name == n) for n in ("Sol Ring", rog.CRADLE))
    both = [m.pay for m, _q in casts(p, rog.WITNESS) if m.pay.used == {ring, cradle}]
    assert both and all(m.entries[0].split(":")[0] == ring for m in both) and first != second


def test_a_tap_the_payment_does_not_reach_is_no_part_of_it():
    p = position(["Forest", "Taiga", "Sol Ring"], [])
    src = {s.name: s for s in p.sources()}
    pay = S.R.pay("{1}{G}", p.sources(), Counter())
    more = S.replace(pay, taps=[(src["Forest"], ""), (src["Taiga"], ""), (src["Sol Ring"], "")], colours=[],
                     entries=[src[n].entry for n in ("Forest", "Taiga", "Sol Ring")], used={src[n].key for n in src})
    assert len(S._followed(p, "{1}{G}", 0, more).entries) == 2


def test_a_ready_engine_whose_first_move_is_unpayable_is_set_up():
    """tr-tryrog-18 fresh-09: {C}{C} floating, Talon Gates' {4} unpayable; Oboro's {2} untaps Gaea's Cradle first."""
    name, d = play("tryrog-18-fresh-09-67")[-1]
    assert name == rog.OBORO and "set-up for oboro_talon_cradle" in d.rationale, d.rationale
