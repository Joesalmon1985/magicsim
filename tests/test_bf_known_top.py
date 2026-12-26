"""A card known on top of our library is a card we hold until we draw it (tr-r17 ia-seen-01 rows 130 to 136: Vampiric Tutor put Thassa's
Oracle there for a win next turn, and Diabolic Intent shuffled it away for Intuition, which the plan valued lower)."""
import json
from pathlib import Path

import pytest

from tests.test_bf_payoff import interactive

ROWS = json.loads((Path(__file__).resolve().parent / "fixtures" / "bf-known-top.json").read_text(encoding="utf-8"))["top"]


@pytest.fixture(autouse=True)
def _exact(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def _without(rows, card):
    """The same prompts without one permanent of an opponent. In the game Collector Ouphe shut Lion's Eye Diamond, and the win Diabolic Intent was
    cast for, the Breach loop by Intuition, was not there (forced case bf-w16)."""
    rows = json.loads(json.dumps(rows))
    for r in rows:
        for p in r["observation"].get("board") or []:
            if not p.get("is_you") and p.get("battlefield"):
                p["battlefield"] = [c for c in p["battlefield"] if c["name"] != card]
    return rows


def test_a_search_worth_less_than_the_card_on_top_is_not_cast():
    name, d, ag = interactive(_without(ROWS, "Collector Ouphe"))
    assert ag.csi_top == ["Thassa's Oracle"]
    assert name != "Diabolic Intent", d.rationale[:300]


def test_the_same_search_is_cast_when_nothing_is_known_on_top():
    name, d, ag = interactive(_without(ROWS[2::2], "Collector Ouphe"))
    assert ag.csi_top == [] and name == "Diabolic Intent", d.rationale[:300]


def test_no_search_for_a_loop_that_collector_ouphe_stops():
    name, d, _ag = interactive(ROWS[2::2])
    assert name != "Diabolic Intent", d.rationale[:300]
