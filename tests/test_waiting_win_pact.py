"""A win that waits for our own triggers keeps its mana from payments we may refuse, never from one that loses the game
(tests/fixtures/waiting-win-pact-rows.json: tr-r15b ia-fresh-02, Sisay's upkeep with Pact of Negation's trigger)."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.coordinator import _optional_payment
from tests.test_pay_legal_mana import _agent, _decide

ROWS = json.loads((Path(__file__).parent / "fixtures" / "waiting-win-pact-rows.json").read_text(encoding="utf-8"))
EMIEL = "Whenever another creature enters the battlefield under your control, you may pay {G/W}. If you do, put a +1/+1 counter on it."


def _pays(asks=None):
    a = _agent(ROWS["upkeep"])
    d = _decide(a, copy.deepcopy(ROWS["upkeep"]))
    assert d.params == {"choice": "no"} and "a win is on the board" in d.rationale          # the win is there, behind the trigger
    row = copy.deepcopy(ROWS["pay"])
    if asks is not None:
        row["observation"]["stack"][-1]["ability_text"] = asks
    return _decide(a, row)


def test_pact_is_paid_with_a_win_on_the_board():
    assert _pays().params == {"choice": "yes"}
    kept = _pays(EMIEL)                                                 # near miss: refusing this costs nothing
    assert kept.params == {"choice": "no"} and "its mana is kept" in kept.rationale


@pytest.mark.parametrize("asks,optional", [
    ("", True), (EMIEL, True), ("Whenever you cast a spell, you may pay {W/B}. If you do, each opponent loses 1 life.", True),
    ("At the beginning of your next upkeep, pay {3}{U}{U}. If you don't, you lose the game.", False),
    ("At the beginning of your upkeep, sacrifice this enchantment unless you pay {2}.", False)])
def test_the_price_of_a_refusal_is_read_from_what_asks(asks, optional):
    assert _optional_payment("Pay {2}?", asks) is optional
