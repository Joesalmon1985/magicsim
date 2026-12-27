"""Wins that were there and that the planners did not see: one card short in hand, one attack short, a spell that pays for itself (forced cases, and the owner's game 220026)."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import forced_tactics as F  # noqa: E402

from commander_lab.agents.csi.player import CsiPlayer  # noqa: E402
from commander_lab.agents.generalist.player import AgentConfig  # noqa: E402
from commander_lab.players.base import SeatInfo  # noqa: E402
from tests.test_competitive import _replay  # noqa: E402
from tests.test_win_exec import CAT  # noqa: E402

ROWS = json.loads((ROOT / "tests/fixtures/win-repairs.json").read_text(encoding="utf-8"))
SISAY, SPIDER = "Sisay, Weatherlight Captain", "Spider-Woman, Stunning Savior"


def play(key, change=None, upto=99):
    """(the name of what is chosen, the whole answer) at each of the case's rows."""
    case = copy.deepcopy(ROWS[key])
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{case['agent']}.toml"), catalogue=CAT)
    a.csi_params.decision_ms = 0
    row = case["rows"][0]
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=case["commander"], decklist=case["decklist"], opponents=case["opponents"]))
    out = []
    for row in case["rows"][:upto]:
        board = {b["name"]: b for b in row["observation"]["board"]}
        if change:
            change(board)
        req = _replay(row)
        req.player_name = row["player"]
        a.on_prompt(req)
        d = a.decide(req)
        names = {str(c["id"]): c["name"] for b in board.values() for c in b["battlefield"]} | {str(c.get("id")): c["name"] for c in row["legal"].get("choices") or []}
        picks = str(d.params.get("attackers") or d.params.get("choice")).removeprefix("mana:").split(",")
        out.append(([names.get(p, p) for p in picks], d))
    return out


# ---- Derevi is cast, the attack untaps, and Emiel follows (game 220026, Sisay, turn 5)

def test_the_untaps_of_this_turns_attack_are_counted_when_derevi_is_cast_first():
    main, attack, whom, one, two = play("derevi-raid")
    assert "wins this turn: cast Derevi" in main[1].rationale and "attack; cast Emiel the Blessed" in main[1].rationale
    assert sorted(attack[0]) == [SISAY, SPIDER] and whom[0] == ["Hashaton"]
    assert sorted(one[0] + two[0]) == ["Savannah", "Tundra"]                    # the two white of Emiel


def flier(board):
    bird = next(c for c in board["Sisay"]["battlefield"] if c["name"] == "Birds of Paradise")
    for name in ("Hashaton", "Kinnan", "Owner"):
        board[name]["battlefield"].append(dict(bird, id=f"x{name}", tapped=False))


def fresh(board):
    for c in board["Sisay"]["battlefield"]:
        if c["name"] in (SISAY, SPIDER):
            c["summoning_sick"] = True


@pytest.mark.parametrize("change", [flier, fresh])
def test_no_win_is_seen_where_a_flier_may_block_or_our_creatures_came_this_turn(change):
    assert "wins this turn" not in play("derevi-raid", change, 1)[0][1].rationale


# ---- the forced cases, and beside each a board where nothing changes

CASES = {c["id"][:6]: c for d in ("kinnan", "sisay") for c in F.load(d)}


def forced(name, hand=None, tapped=None, theirs=(), gone=()):
    case = copy.deepcopy(CASES[name])
    mine = case["position"][case["seat"]]
    mine["hand"] = mine["hand"] if hand is None else hand
    mine["tapped"] = (mine.get("tapped") or []) if tapped is None else tapped
    mine["battlefield"] = [c for c in mine["battlefield"] if c not in gone]
    if theirs:
        case["position"]["RogThras"] = {"battlefield": list(theirs)}
    return F.routed(case, F.view_of(case)[2])


@pytest.mark.parametrize("name, first", [
    ("si-w20", "Colossal Skyturtle"), ("si-w21", "Colossal Skyturtle"), ("si-w23", "Demonic Tutor"), ("kn-w24", "Dramatic Reversal"), ("kn-m05", "Dramatic Reversal")])
def test_a_card_in_hand_brings_what_the_line_lacks(name, first):
    got = forced(name)
    assert got.done and first in [a.name for a in got.acts][:2]


@pytest.mark.parametrize("name, how", [
    ("si-w20", {"tapped": ["Bayou", "Savannah", "Plateau", "Selvala, Heart of the Wilds"]}),        # the channel is not paid
    ("si-w20", {"theirs": ["Cursed Totem"]}), ("si-w23", {"theirs": ["Opposition Agent"]}),         # Emiel may not blink; the tutor finds nothing for us
    ("kn-m05", {"tapped": ["Sol Ring", "Island", "Tropical Island", "Breeding Pool"]}),
])
def test_no_line_where_the_step_before_it_is_not_there(name, how):
    assert not forced(name, **how).done


def test_under_cursed_totem_the_convert_planner_has_no_loop(monkeypatch):
    """Emiel's blink and Sisay's search are abilities of creatures: sisay_convert planned them all the same."""
    from commander_lab.agents.csi import sisay_convert as sc
    from commander_lab.agents.csi import win_search
    case, seen, read = copy.deepcopy(CASES["si-w01"]), [], win_search.position
    monkeypatch.setattr(win_search, "position", lambda ctx, *a, **k: (seen.append(ctx), read(ctx, *a, **k))[1])
    plans = []
    for theirs in ([], ["Cursed Totem"]):
        case["position"]["RogThras"] = {"battlefield": theirs}
        seen.clear()
        F.view_of(case)
        plans.append(sc.simulate(sc.read_model(seen[0], 2990)))
    assert plans[0].steps and not plans[1].steps and not plans[1].win and "switched off" in plans[1].reason
