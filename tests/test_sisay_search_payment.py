"""Sisay's search payment (training round 7): the plan paid the search with Sisay's own spell-only mana, the bridge
cancelled the payment ('tap target not available': it never taps the object it pays for), no target prompt came and
the same plan was sent again on later turns. Rows are recorded decisions of tr-r07 (tests/fixtures/
sisay-search-payment.json; each row's ``_source`` names its game, seat file and 1-based row)."""
import copy
import json
from pathlib import Path

from commander_lab.agents.csi import sisay_dev as sd
from tests.test_competitive import _replay
from tests.test_sisay_development import _agent, _is_search

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/sisay-search-payment.json").read_text(encoding="utf-8"))


def _row(k):
    return copy.deepcopy(ROWS[k])


def _decide(row, agent=None):
    req = _replay(row)
    req.player_name = row["player"]
    a = agent or _agent(row)
    return a, a.decide(req)


def _entries(plan):
    return [e.partition(":")[0] for e in (plan or "").split(",") if e]


def test_cauldron_search_is_not_paid_with_sisays_own_mana():
    """gf g01-77b9 Sisay2 row 225: Agatha's Soul Cauldron out, Pilgrim, Boseiju, Mana Confluence, Otawara, Tundra,
    Tropical Island untapped. The plan 'p61,p65,p10:0,p344,p62' tapped Sisay (p10) for the third colour."""
    row = _row("77b9-225")
    assert _is_search(next(c for c in row["legal"]["choices"] if c.get("id") == "p10"))
    _, d = _decide(row)
    assert d.params["choice"] == "p10"
    plan = d.params.get("mana_plan")
    assert plan, d.rationale
    ids = _entries(plan)
    assert "p10" not in ids, plan
    assert len(ids) == len(set(ids)) == 5, plan
    # with the Cauldron any mana pays any colour: the plan takes the painless lands (Tundra p431, Tropical Island
    # p432) and spares Mana Confluence's life
    assert {"p61", "p65", "p62"} <= set(ids) and "p344" not in ids, plan


def test_a_search_without_cauldron_never_uses_sisays_restricted_mana():
    """Same row with the Cauldron gone: Sisay's 'legendary spell only' mana pays no ability, so with only one
    source of B/R left there is no explicit plan (the bridge pays or the search waits)."""
    row = _row("77b9-225")
    for p in row["observation"]["board"]:
        if p.get("is_you"):
            p["battlefield"] = [x for x in p["battlefield"] if x["name"] != "Agatha's Soul Cauldron"]
    _, d = _decide(row)
    # the pilot no longer activates a search it cannot pay (it casts a tutor with Sisay's {C} instead); whatever it
    # does, a search is never paid by Sisay
    assert d.params.get("choice") != "p10" or "p10" not in _entries(d.params.get("mana_plan"))


def test_recorded_self_tap_rows_no_longer_tap_the_paying_source():
    for k in ("1a75-99",):
        row = _row(k)
        _, d = _decide(row)
        assert "p10" not in _entries(d.params.get("mana_plan")), (k, d.params)


def test_a_search_that_draws_no_prompt_is_recorded_and_its_plan_not_resent():
    """Row 225 then row 226 (the same turn, no target prompt between): the failure is noticed, the plan is marked
    bad, and a later turn that computes the same plan sends none."""
    row = _row("77b9-225")
    a, d = _decide(row)
    plan = d.params.get("mana_plan")
    mem = a_mem(a)
    assert mem["sent"]["plan"] == plan and not mem["sent"]["prompted"]
    r2 = _row("77b9-226")
    _decide(r2, a)
    mem = a_mem(a)
    assert mem["failed_searches"] == 1 and plan in mem["bad_plans"]
    # the same board on a later turn: the same payment is not sent again
    later = _row("77b9-225")
    later["turn"] = row["turn"] + 1
    _, d3 = _decide(later, a)
    assert d3.params.get("mana_plan") != plan


def a_mem(agent):
    return agent.memory.__dict__.get(sd.MEM) if hasattr(agent, "memory") else None


def test_repair_replaces_the_recorded_plan():
    """csi/payment.py on the recorded row 225: the competitive plan taps the permanent being activated (p10)."""
    from commander_lab.agents.csi import payment
    row = _row("77b9-225")
    a = _agent(row)
    seen = {}
    real = payment.repair

    def spy(ctx, st, action, plan):
        seen["in"], seen["out"] = plan, real(ctx, st, action, "p61,p65,p10:0,p344,p62")
        seen["bad"] = payment.bad_entries(ctx, payment.activated(ctx, action)[2], "p61,p65,p10:0,p344,p62")
        return real(ctx, st, action, plan)
    payment.repair = spy
    try:
        req = _replay(row)
        req.player_name = row["player"]
        a.decide(req)
    finally:
        payment.repair = real
    assert seen["bad"] == ["p10:0"]
    assert seen["out"] and "p10" not in _entries(seen["out"]) and len(_entries(seen["out"])) == 5, seen


def a_mem(agent):
    return agent.memory.__dict__.get(sd.MEM) if hasattr(agent, "memory") else None

