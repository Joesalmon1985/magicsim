"""M0 instrumentation (docs/cedh/architecture/AUDIT.md section 4 M0, section 5): counters only, no behaviour change;
and the exact-replay stall watchdog that counts decisions instead of minutes (runner.StallWatch)."""

from __future__ import annotations

import json
import sys
import threading
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from commander_lab.agents.csi import metrics
from commander_lab.agents.csi.metrics import M0, counted
from commander_lab.config import GameConfig
from commander_lab.runner import StallWatch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


# ---- planning-call counters ------------------------------------------------------------------------------------
def test_a_recursive_planner_counts_once_per_outermost_call():
    @counted("t.search")
    def search(n):
        return 0 if n == 0 else search(n - 1) + 1

    metrics.drain()
    assert search(5) == 5 and search(2) == 2
    assert metrics.drain()["calls"]["t.search"] == 2


def test_counters_are_per_thread_so_seats_do_not_mix():
    @counted("t.sim")
    def sim():
        return 1

    metrics.drain()
    seen = {}

    def other():
        metrics.drain()
        sim(), sim(), sim()
        seen["other"] = metrics.drain()["calls"]["t.sim"]

    th = threading.Thread(target=other)
    th.start()
    sim()
    th.join()
    assert seen["other"] == 3
    assert metrics.drain()["calls"]["t.sim"] == 1


def test_the_planners_are_wrapped_once_and_still_return_the_same_results():
    from commander_lab.agents.csi import planner, rogthras, sisay_convert
    metrics.wrap_planners()
    metrics.wrap_planners()
    assert getattr(planner.search_win, "_m0", False) and getattr(sisay_convert.simulate, "_m0", False)
    assert getattr(rogthras.simulate, "_m0", False) and getattr(planner.Valuer.value, "_m0", False)
    assert not getattr(planner.search_win.__wrapped__, "_m0", False)     # wrapped once, not twice


# ---- folding a decision ----------------------------------------------------------------------------------------
def _end(m: M0, **kw):
    args = dict(mem={}, unsupported=Counter(), turn_plans={"made": 0, "done": 0, "aborted": {}}, turn=3, my_turn=True,
                kind="priority", message="", model_win=False, life=40, library=60)
    args.update(kw)
    return m.end(**args)


def test_a_decision_folds_planning_payment_and_prompt_counters():
    m = M0()
    unsupported = Counter({"old:key": 2})
    tp = {"made": 0, "done": 0, "aborted": {}}
    m.begin(unsupported, tp, False)
    metrics.bump("win_search", 3)
    metrics.bump("sisay_convert.simulate")
    metrics.rolled_back("Enlightened Tutor")
    metrics.hidden("Sisay's search")
    metrics.hidden("Sisay's search")                 # one event per decision
    unsupported["GAME_CHOOSE_CHOICE:unknown:pick a creature type"] += 1
    tp2 = {"made": 1, "done": 0, "aborted": {"payment or engine refused": 1}}
    rec = _end(m, unsupported=unsupported, turn_plans=tp2, kind="unknown", message="Pick a creature type")
    assert rec["calls"] == {"win_search": 3, "sisay_convert.simulate": 1}
    assert rec["rolled_back"] == ["Enlightened Tutor"] and rec["hidden"] == ["Sisay's search"]
    assert rec["unexpected"] == ["GAME_CHOOSE_CHOICE:unknown:pick a creature type"]
    st = m.stats
    assert st["planning"]["total"] == 4 and st["planning"]["by_turn"] == {"3": 4}
    assert st["plans"]["committed"] == 1 and st["plans"]["abandoned"] == {"payment or engine refused": 1}
    assert st["unexpected"]["count"] == 1 and st["unexpected"]["samples"][0]["message"] == "Pick a creature type"
    assert st["rolled_back"]["cards"] == {"Enlightened Tutor": 1} and st["hidden"]["count"] == 1
    # a quiet decision adds nothing and records nothing
    m.begin(unsupported, tp2, False)
    assert _end(m, unsupported=unsupported, turn_plans=tp2) == {}
    assert st["planning"]["total"] == 4 and st["unexpected"]["count"] == 1


def test_module_runs_follow_the_executors_memory_and_convert_on_a_won_turn():
    m = M0()
    tp = {"made": 0, "done": 0, "aborted": {}}
    # turn 5: Sisay's conversion starts, then abandons
    m.begin(Counter(), tp, False)
    assert _end(m, mem={"sisay_convert": {"active": True}}, turn=5)["module"] == {"sisay_convert": "started"}
    m.begin(Counter(), tp, False)
    metrics.bump("sisay_convert.simulate")
    rec = _end(m, mem={"sisay_convert": {"active": False, "reason": "no outlet"}}, turn=5)
    assert rec["module"] == {"sisay_convert": "ended: no outlet"}
    assert m.stats["planning"]["while_live"] == 1      # the simulator ran while the loop was live
    # turn 9: it runs again and the seat wins that turn
    m.begin(Counter(), tp, False)
    _end(m, mem={"sisay_convert": {"active": True, "plan": "kills every opponent"}}, turn=9)
    m.begin(Counter(), tp, True)
    metrics.win_found("sisay_convert")
    assert _end(m, mem={"sisay_convert": {"active": True}}, turn=9)["win_found"] == ["sisay_convert"]
    s = m.summary(True)
    mod = s["modules"]["sisay_convert"]
    assert mod["started"] == 2 and mod["runs"] == 2 and mod["completed"] == 1 and mod["failed"] == 1
    assert mod["ended"] == {"no outlet": 1}
    assert s["wins"]["converted"] and s["wins"]["missed_turns"] == [] and s["wins"]["first_seen"] == 9


def test_a_loop_still_live_when_the_turn_passes_is_an_end_and_a_missed_win_is_counted():
    m = M0()
    tp = {"made": 0, "done": 0, "aborted": {}}
    m.begin(Counter(), tp, False)
    _end(m, mem={"rog_lines": {"active": True, "log": []}}, turn=4, model_win=True)
    m.begin(Counter(), tp, False)
    rec = _end(m, mem={"rog_lines": {"active": True, "log": []}}, turn=5, my_turn=False)
    assert rec["module"] == {"rogthras": "ended: the turn ended with the loop running"}
    s = m.summary(False)
    assert s["wins"]["seen_turns"] == [4] and s["wins"]["missed_turns"] == [4] and not s["wins"]["converted"]
    assert s["modules"]["rogthras"]["failed"] == 1


def test_the_kinnan_loop_is_live_from_its_first_step_until_it_ends():
    m = M0()
    tp = {"made": 0, "done": 0, "aborted": {}}
    m.begin(Counter(), tp, False)
    assert _end(m, mem={"csi_kinnan": {"turn": 7, "steps": 1}}, turn=7)["module"] == {"kinnan_loop": "started"}
    m.begin(Counter(), tp, False)
    rec = _end(m, mem={"csi_kinnan": {"turn": 7, "steps": 4, "ended": True,
                                      "abandoned": "Finale of Devastation is not offered"}}, turn=7)
    assert rec["module"] == {"kinnan_loop": "ended: Finale of Devastation is not offered"}


def test_life_lost_on_our_own_turn_is_counted():
    m = M0()
    tp = {"made": 0, "done": 0, "aborted": {}}
    for life, mine in ((40, True), (35, True), (30, False), (28, True)):
        m.begin(Counter(), tp, False)
        _end(m, life=life, my_turn=mine, turn=2 if mine and life >= 35 else 3)
    assert m.stats["self"]["own_turn_life_lost"] == 5 and m.stats["self"]["last_life"] == 28


# ---- the pilot: the decision JSON keeps every byte it had, plus the m0 key ------------------------------------
def test_the_decision_is_unchanged_and_the_counters_ride_along():
    from tests.test_csi import _row, csi_agent
    r, req = _row("csi-bf-final50b-g15.json", "22")
    a = csi_agent()
    d = a.decide(req)
    b = csi_agent()
    b.m0 = None                                      # the pilot without the counters
    _r, req2 = _row("csi-bf-final50b-g15.json", "22")
    e = b.decide(req2)
    assert d.params == e.params and d.rationale == e.rationale
    import compare_games as cg
    m0 = json.loads(d.plan)["m0"]
    assert cg.plan_sans_counters(d.plan) == cg.plan_sans_counters(e.plan)    # only wall-clock timings may differ
    assert list(json.loads(d.plan))[-2:] == ["m0", "controller"]      # appended last, the controller's record after it
    assert "model" in m0["win_found"] and m0["calls"].get("win_search", 0) >= 1
    stats = a.game_stats()["csi"]["m0"]
    assert stats["wins"]["seen_turns"] == [req.turn] and stats["planning"]["total"] >= 1


# ---- the exact-replay stall watchdog -------------------------------------------------------------------------
def _ctl(n, name="seat0"):
    return SimpleNamespace(stats=SimpleNamespace(decisions=n), name=name)


def test_deterministic_mode_fails_a_stall_by_decisions_not_minutes():
    g = GameConfig(stall_minutes=20)
    a, b = _ctl(100), _ctl(50, "seat1")
    w = StallWatch(g, det=True)
    w.progress([a, b])
    assert not w.stalled([a, b], idle_s=21 * 60)           # 21 minutes of a slow but legitimate turn: not a stall
    a.stats.decisions = 100 + 1800                          # a Mount Doom kill's worth
    assert not w.stalled([a, b], idle_s=60 * 60)
    a.stats.decisions = 100 + 12000
    assert w.stalled([a, b], idle_s=1.0) and w.kind == "decisions"
    w.progress([a, b])                                      # a new turn: counted afresh
    assert not w.stalled([a, b], idle_s=1.0)
    assert w.stalled([a, b], idle_s=121 * 60) and w.kind == "wall_time"     # the last-resort safety net


def test_live_play_keeps_the_wall_time_watchdog():
    g = GameConfig(stall_minutes=20)
    a = _ctl(0)
    w = StallWatch(g, det=False)
    w.progress([a])
    a.stats.decisions = 50000
    assert not w.stalled([a], idle_s=19 * 60)
    assert w.stalled([a], idle_s=21 * 60) and w.kind == "wall_time"


def test_the_safety_net_is_never_shorter_than_stall_minutes():
    w = StallWatch(GameConfig(stall_minutes=300, stall_minutes_deterministic=120), det=True)
    assert w.minutes == 300
    w = StallWatch(GameConfig(stall_minutes=0, stall_minutes_deterministic=0, stall_decisions_per_turn=0), det=True)
    assert not w.stalled([_ctl(10 ** 6)], idle_s=10 ** 6)


# ---- scripts ---------------------------------------------------------------------------------------------------
def test_compare_games_plans_option_ignores_only_the_counters():
    import compare_games as cg
    a = json.dumps({"kind": "priority", "lead": "csi", "m0": {"calls": {"win_search": 2}}})
    b = json.dumps({"kind": "priority", "lead": "csi"})
    assert cg.plan_sans_counters(a) == cg.plan_sans_counters(b)
    assert cg.plan_sans_counters(json.dumps({"lead": "x"})) != cg.plan_sans_counters(b)
    assert cg.plan_sans_counters('{"truncated') == '{"truncated'


def test_train_report_aggregates_m0_per_deck_and_classifies_losses(tmp_path):
    import train_report as tr
    game = tmp_path / "g"
    (game / "privileged").mkdir(parents=True)
    ev = [{"type": "turn_change", "turn": 6, "active_player": "Sisay"},
          {"type": "game_action", "message": "Sisay lost the game due life is 0 or less"},
          {"type": "turn_change", "turn": 7, "active_player": "Kinnan"},
          {"type": "game_action", "message": "RogThras lost the game due draw from empty library"},
          {"type": "game_action", "message": "BlueFarm lost the game due life is 0 or less"}]
    (game / "privileged" / "server_game_events.jsonl").write_text("\n".join(json.dumps(e) for e in ev), encoding="utf-8")
    lost = tr.losses(game)
    assert lost["Sisay"]["kind"] == "own_turn_life" and lost["RogThras"]["kind"] == "decked"
    assert lost["BlueFarm"]["kind"] == "other"
    m = M0()
    m.begin(Counter(), {"made": 0}, False)
    metrics.win_found("sisay_convert")
    _end(m, turn=6)
    m0 = m.summary(False)
    row = {"status": "completed", "mode": "gf", "seats": ["BlueFarm", "Kinnan", "RogThras", "Sisay"], "game_id": "g",
           "_m0": {"Sisay": m0}, "_losses": lost}
    agg = tr.m0_for([row], "Sisay")
    assert agg["seats_with_m0"] == 1 and agg["win_seen_seats"] == 1 and agg["converted"] == 0
    assert agg["missed_win_turns"] == 1 and agg["self_inflicted_losses"] == 1
    assert tr.m0_for([row], "RogThras")["self_inflicted_losses"] == 1
    assert tr.m0_for([row], "BlueFarm")["self_inflicted_losses"] == 0
    md = "\n".join(tr.m0_markdown({"gf": {d: tr.m0_for([row], d) for d in tr.DECK_ORDER}}))
    assert "| Sisay | 1 (1) |" in md
