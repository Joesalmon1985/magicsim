"""An opponent's colours, colour indicators included (cardfacts.identity), and casts from its graveyard, which Silence and Orim's Chant stop
like any other (csi/interact/clock.py, moment.py)."""

import json

import pytest

from commander_lab.agents.csi.cardfacts import identity
from commander_lab.agents.csi.interact import clock
from tests.test_answer_mode import ROOT, ask, pilot, seat
from tests.test_csi import _catalogue

ROWS = json.loads((ROOT / "tests/fixtures/graveyard-casts.json").read_text(encoding="utf-8"))
OTHERS = {"RogSi": ("Rograkh, Son of Rohgahh", "Silas Renn, Seeker Adept"), "BlueFarm": ("Kraum, Ludevic's Opus", "Tymna the Weaver")}


def hashaton():
    p = pilot("hashaton")
    p.info.opponents = [{"name": n, "commander": " + ".join(c)} for n, c in OTHERS.items()]
    return p


def test_rograkh_is_red_for_whoever_commands_it():
    cat = _catalogue()
    assert identity("Rograkh, Son of Rohgahh", cat) == {"R"}
    assert identity("Silas Renn, Seeker Adept", cat) == {"U", "B"}
    assert identity("Sol Ring", cat) == identity("no such card", cat) == frozenset()


def test_an_escape_from_the_graveyard_is_a_cast():
    """tr-r16 ia-fresh-06 row 38: Lion's Eye Diamond escaped, Brain Freeze in the graveyard, no card in RogSi's hand. The Chant was
    held for eighteen more prompts."""
    assert ask(hashaton(), ROWS["indicator"]) == "Orim's Chant"


def test_a_breach_line_in_play_still_casts_every_step():
    """tr-r16 ia-seen-02 row 160: Underworld Breach and Grinding Station both in play, so nothing was "missing"."""
    assert ask(hashaton(), ROWS["loop"]) == "Orim's Chant"


def no_breach(row):
    who = seat(row, row["active_player"])
    who["battlefield"] = [p for p in who["battlefield"] if p["name"] != "Underworld Breach"]


def another_turn(row):
    row["active_player"] = "Sisay"


def the_end_is_on_the_stack(row):
    who = row["active_player"]
    seat(row, who)["library_size"] = 1
    row["observation"]["stack"] = [{"name": "Thassa's Oracle", "owner": who, "controller": who}, {"name": "Demonic Consultation", "owner": who, "controller": who}]


@pytest.mark.parametrize("change", [no_breach, another_turn, the_end_is_on_the_stack])
@pytest.mark.parametrize("row", ["indicator", "loop"])
def test_the_chant_waits(row, change):
    assert ask(hashaton(), ROWS[row], change) == "pass"


def test_the_clock_reads_red_lines_of_a_deck_whose_red_is_an_indicator():
    from commander_lab.agents.generalist.view import build_view
    from tests.test_competitive import _replay
    req = _replay(ROWS["indicator"])
    req.player_name = "Hashaton"
    view = build_view(req, _catalogue())
    opp = next(o for o in view.opponents if o.name == "RogSi")
    assert clock.seat_of(opp, _catalogue(), OTHERS["RogSi"]).colours == {"U", "B", "R"}
