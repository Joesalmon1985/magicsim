"""Which answer goes where: what round 22's games showed (the ids are data/training/failures.json's), each with a case where the old play was right."""
import copy
import json
from pathlib import Path

import pytest

from tests import test_r21_interact as asked

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r22-targets.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(asked, "ROWS", ROWS)


ask = asked.ask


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


# F-001: the only answer to the win that comes next

def test_the_only_answer_to_the_next_win_is_not_spent_on_a_later_one():
    assert ask("next-winner")[0] == "no"                                           # Swords to Plowshares: Kinnan holds Basalt Monolith and plays next


def test_it_is_there_when_that_player_has_the_engine_in_play():
    def kept(row, board, me):
        """The same turns with the answer still in hand."""
        was = copy.deepcopy(ROWS["next-winner"]["rows"][0])
        before = {b["name"]: b for b in was["observation"]["board"]}
        board[me].update(hand=board[me]["hand"] + [c for c in before[me]["hand"] if c["name"] == "Swords to Plowshares"], battlefield=before[me]["battlefield"])
        board["Sisay"]["battlefield"], row["legal"] = before["Sisay"]["battlefield"], was["legal"]
    assert ask("next-winner-casts", kept)[0] == "no"                               # Basalt Monolith on the stack: Bloom Tender is still the dearest target
    pick, why, _ = ask("next-winner-ready", kept)
    assert pick == "Swords to Plowshares" and "goes to Kinnan" in why


def test_it_goes_where_we_hold_another_answer_or_nobody_wins_before():
    def another(row, board, me):
        board[me]["hand"].append({**board[me]["hand"][0], "name": "Deadly Rollick", "id": "h1", "mana_cost": "{3}{B}", "is_land": False, "rules": []})
    assert ask("next-winner", another)[0] == "Swords to Plowshares"
    assert ask("next-winner", asked.bare("Kinnan"))[0] == "Swords to Plowshares"


# F-265: the piece, not the mana it borrows

def test_the_exchange_takes_the_piece_of_the_line_not_the_mana_creature():
    assert ask("exchange-target")[0] == "Marvin, Murderous Mimic"                  # it has Avacyn's Pilgrim's mana ability beside it


def test_a_creature_that_makes_the_mana_itself_is_replaced_by_the_next():
    def change(row, board, me):
        marvin = next(p for p in board["Sisay"]["battlefield"] if p["name"].startswith("Marvin"))
        marvin.update(name="Birds of Paradise", rules=["Flying", "{T}: Add one mana of any color."], power="0", toughness="1")
        next(c for c in row["legal"]["choices"] if c["id"] == marvin["id"])["name"] = "Birds of Paradise"
    assert ask("exchange-target", change)[0] == "Esper Sentinel"
