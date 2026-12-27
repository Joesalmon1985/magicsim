"""The land a search brings, every deck (fetch_colours.py): a colour we need and do not make first, except where it costs this turn's mana
play or the planner tells the lands apart (tests/fixtures/fetch-colours.json, rounds 15b and 16)."""
from __future__ import annotations

import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import fetch_colours
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.decks import parse_deck_file
from commander_lab.players.base import SeatInfo
from tests.test_csi import _catalogue
from tests.test_pay_legal_mana import _decide, _me

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/fetch-colours.json").read_text(encoding="utf-8"))


def _found(key, cfg, change=None, **params):
    """The name of the land this decision takes."""
    row = copy.deepcopy(ROWS[key])
    if change:
        change(row)
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{cfg}.toml"), catalogue=_catalogue())
    a.csi_params.decision_ms = 0
    a.config.params.update({"csi_fetch_near": fetch_colours.ON, **params})
    if a.config.params["csi_fetch_near"] is None:       # as the rounds play: no parameter given
        del a.config.params["csi_fetch_near"]
    d = parse_deck_file(ROOT / f"decks/benchmark/{'cedh-pod-v1' if row['player'] == 'Sisay' else 'cedh-six-v1'}/{row['player'].lower()}.txt")
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=" + ".join(d.commanders),
                             decklist=[f"1 {c} (commander)" for c in d.commanders] + [f"{q} {n}" for q, n in d.cards]))
    got = _decide(a, row).params["choice"]
    return next(c["name"] for c in row["legal"]["choices"] if str(c["id"]) == str(got))


def _in_play(name, *rules):
    return lambda row: _me(row).setdefault("battlefield", []).append({"name": name, "id": "p997", "tapped": False, "types": ["Land"], "rules": list(rules)})


@pytest.mark.parametrize("cfg", ["csi-001-basic", "csi-001-basic-goldfish"])
def test_the_colour_nothing_of_ours_makes_comes_first(cfg):
    """Bayou, with Tropical Island and Ignoble Hierarch in hand: Deafening Silence and Sisay waited for {W}."""
    assert _found("sisay-savannah", cfg) == "Savannah"


def test_near_miss_a_colour_we_already_make(monkeypatch):
    plains = _in_play("Plains", "{T}: Add {W}.")
    now = _found("sisay-savannah", "csi-001-basic", plains)
    monkeypatch.setattr(fetch_colours, "pick", lambda *_a: [])
    assert _found("sisay-savannah", "csi-001-basic", plains) == now


def test_near_miss_the_colour_would_cost_this_turns_mana_creature():
    """Plateau brings {W}, and Ignoble Hierarch in hand is not cast this turn."""
    assert _found("sisay-hierarch", "csi-001-basic") == "Taiga"


def test_with_a_planner_only_a_land_worth_the_same_to_it():
    """Hashaton costs {W}{U} and had no white; Tundra was worth 4.04 to the plan, Underground Sea 4.10."""
    assert _found("hashaton-tundra", "csi-001") == "Tundra"


def test_near_miss_the_planner_tells_the_lands_apart(monkeypatch):
    """A land worth more to the plan than a play of this turn (PLAY) stands: Underground Sea, 0.06 ahead, is not that far; with no such margin it is."""
    assert _found("hashaton-tundra", "csi-001", csi_fetch_near=0.0) == "Tundra"
    monkeypatch.setattr(fetch_colours, "PLAY", 0.01)
    assert _found("hashaton-tundra", "csi-001", csi_fetch_near=0.0) == "Underground Sea"


def test_on_for_sisay_alone_until_the_other_decks_are_measured():
    """Her search costs five colours. A parameter given for her still rules; a deck with fewer colours in its commander's ability has it off."""
    assert _found("sisay-savannah", "csi-001-basic", csi_fetch_near=None) == "Savannah"
    assert _found("sisay-savannah", "csi-001-basic", csi_fetch_near=fetch_colours.NEAR) == "Savannah"      # the land the two turns want, with or without the parameter
    assert _found("hashaton-tundra", "csi-001", csi_fetch_near=None) == "Tundra"           # the two turns with it cast more, whatever the parameter


def test_what_a_commanders_ability_costs_is_read_from_its_text():
    ctx = SimpleNamespace(catalogue=_catalogue())
    cols = lambda n: {"".join(sorted(p)) for p in fetch_colours.asked(ctx, n)}
    assert cols("Sisay, Weatherlight Captain") == set("WUBRG") and cols("Kinnan, Bonder Prodigy") == {"G", "U"}
    assert cols("Thrasios, Triton Hero") == set() == cols("Hashaton, Scarab's Fist")      # generic only; a trigger is no activated ability


def _sisay_out(*hand):
    """Sisay in play, Tropical Island and these cards in hand: green and blue are there, her search still lacks white, black and red."""
    def change(row):
        me = _me(row)
        me["hand"] = [c for c in me["hand"] if c["name"] == "Tropical Island"] + [{"name": n, "id": f"p99{i}"} for i, n in enumerate(hand)]
        me.setdefault("battlefield", []).append({"name": "Sisay, Weatherlight Captain", "id": "p998", "tapped": False, "types": ["Creature"],
                                                 "power": 2, "toughness": 2, "rules": []})
        me["commanders"] = None                         # the engine lists a commander only while it is in the command zone
    return change


def test_her_search_is_a_goal_after_what_is_to_be_cast():
    assert {c["name"] for c in ROWS["sisay-savannah"]["legal"]["choices"]} == {"Bayou", "Plateau", "Savannah", "Taiga", "Volcanic Island"}
    assert _found("sisay-savannah", "csi-001-basic", _sisay_out()) == "Plateau"                             # two of the three it lacks
    assert _found("sisay-savannah", "csi-001-basic", _sisay_out("Vampiric Tutor")) == "Bayou"               # the card in hand needs black
