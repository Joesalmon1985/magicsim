"""The first untap of an engine whose payment the engine does not see (tr-r13b ia-fresh-06: Lotus Petal beside Kinnan and Nyxbloom
Ancient makes four mana, Basalt Monolith's untap was not listed, and the committed win was given up)."""

import pytest

from commander_lab.agents.csi import win_exec as X
from commander_lab.agents.csi import win_search as W
from tests.test_kin_setup import decided
from tests.test_win_exec import BASALT, FINALE, KINNAN, NYX, PROPHET, board, context

LIB = [FINALE, NYX, "Llanowar Elves", "Birds of Paradise"]
PETAL, PACK = "Lotus Petal", "Stonework Packbeast"


def first(bf, listed=False, tapped=(BASALT,), **kw):
    """The first action of the proved win; ``listed``: the engine offers the untap."""
    p = board((KINNAN, BASALT, PROPHET, PACK, *bf), lib=LIB, tapped=tapped, **kw)
    r = W.prove(p)
    if r is None:
        return p, None, "no win"
    rock = next(b for b in p.bf if b.name == BASALT)
    ch = [{"id": str(rock.id), "name": BASALT, "action": "activate", "index": 0}] if listed else []
    return (p, *X.next_action(context(p, choices=ch), p, r))


def name(p, act):
    ch = act.action["choice"]
    return next(b.name for b in p.bf if ch == "mana:" + str(b.id))


def test_the_recorded_row_floats_the_petal():
    got, d, _ = decided("petal-behind-nyxbloom", "csi-001")
    assert got == "mana:" + PETAL and "committed" in d.rationale


def test_the_payment_is_floated_when_the_untap_is_not_listed():
    p, act, why = first((NYX, PETAL))
    assert why == "" and name(p, act) == PETAL and "first untap" in act.why


def test_a_listed_untap_is_activated_at_once():
    p, act, _ = first((NYX, PETAL), listed=True)
    assert not act.action["choice"].startswith("mana:") and act.ability == "untap"


def test_a_source_that_stays_is_floated_before_one_that_is_sacrificed():
    p = board((KINNAN, BASALT, "Arcane Signet", PETAL), lib=LIB, tapped=(BASALT,))
    pay = W.pays(p, "{4}", ability=True)[0]
    tap = X.float_next(p, W.Step("engine", BASALT, cost="{4}", pay=pay))
    assert tap.name == "Arcane Signet"


def test_near_misses():
    assert first((PETAL,))[1] is None                                   # two mana: the untap cannot be paid
    assert first((NYX, PETAL), tapped=(BASALT, PETAL))[1] is None        # nothing left to tap
    p = board((KINNAN, BASALT, NYX, PETAL), lib=LIB, tapped=(BASALT,), pool={"G": 3})
    pay = W.pays(p, "{3}", ability=True)[0]
    assert X.float_next(p, W.Step("engine", BASALT, cost="{3}", pay=pay)) is None      # floating already: no Petal for nothing
