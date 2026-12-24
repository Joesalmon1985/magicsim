"""Certain wins that were in hand and not taken (round 18, goldfish: gf-fresh-01 seat 1, gf-fresh-06 seat 2, gf-fresh-02 seat 0): the Breach
loop asked before a new plan, Lion's Eye Diamond cracked under Diabolic Intent, Beseech the Mirror escaped for a free Brain Freeze, and one
Brain Freeze that empties what is left of the library."""
import copy
import json
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

from commander_lab.agents.csi import bf_model as B
from commander_lab.agents.csi import planner, turbo
from commander_lab.agents.csi.model import FREEZE, LED, ORACLE, Act
from tests.rogsi_rows import agent, decide, me
from tests.test_turbo import CAT, ROG

ROWS = json.loads((Path(__file__).parent / "fixtures" / "wins-in-hand-rows.json").read_text(encoding="utf-8"))
BREACH, INTENT, BESEECH = "Underworld Breach", "Diabolic Intent", "Beseech the Mirror"


def _asked(key, change=None, storm=0, plan=None):
    row = copy.deepcopy(ROWS[key])
    if change:
        change(row)
    a = agent(row)
    if storm:
        a.memory.csi_casts = (row["turn"], storm)
        a.memory.csi_casts_in = (row["turn"], row["active_player"])
    d = decide(a, row)
    names = {str(c["id"]): c["name"] for c in row["legal"].get("choices") or []}
    return a, names.get(str(d.params["choice"]), d.params["choice"]), d


@lru_cache(maxsize=None)
def _state(key, storm=0):
    a, _n, _d = _asked(key, storm=storm)
    return a.csi_last.state


def _loop(a, row):
    """What loop_first says at the decision just made."""
    seen = []
    ask = a.csi.recommend

    def look(ctx):
        seen.append(a.csi.loop_first(ctx, ctx.csi.state) if getattr(ctx, "csi", None) is not None else None)
        return ask(ctx)
    a.csi.recommend = look
    a.turn_plans_enabled = False
    memory = copy.deepcopy({k: a.memory.__dict__.get(k) for k in ("csi_petal", "csi_mill")})
    decide(a, row)
    return seen[-1], memory


def _loop_at(key, change=None, storm=2):
    row = copy.deepcopy(ROWS[key])
    if change:
        change(row)
    a = agent(row)
    a.memory.csi_casts = (row["turn"], storm)
    a.memory.csi_casts_in = (row["turn"], row["active_player"])
    return _loop(a, row)[0]


def test_the_petal_loop_has_the_turn_once_breach_is_there():
    assert _loop_at("01:224") == "Brain Freeze mills our library"


def test_a_broken_loop_leaves_the_turn_to_the_planner():
    assert _loop_at("01:224", storm=0) == ""                    # the count says no: too small a storm

    def lost(row):
        q = me(row)
        q["exile"].append(next(c for c in q["graveyard"] if c["name"] == "Lotus Petal"))
        q["graveyard"] = [c for c in q["graveyard"] if c["name"] != "Lotus Petal"]
    assert _loop_at("01:224", change=lost) == ""


def test_the_last_brain_freeze_leaves_the_oracles_blue():
    a, name, d = _asked("01:304", storm=2)
    assert name == FREEZE, d.rationale
    vault = next(p["id"] for p in me(ROWS["01:304"])["battlefield"] if p["name"] == "Mana Vault")
    assert str(vault) in d.params["mana_plan"], d.params


def test_five_cards_and_too_little_storm_or_mana_is_no_win():
    s = _state("01:304", storm=2)
    assert B.last_freeze(s) and not B.last_freeze(replace(s, storm=0))
    assert not B.last_freeze(replace(s, sources=tuple(x for x in s.sources if x.name != "Treasure Token")))
    assert not B.last_freeze(replace(s, library=s.library - {ORACLE}, top=()))
    assert not B.last_freeze(replace(s, breach=False))


def _ends_in_the_loop(acts):
    assert [x.card for x in acts[-5:]] == [INTENT, BREACH, LED, LED, BESEECH] and acts[-1].kind == "escape" and acts[-1].target == FREEZE
    assert acts[-5].extra == ("led", "R")


def test_the_diamond_under_the_tutor_and_beseech_from_the_graveyard():
    a, name, d = _asked("06:42")
    assert name == INTENT and a.csi_last.base.win_now.risk == 0, d.rationale
    _ends_in_the_loop(a.csi_last.base.win_now.acts)


def test_a_tutor_cast_again_from_the_graveyard_goes_under_the_diamond_too():
    """Row 79: Flashback on Diabolic Intent, with Rograkh at {2} (a pilot that sees this row alone does not know of the first cast)."""
    s = _state("06:79")
    dear = tuple((n, "{2}" if n == ROG else c) for n, c in s.command)
    r = planner.search_win(replace(s, command=dear, tax=tuple((n, "{2}" if n == ROG else c) for n, c in s.tax)), CAT, planner.Params())
    assert r.won and r.risk == 0
    assert any(x.kind == "flashback" and x.card == INTENT and x.extra[:1] == ("led",) for x in r.acts)
    _ends_in_the_loop(r.acts)


def test_breach_comes_before_gamble():
    a, name, d = _asked("02:63")
    order = [st.act.card for st in a.turn_plan.steps]
    assert a.csi_last.base.win_now.risk == 0 and order.index(BREACH) < order.index("Gamble"), order


def test_the_sacrificed_commander_stays_as_fuel_only_with_breach_near():
    s = replace(_state("06:42"), hand=(INTENT, "Dark Ritual"), battlefield=_state("06:42").battlefield - {LED})
    body = s.bodies[0]
    assert body not in turbo.sacrificed(s, CAT).graveyard
    near = replace(s, breach=True, battlefield=s.battlefield | {BREACH, LED})
    assert body in turbo.sacrificed(near, CAT).graveyard and body not in dict(turbo.sacrificed(near, CAT).command)


def test_the_commander_prompt_follows_the_plan():
    _a, name, d = _asked("06:44")
    assert name == "yes" or d.params["choice"] == "yes"              # no win is planned: to the command zone
    row = copy.deepcopy(ROWS["06:44"])
    a, _n, _d = _asked("06:42")
    d = decide(a, row)
    assert d.params["choice"] == "no", d.rationale


def test_a_guide_in_the_hand_the_diamond_discards_pays_nothing_more():
    s = replace(_state("06:42"))
    n = B.apply(s, Act("cast", INTENT, BREACH, ("led", "R")), CAT)
    assert "Simian Spirit Guide" not in {x.name for x in n.sources}


def test_an_exiled_card_does_not_escape():
    s = replace(_state("06:42"), breach=True, graveyard=frozenset({"Timetwister", "Dark Ritual", "Gitaxian Probe", "Snap"}))
    assert B.apply(s, Act("escape", LED), CAT) is None
    assert planner.search_win(replace(s, hand=()), CAT, planner.Params()).won == ""


def test_a_library_one_card_too_big_or_one_blue_short_is_no_last_freeze():
    s = replace(_state("01:304", storm=2), storm=2, sources=(), pool=(("C", 1), ("U", 3)), library_size=9)
    assert B.last_freeze(s)                                             # storm 3: nine cards
    assert not B.last_freeze(replace(s, library_size=10))
    assert not B.last_freeze(replace(s, pool=(("C", 2), ("U", 2))))


def _breach(**kw):
    s = _state("06:42")
    yard = frozenset({"Dark Ritual", "Gitaxian Probe", "Snap", "Timetwister", "Rite of Flame", "Cabal Ritual", FREEZE, LED})
    base = {"breach": True, "main": True, "hand": (), "pool": (), "sources": (), "graveyard": yard, "library_size": 60, "storm": 6,
            "library": s.library - yard, "battlefield": frozenset({BREACH})}
    return replace(s, **{**base, **kw})


def test_a_brain_freeze_on_the_stack_is_counted_once():
    """Storm 6 is the Brain Freeze and five spells before it: 18 cards, not 21."""
    assert B.led_loop(_breach(), cast=True)
    # one Brain Freeze alone: its own six copies empty 18 cards, and not 19
    one = _breach(storm=6, library_size=18, pool=(("U", 2),))
    assert B.last_freeze(one, cast=True) and not B.last_freeze(replace(one, library_size=19), cast=True)


def test_no_diamond_no_loop():
    s = _breach()
    gone = s.graveyard - {LED}
    assert not B.led_loop(replace(s, graveyard=gone, exile=s.exile | {LED}), cast=True)
    assert not B.led_loop(replace(s, graveyard=gone, library=s.library | {LED}), cast=True)
