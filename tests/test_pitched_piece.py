"""A card of a line of ours is exiled for Force of Will only where the game ends otherwise (csi/interact/answers.py, counters.py)."""

import json

import pytest

from tests.test_answer_mode import ROOT, ask, pilot, seat

ROWS = json.loads((ROOT / "tests/fixtures/pitched-piece.json").read_text(encoding="utf-8"))
FORCE = "Force of Will"


def test_the_last_blue_card_goes_when_they_win_now():
    """tr-r16 ia-seen-01 row 254: Chord of Calling won the game on that turn, and Thassa's Oracle was the only other blue card."""
    assert ask(pilot(), ROWS["chord"]) == FORCE


def another_spell(name):
    def change(row):
        row["observation"]["stack"][0]["name"] = name
    return change


@pytest.mark.parametrize("name", ["Sylvan Library", "Birds of Paradise"])
def test_the_piece_stays_for_a_spell_that_does_not_win(name):
    assert ask(pilot(), ROWS["chord"], another_spell(name)) == "pass"


def test_no_blue_card_no_force():
    def change(row):
        me = seat(row, "BlueFarm")
        me["hand"] = [c for c in me["hand"] if c["name"] != "Thassa's Oracle"]
    assert ask(pilot(), ROWS["chord"], change) == "pass"


def exile(others):
    def change(row):
        me = seat(row, "BlueFarm")
        me["hand"] = [c for c in me["hand"] if c["name"] != FORCE] + [{"name": n, "id": f"x{i}", "mana_cost": "{U}", "rules": []} for i, n in enumerate(others)]
        row["observation"]["stack"].insert(0, {"name": FORCE, "owner": "BlueFarm", "controller": "BlueFarm"})
        blue = [c for c in me["hand"] if c["name"] in ("Thassa's Oracle", *others)]
        row.update(ROWS["exile"], legal={**ROWS["exile"]["legal"], "choices": [{"name": c["name"], "id": c["id"], "index": i, "target_type": "card"} for i, c in enumerate(blue)]})
    return change


def test_the_exile_prompt_takes_the_piece_only_when_it_is_alone():
    for others, want in (([], "Thassa's Oracle"), (["Mystic Remora"], "Mystic Remora")):
        p = pilot()
        ask(p, ROWS["chord"])
        assert ask(p, ROWS["chord"], exile(others)) == want
