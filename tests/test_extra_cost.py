"""A kicker is paid only beside its spell (csi/extra_cost.py): training round 16's Orim's Chant (ia-fresh-06 rows 55 and 56), from the
seat's own decision records (tests/fixtures/extra-cost.json), each with its near miss."""
import copy
import json

import pytest

from commander_lab.agents.csi import extra_cost, resources
from tests.test_pact_debt import ROOT, _ctx, _me, _pilot, _request

ROWS = json.loads((ROOT / "tests/fixtures/extra-cost.json").read_text(encoding="utf-8"))
CHANT = "Orim's Chant"


def _row(k):
    return copy.deepcopy(ROWS[k])


def _white(row, n=1):
    """``n`` more lands that make white."""
    sea = next(x for x in _me(row)["battlefield"] if x["name"] == "Tundra")
    _me(row)["battlefield"] += [dict(copy.deepcopy(sea), id=f"p97{i}", tapped=False) for i in range(n)]
    return row


def _answer(row, needed=None):
    p = _pilot("Hashaton")
    if needed is not None:
        p.memory.__dict__[extra_cost.NEEDED] = (row["turn"], CHANT, needed)
    return p.decide(_request(row)).params["choice"]


def test_a_kicker_that_cannot_be_paid_is_declined():
    assert _row("kicker")["message"] == "Pay Kicker {W} ?" and _answer(_row("kicker")) == "no"
    assert _answer(_row("kicker"), needed=True) == "no"         # Tundra and Mana Vault: one white


def test_with_the_mana_for_both_the_reason_for_the_cast_decides():
    assert _answer(_white(_row("kicker"))) == "yes"             # nothing is known: as before
    assert _answer(_white(_row("kicker")), needed=True) == "yes"
    assert _answer(_white(_row("kicker")), needed=False) == "no"


def test_what_the_plan_already_took_does_not_pay_the_kicker():
    row = _white(_row("kicker"))
    p = _pilot("Hashaton")
    ctx = _ctx(p, row)
    assert extra_cost.together(ctx, CHANT, "{W}")
    ids = [s.id for s in resources.read(ctx) if "W" in s.colours]
    p.memory.__dict__["csi_cast_try"] = (CHANT, (), ",".join(dict.fromkeys(ids)), "p13")
    assert not extra_cost.together(ctx, CHANT, "{W}")


@pytest.mark.parametrize("needed,taps", [(True, 2), (False, 1)])
def test_the_payment_is_made_for_the_kicker_the_reason_needs(needed, taps):
    row = _white(_row("chant"))
    p = _pilot("Hashaton")
    p.memory.__dict__[extra_cost.NEEDED] = (row["turn"], CHANT, needed)
    c = next(c for c in row["legal"]["choices"] if c["name"] == CHANT)
    plan = extra_cost.plan(_ctx(p, row), {"choice": str(c["id"])}, "p337:0")
    assert len({e.partition(":")[0] for e in plan.split(",")}) == taps
