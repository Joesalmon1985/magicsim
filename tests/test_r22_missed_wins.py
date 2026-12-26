"""Round 22's wins that RogThras held and did not take, asked again as they were recorded."""
import json
from pathlib import Path

import pytest

from tests import test_r21_planning as planning

ROWS = json.loads((Path(__file__).parent / "fixtures" / "r22-missed-wins.json").read_text(encoding="utf-8"))
GIRL, WITNESS, SAMUT, FINALE = "The Unbeatable Squirrel Girl", "Eternal Witness", "Samut, Hazoret's Champion", "Finale of Devastation"


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


ask = planning.ask


def without(*names):
    def change(row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] not in names]
        row["legal"]["choices"] = [c for c in row["legal"].get("choices") or [] if c.get("name") not in names]
    return change


# ---- a kill with the cards we hold goes before an engine that has to look for its finisher ---------------------------------------

def test_the_kill_goes_before_an_engine_that_only_digs():
    pick, why = ask("a kill with the cards we hold")
    assert pick == GIRL and "set-up for attack" in why and SAMUT in why, why


def test_without_the_kill_the_engine_that_digs_is_still_set_up():
    pick, why = ask("a kill with the cards we hold", without(GIRL))
    assert pick != GIRL and "set-up for witness_snap_cradle" in why, why


def test_a_running_engine_that_only_digs_gives_way_to_the_kill():
    pick, why = ask("an engine runs and the hand kills")
    assert pick == "Formidable Speaker" and "set-up for attack" in why and FINALE in why, why


def test_a_running_engine_digs_when_the_hand_does_not_kill():
    pick, why = ask("an engine runs and the hand kills", without(GIRL))
    assert "thrasios_dig" in why, why


# ---- Eternal Witness returns Finale of Devastation -------------------------------------------------------------------------------

def loop(green, library=1):
    """The loop has made this much mana, and the deck is drawn."""
    def change(_row, me):
        me["mana_pool"], me["library_size"] = {"G": green}, library
    return change


def test_the_finisher_in_the_graveyard_is_a_verified_kill():
    _pick, why = ask("only a look at the library")
    assert "finale_haste verified" in why and "Eternal Witness returns it" in why, why


def test_no_kill_without_the_finisher_in_the_graveyard():
    def exiled(_row, me):
        me["graveyard"] = [c for c in me["graveyard"] if (c if isinstance(c, str) else c["name"]) != FINALE]
    assert "not a verified win" in ask("only a look at the library", exiled)[1]


def test_she_returns_it_once_the_mana_is_there():
    pick, why = ask("she can return the finisher", loop(130))
    assert pick == FINALE, why


def test_she_returns_snap_while_the_mana_is_short():
    pick, why = ask("she can return the finisher", loop(12))
    assert pick == "Snap", why
