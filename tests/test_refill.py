"""A graveyard put back into the library as the answer to a win with an empty library (csi/interact/graves.py), and the prompts after it."""

import json

import pytest

from tests.test_answer_mode import COMMANDERS, ROOT, ask, pilot, seat

COMMANDERS.setdefault("kinnan", ("Kinnan, Bonder Prodigy",))
ROWS = json.loads((ROOT / "tests/fixtures/refill.json").read_text(encoding="utf-8"))


def test_endurance_answers_the_oracle_once_the_library_is_gone():
    """tr-r16 ia-seen-06 row 91: library 0, three cards in the graveyard, devotion 2. RogSi won with Endurance in our hand."""
    assert ask(pilot("kinnan"), ROWS["oracle"]) == "Endurance"


def test_not_before_the_library_is_gone():
    """Row 90: Demonic Consultation is still on the stack, and would exile the cards put back as well."""
    assert ask(pilot("kinnan"), ROWS["before"]) == "pass"


def small_graveyard(row):
    del seat(row, "RogSi")["graveyard"][1:]


def full_library(row):
    seat(row, "RogSi")["library_size"] = 40


def one_more_exiler(row):
    row["observation"]["stack"].insert(0, {"name": "Tainted Pact", "owner": "RogSi", "controller": "RogSi"})


def stopped_already(row):
    row["observation"]["stack"].insert(0, {"name": "Louisoix's Sacrifice", "owner": "Sisay", "controller": "Sisay", "targets": [{"name": "Thassa's Oracle"}]})


@pytest.mark.parametrize("change", [small_graveyard, full_library, one_more_exiler, stopped_already])
def test_endurance_waits(change):
    assert ask(pilot("kinnan"), ROWS["oracle"], change) == "pass"


def after(row, part, item):
    row.update(ROWS[part])
    row["observation"]["stack"].insert(0, item)


def test_it_is_evoked_when_its_mana_is_not_there():
    p = pilot("kinnan")
    ask(p, ROWS["oracle"])
    assert ask(p, ROWS["oracle"], lambda row: after(row, "pay", {"name": "Endurance", "owner": "Kinnan", "controller": "Kinnan"})).startswith("Cast with Evoke")


def test_its_trigger_names_the_player_who_would_win():
    def change(row):
        after(row, "target", ROWS["trigger"])
        row["legal"] = {**row["legal"], "choices": [{"name": b["name"], "target_type": "player", "index": i, "id": f"p{i + 1}", "is_you": b["name"] == "Kinnan"}
                                                    for i, b in enumerate(row["observation"]["board"])]}
    assert ask(pilot("kinnan"), ROWS["oracle"], change) == "RogSi"
