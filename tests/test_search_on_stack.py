"""Silence while a permanent's search is on the stack: its card is found, and not cast this turn (csi/interact/moment.py)."""

import json

import pytest

from tests.test_answer_mode import ROOT, ask, pilot, seat

ROW = json.loads((ROOT / "tests/fixtures/search-on-stack.json").read_text(encoding="utf-8"))["wishclaw"]


def ability(row):
    return next(it for it in row["observation"]["stack"] if it.get("ability_text"))


def test_silence_meets_the_search():
    """tr-r16 ia-fresh-02 row 340: Wishclaw Talisman's ability, eight mana left, and Dack Fayden wins once it is found."""
    assert ask(pilot("sisay"), ROW) == "Silence"


@pytest.mark.parametrize("change", [lambda row: ability(row).update(ability_text="{1}, {T}: Draw a card."),
                                    lambda row: ability(row).update(controller=row["player"], owner=row["player"]),
                                    lambda row: [p.update(tapped=True) for p in seat(row, "Hashaton")["battlefield"]]],
                         ids=["it finds nothing", "it is our own", "no mana for what it finds"])
def test_and_waits_otherwise(change):
    assert ask(pilot("sisay"), ROW, change) == "pass"
