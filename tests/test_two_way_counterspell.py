"""A counterspell that can also destroy is not held for want of a spell to counter (F-228: r21 ia-fresh-14 s1 row 43, Red Elemental Blast and Kinnan)."""
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi.specialist import CsiSpecialist
from tests.test_answer_mode import _catalogue

CAT = _catalogue()


def held(card, *board, goldfish=0, alive=True):
    me = NS(rec=lambda action, score, why, **k: NS(action=action, score=score), p=lambda name, d=None: goldfish if name == "csi_goldfish" else d)
    me._destroys_too = lambda ctx, name: CsiSpecialist._destroys_too(me, ctx, name)
    ctx = NS(catalogue=CAT, choices=[{"id": "h1", "name": card, "action": "cast"}],
             view=NS(me=NS(name="us"), stack=[], opponents=[NS(alive=alive, battlefield=[NS(name=n) for n in board])]))
    return bool(CsiSpecialist._hold_interaction(me, ctx))


def test_it_is_free_to_be_weighed_with_a_blue_permanent_in_play():
    assert not held("Red Elemental Blast", "Forest", "Kinnan, Bonder Prodigy")


@pytest.mark.parametrize("case", [dict(card="Red Elemental Blast", board=["Forest", "Llanowar Elves"]), dict(card="Force of Will", board=["Kinnan, Bonder Prodigy"]),
                                  dict(card="Red Elemental Blast", board=["Kinnan, Bonder Prodigy"], goldfish=1),
                                  dict(card="Red Elemental Blast", board=["Kinnan, Bonder Prodigy"], alive=False)])
def test_otherwise_it_is_held(case):
    assert held(case.pop("card"), *case.pop("board"), **case)
