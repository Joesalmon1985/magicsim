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


def test_a_sisay_kept_in_hand_is_cast_and_counted_without_tax():
    """Bounced, she stays in hand (22c9409): that cast costs {2}{W} and adds nothing to the next one from the command zone."""
    from commander_lab.agents.csi.sisay_dev import SISAY, _sisay_plays
    mem = NS()

    def plays(zone="", played=0):
        me = NS(name="S", commanders=[SISAY] * (zone == "command"),
                battlefield=[NS(name=SISAY, rules=[f"Commander {played} times played from the command zone."])] * (zone == "field"))
        stack = [{"name": SISAY, "owner": "S"}] * (zone == "stack")
        return _sisay_plays(NS(memory=mem, kind="priority", view=NS(me=me, stack=stack, hand=[NS(name=SISAY)] * (zone == "hand"))))
    assert [plays("command"), plays("stack"), plays("stack"), plays("field", 1)] == [0, 1, 1, 1]
    assert [plays("hand"), plays("stack"), plays("graveyard"), plays("command")] == [1, 1, 1, 1]        # from hand, and countered
    assert [plays("stack"), plays("command")] == [2, 2]                                                    # near miss: from the zone again
    mem.csi_cmd_tax = {SISAY: 3}                    # one more came and went between two decisions
    assert plays("command") == 3
