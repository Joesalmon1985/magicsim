"""Hashaton's searches and its lands: the land goes before a tutor that a counter could tax (F-144), and a tutor does not put a spell in place of the
draw that may be the second land (F-122)."""
import json
from pathlib import Path

import pytest

from tests import test_r21_older_answers as T
from tests.test_r21_develop import _end_step_before_ours

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r21-hashaton-land.json").read_text(encoding="utf-8"))
LANDS, ONE = "two lands and a tutor", "one land and a tutor"


@pytest.fixture(autouse=True)
def rows(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(T, "ROWS", ROWS)


def test_the_land_goes_before_the_tutor():
    # tr-r18 ia-fresh-05 row 44: Demonic Tutor from both lands with two more in hand, and Daze asked for one mana
    name, why, _ = T.ask(LANDS)
    assert name == "Vault of Champions" and "before Demonic Tutor" in why


def test_without_a_land_to_play_the_tutor_is_cast():
    def change(row, me, _all):
        me["hand"] = [h for h in me["hand"] if h["name"] not in ("Vault of Champions", "Flooded Strand")]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] not in ("Vault of Champions", "Flooded Strand")]
    assert T.ask(LANDS, change)[0] == "Demonic Tutor"


def test_with_one_land_and_none_in_hand_mystical_tutor_leaves_the_draw():
    assert T.ask(ONE)[0] in ("pass", "no", None)


def test_with_a_second_land_out_mystical_tutor_is_cast():
    def change(_row, me, _all):
        land = next(c for c in me["battlefield"] if c["name"] == "Sea of Clouds")
        me["battlefield"].append({**land, "id": "x9", "tapped": True})
        _end_step_before_ours(_row, me)                                            # its time: the end of the turn before ours (F-115)
    assert T.ask(ONE, change)[0] == "Mystical Tutor"
