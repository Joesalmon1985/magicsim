"""A finisher is any haste for all our creatures plus enough attackers, cast from wherever its cards lie; an outlet is paid by colour;
a committed payment survives a reordering (round 12 fresh-03 and fresh-05)."""
from __future__ import annotations

from collections import Counter
from dataclasses import replace

import pytest

from commander_lab.agents.csi import rogthras as rog
from commander_lab.agents.csi.payment import in_order_of, same_payment
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_rog_rounds import ROWS, play


def boards(key, monkeypatch):
    got, o = [], rog.simulate
    monkeypatch.setattr(rog, "simulate", lambda b: (got.append(b), o(b))[1])
    play(key)
    monkeypatch.setattr(rog, "simulate", o)
    return got[0]


@pytest.fixture
def early(monkeypatch):
    """Seven green, Talon Gates untapped, Nantuko in play, Nature's Rhythm in the graveyard, Samut in the library."""
    return boards("r12-fresh-03-99", monkeypatch)


def grown(b, n):
    """``b`` with ``n`` more summoning-sick 1/1s."""
    p = next(p for p in b.perms.values() if p.name == "Insect Token")
    more = [replace(p, id=f"i{i}") for i in range(n)]
    return replace(b, bf={**b.bf, "Insect Token": b.bf["Insect Token"] + more}, perms={**b.perms, **{q.id: q for q in more}},
                   creatures=b.creatures + n)


def test_the_tutor_in_the_graveyard_finds_the_haste_before_the_engine_runs_on():
    name, d = play("r12-fresh-03-99")[0]
    assert name == "Nature's Rhythm" and "Samut, Hazoret's Champion" in d.rationale, d.rationale
    assert d.params["mana_plan"].split(",").count("GREEN") == 6            # X=2 and the harmonize cost, not {X}{G}{G}


def test_the_engine_stops_when_the_attack_is_lethal(early):
    b = replace(grown(early, 200), haste_all=True)
    assert rog.haste_attack_step(b, "oboro_talon_cradle").kind == "attack"
    b = replace(early, haste_all=True)
    s = rog.haste_attack_step(b, "oboro_talon_cradle")
    assert s.kind in rog.LOOP_STEPS + ("float",)                          # one more pass, one more attacker


def test_no_haste_in_reach_is_no_finisher(early):
    fins = lambda b: rog.haste_attack(b, next(e for e in rog.engines(b) if e.id == "oboro_talon_cradle"), "oboro_talon_cradle", 10, [])  # noqa: E731
    b = grown(early, 200)
    assert fins(b).finisher == rog.HASTE_ATTACK
    assert fins(replace(b, gy=b.gy - {rog.RHYTHM})) is None               # exiled: nothing finds Samut
    assert fins(replace(b, library=b.library - {rog.SAMUT})) is None      # nothing to find
    assert fins(replace(b, kill_budget=5)) is None
    # without a landfall creature the engine makes no attackers, and those in play are too few
    lone = replace(early, perms={i: p for i, p in early.perms.items() if p.name != rog.NANTUKO})
    assert rog.pass_body(early, "oboro_talon_cradle") == 1 and rog.pass_body(lone, "oboro_talon_cradle") == 0
    assert fins(lone) is None


def test_without_an_engine_the_payment_may_not_tap_the_attackers(early):
    b = grown(replace(early, pool=Counter({"G": 6})), 200)
    p = rog.haste_attack(b, None, "", 10, [])
    assert p is not None and p.finisher == rog.HASTE_ATTACK
    assert rog.haste_attack(replace(b, pool=Counter({"G": 5}), taps={}, filters=[]), None, "", 10, []) is None
    assert rog.haste_attack(replace(b, pool=Counter({"C": 9}), taps={}, filters=[]), None, "", 10, []) is None


def test_ways_read_the_zone_and_its_own_cost(early):
    w = rog.ways(early, rog.SAMUT)
    assert [(x.name, x.zone, x.cost, x.x) for x in w] == [(rog.RHYTHM, "graveyard", "{X}{G}{G}{G}{G}", 2)]
    held = replace(early, gy=set(), hand={**early.hand, rog.RHYTHM: "h"})
    assert [(x.zone, x.cost) for x in rog.ways(held, rog.SAMUT)] == [("hand", "{X}{G}{G}")]
    assert rog.own_way(early, rog.FINALE) is None                         # in the graveyard, with no cast from there
    assert rog.own_way(early, rog.THRASIOS).zone == "command"
    assert rog.ways(replace(early, locks={"agent": True}), rog.SAMUT) == []


def test_an_outlet_is_paid_by_colour(monkeypatch):
    b = boards("r12-fresh-03-88", monkeypatch)                            # {G}{G}{G}, Talon Gates' {1}: any colour
    line = "oboro_talon_cradle"
    p = rog.pay_any(b, line, "{G}{U}", legendary=True)
    assert p is not None and "U" in p.colours and rog.loop_survives(b, line, p)
    assert rog.colours_missing(b, line, "{G}{U}") == ""
    eng = next(e for e in rog.engines(b) if e.id == line)
    assert rog.outlet_missing(b, eng, line, 10) == ""
    green = replace(b, filters=[], taps={}, pool=Counter({"G": 28000}))
    assert rog.colours_missing(green, "", "{G}{U}") == "U" and rog.pay_any(green, "", "{G}{U}") is None
    why = rog.outlet_missing(green, eng, "squirrel_vitality_shangchi", 10)
    assert "nothing makes {U}" in why                                     # whatever the size of the pool


def test_the_same_sources_in_another_order_are_the_same_payment():
    assert in_order_of("p31:0,p25,p28", "p31:0,p28,p25") == "p31:0,p28,p25"
    assert same_payment("GREEN,p1,GREEN", "GREEN,GREEN,p1") and same_payment("p31:0,p2", "p2,p31") and same_payment(None, "")
    for other in ("p31:1,p25,p28", "p31:0,p25", "p31:0,p25,p29", "p31:0,p25,p25", ""):
        assert not same_payment(other, "p31:0,p28,p25"), other
    assert not same_payment("GREEN,BLUE", "GREEN,GREEN")


def test_the_committed_x_survives_a_reordering():
    rows = ROWS["r12-fresh-05-79"] + ROWS["r12-fresh-05-80"]
    ag = CsiPlayer(config=AgentConfig.load("configs/agents/csi-001-basic-goldfish.toml"))
    cmd, dl = deck_lines("rogthras")
    ag.on_game_start(SeatInfo(game_id="t", seat=rows[0]["seat"], name="RogThras", commander=" + ".join(cmd), decklist=dl))
    out = []
    for i, r in enumerate(rows):
        q = _replay(r)
        q.player_name, q.seq = "RogThras", i
        out.append(ag.decide(q))
    assert len(out[0].params["mana_plan"].split(",")) == 3                # {2}{U}
    assert out[1].params["amount"] == 2, out[1].rationale


def test_really_different_sources_are_guarded_as_before(monkeypatch):
    seen = []
    o = rog.guard_x_cast

    def guard(ctx, action):
        mem = ctx.memory.__dict__.setdefault(rog.MEM, {})
        own = mem.get("xcast") or {}
        plan = action.get("mana_plan")
        if own.get("plan") and plan:
            mem["xcast"] = dict(own, plan=plan + ",p999")
        got = o(ctx, action)
        seen.append((mem.get("xcast") or {}).get("by"))
        return got
    monkeypatch.setattr(rog, "guard_x_cast", guard)
    play("r12-fresh-05-79")
    assert seen and seen[-1] == "reference"


# ---- development: Mox Diamond's land, creatures that untap lands (round 13 fresh-05, fresh-06) --------------------------------

def test_mox_diamond_is_cast_for_a_land_settled_first_and_the_prompt_follows():
    out = play("r13-fresh-05-18")
    assert out[0][0] == "Mox Diamond"
    assert out[2][1].params["choice"] == "yes" and "Deserted Temple" in out[2][1].rationale


def test_mox_diamond_stays_in_hand_when_its_land_is_a_piece():
    name, d = play("r13-fresh-06-11")[0]                                  # Talon Gates is the only land in hand
    assert name != "Mox Diamond", d.rationale


def test_the_land_a_mox_takes(monkeypatch):
    b = boards("r13-fresh-05-18", monkeypatch)
    assert rog.discard_land(b) == "Deserted Temple"
    no = {h: i for h, i in b.hand.items() if h != "Deserted Temple"}
    assert rog.discard_land(replace(b, hand=no)) is None
    assert rog.discard_land(replace(b, hand={**no, rog.CRADLE: "c"})) is None
    assert rog.discard_land(replace(b, hand={**b.hand, "Command Tower": "t"})) == ""
    idle = {"Deserted Temple": "d", "Mox Diamond": "m", "Force of Will": "f"}
    assert rog.discard_land(replace(b, hand=idle, command=set())) is None                  # its mana casts nothing this turn


def test_cloud_of_faeries_counts_as_the_mana_it_untaps(monkeypatch):
    name, d = play("r13-fresh-05-253")[0]
    assert name == "Cloud of Faeries", d.rationale
    b = boards("r13-fresh-05-253", monkeypatch)
    card, _, p, gain = rog.untap_body(b)
    assert card == name and gain == 1                                     # and Gaea's Cradle counts one creature more
    # lands that would be untapped make less than it costs: only one of ours can be
    tower = next(i for i, q in b.perms.items() if q.name == "Tropical Island")
    rock = replace(b.perms[tower], id="r", name="Rock", is_land=False)
    few = replace(b, perms={"r": rock, tower: b.perms[tower]}, taps={"r": b.taps[tower], tower: b.taps[tower]})
    assert rog.untap_body(few) is None


def test_creature_mana_comes_before_thrasios(monkeypatch):
    from tests.test_rogthras_lines_3 import _name
    rows = ROWS["r13-fresh-05-253"]
    import copy
    x = copy.deepcopy(rows[0])
    me = next(s for s in x["observation"]["board"] if s.get("is_you"))
    cloud = next(c for c in me["hand"] if c["name"] == "Cloud of Faeries")
    me["hand"].remove(cloud)
    rog_ = next(c for c in me["battlefield"] if c["name"] == rog.ROGRAKH)
    me["battlefield"].append(dict(rog_, **{**cloud, "id": "p160", "summoning_sick": True}))
    cradle = next(c for c in me["battlefield"] if c["name"] == rog.CRADLE)
    cradle["rules"] = [r.replace("you control: 1", "you control: 2") for r in cradle["rules"]]       # its own count
    x["legal"]["choices"] = [c for c in x["legal"]["choices"] if c["name"] != "Cloud of Faeries"]
    ag = CsiPlayer(config=AgentConfig.load("configs/agents/csi-001-basic-goldfish.toml"))
    cmd, dl = deck_lines("rogthras")
    ag.on_game_start(SeatInfo(game_id="t", seat=x["seat"], name="RogThras", commander=" + ".join(cmd), decklist=dl))
    q = _replay(x)
    q.player_name, q.seq = "RogThras", 0
    d = ag.decide(q)
    assert _name(x, d) == "Enduring Vitality", d.rationale


# ---- a land that untaps Gaea's Cradle, found by the turn's own tutor (round 13 ia-fresh-06) -----------------------------------

def _edited(key, edit):
    import copy
    x = copy.deepcopy(ROWS[key][0])
    edit(x, next(s for s in x["observation"]["board"] if s.get("is_you")))
    ag = CsiPlayer(config=AgentConfig.load("configs/agents/csi-001-basic-goldfish.toml"))
    cmd, dl = deck_lines("rogthras")
    ag.on_game_start(SeatInfo(game_id="t", seat=x["seat"], name="RogThras", commander=" + ".join(cmd), decklist=dl))
    q = _replay(x)
    q.player_name, q.seq = "RogThras", 0
    return ag.decide(q).rationale


def test_a_searched_land_untaps_cradle_and_the_engine_runs_this_turn():
    """Cradle pays Enduring Vitality; Sylvan Scrying, Deserted Temple, four from Cradle for Squirrel Girl, and four left: Shang-Chi's
    two were kept for her ability."""
    name, d = play("r13-ia-fresh-06-149")[0]
    assert name == "Enduring Vitality" and "sets up an engine that runs this turn" in d.rationale, d.rationale
    assert "Sylvan Scrying -> Deserted Temple" in d.rationale


def test_no_engine_this_turn_without_the_land_drop_or_the_land():
    def dropped(x, me):
        x["observation"]["land_drops_used"] = 1

    def gone(x, me):
        me["graveyard"] += [{"name": n, "id": n} for n in ("Deserted Temple", "Minamo, School at Water's Edge")]
    for edit in (dropped, gone):
        assert "runs this turn" not in _edited("r13-ia-fresh-06-149", edit)
