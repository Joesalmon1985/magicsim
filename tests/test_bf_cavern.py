"""Cavern of Souls names Thassa's Oracle's type once Tymna the Weaver does not need its colours (tr-r16 gf-seen-03 row 16: Human was named
with the Oracle in hand and one other blue source), and the card model pays by the type that was named."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.model import CAVERN, ORACLE, TYMNA, Act, Src, apply, cast_from_command, replace
from tests.test_bf_payoff import interactive
from tests.test_bf_tutors import _play
from tests.test_bluefarm_boards import CAT, state

ROWS = json.loads((Path(__file__).resolve().parent / "fixtures" / "bf-cavern.json").read_text(encoding="utf-8"))
TWO = (Src("Watery Grave", "UB", land=True), Src(CAVERN, "C", land=True))


@pytest.fixture(autouse=True)
def _exact(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def named(row, d):
    if "text" in d.params:
        return d.params["text"]
    return row["legal"]["choices"][int(d.params["choice"])]["description"]


def test_the_oracle_in_hand_gets_the_type():
    row = ROWS["goldfish"]
    assert named(row, _play([row])[1]) in ("Merfolk", "Wizard")


def test_against_opponents_too_once_tymna_is_out():
    row = ROWS["tymna out"]
    assert named(row, interactive([row])[1]) in ("Merfolk", "Wizard")


def test_a_type_the_prompt_lists_is_chosen_from_the_list():
    row = copy.deepcopy(ROWS["goldfish"])
    row["legal"]["choices"].append({"index": len(row["legal"]["choices"]), "description": "Merfolk"})
    d = _play([row])[1]
    assert "text" not in d.params and named(row, d) == "Merfolk"


def test_a_goldfish_game_without_the_oracle_names_as_before():
    row = ROWS["one land"]
    assert named(row, _play([row])[1]) in ("Human", "Cleric")


@pytest.mark.parametrize("kind,oracle,tymna", [("Wizard", True, False), ("Merfolk", True, False), ("Human", False, True), ("", False, True)])
def test_the_model_pays_by_the_type_named(kind, oracle, tymna):
    s = replace(state((), hand=(ORACLE,)), sources=TWO, cavern=kind)
    after = apply(s, Act("cast", ORACLE), CAT)
    assert (after is not None) is oracle
    if after is not None:
        assert next(x for x in after.tapped if x.name == CAVERN).colours == "C"      # for all else it still makes {C}
    lands = TWO + (Src("Plains", "W", land=True),)
    want = replace(s, sources=lands[1:] + (Src("Ancient Tomb", "C", 2, land=True),))
    assert (cast_from_command(want, TYMNA, "{1}{W}{B}") is not None) is tymna


def test_no_colour_for_a_spell_that_is_no_creature():
    s = replace(state((), hand=("Brain Freeze",)), sources=(Src(CAVERN, "C", land=True), Src("Ancient Tomb", "C", 2, land=True)), cavern="Wizard")
    assert apply(s, Act("cast", "Brain Freeze"), CAT) is None
