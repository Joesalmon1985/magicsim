"""Round 10's shown misplays, replayed: each row is the decision where a seat had a win or wasted its cards.

The assertions name the kind of play that was missed, not the recorded game's later turns.
"""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/tr-r10-rows.json").read_text(encoding="utf-8"))
SEATS = {"Kinnan": "csi-001-goldfish", "BlueFarm": "csi-001-goldfish", "RogThras": "csi-001-basic-goldfish",
         "Sisay": "csi-001-basic-goldfish"}


def play(key):
    """(the decision, the name chosen, whose permanent it is)."""
    row, seat = ROWS[key], key.split()[0]
    agent = CsiPlayer(config=AgentConfig.load(ROOT / "configs" / "agents" / f"{SEATS[seat]}.toml"))
    commanders, deck = deck_lines(seat.lower())
    agent.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=seat, commander=" + ".join(commanders), decklist=deck))
    req = _replay(row)
    req.player_name = seat
    d = agent.decide(req)
    choice = str(d.params.get("choice")).removeprefix("mana:")
    c = next((c for c in row["legal"].get("choices", []) if str(c.get("id")) == choice), {})
    return d, c.get("name"), c.get("controller")


@pytest.mark.parametrize("key", ["fresh-03:46", "fresh-11:120", "fresh-12:65"])
def test_kinnan_commits_the_win_it_missed(key):
    d, _name, _who = play("Kinnan " + key)
    assert "committed win" in d.rationale and "not a win" not in d.rationale, d.rationale


@pytest.mark.parametrize("key", ["fresh-11:25", "fresh-04:46", "seen-05:24", "seen-02:21"])
def test_kinnan_keeps_a_tutor_that_reaches_no_part_of_a_win(key):
    row = ROWS["Kinnan " + key]
    _d, name, _who = play("Kinnan " + key)
    was = next(c["name"] for c in row["legal"]["choices"] if str(c.get("id")) == str(row["decision"]["choice"]))
    assert name and name != was


def test_transmute_artifact_leaves_the_mana_for_the_difference():
    d, name, _who = play("Kinnan fresh-08:38")
    assert name == "Transmute Artifact" and d.params["mana_plan"] == "p20,p18"


def test_a_live_engine_without_a_win_pays_for_digs():
    d, name, _who = play("Kinnan seen-11:58")
    assert name == "Basalt Monolith" and "a look, not a win" in d.rationale


def test_blue_farm_runs_the_station_loop_on_sol_ring():
    d, _name, _who = play("BlueFarm seen-04:31")
    assert "breach_grinding_station" in d.rationale
    _d, name, _who = play("BlueFarm seen-04:33")
    assert name == "Badlands"                       # Underworld Breach's {R}


@pytest.mark.parametrize("key", ["seen-02:229", "fresh-07:113", "seen-12:60", "fresh-11:118"])
def test_derevi_untaps_our_own_mana(key):
    d, name, _who = play("Sisay " + key)
    assert "untap our tapped mana source" in d.rationale
    assert {"seen-02:229": "Mana Vault", "fresh-07:113": "Selvala, Heart of the Wilds", "seen-12:60": "Bloom Tender",
            "fresh-11:118": "Sol Ring"}[key] == name


def test_sisay_finds_cradle_and_emiel_from_one_selvala_tap():
    d, _name, _who = play("Sisay fresh-07:100")
    assert "search Sisay, Weatherlight Captain -> Gaea's Cradle" in d.rationale, d.rationale


def test_selvala_pays_the_spell_being_cast():
    d, _name, _who = play("Sisay fresh-07:101")
    items = [i["description"] for i in ROWS["Sisay fresh-07:101"]["legal"]["items"]]
    assert dict(zip(items, d.params["amounts"])).get("W", 0) >= 2, d.params


def test_a_held_spell_does_not_stop_thrasios():
    _d, name, _who = play("RogThras fresh-04:115")
    assert name == "Thrasios, Triton Hero"


def test_the_held_spell_starts_an_engine_the_same_turn():
    """Before combat, with every creature untapped, Finale X = 3 for Spellseeker runs the Witness loop this turn: no draw is waited for."""
    d, name, _who = play("RogThras fresh-04:99")
    assert name == "Finale of Devastation" and "set-up for witness_snap_cradle" in d.rationale, d.rationale


def test_a_waiting_win_keeps_its_mana_from_an_optional_payment():
    """Bench sp07: Emiel's trigger over a won board; its {G/W} was paid with the Bloom Tender the win blinks."""
    agent = CsiPlayer(config=AgentConfig.load(ROOT / "configs" / "agents" / f"{SEATS['Sisay']}.toml"))
    commanders, deck = deck_lines("sisay")
    rows = [ROWS["Sisay sp07:0"], ROWS["Sisay sp07:1"]]
    agent.on_game_start(SeatInfo(game_id="t", seat=rows[0]["seat"], name="Sisay", commander=" + ".join(commanders),
                                 decklist=deck))
    for row in rows:
        req = _replay(row)
        req.player_name = "Sisay"
        d = agent.decide(req)
        assert d.params == {"choice": "no"} and "a win is on the board" in d.rationale, d.rationale


@pytest.mark.parametrize("text,optional", [
    ("Pay {G/W} and put a +1/+1 counter on it?", True), ("Pay {3}{U}{U}? If you don't, you lose the game", False),
    ("Pay {2} or sacrifice it?", False), ("Put a land onto the battlefield?", False)])
def test_only_payments_whose_refusal_costs_nothing_are_declined(text, optional):
    from commander_lab.agents.csi.coordinator import _optional_payment
    assert _optional_payment(text) is optional
