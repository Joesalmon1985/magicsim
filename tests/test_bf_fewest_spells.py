"""Two loops win from the same board, and an opponent's Rhystic Study draws from every spell: the one with fewer spells is played.

tr-r17 ia-seen-03, Blue Farm from row 250: Underworld Breach, Grinding Station, Lion's Eye Diamond and Brain Freeze, 67 cards left at row 259.
The Station loop had begun and went on, three cards for each spell, until Hashaton drew Silence; the Brain Freeze loop needs five spells."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import bf_model as M
from commander_lab.agents.csi.model import FREEZE, LED, ORACLE, STATION, AState
from tests.test_bf_payoff import interactive

ROWS = json.loads((Path(__file__).parent / "fixtures" / "bf-fewest-spells.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def without_study(row):
    r = copy.deepcopy(row)
    for p in r["observation"]["board"]:
        p["battlefield"] = [c for c in p["battlefield"] if c["name"] != "Rhystic Study"]
    return r


def test_the_loop_under_way_gives_way_to_the_shorter_one():
    got, d, _ = interactive(ROWS["study"])
    assert got == LED, d.rationale


def test_where_nobody_draws_the_loop_under_way_goes_on():
    got, d, _ = interactive([without_study(r) for r in ROWS["study"]])
    assert got == STATION, d.rationale


def test_the_tax_is_paid_where_the_diamond_pays_for_the_rest():
    """One blue floats over the last Brain Freeze and the Diamond comes back for the Oracle's {U}{U}: Hashaton gets no card."""
    assert interactive(ROWS["tax"])[1].params["choice"] == "yes"


def test_with_the_library_gone_the_oracle_comes_and_its_tax_is_paid():
    """The same game replayed: the third Diamond's blue went into another Brain Freeze with no card left to mill, one blue floated unused
    at the Study's {1}, and the card Hashaton drew for it was Silence."""
    got, d, _ = interactive(ROWS["last"][:5])
    assert got == ORACLE, d.rationale
    assert interactive(ROWS["last"])[1].params["choice"] == "yes"


def test_there_is_no_loop_without_a_card_to_mill():
    assert M.led_loop(state()) and not M.led_loop(state(library=frozenset(), library_size=0))


def state(**kw):
    s = AState(hand=(), battlefield=frozenset({"Underworld Breach", STATION, LED}),
               sources=(), breach=True, main=True)
    d = dict(graveyard=frozenset({FREEZE, "Tundra", "Plateau", "Scrubland", "Silence", "Badlands", "Swan Song", "Bayou"}), artifacts=2,
             library=frozenset({ORACLE, "Gamble"}), library_size=67, storm=6)
    return M._dc_replace(s, **{**d, **kw})


def test_the_spells_are_counted():
    assert M.freeze_casts(state()) == 5              # 21, 27 and 33 cards: Freeze, Diamond and Freeze, Diamond and Freeze
    assert M.freeze_casts(state(storm=0)) == 9
    assert M.freeze_first(state(), 12) and not M.freeze_first(state(), 5)


def test_a_loop_that_runs_out_of_cards_to_exile_is_no_choice():
    assert not M.freeze_first(state(graveyard=frozenset({FREEZE, "Tundra"})), 22)


def test_the_diamonds_mana_goes_on_into_the_next_brain_freeze():
    gone = state(battlefield=frozenset({"Underworld Breach", STATION}), pool=(("U", 3),),
                 graveyard=frozenset({FREEZE, LED, "Tundra", "Plateau", "Scrubland"}))
    assert M.freeze_first(gone, 22, begun=True) and not M.freeze_first(gone, 22)
    assert not M.freeze_first(M._dc_replace(gone, pool=()), 22, begun=True)
