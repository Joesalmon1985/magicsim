"""The mode and the target of an answer follow from what it was cast for (csi/interact/answers.py, aim.py), and what Orim's Chant stops
besides spells already waited for: an attack, and Thassa's Oracle before the library is gone (moment.py)."""

import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.interact.answers import AT_A_SPELL
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay
from tests.test_csi import _catalogue

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/answer-mode.json").read_text(encoding="utf-8"))


COMMANDERS = {"sisay": ("Sisay, Weatherlight Captain",), "bluefarm": ("Kraum, Ludevic's Opus", "Tymna the Weaver"), "rogthras": ("Rograkh, Son of Rohgahh", "Thrasios, Triton Hero"),
              "hashaton": ("Hashaton, Scarab's Fist",)}


def pilot(deck="bluefarm", goldfish=False):
    cmd = COMMANDERS[deck]
    text = (ROOT / f"decks/benchmark/cedh-{'six' if deck in ('hashaton', 'rogsi') else 'pod'}-v1/{deck}.txt").read_text(encoding="utf-8")
    cards = [x.strip() for x in text.splitlines() if x[:1].isdigit() and x.strip().partition(" ")[2] not in cmd]
    config = ("csi-001" if deck == "bluefarm" else "csi-001-basic") + ("-goldfish" if goldfish else "")
    p = CsiPlayer(config=AgentConfig.load(ROOT / f"configs/agents/{config}.toml"), catalogue=_catalogue())
    p.csi_params.decision_ms = 0
    p.on_game_start(SeatInfo(game_id="t", seat=0, name="us", commander=" + ".join(cmd), decklist=[f"1 {c} (commander)" for c in cmd] + cards, opponents=[]))
    return p


def ask(p, row, change=lambda row: None):
    row = copy.deepcopy(row)
    change(row)
    req = _replay(row)
    req.player_name = row["player"]
    pick = str(p.decide(req).params.get("choice"))
    return next((str(c.get("name") or c.get("description")) for i, c in enumerate(row["legal"]["choices"]) if pick in (str(c.get("id")), str(c.get("index", i)))), "pass")


def test_a_blast_cast_at_a_spell_counters_it():
    """tr-r16 ia-fresh-03 rows 71 and 72: cast at Kinnan, Bonder Prodigy, the mode destroyed Thrasios and Kinnan resolved."""
    p = pilot()
    assert ask(p, ROWS["cast"]) == "Red Elemental Blast"
    assert ask(p, ROWS["mode"]).startswith("Counter target")


def test_the_order_of_the_modes_does_not_matter():
    def turned(row):
        a, b = row["legal"]["choices"][:2]
        a["description"], b["description"] = b["description"], a["description"]
    p = pilot()
    ask(p, ROWS["cast"])
    assert ask(p, ROWS["mode"], turned).startswith("Counter target")


def test_a_blast_that_was_cast_for_no_spell_keeps_its_rule():
    """Nobody noted a spell it is for, or that spell has left the stack: the card's own rule picks."""
    assert ask(pilot(), ROWS["mode"]).startswith("Destroy target")
    p = pilot()
    ask(p, ROWS["cast"])
    assert ask(p, ROWS["mode"], lambda row: row["observation"].update(stack=row["observation"]["stack"][:1])).startswith("Destroy target")


@pytest.mark.parametrize("name, spells", [("Red Elemental Blast", 1), ("Pyroblast", 1), ("Ertai Resurrected", 1), ("Hullbreaker Horror", 1)])
def test_the_modes_of_our_cards_are_told_apart(name, spells):
    modes = [m for r in _catalogue().get(name)["rules"] if "&bull" in r for m in r.split("&bull")[1:]]
    assert len(modes) == 2 and sum(bool(AT_A_SPELL.search(m)) for m in modes) == spells


def test_removal_goes_where_its_reason_points():
    """tr-r16 ia-fresh-01 rows 325 and 326: Cyclonic Rift for the engine of Valley Floodcaller and Birds of Paradise took an Orc Army. The
    piece whose loss breaks it is the Floodcaller: a second Bird was there."""
    p = pilot("rogthras")
    assert ask(p, ROWS["rift"]) == "Cyclonic Rift"
    assert ask(p, ROWS["rift_at"]) == "Valley Floodcaller"
    assert ask(pilot("rogthras"), ROWS["rift_at"]) == "Orc Army Token"         # no reason noted: the general value


def test_no_creature_attacks_when_the_attack_would_kill_us():
    """tr-r16 ia-seen-05 row 392: 4 life, 9 power against us, and Orim's Chant stayed in the hand."""
    assert ask(pilot("hashaton"), ROWS["chant"]) == "Orim's Chant"


def seat(row, name):
    return next(p for p in row["observation"]["board"] if p["name"] == name)


def more_life(row):
    seat(row, "Hashaton")["life"] = 30


def one_white(row):
    """The spell can be paid, its kicker cannot."""
    for p in seat(row, "Hashaton")["battlefield"]:
        p["tapped"] = p["name"] != "Scrubland"


def tapped_attackers(row):
    for p in seat(row, "RogSi")["battlefield"]:
        p["tapped"] = True


def later(row):
    row["step"] = "POSTCOMBAT_MAIN"


def a_spell_first(row):
    row["observation"]["stack"] = [{"name": "Gitaxian Probe", "owner": "RogSi", "controller": "RogSi"}]


@pytest.mark.parametrize("change", [more_life, one_white, tapped_attackers, later, a_spell_first])
def test_the_chant_waits(change):
    assert ask(pilot("hashaton"), ROWS["chant"], change) == "pass"


def test_the_chant_meets_an_oracle_before_the_library_goes():
    """tr-r16 ia-fresh-06 rows 55 and 56: it was cast after Demonic Consultation, when nothing was left for it to stop."""
    assert ask(pilot("hashaton"), ROWS["oracle"]) == "Orim's Chant"


def on_the_stack(row):
    row["observation"]["stack"].append({"name": "Demonic Consultation", "owner": "RogSi", "controller": "RogSi"})


def few_cards(row):
    seat(row, "RogSi")["library_size"] = 2


def nothing_to_cast(row):
    seat(row, "RogSi").update(hand_size=0, battlefield=[p for p in seat(row, "RogSi")["battlefield"] if p["name"] != "Underworld Breach"])


@pytest.mark.parametrize("change", [on_the_stack, few_cards, nothing_to_cast])
def test_an_oracle_it_does_not_stop(change):
    assert ask(pilot("hashaton"), ROWS["oracle"], change) == "pass"


def test_the_cast_says_whether_it_needs_its_kicker():
    """No attack: only with the kicker. No more spells: without it, and with one white source it must be refused (row 57)."""
    for row, needed in (("chant", True), ("oracle", False)):
        p = pilot("hashaton")
        assert ask(p, ROWS[row]) == "Orim's Chant"
        assert p.memory.__dict__["csi_kicker"] == (ROWS[row]["turn"], "Orim's Chant", needed)


def test_goldfish_games_ask_none_of_it():
    p = pilot(goldfish=True)
    p.memory.__dict__["csi_answer_intent"] = {"turn": ROWS["mode"]["turn"], "card": "Red Elemental Blast", "target": "Kinnan, Bonder Prodigy"}
    assert ask(p, ROWS["mode"]).startswith("Destroy target")
