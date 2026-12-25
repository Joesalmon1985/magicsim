"""Winning lines round 21's games dropped, missed or broke halfway, asked again as they were recorded."""
import json
import re
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ORACLE = "Thassa's Oracle"
ROWS = json.loads((Path(__file__).parent / "fixtures" / "r21-lines.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def at(key, change):
    """``change`` at the case's last row alone."""
    last = ROWS[key]["rows"][-1]["message"]

    def f(row, me):
        if row["message"] == last:
            change(row, me)
    return f


def test_the_finisher_in_play_comes_back_to_hand_and_enters_again():
    name, why = ask("oracle_back")                                                 # F-211
    assert name == "Snapback" and "verified win" in why and ORACLE in why, why


def test_without_the_card_that_answers_her_trigger_she_stays():
    def alone(row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] != "Demonic Consultation"]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Demonic Consultation"]
    assert ask("oracle_back", alone)[0] != "Snapback"


def test_a_step_of_a_win_is_not_copied_onto_its_finisher():
    name, why = ask("copy")                                                        # F-212
    assert name == "no" and "does not copy" in why, why


def test_a_copy_outside_a_win_is_taken():
    ROWS["copy alone"] = {**ROWS["copy"], "rows": ROWS["copy"]["rows"][-1:]}
    assert ask("copy alone")[0] == "yes"


@pytest.mark.parametrize("key", ("pact_rogsi", "pact_bf"))
def test_pact_looks_on_while_the_oracle_is_among_the_last_cards(key):
    name, why = ask(key)                                                           # F-147
    assert name == "no" and "among the last 5" in why, why


@pytest.mark.parametrize("key", ("pact_rogsi", "pact_bf"))
def test_pact_stops_when_the_oracle_may_not_be_there(key):
    def exiled(row, me):                            # one of our cards lies face down: it may be she
        me["library_size"] -= 1
    assert ask(key, at(key, exiled))[0] == "yes"


def test_consultation_with_six_cards_left_finds_no_answer():
    assert ask("blind")[0] == "no"                                                 # F-236

    def more(row, me):
        me["library_size"] = 40
    assert ask("blind", more)[0] == "Demonic Consultation"


def test_a_squirrel_is_tapped_first_when_the_ability_is_not_offered():
    name, why = ask("squirrel")                                                    # F-233
    assert name.startswith("mana:") and "not offered yet" in why, why


def test_nothing_is_floated_where_the_engine_counts_the_mana_as_we_do():
    def no_kinnan(row, me):
        me["battlefield"] = [c for c in me["battlefield"] if not c["name"].startswith("Kinnan")]
    assert "not offered yet" not in ask("squirrel", no_kinnan)[1]
