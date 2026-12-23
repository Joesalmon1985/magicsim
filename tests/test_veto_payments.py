"""A veto marked any_payment holds for every payment another part would make for the cast (csi/arbiter.py)."""

import pytest

from commander_lab.agents.csi.arbiter import arbitrate_levels
from commander_lab.agents.generalist.core import Recommendation
from commander_lab.decisions import LegalSpec

LEGAL = LegalSpec(response_type="select", choices=[{"id": i, "name": i, "action": "cast"} for i in ("p1", "p2")])
CAST, PAID = {"choice": "p1"}, {"choice": "p1", "mana_plan": "p7,p8"}


def rec(action, score, level, **features):
    return Recommendation(action, score, "why", "csi", features={"csi_level": level, **features})


def chosen(*recs):
    return arbitrate_levels([rec({"choice": "no"}, 0.5, 6), *recs], {}, LEGAL).action


@pytest.mark.parametrize("veto, support, holds", [(4, 5, True), (4, 6, True), (4, 3, False), (3, 3, True), (3, 2, False), (2, 2, True), (2, 1, False)])
def test_the_paid_cast_is_vetoed_at_the_same_level(veto, support, holds):
    for v in (rec(CAST, -150.0, veto, any_payment=True), rec(PAID, -150.0, veto)):
        assert chosen(rec(PAID, 60.0, support), v) == ({"choice": "no"} if holds else PAID)


def test_an_unmarked_veto_leaves_a_plan_its_own_use_of_the_card():
    """'No interaction in goldfish' vetoes Snap at an opponent; the plan casts it on our own Eternal Witness."""
    assert chosen(rec(PAID, 420.0, 3), rec(CAST, -1000.0, 2)) == PAID
    # and a marked veto beside it spreads with its own level only
    assert chosen(rec(PAID, 420.0, 3), rec(CAST, -1000.0, 2), rec(CAST, -150.0, 4, any_payment=True)) == PAID


def test_another_cast_and_another_payment_stand():
    other = {"choice": "p2", "mana_plan": "p7"}
    assert chosen(rec(PAID, 60.0, 5), rec(other, 40.0, 5), rec(CAST, -150.0, 4, any_payment=True)) == other
    way = {"choice": "p1", "mana_plan": "p9"}                       # a veto on one payment is about that payment
    assert chosen(rec(PAID, 60.0, 5), rec(way, 40.0, 5), rec(PAID, -150.0, 4)) == way
