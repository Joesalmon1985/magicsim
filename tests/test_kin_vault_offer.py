"""Mana Vault's upkeep offer under Kinnan: {4} of lands and rocks for four colourless is no gain when the turn's plays go with it
(tr-r19 ia-fresh-02 seat 1 rows 114 and 115: Moonsilver Key stayed in hand on the turn before the promised win)."""
from __future__ import annotations

import json

import pytest

from commander_lab.agents.csi import kinnan_dev as K
from tests.test_kin_r16ia import ROOT, ask, pilot

ROW = json.loads((ROOT / "tests/fixtures/kin-vault-offer.json").read_text(encoding="utf-8"))["114"]


def test_the_price_is_not_paid_out_of_the_turn_before_the_win():
    d = ask(pilot(), ROW)
    assert d.params["choice"] == "no" and "the next turn wins without it" in d.rationale


@pytest.mark.parametrize("kept,paid,says", [(17.8, 9.1, "no"), (15.0, 26.0, None), (9.0, 9.0, None), (K.WIN_NEXT + 1, 20.0, "no")])
def test_no_more_mana_is_never_a_reason_to_pay(monkeypatch, kept, paid, says):
    """What the plays of the turn are worth, kept and paid: worse is refused; better or the same is left to the older rules."""
    worth = iter([kept, paid])
    monkeypatch.setattr(K, "setup", lambda pos, *_a: (next(worth, 0.0), 0.0, [], None))
    d = ask(pilot(), ROW)
    assert ("kinnan dev: Mana Vault stays tapped" in d.rationale) == (says == "no") and "kinnan dev: untap Mana Vault" not in d.rationale
