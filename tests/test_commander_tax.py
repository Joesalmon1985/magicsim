"""A commander's tax is counted at every decision (tr-r14 ia-seen-03: Kinnan's second cast was planned for {G}{U}, and the payment the
plan left short tapped an empty Gaea's Cradle)."""

from types import SimpleNamespace as NS

from commander_lab.agents.csi.specialist import _commander_cost
from tests.test_csi import _catalogue

KINNAN = "Kinnan, Bonder Prodigy"


def test_a_commander_that_came_and_went_is_taxed():
    mem = NS()

    def cost(zone=(KINNAN,), field=(), kind="priority"):
        me = NS(name="K", commanders=list(zone), battlefield=[NS(name=KINNAN, rules=[r]) for r in field])
        return _commander_cost(NS(memory=mem, kind=kind, catalogue=_catalogue(), view=NS(me=me, stack=[], hand=[])), KINNAN)
    assert cost() == "{G}{U}"
    assert cost(zone=(), kind="choose_choice") == "{G}{U}"              # being paid: it may still be undone
    assert cost() == "{G}{U}"
    assert cost(zone=()) == cost() == "{2}{G}{U}"                       # cast, and back: countered or dead
    assert cost(zone=(), field=["Commander 2 times played from the command zone."]) == cost() == "{4}{G}{U}"
