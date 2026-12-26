"""Mnemonic Betrayal is cast for what its mana can still cast from the opponents' graveyards (tr-r17 ia-seen-02 row 160)."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import bf_go
from commander_lab.agents.csi.model import Src, replace
from tests.test_bf_payoff import interactive
from tests.test_bluefarm_boards import CAT, state

ROW = json.loads((Path(__file__).resolve().parent / "fixtures" / "bf-betrayal.json").read_text(encoding="utf-8"))["betrayal"]
CARD = "Mnemonic Betrayal"


@pytest.fixture(autouse=True)
def _exact(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def test_the_last_three_lands_are_not_spent_on_it():
    name, d, _ag = interactive([copy.deepcopy(ROW)])
    assert name != CARD, d.rationale[:300]


def held(lands, graves, **kw):
    s = replace(state((), hand=(CARD,)), sources=tuple(Src("Underground Sea", "UB", land=True) for _ in range(lands)), **{"land_drop": False, **kw})
    ctx = NS(kind="priority", catalogue=CAT, choices=[{"id": "p1", "name": CARD, "action": "cast"}, {"id": "p2", "name": "Sol Ring", "action": "cast"}],
             view=NS(opponents=[NS(graveyard=list(g)) for g in graves]))
    return [a for a in bf_go.nothing_to_borrow(NS(rec=lambda act, score, why, **k: act["choice"]), ctx, NS(state=s, base=NS(win_now=NS(acts=()))))]


def test_it_waits_only_while_nothing_there_can_be_paid():
    assert held(3, [["Demonic Tutor"], ["Taiga"]]) == ["p1"]
    assert held(5, [["Demonic Tutor"], []]) == []
    assert held(4, [["Demonic Tutor"], []]) == ["p1"]
    assert held(4, [["Demonic Tutor"], ["Vampiric Tutor"]]) == []
    assert held(6, [["Taiga"], []]) == ["p1"]                                   # a land is not cast
    assert held(3, [["Vampiric Tutor"], []], hand=(CARD, "Lotus Petal")) == []  # the Petal pays
    assert held(2, [["Vampiric Tutor"], []]) == []                              # it cannot be cast at all: nothing to say
