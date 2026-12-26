"""What round tr-v9's games showed about targets, whose question is asked, searches and the protection of a win."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "v9-batch-d.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


# -- an optional target of harm ---------------------------------------------------------------------------------------------------
def test_a_damage_trigger_with_an_optional_target_takes_none_of_ours():
    assert ask("only ours left")[0] == "no"                                 # ia-fresh-12 s3 row 307: Sisay herself was hit six times and died
    assert ask("theirs is there")[0] == "Pia, Aether Ascetic"               # row 295: an opposing creature is still hit


def test_a_trigger_that_helps_still_takes_ours():
    def helps(row, me):
        row["observation"]["stack"][-1]["ability_text"] = "Whenever Bloom Tender becomes tapped, untap up to one target creature."
    assert ask("only ours left", helps)[0] != "no"

    def must(row, me):                                                      # without the choice of no target one of ours has to be named
        row["legal"].update(required=True, can_cancel=False)
    assert ask("only ours left", must)[0] != "no"


# -- whose question it is ---------------------------------------------------------------------------------------------------------
def test_a_search_is_not_declined_by_the_rule_for_tainted_pact():
    pick, why = ask("ranger-captain search")                                # ia-fresh-08 s2 row 110
    assert pick == "yes" and "Tainted Pact" not in why

    def the_pact(row, me):                                                  # the Pact's own question is still its rule's
        row["message"] = "Put Swamp into your hand?"
        row["observation"]["stack"] = [{"name": "Tainted Pact", "owner": row["player"], "source_card": "Tainted Pact"}]
    assert ask("ranger-captain search", the_pact)[0] == "no"
