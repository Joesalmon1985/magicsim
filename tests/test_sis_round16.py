"""Sisay and the shared payments after round 16 (tests/fixtures/sis-round16-rows.json): the rock counted with its own mana, an undone cast paid
another way, a planeswalker known as used, the commander before a tutor that can wait. Each with its near miss."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import payment
from tests.test_pay_legal_mana import _agent, _decide, _me
from tests.test_sisay_r11_chains import ask, pilot

ROWS = json.loads((Path(__file__).parent / "fixtures" / "sis-round16-rows.json").read_text(encoding="utf-8"))


def _asks(key, change=None, agent=None):
    row = copy.deepcopy(ROWS[key])
    if change:
        change(row)
    return ask(row, agent or pilot(row)) if row["player"] == "Sisay" else _decide(agent or _agent(row), row)


def _source(key, pid):
    return next(p["name"] for p in _me(ROWS[key])["battlefield"] if p["id"] == pid.split(":")[0])


@pytest.mark.parametrize("key,pays", [("vault-fresh", "Underground Sea"), ("vault-seen", "Mount Doom")])
def test_a_rock_leaves_the_commander_castable_with_its_own_mana(key, pays):
    """Mana Vault was paid by the one white source, and Sisay's {2}{W} waited a turn."""
    got = _asks(key).params
    assert got["choice"] == ROWS[key]["decision"]["choice"] and _source(key, got["mana_plan"]) == pays


def _plains(row):
    _me(row)["battlefield"].append({"name": "Plains", "id": "p997", "tapped": False, "types": ["Land"], "rules": ["{T}: Add {W}."]})


def _context(monkeypatch, key, change=None):
    """(context, action) as the shared payments see the decision."""
    seen = []
    was = payment.repair
    monkeypatch.setattr(payment, "repair", lambda ctx, st, action, plan: seen.append((ctx, dict(action))) or was(ctx, st, action, plan))
    _asks(key, change)
    return seen[-1]


def test_only_a_rock_that_enters_untapped_brings_mana(monkeypatch):
    ctx, _action = _context(monkeypatch, "vault-seen")
    assert sum(len(s.units) for s in payment.its_own_mana(ctx, "Mana Vault")) == 3
    assert not payment.its_own_mana(ctx, "Demonic Tutor")
    vault = dict(payment._card(ctx, "Mana Vault"))
    monkeypatch.setattr(payment, "_card", lambda _c, _n: vault | {"rules": ["{this} enters tapped."] + list(vault["rules"])})
    assert not payment.its_own_mana(ctx, "Mana Vault")


def test_a_two_coloured_land_pays_the_seal_and_the_vault_stays():
    """Imperial Seal {B}: sent without a plan it tapped Mana Vault too, and Ad Nauseam was not castable the turn after."""
    got = _asks("seal").params
    assert got["choice"] == "p14" and "Mana Vault" not in {_source("seal", e) for e in got["mana_plan"].split(",")}


def test_another_exact_payment_after_an_undone_commander(monkeypatch):
    name = "Sisay, Weatherlight Captain"

    def again(change):
        ctx, _sent = _context(monkeypatch, "worldly", change)
        action = {"choice": "p9"}
        first = payment.repair(ctx, None, action, None) or payment.cast_plan(ctx, action, None)
        mem = ctx.memory.__dict__
        mem["csi_rolled_back"] = {name: {"turn": ctx.view.turn, "n": 1, "at": {"s": [first]}}}
        other = payment.another_way(ctx, action, first)
        mem["csi_rolled_back"][name]["turn"] -= 1   # near miss: undone on another turn's board
        assert payment.another_way(ctx, action, first) == first
        return first, other
    first, other = again(_plains)
    assert other and not payment.same_payment(other, first)
    first, other = again(None)                      # near miss: three sources for three mana, there is no other way
    assert payment.same_payment(other, first)


def test_a_used_planeswalker_does_not_begin_the_line_again():
    """Tyvar untapped the Hierarch, the line still began with that, and Worldly Tutor behind it was not cast."""
    a = pilot(ROWS["tyvar-24"])
    assert _asks("tyvar-24", agent=a).params["choice"] == "p156"
    got = _asks("tyvar28", agent=a)
    assert got.params["choice"] == "p45" and "Worldly Tutor" in got.rationale

    def offered(row):                               # near miss: his ability is offered, so it is still to come
        row["legal"]["choices"].append(copy.deepcopy(next(c for c in ROWS["tyvar-24"]["legal"]["choices"] if c["id"] == "p156")))
    again = pilot(ROWS["tyvar28"])
    _asks("tyvar28", offered, again)
    assert not (again.memory.__dict__["csi_walkers_used"][1] if hasattr(again, "memory") else frozenset())


def test_the_commander_comes_before_the_tutor_that_can_wait():
    """Three mana, Worldly Tutor and Sisay: she is cast now, the tutor next turn, and the win is no later."""
    got = _asks("worldly")
    assert got.params["choice"] == "p9" and "cast Sisay, Weatherlight Captain; next turn; cast Worldly Tutor for" in got.rationale
    more = _asks("worldly", _plains)                # near miss: mana for both, and neither waits
    assert "next turn; cast Worldly Tutor" not in more.rationale


# ---- mana without end: the outlet untapped by a blinked Ioreth, and the search used when no kill is there -----------------------------

IORETH, TYVAR, SAMUT = "Ioreth of the Healing House", "Tyvar, Jubilant Brawler", "Samut, Hazoret's Champion"


def _exiled(*names):
    """These cards of ours are in exile, whether they were in play or in the library."""
    def change(row):
        me = _me(row)
        gone = {p["id"] for p in me["battlefield"] if p["name"] in names}
        me["battlefield"] = [p for p in me["battlefield"] if p["id"] not in gone]
        me["exile"] = list(me.get("exile") or []) + [{"name": n, "id": f"x{i}"} for i, n in enumerate(names)]
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if str(c["id"]).split(":")[-1] not in gone]
    return change


def _ia(change=None, key="ioreth-doom"):
    from commander_lab.agents.csi import win_loops, win_search
    row, seen = copy.deepcopy(ROWS[key]), []
    if change:
        change(row)
    real = win_search.position
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(win_search, "position", lambda *a, **k: seen.append(real(*a, **k)) or seen[-1])
        got = ask(row, pilot(row, "csi-001-basic"))
    win_loops._ROLES.pop(("chain", "Sisay"), None)
    return got, seen[0]


def test_a_blinked_ioreth_untaps_the_outlet():
    """Derevi was in exile: Emiel returns Ioreth, who untaps Mount Doom, 24 times (the pilot dug with Kinnan and lost)."""
    from commander_lab.agents.csi import win_loops
    got, pos = _ia()
    assert "[win] committed: (24 times Mount Doom" in got.rationale
    acts = win_loops.solve(pos).acts
    doom = next(str(p.id) for p in pos.bf if p.name == "Mount Doom")
    turns = [a for a in acts if a.kind == "twiddle" and a.text == "untap another target permanent"]
    assert sum(a.kind == "outlet" for a in acts) == 24 and sum(a.targets == (doom,) for a in turns) == 23
    ready = True                                    # she turns only untapped: the start, or a blink since
    ioreth = turns[0].pid
    for a in acts:
        ready = ready or a.kind == "blink" and a.target == ioreth
        if a.pid == ioreth:
            assert ready
            ready = False


def test_the_same_win_from_the_searches_of_turn_eight():
    """Two rounds before, with Emiel in hand: Selvala, haste, Ioreth and Mount Doom are found by the search, and Mount Doom kills."""
    got, _pos = _ia(key="ioreth-turn8")
    assert "[win] committed: (27 times the outlet still to come" in got.rationale and "cast Emiel the Blessed" in got.rationale
    got, _pos = _ia(_exiled(IORETH), "ioreth-turn8")        # near miss: without Ioreth there is no such kill
    assert "[win]" not in got.rationale


def test_without_a_way_to_untap_the_outlet_it_is_no_win():
    """Near misses: no Ioreth to be had; no haste to be had, so what is blinked cannot tap."""
    from commander_lab.agents.csi import win_loops
    for change in (_exiled(IORETH), _exiled(TYVAR, SAMUT, "Shang-Chi, Master of Kung Fu")):
        got, pos = _ia(change)
        assert "[win]" not in got.rationale and win_loops.solve(pos) is None


def test_mana_without_end_searches_before_it_digs():
    """No kill (Ioreth is in exile) and the engine turns: Sisay searches, and what she finds is asked about before Kinnan digs."""
    from commander_lab.agents.csi import win_loops
    got, pos = _ia(_exiled(IORETH))
    assert "mana without end and no kill yet" in got.rationale and got.params["choice"] == "p10"
    plan = win_loops.stock(pos)
    assert plan.acts[-1].kind == "search" and win_loops.useful(pos.card(plan.acts[-1].picks[0]))
    # near misses: no engine (Selvala is gone), and nothing left worth finding
    assert win_loops.stock(_ia(_exiled(IORETH, "Selvala, Heart of the Wilds"))[1]) is None
    left = [n for n in win_loops.Sim(pos, True).lib if win_loops.useful(pos.card(n))]
    assert left and win_loops.stock(_ia(_exiled(IORETH, *left))[1]) is None
    assert win_loops.useful(pos.card("Mox Amber")) is None and win_loops.useful(pos.card("Command Tower")) is None
