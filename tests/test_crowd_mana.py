"""An answer is paid with the mana of an ability that taps several other permanents of ours (csi/interact/answers.crowd_mana)."""

import copy
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi.interact.answers import crowd_mana
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.agents.generalist.view import build_perm
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_csi import _catalogue

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/food-mana-answers.json").read_text(encoding="utf-8"))
OFFER = "An Offer You Can't Refuse"


def answer(name, change=lambda me: None, row=None):
    row = copy.deepcopy(row or ROWS[name])
    change(next(p for p in row["observation"]["board"] if p["is_you"]))
    cmd, deck = deck_lines("sisay")
    pilot = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic.toml"), catalogue=_catalogue())
    pilot.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=" + ".join(cmd), decklist=deck, opponents=[]))
    req = _replay(row)
    req.player_name = row["player"]
    pick = pilot.decide(req).params["choice"]
    return next((c.get("name") or c.get("description") for c in row["legal"]["choices"] if pick in (c.get("id"), str(c.get("index")))), "pass")


@pytest.mark.parametrize("name", ["reshape", "finale"])
def test_two_foods_pay_for_the_counterspell(name):
    """tr-r13 ia-fresh-05 Sisay 186 and 313: every land tapped, two Foods beside The Cabbage Merchant, and the winning spell went through."""
    assert answer(name) == OFFER


def foods(me):
    return [p for p in me["battlefield"] if p["name"] == "Food Token"]


@pytest.mark.parametrize("case", ["one Food", "one untapped Food", "no Merchant"])
def test_without_that_mana_nothing_is_paid(case):
    def change(me):
        if case == "one Food":
            for p in foods(me)[1:]:
                me["battlefield"].remove(p)
        elif case == "one untapped Food":
            for p in foods(me)[1:]:
                p["tapped"] = True
        else:
            me["battlefield"] = [p for p in me["battlefield"] if p["name"] != "The Cabbage Merchant"]
    assert answer("finale", change) == "pass"


def test_the_engine_s_questions_while_it_is_paid():
    row = copy.deepcopy(ROWS["finale"])
    row["observation"]["stack"].insert(0, {"owner": "Sisay", "name": OFFER, "targets": [{"name": "Finale of Devastation", "id": "p1"}]})
    row.update(decision_type="GAME_CHOOSE_CHOICE", message="Select a color of mana to add 1 of it",
               legal={"response_type": "index", "choices": [{"index": i, "description": d} for i, d in enumerate(("White", "Blue", "Black", "Red", "Green"))]})
    assert answer("", row=row) == "Blue"


def made(*board):
    perms = [build_perm({"id": f"p{i}", "name": n, "rules": rules, "tapped": tapped}, "me", _catalogue(), []) for i, (n, rules, tapped) in enumerate(board)]
    return ["".join(sorted(u.colors)) for u in crowd_mana(NS(me=NS(battlefield=perms)))]


def test_the_ability_is_read_by_its_words():
    cook = ("The Cabbage Merchant", ["Tap two untapped Foods you control: Add one mana of any color."], False)
    food, eaten = ("Food Token", [], False), ("Food Token", [], True)
    assert made(cook, food, food, food) == ["BGRUW"] and len(made(cook, food, food, food, food)) == 2
    assert len(made(cook, cook, food, food)) == 1                                              # a Food pays once
    assert made(cook, food, eaten) == made(food, food) == []
    assert made(("X", ["Tap two untapped creatures you control: Add {C}."], False), food, food) == []
    assert made(("X", ["Tap five untapped Zombies you control: Create a token."], False), *[("Zombie Token", [], False)] * 5) == []
    # one other permanent for one mana: the frozen plan reads that itself
    assert made(("Relic of Legends", ["Tap an untapped legendary creature you control: Add one mana of any color."], False), food, food) == []
