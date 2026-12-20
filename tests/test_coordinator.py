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
