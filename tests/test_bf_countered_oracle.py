"""Thassa's Oracle countered in the Breach loop (tr-r15 ia-fresh-01 rows 248-302: Kinnan's Mindbreak Trap was on the escaped Oracle; Brain
Freeze then emptied our own library for a Tainted Pact in response to a trigger that never came, and the next draw lost the game)."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.model import mills_them_out
from commander_lab.agents.csi.stackread import still_comes
from tests.test_bf_payoff import interactive

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-countered-oracle.json").read_text(encoding="utf-8"))
ORACLE, TRAP = "Thassa's Oracle", "Mindbreak Trap"


@pytest.fixture(autouse=True)
def _deterministic(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def after_the_trap(library):
    """The next priority in our main phase: the stack empty, the Oracle exiled, the mana still floating."""
    row, then = copy.deepcopy(ROWS["before"]), copy.deepcopy(ROWS["trap"])
    me, was = row["observation"]["board"][0], then["observation"]["board"][0]
    oracle = next(c for c in me["graveyard"] if c["name"] == ORACLE)
    for zone in ("graveyard", "exile", "mana_pool"):
        me[zone] = was[zone]
    me["exile"].append(oracle)
    me["library_size"] = library
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != ORACLE]
    return row


def test_nothing_is_spent_while_the_oracle_is_being_countered():
    name, d, ag = interactive([ROWS["trap"]])
    assert name == "no" and "being countered" in d.rationale, d.rationale
    assert not ag.csi_last.state.oracle_trigger and not ag.csi_last.base.win_now.won


def test_the_target_is_an_opponent():
    name, d, _ = interactive([ROWS["target"]])
    assert name == "Kinnan", d.rationale


def test_the_loop_goes_on_with_the_opponents_libraries():
    name, d, _ = interactive([after_the_trap(37)])
    assert name == "Brain Freeze" and "mill loop" in d.rationale, d.rationale


def test_with_an_answer_to_the_trap_the_oracle_still_comes():
    row = copy.deepcopy(ROWS["trap"])
    row["observation"]["stack"].insert(0, {"owner": "BlueFarm", "name": "Force of Will", "targets": [{"name": TRAP, "id": "x"}]})
    _, _, ag = interactive([row])
    assert ag.csi_last.state.oracle_trigger


def test_what_is_going_to_resolve():
    mine, theirs = {"owner": "me", "name": ORACLE}, {"owner": "you", "name": TRAP, "targets": [{"name": ORACLE}]}
    assert still_comes(ORACLE, [mine], "me") and not still_comes(ORACLE, [mine, theirs], "me")
    assert still_comes(ORACLE, [mine, {"owner": "you", "name": "Opt"}], "me")                   # aimed at nothing of ours
    assert not still_comes(ORACLE, [{"owner": "you", "name": ORACLE}], "me")
    trigger = dict(mine, ability_text="When Thassa's Oracle enters")
    assert still_comes(ORACLE, [trigger], "me")
    # removal takes the creature, the trigger stays
    assert still_comes(ORACLE, [trigger, {"owner": "you", "name": "Swords to Plowshares", "targets": [{"name": ORACLE + " (1/3)"}]}], "me")
    # our own answer to the counter
    assert still_comes(ORACLE, [mine, theirs, {"owner": "me", "name": "Force of Will", "targets": [{"name": TRAP}]}], "me")


def test_the_mill_loop_starts_only_where_it_empties_their_libraries():
    assert mills_them_out((85, 86, 88), 37, 29, 12)
    assert not mills_them_out((85, 86, 88), 5, 6, 2)
    assert not mills_them_out((85, 86, 88), 37, 2, 12)          # not one Brain Freeze to escape
    assert mills_them_out((0, 0, 3), 1, 3, 0)
