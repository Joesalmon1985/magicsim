"""Cyclonic Rift for its overload cost (csi/interact/overload.py)."""

import copy
import json
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi.interact import clock
from commander_lab.agents.csi.interact.overload import emptied
from commander_lab.agents.generalist.core import Recommendation
from tests.test_aim import position
from tests.test_answer_mode import ROOT, _catalogue, _replay, pilot, seat

ROW = json.loads((ROOT / "tests/fixtures/overload.json").read_text(encoding="utf-8"))["birds"]
RIFT = "Cyclonic Rift"


def sent(p, change=lambda row: None):
    row = copy.deepcopy(ROW)
    change(row)
    req = _replay(row)
    req.player_name = row["player"]
    params = p.decide(req).params
    return next((c["name"] for c in row["legal"]["choices"] if c.get("id") == params.get("choice")), "pass"), params


def tap(n):
    def change(row):
        for p in [p for p in seat(row, "RogThras")["battlefield"] if not p.get("tapped") and p["name"] != "Island"][n:]:
            p["tapped"] = True
    return change


def test_the_mana_for_all_of_them_is_there():
    """tr-r16 ia-fresh-01 rows 325 and 326: eight sources up, and Rift returned one Orc Army token."""
    name, params = sent(pilot("rogthras"))
    assert name == RIFT and params.get("text") == "overload" and len(params["mana_plan"].split(",")) >= 6


def test_not_without_seven_mana_and_not_in_goldfish():
    assert sent(pilot("rogthras"), tap(2))[1].get("text") is None
    assert sent(pilot("rogthras", goldfish=True))[1].get("text") is None


def test_every_nonland_permanent_leaves():
    part, ctx = position({"Kinnan": ["Basalt Monolith", "Mana Vault", "Bloom Tender", "Command Tower"]}, kind="priority")
    opp = ctx.view.opponents[0]
    full = clock.seat_of(opp, ctx.catalogue)
    bare = emptied(full, clock.HAND)
    assert {p.name for p in bare.pieces if p.name} == {"Command Tower"} and bare.hand == full.hand and bare.debt == 4
    assert {"Basalt Monolith", "Bloom Tender"} <= bare.known


KINNAN = ["Kinnan, Bonder Prodigy", "Basalt Monolith", "Bloom Tender", "Command Tower", "Breeding Pool", "Misty Rainforest"]


def asked(monkeypatch, step="END_TURN", theirs=KINNAN, recs=(), last=True, held=(), stack=(), who="RogThras"):
    part, ctx = position({"Kinnan": theirs}, kind="priority", hand=[(RIFT, "cast")])
    v = ctx.view
    v.active_player, v.step, v.hand, v.stack = who, step, [NS(name=n, id=n) for n in (RIFT, *held)], list(stack)
    ctx.cedh = None
    part.player._plan_state, part.player._trace_plan = lambda c: "state", lambda *a: "p1,p2"
    mod = "commander_lab.agents.csi.interact.overload."
    monkeypatch.setattr(mod + "pay", lambda s, c, trace=None: "left")
    monkeypatch.setattr(mod + "_last_turn_before_ours", lambda m, r: last)
    part._held = lambda c, s: ([(1.0, n) for n in held], [])
    part._payable = lambda c, s, n: False
    part._ours_next = lambda c: False
    got = part.overload(ctx, list(recs), [])
    return [(r.action["text"], r.features["csi_level"]) for r in got]


def test_at_the_end_of_the_turn_before_ours(monkeypatch):
    assert asked(monkeypatch) == [("overload", 2)]
    assert asked(monkeypatch, step="PRECOMBAT_MAIN") == asked(monkeypatch, last=False) == []
    assert asked(monkeypatch, theirs=KINNAN[3:]) == []                                             # nobody is about to win
    assert asked(monkeypatch, held=["Force of Will"]) == []                                        # its mana is another answer's


def test_a_cast_for_one_takes_them_all(monkeypatch):
    aim = Recommendation({"choice": "p90"}, 6.0, "answer Birds of Paradise now", "staple")
    never = Recommendation({"choice": "p90"}, -150.0, "waits", "csi", features={"csi_level": 4})
    assert asked(monkeypatch, step="UPKEEP", recs=[aim]) == [("overload", 6)]
    assert asked(monkeypatch, step="UPKEEP", recs=[aim, never]) == []
    # on our own turn the mana has other uses (the recorded row: no single permanent slows them): here one permanent does nearly as much
    assert asked(monkeypatch, step="PRECOMBAT_MAIN", recs=[aim], who="Us") == asked(monkeypatch, who="Us") == []
