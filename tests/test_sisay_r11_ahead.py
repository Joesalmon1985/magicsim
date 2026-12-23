"""Sisay's turns to the win (csi/sis_ahead.py): recorded rows of rounds tr-r10b and tr-r11 where her development lost a turn."""
from __future__ import annotations

import copy
import json
from dataclasses import replace
from pathlib import Path

import pytest

from commander_lab.agents.csi import sis_ahead as A
from commander_lab.agents.csi import win_chain as C
from commander_lab.agents.csi import win_loops as L
from tests.test_sisay_r11_chains import ask, position

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/sis-ahead-rows.json").read_text(encoding="utf-8"))


def name(row, d):
    return next((c["name"] for c in row["legal"].get("choices", []) if c.get("id") == d.params.get("choice")), d.params.get("choice"))


def me(row):
    return next(p for p in row["observation"]["board"] if p.get("is_you"))


@pytest.mark.parametrize("key, turns, first", [
    ("r11-fresh-02-40", 1, "search Gaea's Cradle; cast Avacyn's Pilgrim"),      # Cradle fetched, a mana creature from its mana
    ("r11-fresh-05-58", 1, "cast Selvala"),
    ("r11-fresh-09-39", 1, "cast Green Sun's Zenith for Selvala"),              # a tutor as a plan step
    ("r11-fresh-10-14", 2, "cast Bloom Tender"),
    ("r10b-seen-12-35", 1, "land Otawara"),
])
def test_the_line_and_its_length(key, turns, first):
    d = ask(ROWS[key])
    assert f"wins in {turns} turn(s): {first}" in d.rationale, d.rationale


def test_an_attack_no_one_can_block_is_planned_before_the_last_mana(monkeypatch):
    """r11 fresh-07 row 104: three attackers, a defender with every creature tapped, Derevi in play. The mana is spent, the
    connections untap it, and Emiel is fetched after combat."""
    row = ROWS["r11-fresh-07-104"]
    assert "wins this turn: search Gaea's Cradle; attack; search Emiel" in ask(row).rationale
    p = position(row, monkeypatch)
    p.partial = p.precombat = True
    ch = C.Chain(p)
    assert len(ch.hitters(ch.start)) == 3
    # an untapped flyer beside every opponent could block any of them: no connection is certain, no such line
    wall = copy.deepcopy(next(x for x in p.bf if x.name == "Birds of Paradise"))
    for o in p.opps:
        o.battlefield = list(o.battlefield) + [replace(wall, tapped=False)]
    ch = C.Chain(p)
    assert ch.hitters(ch.start) == []
    line = C.Chain(p).ahead(1, 400)
    assert line is None or not any(m.kind == "attack" for m in line)


def test_what_makes_one_colour_pays_before_what_makes_many():
    """r11 seen-06 row 37: Sisay was paid with Bloom Tender and Mana Confluence, and Gaea's Cradle's green was wasted."""
    row = ROWS["r11-seen-06-37"]
    d = ask(row)
    ids = {p["id"]: p["name"] for p in me(row)["battlefield"]}
    used = {ids[e.partition(":")[0]] for e in d.params["mana_plan"].split(",")}
    assert name(row, d) == "Sisay, Weatherlight Captain" and "Gaea's Cradle" in used and "Bloom Tender" not in used, d.params


def test_a_line_is_the_same_every_time_and_bounded(monkeypatch):
    p = position(ROWS["r11-fresh-02-40"], monkeypatch)
    a, b = C.Chain(p), C.Chain(p)
    assert a.ahead(3, 1000) == b.ahead(3, 1000) and a.nodes == b.nodes <= 1000


def test_a_line_needs_its_cards(monkeypatch):
    p = position(ROWS["r11-fresh-02-40"], monkeypatch)
    line = C.Chain(p).ahead(3, 1000)
    q = p.copy()
    q.lib = p.lib - {"Emiel the Blessed"}
    assert C.Chain(p).holds(line) and not C.Chain(q).holds(line)


def test_what_the_line_needs_is_not_spent_on_the_rest(monkeypatch):
    """The turn is done but for the wait: a cast of a card the line still needs is vetoed, nothing else is said."""
    from types import SimpleNamespace as NS
    p = position(ROWS["r11-fresh-05-58"], monkeypatch)
    line = C.Chain(p).ahead(3, 1000)
    cut = next(i for i, m in enumerate(line) if m.kind == "turn")
    later = [m.name for m in line[cut:] if m.kind == "cast" and m.name in p.hand]
    assert later
    spec = NS(rec=lambda action, score, why, **k: (action, score))
    ctx = NS(choices=[{"id": n, "name": n, "action": "cast"} for n in p.hand])
    got = A._spare(spec, ctx, C.Chain(p), [C.Move("turn", "")] + line[cut + 1:], "x")
    assert {a["choice"] for a, s in got if s < 0} >= set(later)


def test_a_protected_opponent_is_no_win_but_the_others_die(monkeypatch):
    """r10b seen-02 row 200: Kinnan's The One Ring. No win is claimed; the engine is still turned on the other two."""
    row = ROWS["r10b-seen-02-200"]
    d = ask(row)
    assert "not yet a win, Kinnan cannot be reached this turn" in d.rationale and "[win] committed" not in d.rationale
    p = position(row, monkeypatch)
    p.partial = False
    assert p.shield == ("Kinnan",) and L.solve(p) is None
    p.shield = tuple(o.name for o in p.opps)
    p.partial = True
    assert L.solve(p) is None


@pytest.mark.parametrize("key, found", [("r11-fresh-05-26", "Selvala, Heart of the Wilds"), ("r11-seen-04-7", "Mox Diamond")])
def test_a_tutor_finds_what_the_plan_or_the_hand_lacks(key, found):
    assert name(ROWS[key], ask(ROWS[key])) == found


@pytest.mark.parametrize("key", ["r10b-seen-07-24", "r10b-seen-08-37"])
def test_chrome_mox_imprints_a_card_of_our_hand(key):
    row = ROWS[key]
    assert ask(row).params["choice"] in {h["id"] for h in me(row)["hand"]}


def test_gaeas_cradle_waits_for_a_creature():
    row = ROWS["r11-seen-08-3"]
    assert name(row, ask(row)) == "Starting Town"
    alone = copy.deepcopy(row)                      # the only land in hand is played all the same
    alone["legal"]["choices"] = [c for c in alone["legal"]["choices"] if c["name"] == "Gaea's Cradle" or c.get("action") != "land"]
    me(alone)["hand"] = [h for h in me(alone)["hand"] if h["name"] == "Gaea's Cradle" or h["id"] not in {
        c["id"] for c in row["legal"]["choices"] if c.get("action") == "land"}]
    assert name(alone, ask(alone)) == "Gaea's Cradle"


def test_nothing_is_cast_while_our_fetch_land_is_on_the_stack():
    row = ROWS["r11-fresh-02-17"]
    assert ask(row).params == {"choice": "no"}


def test_a_search_that_was_undone_is_not_tried_again_this_turn():
    from types import SimpleNamespace as NS

    from commander_lab.agents.csi import sisay_dev as sd
    spec = NS(rec=lambda action, score, why, **k: (action, score))
    ctx = NS(choices=[{"id": "p10", "name": sd.SISAY, "action": "activate", "playable_abilities": ["Search your library for a card"]}],
             memory=NS(**{sd.MEM: {"failed_turn": 7}}), view=NS(turn=7))
    assert sd.failed_guard(spec, ctx) == [({"choice": "p10"}, -200.0)]
    ctx.view.turn = 8
    assert sd.failed_guard(spec, ctx) == []


@pytest.mark.parametrize("pays, closed", [(None, True), ("p1,p2", True), ("p2,p1", True), ("p1,p3", False)])
def test_an_undone_search_may_be_paid_another_way(monkeypatch, pays, closed):
    """tr-r15b fresh-02 Sisay 85: one undone payment closed the search for the turn and Emiel was cast; round 15 won on the third try."""
    from types import SimpleNamespace as NS

    from commander_lab.agents.csi import sisay_dev as sd
    monkeypatch.setattr(sd, "search_payment", lambda ctx, b: None if pays is None else (pays, []))
    ctx = NS(choices=[{"id": "p10", "name": sd.SISAY, "action": "activate", "playable_abilities": ["Search your library for a card"]}],
             memory=NS(**{sd.MEM: {"failed_turn": 7, "bad_plans": ["p1,p2"]}}), view=NS(turn=7))
    (veto, score, every), = sd.failed_guard(NS(rec=lambda action, score, why, **k: (action, score, k["any_payment"])), ctx, object())
    assert veto == {"choice": "p10"} and score < 0 and every is closed


def test_the_source_that_asks_for_a_colour_is_tapped_last(monkeypatch):
    """tr-r11b fresh-01 row 21: Starting Town, then Otawara, for {1}{R}: the Town's mana paid the {1}, blue did not pay the
    {R} and the cast was undone. Our own payments name the one-colour source first."""
    row, got = ROWS["r11b-fresh-01-21"], []
    real = A.position
    monkeypatch.setattr(A, "position", lambda ctx: got.append((ctx, real(ctx))) or got[-1][1])
    ask(row)
    ctx, pos = next((c, p) for c, p in got if p is not None)
    act = L.LoopAct("cast", "", "Samut, Hazoret's Champion")
    action, colours = A._direct(ctx, pos, act, ["p62", "p59"])
    assert action["mana_plan"] == "p59,p62:1" and colours == ["R"]
    assert A._direct(ctx, pos, act, ["p59"]) is None            # one land does not pay it


def test_green_suns_zenith_is_for_a_card_the_mana_reaches(monkeypatch):
    """tr-r11b fresh-10 row 38: cast for Emiel (X=4) counting Shang-Chi's mana, which pays abilities only; undone twice."""
    from types import SimpleNamespace as NS
    d = ask(ROWS["r11b-fresh-10-38"])
    assert "cast Green Sun's Zenith for Kinnan" in d.rationale and "Emiel the Blessed;" not in d.rationale.split("next turn")[0]
    act = L.LoopAct("cast", "", "Green Sun's Zenith", picks=("Kinnan, Bonder Prodigy",), x=2)
    monkeypatch.setattr(A, "position", lambda ctx: NS(life=30))
    spec = NS(rec=lambda action, score, why, **k: action)
    ctx = NS(memory=NS(**{A.MEM: {"act": act, "turn": 4}}), kind="amount", choices=[],
             view=NS(turn=4, stack=[{"name": "Green Sun's Zenith"}]),
             req=NS(message="Announce the value for {X} (source: Green Sun's Zenith)", legal=NS()))
    assert A.answer(spec, ctx) == [{"amount": 2}]
    ctx.view.turn = 5
    assert A.answer(spec, ctx) == []
