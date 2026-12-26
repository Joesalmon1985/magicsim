"""A running loop keeps what its next cycle needs. Rows of the scenario boards bp02, bp03, rp07, rp09, rp10, rp13 and rp15
(bench-r10d), each the decision that ended a loop or never started it."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/running-loops.json").read_text(encoding="utf-8"))
CFG = {"RogThras": ("rogthras", "csi-001-basic-goldfish"), "BlueFarm": ("bluefarm", "csi-001-goldfish"),
       "Kinnan": ("kinnan", "csi-001-goldfish")}


@pytest.mark.parametrize("key,want", [
    ("rp07", "Badgermole Cub"),           # the loop only digs; the cards in hand kill (test_a_loop_that_only_digs_...)
    ("rp09", "Eternal Witness"),          # not a Thrasios draw with the mana Witness is paid from
    ("rp10", "Eternal Witness"),
    ("rp13", "Earthcraft"),               # Squirrel Girl is not offered before the mana is there
    ("rp15", "Earthcraft"),
    ("bp02", "Lotus Petal"),              # five cards left: the Diamond among them still pays the Oracle
    ("bp03", "Lotus Petal"),              # Demonic Tutor and Breach are storm already
    # the boards' second run (bench-r10e)
    ("kp16-rock", "Basalt Monolith"),     # the rock was returned to hand: cast again, it starts the engine again
    ("kp16-pips", "mana:p11"),            # {G} floats first: a two-ability source on the way loses the trigger's answer
    ("bp01-imprint", "no"),               # the Station loop's Mox exiled Thassa's Oracle
    ("bp02-last", "Grinding Station"),    # two cards left, no artifact: Station mills with itself
    ("rp07-attack", "no"),                # a lethal attack is declared: nothing is cast before its damage
    ("rp08-cradle", "mana:p8"),           # Talon's {C} pays Oboro: Cradle is tapped before it is untapped
    ("rp09-stuck", "Snap"),               # the activation would leave only mana that pays no spell
    ("rp13-army", "The Unbeatable Squirrel Girl"),      # more Squirrels before a draw taps them all
    ("rp15-haste", "Mox Amber"),          # Samut is in hand: her red mana, not 28 more cards
    ("rp15-double", "Earthcraft"),        # haste is there and 88 attackers are not lethal: Earthcraft pays another doubling
    # the replay of round 10
    ("r10b-transmute", "mana:p23"),       # the engine does not count Kinnan's extra mana: float it, or Drift is cast instead
    ("r11-transmute-paid", "Drift of Phantasms"),       # from the pool: auto-tap spent the mana Basalt Monolith needed
    ("r10b-tithe", "no"),                 # an opponent's trigger over our dig: nothing is cast in response
])
def test_the_loop_goes_on(key, want):
    d, name = play(ROWS[key])
    assert name == want, d.rationale
    if key == "bp03":
        assert "Petal loop" in d.rationale
    if key == "r11-transmute-paid":
        assert d.params["mana_plan"] == "BLUE,BLUE,GREEN" and d.params["text"] == "transmute"


def play(rows):
    """(the last decision, the name of what it chooses)."""
    seat = rows[0]["player"]
    deck, cfg = CFG[seat]
    ag = CsiPlayer(config=AgentConfig.load(ROOT / f"configs/agents/{cfg}.toml"))
    cmd, dl = deck_lines(deck)
    ag.on_game_start(SeatInfo(game_id="t", seat=rows[0]["seat"], name=seat, commander=" + ".join(cmd), decklist=dl))
    for k, r in enumerate(rows):
        q = _replay(r)
        q.player_name, q.seq = seat, k
        d = ag.decide(q)
    names = {str(c.get("id")): c.get("name") for c in rows[-1]["legal"].get("choices") or []}
    got = str(d.params.get("choice"))
    return d, names.get(got, got)


def test_a_loop_that_only_digs_gives_way_to_a_kill_in_hand_and_to_nothing_less():
    """rp07: Oboro's loop makes one mana a pass and needs about sixteen draws to find a finisher. Badgermole Cub ({G} and Talon Gates), Snap (Oboro's
    mana, doubled by the Cub; Gaea's Cradle and Tropical Island untap) and Spellseeker for Finale of Devastation are all payable, leave six
    green, both loops and five attackers for three opponents: a kill this turn without a draw. Without Spellseeker there is none, and the loop
    goes on: not Eternal Witness with the last mana, as Snap could not follow."""
    d, name = play(ROWS["rp07"])
    assert name == "Badgermole Cub" and "Spellseeker -> Finale of Devastation" in d.rationale, d.rationale
    rows = json.loads(json.dumps(ROWS["rp07"]))
    for r in rows:
        me = next(q for q in r["observation"]["board"] if q.get("is_you"))
        me["hand"] = [c for c in me["hand"] if c["name"] != "Spellseeker"]
        r["legal"]["choices"] = [c for c in r["legal"].get("choices") or [] if c.get("name") != "Spellseeker"]
    d, name = play(rows)
    assert name == "Oboro Breezecaller" and "set-up" not in d.rationale, d.rationale


def test_a_mulligan_trial_answers_only_its_own_hand(tmp_path, monkeypatch):
    from commander_lab.agents.csi.player import FORCED_HANDS, forced_mulligan
    f = tmp_path / "hands.json"
    f.write_text(json.dumps([{"player": "Kinnan", "hand": ["Forest", "Sol Ring"], "answer": "yes"}]), encoding="utf-8")
    monkeypatch.setenv(FORCED_HANDS, str(f))
    assert forced_mulligan("Kinnan", ["Sol Ring", "Forest"]) == "yes"
    assert forced_mulligan("Sisay", ["Sol Ring", "Forest"]) is None
    assert forced_mulligan("Kinnan", ["Sol Ring", "Island"]) is None
