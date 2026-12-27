"""Ad Nauseam out of the graveyard under Underworld Breach, paid for by Lion's Eye Diamond's black (forced case bf-m15), and City of Traitors, whose mana
floats when the next land sends it away (bf-m16)."""
from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import forced_tactics as F  # noqa: E402
from agent_replay import request_from_row  # noqa: E402

from commander_lab.agents.csi import bf_model, model  # noqa: E402

LED, DIG, BREACH = "Lion's Eye Diamond", "Ad Nauseam", "Underworld Breach"
CASES = {c["id"][:6]: c for c in F.load("bluefarm")}
COLOURS = ["White", "Blue", "Black", "Red", "Green"]


def ask(mode, change=None):
    """(what is played, the colour then named), with the choices as the engine words them."""
    case, seat = copy.deepcopy(CASES["bf-m15"]), "BlueFarm"
    if change:
        change(case["position"][seat])
    doc = {"seat": list(F.seats(seat)).index(seat), "seats": [{"name": n, "commander": c} for n, c in F.seats(seat).items()]}
    pilot, row = F._player(doc, mode), F.row(case["position"], seat)
    me = next(b for b in row["observation"]["board"] if b["is_you"])
    ids = {c["name"]: c["id"] for zone in ("battlefield", "graveyard") for c in me[zone]}
    texts = {LED: "Discard your hand, Sacrifice {this}: Add three ma..."} | ({DIG: f"Cast {DIG} with Escape"} if BREACH in ids else {})
    row["legal"]["choices"] += [{"name": n, "action": "activate", "id": ids[n], "index": 8 + i, "playable_abilities": [t]} for i, (n, t) in enumerate(texts.items())]
    req = request_from_row(row)
    pilot.on_prompt(req)
    play = F._said(row, pilot.decide(req).params).get("play")
    row = copy.deepcopy(row) | {"decision_type": "GAME_CHOOSE_CHOICE", "message": "Select a color of mana to add 3 mana", "decision_id": "f:2", "game_seq": 2,
                                "legal": {"response_type": "select", "choices": [{"index": i, "description": c} for i, c in enumerate(COLOURS)]}}
    req = request_from_row(row)
    pilot.on_prompt(req)
    return play, COLOURS[int(pilot.decide(req).params["choice"])]


@pytest.mark.parametrize("mode", ["gf", "ia"])
def test_the_diamond_is_cracked_for_the_black_of_the_dig_in_the_graveyard(mode):
    assert ask(mode) == (LED, "Black")


def test_the_dig_is_offered_only_where_it_can_be_cast_again():
    state = F.ask(CASES["bf-m15"]["position"])[2]
    digs = lambda s: [a.label() for a in bf_model._dug_from_the_graveyard(s, F._catalogue())]        # noqa: E731
    assert digs(state) == [f"escape {DIG}", f"crack {LED} -> B"]
    assert digs(model.replace(state, breach=False)) == []
    assert digs(model.replace(state, graveyard=frozenset(sorted(state.graveyard - {DIG})[:2]) | {DIG})) == []     # three other cards go with it
    assert digs(model.replace(state, artifact_lock=True)) == [f"escape {DIG}"]
    assert digs(model.replace(state, library_size=0)) == []                      # nothing is left to draw


def test_the_city_floats_its_mana_when_a_land_sends_it_away():
    state = F.ask(CASES["bf-m16"]["position"])[2]
    then = model.apply(state, model.Act("land", "Tundra"), F._catalogue())
    assert dict(then.pool) == {"C": 2} and "City of Traitors" in then.graveyard
    spent = model.apply(model.replace(state, sources=(), tapped=state.sources), model.Act("land", "Tundra"), F._catalogue())
    assert not spent.pool
