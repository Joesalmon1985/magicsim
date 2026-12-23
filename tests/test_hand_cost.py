"""A card of ours as the price of an effect: the hidden cards in the engine's list are no choice (csi/handcost.py)."""

import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.competitive.combo import hand_cost_prompt
from commander_lab.agents.csi.handcost import ours_only
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_csi import _catalogue

ROOT = Path(__file__).resolve().parents[1]
ROW = json.loads((ROOT / "tests/fixtures/chrome-mox-hidden-cards.json").read_text(encoding="utf-8"))
BIRDS = {"id": "p900", "name": "Birds of Paradise"}


def prompt(change=lambda row: None):
    row = copy.deepcopy(ROW)
    change(row)
    return _replay(row)


def hand(row):
    return next(p for p in row["observation"]["board"] if p["is_you"])["hand"]


def test_only_the_cards_of_our_hand_are_offered():
    req = prompt()
    got = ours_only(req)
    assert [c["name"] for c in got.legal.choices] == ["Sowing Mycospawn"] and len(req.legal.choices) > 5        # the request itself is left alone
    assert got.message == req.message and got.legal.response_type == req.legal.response_type


@pytest.mark.parametrize("case", ["nothing hidden", "all hidden", "a card that is not ours", "no target"])
def test_every_other_prompt_is_left_as_it_is(case):
    def change(row):
        ch = row["legal"]["choices"]
        if case == "nothing hidden":
            del ch[1:]
        elif case == "all hidden":
            del ch[0]
        elif case == "a card that is not ours":                # a search or a look at the top: the hidden ones may be meant
            ch.append({**ch[0], "id": "l1", "name": "Forest"})
        else:
            row["decision_type"] = "GAME_SELECT"
    req = prompt(change)
    assert ours_only(req) is req


def answer(row):
    cmd, deck = deck_lines("rogthras")
    pilot = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic.toml"), catalogue=_catalogue())
    pilot.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=" + ".join(cmd), decklist=deck, opponents=[]))
    req = _replay(row)
    req.player_name = row["player"]
    seen = []
    choose = pilot.controller.choose
    pilot.controller.choose = lambda ctx, *a, **k: (seen.append(hand_cost_prompt(ctx, {str(h.id) for h in ctx.view.hand})), choose(ctx, *a, **k))[1]
    pick = pilot.decide(req).params["choice"]
    return next(c["name"] for c in row["legal"]["choices"] if c["id"] == pick), seen


def test_chrome_mox_takes_a_card_of_ours_and_the_keep_rule_speaks():
    """tr-r14 ia-seen-01 RogThras 233: it took a hidden card and the Mox stayed without mana."""
    assert answer(copy.deepcopy(ROW)) == ("Sowing Mycospawn", [True])


def test_mana_stays_while_a_spare_card_is_there():
    """tr-r16 gf-fresh-04 RogThras 16: Birds of Paradise went for the Mox with counterspells beside it."""
    row = copy.deepcopy(ROW)
    me = next(p for p in row["observation"]["board"] if p["is_you"])
    spare = {**row["legal"]["choices"][0]}
    me["battlefield"] = [p for p in me["battlefield"] if p["name"] == "Chrome Mox"]
    hand(row).append({**hand(row)[0], **BIRDS})
    row["legal"]["choices"].append({**spare, **BIRDS, "index": 40})
    hand(row).append({**hand(row)[0], "id": "p901", "name": "Swan Song"})
    row["legal"]["choices"].append({**spare, "id": "p901", "name": "Swan Song", "index": 41})
    assert answer(row)[0] == "Swan Song"
