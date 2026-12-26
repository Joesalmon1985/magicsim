"""The interaction part's mistakes in the owner's games of 26 December 2026: each recorded row of a pilot's seat, and cases beside it in which the rule has to answer
otherwise."""
import json
from pathlib import Path

import pytest

from tests import test_r21_interact as asked

ROWS = json.loads((Path(__file__).parent / "fixtures" / "v10-owner.json").read_text(encoding="utf-8"))
PACT = "Pact of Negation"


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(asked, "ROWS", ROWS)


ask = asked.ask


# a debt that comes due after the game is won

DACK = "Dack Fayden, Helping Hand"


def test_the_pact_goes_over_our_winning_spell_although_the_upkeep_could_not_pay():
    pick, why, _ = ask("own-pact")
    assert pick == PACT and DACK in why


def test_it_waits_where_a_second_answer_stands_that_we_cannot_meet():
    def two(row, _board, _me):
        if row["observation"].get("stack"):
            row["observation"]["stack"].insert(0, {"owner": "Kinnan", "name": "Force of Will", "targets": [{"name": DACK}]})
    assert ask("own-pact", two)[0] == "no"


def test_it_waits_where_the_spell_it_saves_does_not_win():
    def small(row, _board, _me):
        for it in row["observation"].get("stack") or []:
            if it["name"] == DACK:
                it["name"] = "Grand Abolisher"
            for t in it.get("targets") or []:
                t["name"] = "Grand Abolisher"
        row["observation"]["board"] = [dict(b, hand=[h for h in b.get("hand") or [] if h["name"] != DACK]) if b.get("hand") else b for b in row["observation"]["board"]]
        row["legal"]["choices"] = [c for c in row["legal"].get("choices") or [] if c["name"] != DACK]
    assert ask("own-pact", small)[0] == "no"
