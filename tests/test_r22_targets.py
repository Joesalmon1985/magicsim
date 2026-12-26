"""Which answer goes where: what round 22's games showed (the ids are data/training/failures.json's), each with a case where the old play was right."""
import json
from pathlib import Path

import pytest

from tests import test_r21_interact as asked

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r22-targets.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(asked, "ROWS", ROWS)


ask, drop = asked.ask, asked.drop


def on_top(row, name, whose, *targets):
    """Another object on the stack: the engine lists the top one first."""
    row["observation"]["stack"].insert(0, {"name": name, "owner": whose, "targets": [{"id": i, "name": n} for i, n in targets]})


# F-263: a second answer at the same creature

def test_the_second_answer_waits_while_the_first_takes_its_target():
    assert ask("second-answer")[0] == "no"                                         # Into the Flood Maw at Sisay is on the stack, Snuff Out in hand


def test_it_goes_when_the_first_is_countered_or_aims_at_another():
    assert ask("second-answer", lambda row, _b, _me: on_top(row, "Swan Song", "Sisay", ("x1", "Into the Flood Maw")))[0] == "Snuff Out"

    def another(row, board, _me):
        elf = next(p for p in board["Sisay"]["battlefield"] if p["name"] == "Ignoble Hierarch")
        row["observation"]["stack"][0]["targets"] = [{"id": elf["id"], "name": elf["name"]}]
    assert ask("second-answer", another)[0] == "Snuff Out"


# F-266: a lock over the searches in our hand

def test_the_free_exile_takes_the_lock_over_our_tutors():
    pick, why, _ = ask("agent-target")
    assert pick == "Opposition Agent" and "what it shuts" in why                   # Vampiric and Mystical Tutor, Demonic Counsel in hand


def test_without_a_tutor_in_hand_it_takes_what_stops_our_plays():
    def change(row, board, me):
        board[me]["hand"] = [c for c in board[me]["hand"] if "Tutor" not in c["name"] and c["name"] != "Demonic Counsel"]
    assert ask("agent-target", change)[0] == "Grand Abolisher"
