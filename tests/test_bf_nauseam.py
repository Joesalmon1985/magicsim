"""Ad Nauseam against opponents is worth what the cards it reveals win, this turn and out of the seven we keep on the next one (tr-r17
ia-fresh-03 rows 51-53 and 81-84: refused on turns 2 and 3 for "the cards are lost to cleanup"; three turns later the game was over)."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import bf_dig
from commander_lab.agents.csi.bf_model import apply
from commander_lab.agents.csi.model import Act, Src, replace
from commander_lab.agents.csi.planner import Params, Valuer
from tests.test_bf_payoff import interactive
from tests.test_bluefarm_boards import CAT, state

ROWS = json.loads((Path(__file__).resolve().parent / "fixtures" / "bf-nauseam.json").read_text(encoding="utf-8"))
NAUSEAM = "Ad Nauseam"
CAST = Act("cast", NAUSEAM)


@pytest.fixture(autouse=True)
def _exact(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def with_life(row, life):
    row = copy.deepcopy(row)
    for p in row["observation"]["board"]:
        if p.get("is_you"):
            p["life"] = life
    return row


@pytest.mark.parametrize("turn", ["turn 2", "turn 3"])
def test_the_recorded_ad_nauseam_is_cast(turn):
    name, d, _ag = interactive(ROWS[turn])
    assert name == NAUSEAM, d.rationale[:300]


def test_with_little_life_to_reveal_it_waits():
    name, d, _ag = interactive([with_life(ROWS["turn 3"][0], 15)])
    assert name != NAUSEAM, d.rationale[:300]


def test_their_creatures_set_the_life_that_is_left():
    row = copy.deepcopy(ROWS["turn 3"][0])
    for p in row["observation"]["board"]:
        if not p.get("is_you"):
            p["battlefield"] = (p.get("battlefield") or []) + [{"id": f"x{p['name']}{i}", "name": "Phyrexian Metamorph", "power": 8, "toughness": 8,
                                                                "types": ["Creature"], "rules": [], "is_creature": True} for i in range(2)]
    name, d, _ag = interactive([row])
    assert name == NAUSEAM and "for its cards" in d.rationale and "floor of 25" in d.rationale, d.rationale[:300]
    quiet = interactive(ROWS["turn 3"])[1]
    assert "for its cards" not in quiet.rationale              # down to 10 life it is cast for the win


def test_on_an_opponents_turn_it_waits():
    row = copy.deepcopy(ROWS["turn 3"][0])
    row["active_player"] = next(p["name"] for p in row["observation"]["board"] if not p.get("is_you"))
    row["step"] = "UPKEEP"
    for p in row["observation"]["board"]:
        p["is_active"] = p["name"] == row["active_player"]
    name, d, _ag = interactive([row])
    assert name != NAUSEAM, d.rationale[:300]


def cast(floor=10, **kw):
    s = replace(state((), hand=(NAUSEAM,)), sources=(Src("Watery Grave", "UB", land=True), Src("Badlands", "BR", land=True),
                                                     Src("Sol Ring", "C", 2), Src("Command Tower", "WUBRG", land=True)), life=38, **kw)
    v = Valuer(CAT, Params())
    v.nauseam_floor = floor
    return v, s, v.value(apply(s, CAST, CAT))


def test_the_next_turn_is_played_out_against_opponents_only():
    v, s, plain = cast()
    dealt = v.dug_value(s, CAST, plain)
    assert dealt.p_next > plain.p_next + 0.1
    race, s, plain = cast(None)
    race.dug_next = None                       # a goldfish game never asks
    race.dug_value(s, CAST, plain)


def test_the_share_falls_with_the_cards_revealed_and_never_goes_under_the_floor():
    v, s, _val = cast()
    x = bf_dig.on_the_stack(s, (CAST,), CAT, apply)
    assert v.dug_next(replace(x, life=38)) > v.dug_next(replace(x, life=14))
    assert Valuer(CAT, Params()).dug_next(replace(x, life=10)) == 0.0


def test_two_positions_an_allowance_and_no_more():
    v, s, _val = cast()
    x = bf_dig.on_the_stack(s, (CAST,), CAT, apply)
    got = [v.dug_next(replace(x, life=n)) for n in (38, 37, 36)]
    assert got[0] > 0 and got[2] == 0.0
    v.start_decision()
    assert v.dug_next(replace(x, life=36)) > 0
