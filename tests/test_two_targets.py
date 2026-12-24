"""Deflecting Swat at a spell with several targets, one of them ours (csi/interact/answers.py)."""

import json

import pytest

from tests.test_answer_mode import ROOT, ask, pilot, seat

ROW = json.loads((ROOT / "tests/fixtures/two-targets.json").read_text(encoding="utf-8"))["bounce"]
SISAY = "Sisay, Weatherlight Captain"
MINE, THEIRS = 1, 0                  # This Town Ain't Big Enough's targets in the row: Rograkh of its own caster, then our commander


def spell(row):
    return next(it for it in row["observation"]["stack"] if it["name"] == "This Town Ain't Big Enough")


def swat(row, **legal):
    """The Swat resolves: the engine asks target by target, then for the new one (its words as in the game of scenarios/skip/ia-swat-two.toml)."""
    row["observation"]["stack"].append({"owner": row["player"], "name": "Deflecting Swat", "targets": [{"name": "This Town Ain't Big Enough", "id": "p1"}]})
    row["legal"] = legal


def which(i, name):
    def change(row):
        row.update(decision_type="GAME_ASK", message=f"Change this {i} of 2 target: {name}?")
        swat(row, response_type="boolean", respond_with="choice=yes or choice=no", choices=[])
    return change


def answer(p, change):
    import copy

    from tests.test_answer_mode import _replay
    row = copy.deepcopy(ROW)
    change(row)
    req = _replay(row)
    req.player_name = row["player"]
    return p.decide(req).params.get("choice")


def test_our_commander_is_one_of_two_targets():
    """tr-r16 ia-seen-02 row 92: Sisay went back with the Swat free in hand."""
    assert ask(pilot("sisay"), ROW) == "Deflecting Swat"


def test_only_ours_gets_a_new_target():
    p = pilot("sisay")
    ask(p, ROW)
    assert answer(p, which(1, "Rograkh, Son of Rohgahh")) == "no" and answer(p, which(2, SISAY)) == "yes"


def test_the_new_target_is_an_opponents_and_not_one_it_has():
    def new(row):
        row.update(decision_type="GAME_TARGET", message="Select a nonland permanent")
        cards = [{"id": c["id"], "name": c["name"], "target_type": "permanent", **({} if b["name"] == row["player"] else {"controller": b["name"]})}
                 for b in row["observation"]["board"] for c in b["battlefield"]]
        swat(row, response_type="index", required=True, choices=[{**c, "index": i} for i, c in enumerate(cards)])
    p = pilot("sisay")
    ask(p, ROW)
    pick = answer(p, new)
    owner = next(b for b in ROW["observation"]["board"] if any(c["id"] == pick for c in b["battlefield"]))
    assert owner["name"] != "Sisay" and next(c["name"] for c in owner["battlefield"] if c["id"] == pick) != "Rograkh, Son of Rohgahh"


@pytest.mark.parametrize("change", [lambda row: spell(row)["targets"].pop(MINE), lambda row: spell(row).update(targets=[])],
                         ids=["only their own", "no target"])
def test_and_it_stays_where_nothing_of_ours_is_hit(change):
    assert ask(pilot("sisay"), ROW, change) == "pass"


def test_misdirection_needs_a_single_target():
    def held(row):
        next(c for c in row["legal"]["choices"] if c["name"] == "Deflecting Swat")["name"] = "Misdirection"
        me = seat(row, "Sisay")
        for z in ("hand", "your_hand"):
            for c in me.get(z) or []:
                if isinstance(c, dict) and c["name"] == "Deflecting Swat":
                    c["name"] = "Misdirection"
    assert ask(pilot("sisay"), ROW, held) == "pass"
