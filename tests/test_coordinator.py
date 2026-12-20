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


# ---- decisions: the live step, the handler that answered, the unexpected prompt ---------------------------------------

import copy  # noqa: E402

from commander_lab.agents.competitive.combo import INTENT, intent  # noqa: E402
from commander_lab.agents.csi import sisay_convert as sc  # noqa: E402
from tests.test_mana_cushion import ROWS, _agent, _req  # noqa: E402


def _live_ping_row():
    row = copy.deepcopy(ROWS["bf9e-368"])
    row["legal"]["choices"] = [{"index": 0, "description": "Blue"}, {"index": 1, "description": "Red"},
                               {"index": 2, "description": "White"}]
    a = _agent(row, "sisay")
    mem = a.memory.__dict__
    mem[sc.MEM] = {"key": [row["turn"], row["active_player"]], "active": True, "reason": "", "steps": 3,
                   "step_kind": "ping", "colours": [], "ping_colours": ["B", "R"], "split": None, "untap_pid": ""}
    mem[INTENT] = dict(intent(sc.DOOM, "damage to each opponent"), by=sc.MEM, step=3, turn=row["turn"])
    return a, row


def test_a_prompt_of_a_live_step_is_counted_under_the_handler_that_answered_it():
    a, row = _live_ping_row()
    d = a.decide(_req(row))
    assert d.params == {"choice": "1"}
    s = coordinator.stats(a.memory)
    assert s["prompts"] == 1 and s["unexpected"]["count"] == 0
    assert s["handled"] == {"sisay_convert:sisay_convert": 1}


def test_a_prompt_no_handler_recognises_during_a_live_step_is_an_unexpected_prompt():
    a, row = _live_ping_row()
    row["message"] = "Choose a thing nobody planned for"        # not a colour prompt: sisay_convert has no answer
    row["legal"]["choices"] = [{"index": 0, "description": "Alpha"}, {"index": 1, "description": "Beta"}]
    a.decide(_req(row))
    u = coordinator.stats(a.memory)["unexpected"]
    assert u["count"] == 1
    assert list(u["by_key"]) == [f"sisay_convert/ping/{u['samples'][0]['kind']}"]
    smp = u["samples"][0]
    assert smp["objective"] == "sisay_convert" and smp["step"] == "ping"
    assert smp["message"].startswith("Choose a thing") and smp["choices"] == ["Alpha", "Beta"]
    assert smp["answered_by"]


def test_no_live_step_no_unexpected_prompt():
    a, row = _live_ping_row()
    a.memory.__dict__[sc.MEM]["active"] = False
    row["message"] = "Choose a thing nobody planned for"
    a.decide(_req(row))
    assert coordinator.stats(a.memory)["unexpected"]["count"] == 0
    assert coordinator.stats(a.memory)["prompts"] == 0
