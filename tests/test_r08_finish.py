"""Finishing verified kills (training round tr-r08, build tp-b9), replayed from the recorded rows in
tests/fixtures/tr-r08-finish.json:

1. ia-seen-single g03-59fb, Kinnan row 751: Finale X=49, a 54/54 trampling Nyxbloom Ancient sent at Sisay (13) was
   chump-blocked by Derevi (2/3); all 54 damage was assigned to Derevi and Sisay lived.
   ia-seen-single g01-c227, RogThras row 372: 210 attackers could kill all three opponents, the split was capped by
   csi_split_budget 40 and killed two.
2. ia-fresh-single g03-ae54, Kinnan rows 221 and 692: under Sisay's Deafening Silence and Lavinia, the plan cast
   Basalt Monolith as the turn's one noncreature spell and still called Finale of Devastation a verified win; the loop
   then stopped silently with Finale uncastable.
3. gf-fresh-single g02-2c4f, Sisay row 136: the Mount Doom kill did not fit the turn's interaction budget.
4. ia-fresh-single g03-ae54, RogThras rows 531 and 542: Thrasios dug at 1 life under BlueFarm's Orcish Bowmasters.
"""
import re
import pytest
import copy
import json
from pathlib import Path

from commander_lab.agents.csi import combat
from tests.test_competitive import _replay

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/tr-r08-finish.json").read_text(encoding="utf-8"))


def _row(key):
    return copy.deepcopy(ROWS[key])


def _req(row):
    req = _replay(row)
    req.player_name = row.get("player") or req.player_name
    return req


def _kinnan(seat):
    from tests.test_csi_pods import kinnan_agent
    return kinnan_agent(seat=seat)


# ---- 1a. trample damage assignment ---------------------------------------------------------------------------------

def test_59fb_recorded_assignment_put_all_54_on_the_blocker():
    row = _row("59fb-751")
    assert row["decision"]["amounts"] == [54]
    assert "tramples through" in row["message"]


def test_59fb_trampler_assigns_lethal_to_the_blocker_and_tramples_the_rest():
    row = _row("59fb-751")
    d = _kinnan(row["seat"]).decide(_req(row))
    assert d.params["amounts"] == [3], d.rationale
    assert "51 tramples through" in d.rationale


def test_damage_amounts_rules():
    items = [{"default": 3, "min": 0, "max": 10, "description": "A, P/T: 2/3"},
             {"default": 1, "min": 0, "max": 10, "description": "B, P/T: 1/1"}]
    assert combat.damage_amounts(items, 4, 10, trample=True) == [3, 1]
    # no trample: everything is assigned, the cheapest kill first, the rest on the first blocker
    assert combat.damage_amounts(items, 10, 10, trample=False) == [9, 1]
    # not enough power to kill both: the cheaper one dies
    assert combat.damage_amounts(items, 2, 2, trample=False) == [1, 1]


# ---- 1b. the split: gang blocks on a trampler, no budget cap on a kill of every opponent ----------------------------

class _P:
    def __init__(self, power, toughness, kws=()):
        self.power, self.toughness, self._k = power, toughness, set(kws)
        self.tapped = False

    def has(self, k):
        return k in self._k


def test_two_blockers_may_gang_block_one_trampler():
    # tp-b9 counted one blocker per attacker: 10 trample past two 3/3s was 7; both can block it: 4
    assert combat.through([_P(10, 10, ("trample",))], [_P(3, 3), _P(3, 3)]) == 4
    # a plain attacker beside the trampler: one blocker stops it, the other shaves the trampler
    assert combat.through([_P(10, 10, ("trample",)), _P(5, 5)], [_P(3, 3), _P(3, 3)]) == 7
    # flying trampler: only the reach blocker counts
    assert combat.through([_P(10, 10, ("trample", "flying"))], [_P(3, 3), _P(3, 3, ("reach",))]) == 7


def test_c227_recorded_split_killed_two_of_three_under_the_budget():
    assert "csi_split_budget 40" in _row("c227-372")["rationale"]


def test_c227_split_kills_all_three_opponents():
    from tests.test_lethal_split_attack import _agent, _declare
    a = _agent("rogthras", "RogThras", "csi-001-basic")
    by, why, singles, prompts = _declare(a, _row("c227-372"), _row("c227-373"), "RogThras")
    assert "kills every living opponent" in why and "budget" not in why, why
    assert len(by) == 3, by
    print(why, singles, prompts)


# ---- 2. Finale under Deafening Silence and Lavinia: no verified win, no silent stop ------------------------------------

def _without(row, names):
    for side in row["observation"]["board"]:
        if not side.get("is_you"):
            side["battlefield"] = [c for c in side["battlefield"] if c.get("name") not in names]
    return row


def test_ae54_recorded_plan_called_basalt_under_silence_a_verified_win():
    assert "verified win (kinnan_basalt_thrasios)" in _row("ae54k-221")["rationale"]
    assert "verified win" not in _row("ae54k-692")["rationale"]       # the silent stop: a general pass


def test_ae54_basalt_under_silence_and_lavinia_is_not_a_verified_win():
    row = _row("ae54k-221")
    d = _kinnan(row["seat"]).decide(_req(row))
    assert "verified win" not in d.rationale, d.rationale


def test_ae54_built_pool_does_not_dig_for_a_kill_finale_cannot_make():
    """Row 692: Basalt (the turn's noncreature spell) is cast, Finale is in hand. tp-b9 passed priority silently
    (the strategy still read 'verified win'); now no draw-the-whole-library dig for a kill that cannot happen."""
    row = _row("ae54k-692")
    a = _kinnan(row["seat"])
    a.memory.__dict__["csi_noncreature"] = (row["turn"], 1)          # Basalt Monolith cast this turn (row 221)
    d = a.decide(_req(row))
    assert "the kill is this turn" not in d.rationale and "verified win" not in d.rationale, d.rationale
    assert "Kinnan loop" in d.rationale, d.rationale


def test_finale_castable_reads_both_locks():
    from commander_lab.agents.csi import kinnan as kn
    from commander_lab.agents.csi.model import AState
    s = AState(hand=(), sources=())
    assert kn.finale_castable(s)
    assert not kn.finale_castable(AState(hand=(), sources=(), noncreature_left=0))
    assert not kn.finale_castable(AState(hand=(), sources=(), noncreature_mv_cap=11))
    assert kn.finale_castable(AState(hand=(), sources=(), noncreature_mv_cap=12))


def test_ae54_without_the_locks_the_finale_kill_is_this_turn():
    row = _without(_row("ae54k-692"), {"Deafening Silence", "Lavinia, Azorius Renegade"})
    a = _kinnan(row["seat"])
    a.memory.__dict__["csi_noncreature"] = (row["turn"], 1)
    d = a.decide(_req(row))
    assert "the kill is this turn" in d.rationale or "Finale" in d.rationale, d.rationale


# ---- 4. F-009: a dig draw that costs our last life ------------------------------------------------------------------

def _rog():
    from tests.test_lethal_split_attack import _agent
    return _agent("rogthras", "RogThras", "csi-001-basic")


def _chosen(row, d):
    return {c.get("id"): c.get("name") for c in row["legal"]["choices"]}.get(d.params.get("choice"))


def test_ae54_recorded_dig_drew_at_one_life_under_bowmasters():
    for key in ("ae54r-531", "ae54r-542"):
        row = _row(key)
        assert "Thrasios: scry 1" in row["rationale"]
        me = next(b for b in row["observation"]["board"] if b.get("is_you"))
        assert me["life"] == 1


def test_ae54_no_thrasios_draw_at_one_life_under_bowmasters():
    for key in ("ae54r-531", "ae54r-542"):
        row = _row(key)
        d = _rog().decide(_req(row))
        assert _chosen(row, d) != "Thrasios, Triton Hero", (key, d.rationale)


def test_draw_damage_reads_bowmasters_from_the_rules():
    from commander_lab.agents.csi.drawpain import draw_damage, draw_kills
    from commander_lab.agents.generalist.view import build_view
    row = _row("ae54r-531")
    cat = _rog().catalogue
    v = build_view(_req(row), cat)
    assert draw_damage(v) == 1
    assert "life 1" in draw_kills(v)
    row = _row("ae54r-520")                      # life 2: one draw leaves 1
    assert draw_kills(build_view(_req(row), cat)) == ""


# ---- 3. a verified kill gets the interactions it needs ----------------------------------------------------------------

def _sisay(cfg="csi-001-basic-goldfish", executor=0):
    """The reserve path by itself, unless the committed win executor is asked for."""
    from tests.test_lethal_split_attack import _agent
    a = _agent("sisay", "Sisay", cfg)
    a.config.params["csi_win_exec"] = executor
    return a


def test_2c4f_recorded_mount_doom_kill_did_not_fit_the_budget():
    assert "interaction budget: 19 of 32 pings fit this turn" in _row("2c4f-136")["rationale"]


def test_2c4f_mount_doom_kill_is_planned_with_the_kill_budget():
    row = _row("2c4f-136")
    d = _sisay().decide(_req(row))
    assert "sisay convert" in d.rationale and "does not kill" not in d.rationale, d.rationale
    assert "kills" in d.rationale, d.rationale


def test_2c4f_the_executor_speeds_the_slow_engine_up():
    """The same board through the committed win executor: Gaea's Cradle nets 1 a blink, 438 blinks for 32 life; a few
    legends found on the way make each blink worth more, and the kill takes about half of that."""
    d = _sisay(executor=1).decide(_req(_row("2c4f-136")))
    assert "[win] committed" in d.rationale, d.rationale
    assert int(re.search(r"(\d+) blinks", d.rationale).group(1)) < 250, d.rationale


def test_without_a_kill_budget_nothing_changes():
    row = _row("2c4f-136")
    a = _sisay()
    a.config.params.pop("kill_turn_budget", None)
    d = a.decide(_req(row))
    assert "19 of 32 pings fit" in d.rationale, d.rationale


def test_a127_recorded_kill_lost_its_pool_to_chord_of_calling():
    """The 2c4f replay on the first fix (tr-r08fix-finish gf-fresh-single g02-a127) row 303: the kill verified with
    the kill budget, Sisay's search for Mount Doom and Forbidden Orchard's trigger on the stack, and the general
    advisers cast Chord of Calling with the pool the kill reserved."""
    assert "Chord of Calling" in _row("a127-303")["rationale"]


def test_a127_verified_kill_lets_our_own_stack_resolve():
    row = _row("a127-303")
    a = _sisay()
    from commander_lab.agents.csi import coordinator
    coordinator.seed_budget(a.memory, row["turn"], row["active_player"], 170)
    a.memory.__dict__["sisay_convert"] = {"key": [row["turn"], row["active_player"]],
                                          "active": True, "steps": 20, "reason": "",
                                          "plan": "kills every opponent: 32/32 pings, 408 blinks; every living "
                                                  "opponent is dead"}
    d = a.decide(_req(row))
    assert d.params.get("choice") == "no" and "the kill is under way" in d.rationale, d.rationale


def test_model_refuses_a_noncreature_spell_above_the_lavinia_cap():
    """F-080, the same lock for every deck's card model: an opposing Lavinia caps our noncreature spells' mana value
    at our land count (the BlueFarm win search called an uncastable Ad Nauseam verified)."""
    from commander_lab.agents.csi.model import AState, Act, _resolve_cast
    cat = {"Ad Nauseam": {"types": ["Instant"], "mana_value": 5}, "Dark Ritual": {"types": ["Instant"], "mana_value": 1}}
    s = AState(hand=("Ad Nauseam", "Dark Ritual"), sources=(), noncreature_mv_cap=3)
    assert _resolve_cast(s, Act("cast", "Ad Nauseam"), cat, ()) is None
    assert _resolve_cast(s, Act("cast", "Dark Ritual"), cat, ()) is not None
    assert _resolve_cast(AState(hand=("Ad Nauseam",), sources=()), Act("cast", "Ad Nauseam"), cat, ()) is not None


# ---- Kinnan: the dig for Finale's green is the kill's dig (coordinator follow-up) --------------------------------------

@pytest.mark.fallback_loop
def test_fde3_dig_for_a_green_rock_keeps_the_find_budget(monkeypatch):
    """tr-r08fix-mana ia-seen-single g01-fde3 (Kinnan, turn 4) row 404: Finale in hand, no green but the engine's,
    Thrasios digging for a green rock; at 301 interactions the 300 dig stop (meant for a dig with Finale castable)
    cut it and the loop stopped silently ('activated 150 times'). Now the dig for the kill's missing piece has the
    find budget (kinnan_dig_find_interactions 900)."""
    from commander_lab.agents.csi import coordinator
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")     # the dig stops count interactions (as in rounds)
    row = _row("fde3-404")
    assert row["decision"] == {"choice": "no"}
    a = _kinnan(row["seat"])
    coordinator.seed_budget(a.memory, row["turn"], row["active_player"], 320)
    d = a.decide(_req(row))
    assert "Kinnan loop (kinnan_basalt)" in d.rationale and d.params.get("choice") != "no", d.rationale


@pytest.mark.fallback_loop
def test_fde3_a_stopped_dig_abandons_with_the_reason(monkeypatch):
    from commander_lab.agents.csi import coordinator
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    row = _row("fde3-404")
    a = _kinnan(row["seat"])
    coordinator.seed_budget(a.memory, row["turn"], row["active_player"], 950)
    d = a.decide(_req(row))
    mem = a.memory.__dict__["csi_kinnan"]
    assert any("the kill needs the dig and it has stopped" in x for x in mem.get("log") or []), mem


@pytest.mark.fallback_loop
def test_fde3_loop_steps_carry_the_strategic_context():
    """tr-r08fix-mana ia-seen-single g01-fde3 (Kinnan, turn 5) rows 446-470: each loop step rebuilt the whole
    strategic context (0.6-16 s a decision live; the cushion ran past the 20-minute stall watchdog). While the loop
    runs and only mana and tapped state change, the context is carried with the win search redone; every recorded
    decision is unchanged."""
    a = _kinnan(1)
    # M1 (csi/resources.py): Basalt Monolith's untap ({3}) is paid with Sol Ring alone, Kinnan's extra {C} counted
    # (rows 449, 464); the recorded plans also tapped Boseiju (a green source Finale of Devastation wants)
    old, new = {"choice": "p366", "mana_plan": "p23,p46"}, {"choice": "p366", "mana_plan": "p23"}
    for i in range(446, 471):
        row = _row(f"fde3-{i}")
        d = a.decide(_req(row))
        want = new if row["decision"] == old else row["decision"]
        # auto_tap on an action without a payment only clears a mana plan the bridge may still hold (null-casts.md G1)
        got = {k: v for k, v in d.params.items() if k != "auto_tap"}
        assert json.dumps(got, sort_keys=True) == json.dumps(want, sort_keys=True), (i, d.rationale)
    assert a.csi_stats.get("loop_light", 0) >= 10, a.csi_stats.get("loop_light")
