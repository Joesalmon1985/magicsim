"""The same sources named in another order are the same payment: one that failed is not sent again reordered."""

from types import SimpleNamespace

from commander_lab.agents.csi import sisay_dev
from commander_lab.agents.csi.player import CsiPlayer


def _retry(sent, last, other=""):
    ctx = SimpleNamespace(choices=[{"id": "p1", "name": "Rhystic Study", "action": "cast"}], catalogue=None,
                          memory=SimpleNamespace(csi_retry_pay={"Rhystic Study": (other, last)}))
    return CsiPlayer._retry_payment(ctx, {"choice": "p1", **({"mana_plan": sent} if sent else {})})


def test_an_undone_payment_in_another_order_goes_out_the_other_way():
    assert _retry("p3,p2:1", "p2:1,p3") == {"choice": "p1", "auto_tap": True}
    assert _retry("p2:1,p3", "p2:1,p3") == {"choice": "p1", "auto_tap": True}
    assert _retry("", "", "p2,p3") == {"choice": "p1", "mana_plan": "p2,p3"}


def test_another_payment_is_left_alone():
    assert _retry("p2:0,p3", "p2:1,p3") is None         # the same land for another colour
    assert _retry("p2:1,p4", "p2:1,p3") is None
    assert _retry("p2:1,p3", "") is None                # the bridge's own payment failed, not this one


def test_a_failed_search_payment_is_known_in_any_order():
    mem = {"bad_plans": ["p2:1,p3,WHITE"]}
    assert sisay_dev._failed(mem, "WHITE,p3,p2:1") and sisay_dev._failed(mem, "p2:1,p3,WHITE")
    assert not sisay_dev._failed(mem, "WHITE,p3,p2:0") and not sisay_dev._failed(mem, "p3,p2:1")
    assert not sisay_dev._failed({}, "p3")
