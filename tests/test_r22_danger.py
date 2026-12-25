"""What round 22's games showed about reading the opponents' danger and answering at the last moment."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r22-danger.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def player(row, name):
    return next(b for b in row["observation"]["board"] if b["name"] == name)


def test_the_card_after_which_we_cannot_lose_is_cast_when_we_would():
    pick, why = ask("squirrels through")                                           # F-260: ia-seen-05 s2 row 177, 27 squirrels past our block
    assert pick == "Angel's Grace" and "27 damage comes through against 27 life" in why

    def higher(row, me):
        me["life"] = 28
    assert ask("squirrels through", higher)[0] == "no"                             # we live: it is kept for the moment we would not

    def before_blocks(row, me):
        row["step"] = row["observation"]["step"] = "DECLARE_ATTACKERS"
    assert ask("squirrels through", before_blocks)[0] == "no"                      # blocks are still to come

    def empty(row, me):
        player(row, "BlueFarm")["library_size"] = 1
    pick, why = ask("oracle alone", empty)                                         # ia-seen-03 s0 row 190, had the Consultation resolved
    assert pick == "Angel's Grace" and "wins the game for BlueFarm" in why
    assert ask("oracle alone")[0] == "no"                                          # 28 cards left: the trigger does nothing
