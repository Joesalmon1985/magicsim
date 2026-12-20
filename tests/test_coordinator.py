"""M4: the stack coordinator (commander_lab/agents/csi/coordinator.py)."""
from types import SimpleNamespace as NS

from commander_lab.agents.csi import coordinator


def _ctx(turn=3, ap="Sisay1", seq=10, params=None):
    mem = NS(unsupported={})
    return NS(memory=mem, view=NS(turn=turn), req=NS(active_player=ap, seq=seq, message="", legal=NS(choices=[])),
              p=lambda k, d=0.0: (params or {}).get(k, d))


def test_one_counter_counts_a_decision_once_however_many_modules_ask():
    c = _ctx(seq=10)
    assert coordinator.interactions_used(c) == 1
    assert coordinator.interactions_used(c) == 1          # the second module of the same decision
    c.req = NS(active_player="Sisay1", seq=11)
    assert coordinator.interactions_used(c) == 2
    c.req = NS(active_player="Sisay1", seq=25)            # decisions of other seats in between: the seat counter wins
    assert coordinator.interactions_used(c) == 16


def test_the_counter_restarts_with_the_turn_and_the_active_player():
    c = _ctx(seq=10)
    coordinator.interactions_used(c)
    c.req = NS(active_player="Sisay1", seq=30)
    assert coordinator.interactions_used(c) == 21
    c.view = NS(turn=4)
    c.req = NS(active_player="Sisay1", seq=31)
    assert coordinator.interactions_used(c) == 1


def test_budget_left_uses_the_loop_executors_cap():
    c = _ctx(params={"sisay_convert_budget": 2990})
    assert coordinator.budget_left(c) == 2989
    coordinator.seed_budget(c.memory, 3, "Sisay1", 950)
    c.req = NS(active_player="Sisay1", seq=0)
    assert coordinator.budget_left(c) == 2990 - 951


def test_an_abandonment_is_recorded_with_its_reason_and_ending_a_dead_loop_is_not():
    c = _ctx()
    mem = {"active": True, "step_kind": "ping"}
    assert coordinator.end_loop(c, "sisay_convert", mem, "Mount Doom's ping is not offered")
    assert mem["active"] is False
    assert not coordinator.end_loop(c, "sisay_convert", mem, "again")          # not live: nothing to explain
    s = coordinator.stats(c.memory)["abandoned"]
    assert s["count"] == 1 and s["by_objective"] == {"sisay_convert": {"Mount Doom's ping is not offered": 1}}
    assert coordinator._mem(c)["explained"]["sisay_convert"] == 3


def test_a_handover_is_explained_but_is_not_an_abandonment():
    c = _ctx()
    coordinator.end_loop(c, "sisay_loops", {"active": True}, "sisay_convert's board", kind="handover")
    s = coordinator.stats(c.memory)
    assert s["abandoned"]["count"] == 0 and s["completed"] == {"sisay_loops:handover": 1}


def test_m0_counts_an_executor_that_ends_without_a_reason_as_silent():
    from commander_lab.agents.csi.metrics import M0
    m = M0()
    m.live_turn["rogthras"] = 4
    rec = {}
    m._end_explained({"csi_coord": {"explained": {"rogthras": 4}}}, "rogthras", True, "x", 4, rec)
    m._end_explained({"csi_coord": {"explained": {"rogthras": 2}}}, "rogthras", True, "stale", 4, rec)
    m._end_explained({}, "rogthras", False, "turn", 5, rec)
    e = m.stats["coord"]["ends"]
    assert (e["explained"], e["silent"], e["turn_ended_live"]) == (1, 1, 1)
    assert e["samples"][0]["objective"] == "rogthras"
