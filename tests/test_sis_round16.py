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


# ---- a loot in the middle of the win ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("hand,gold,went", [
    (["Chord of Calling", "Deflecting Swat", "Mental Misstep", "Silence", "The Queen of Dale"], 0, {"The Queen of Dale"}),
    (["Chord of Calling", "Silence", "Mox Diamond"], 0, {"Mox Diamond"}),                     # the win's guard after the free mana
    (["Chord of Calling", "Silence"], 0, {"Silence"}),                                        # and the line's own card last of all
    (["Chord of Calling", "Silence", "The Queen of Dale"], 1, {"Silence", "The Queen of Dale"}),   # goldfish: nobody stops the win
])
def test_a_loot_in_the_middle_of_the_win_spares_what_it_needs(hand, gold, went):
    """Silence and Mox Diamond were looted away while Sisay's engine ran, and Force of Will met the win."""
    from types import SimpleNamespace as NS

    from commander_lab.agents.csi import sisay_dev
    plan = NS(turn=4, route=NS(steps=[NS(name="Relic of Legends"), NS(name="Chord of Calling")]))

    def kept(turn):
        ctx = NS(memory=NS(csi_win=plan), catalogue=_agent(ROWS["vault-fresh"]).catalogue, p=lambda _k, _d: gold,
                 view=NS(turn=turn, hand=[NS(name=n) for n in hand]), choices=[{"name": n, "id": f"p{i}"} for i, n in enumerate(hand)])
        spec = NS(rec=lambda action, score, why, **_k: hand[int(action["choice"][1:])])
        return set(sisay_dev._loot_in_a_win(spec, ctx))
    assert set(hand) - kept(4) == went
    assert not kept(5)                              # near miss: no win under way this turn


# ---- a bounce that opens our own win -------------------------------------------------------------------------------------------------

TOTEM, EARTHCRAFT = "p273", "p28"


def _untapped_land_gone(row):
    for p in _me(row)["battlefield"]:
        if p["name"] in ("Bayou", "Exotic Orchard", "Savannah", "Taiga", "Volcanic Island"):
            p["tapped"] = True


def _second_totem(row):
    mine = _me(row)
    lock = next(p for q in row["observation"]["board"] for p in q["battlefield"] if p["name"] == "Cursed Totem")
    next(q for q in row["observation"]["board"] if q is not mine and lock not in q["battlefield"])["battlefield"].append(dict(lock, id="p998"))


@pytest.mark.parametrize("change,took", [(None, True), (_second_totem, False), (_untapped_land_gone, False)])
def test_a_bounce_takes_the_lock_that_alone_keeps_our_win_from_us(change, took):
    """Otawara took Earthcraft and Cursed Totem went on switching off Sisay's search and every mana creature. Near misses: a second Totem
    stays behind; no land pays for the bounce, so nothing is proved."""
    got = _asks("totem", change)
    assert (got.params["choice"] == TOTEM and "without it we win this turn" in got.rationale) is took


def test_a_bounce_sent_to_stop_a_win_keeps_its_target(monkeypatch):
    from commander_lab.agents.csi import sis_ahead
    seen, was = [], sis_ahead.unlock
    monkeypatch.setattr(sis_ahead, "unlock", lambda spec, ctx: seen.append((spec, ctx)) or was(spec, ctx))
    _asks("totem")
    spec, ctx = seen[-1]
    assert [r.action["choice"] for r in was(spec, ctx)] == [TOTEM]
    ctx.memory.__dict__["csi_moment"] = (ctx.view.turn, "Otawara, Soaring City", EARTHCRAFT)
    assert was(spec, ctx) == []


# ---- a counter for mana a spell needs ------------------------------------------------------------------------------------------------

def _one_more_land(row):
    _plains(row)
    row["observation"]["untapped_lands"] = int(row["observation"]["untapped_lands"]) + 1


def _another_step(row):
    row["step"] = "END_TURN"


def _no_study(row):
    _me(row)["hand"] = [c for c in _me(row)["hand"] if c["name"] != "Rhystic Study"]


@pytest.mark.parametrize("change,waits", [(None, True), (_one_more_land, False), (_another_step, False), (_no_study, False)])
def test_a_counter_is_not_paid_with_the_mana_of_a_spell(change, waits):
    """Emiel's {G/W} came from three lands, and Rhystic Study stayed in hand for a turn. Near misses: a fourth land; no main phase, so no
    Study either; no Study."""
    got = _asks("counter", change)
    assert ("the mana is for Rhystic Study" in got.rationale) is waits and (not waits or got.params["choice"] == "no")
