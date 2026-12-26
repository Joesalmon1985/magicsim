"""Optional taxes of opponents (Rhystic Study, Mystic Remora, Esper Sentinel, Smothering Tithe): one rule for every deck (csi/tax_ways.py). They hold no
play and no win back; they are paid when what is under way survives every way the engine may pay; an endless loop pays them. The setting ``taxes`` of the
posture moves one decision: a win or set-up that was found starts now, or a turn later. Rows are cut from the seats' own decision records."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import coordinator, optional_pay, parts, posture, tax_ways, win_exec
from commander_lab.agents.csi import win_search as W
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig, Memory
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay
from tests.test_win_exec import BASALT, CAT, ENGINE, PROPHET, board, context, perms

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/optional-tax.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def exact(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setitem(parts.ON, "posture", True)


def me(row):
    return next(p for p in row["observation"]["board"] if p.get("is_you"))


def pilot(row, **params):
    ag = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{row['agent']}.toml"), catalogue=CAT)
    ag.config.params.update(params)
    ag.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=row["commander"], decklist=ROWS["_decks"][row["deck"]]))
    return ag


def decided(key, ag=None, change=lambda row: None, **params):
    row = copy.deepcopy(ROWS[key])
    change(row)
    ag = ag or pilot(row, **params)
    req = _replay(row)
    req.player_name = row["player"]
    d = ag.decide(req)
    name = next((c.get("name") for c in row["legal"].get("choices") or [] if str(c.get("id")) == str(d.params.get("choice"))), d.params.get("choice"))
    return name, d, ag


# ---- the answer -----------------------------------------------------------------------------------------------------------------
def test_a_tax_that_harms_nothing_is_paid():
    """tr-r22 ia-fresh-16: one untapped, and the count kept it for a spell whose colour it cannot make."""
    name, d, _ = decided("spare")
    assert name == "yes", d.rationale


def test_a_tax_that_could_take_a_colour_is_declined():
    """tr-r22 ia-fresh-18: four mana for {2} and Rograkh's partner; the count said yes, though the engine may tap both blue sources."""
    name, d, _ = decided("colour")
    assert name == "no" and "cannot be paid" in d.rationale, d.rationale


def test_a_rock_that_does_not_untap_pays_no_tax():
    """tr-r22 ia-seen-08: Grim Monolith alone is untapped, and its mana cast Imposter Mech on the next turn."""
    name, d, _ = decided("stays")
    assert name == "no" and "Grim Monolith, which does not untap" in d.rationale, d.rationale

    def signet(row):
        rock = next(p for p in me(row)["battlefield"] if p["name"] == "Grim Monolith")
        rock.update(name="Mind Stone", rules=["{T}: Add {C}."])
    name, d, _ = decided("stays", change=signet)
    assert name == "yes", d.rationale


def test_nothing_is_paid_where_nobody_profits():
    name, d, _ = decided("spare", csi_goldfish=1)
    assert name == "no", d.rationale


def test_the_floating_mana_may_stay_and_a_land_be_tapped(monkeypatch):
    """{C} floats and pays {1}; the engine may tap the only blue source instead (tr-r22 ia-seen-09 row 252: Thassa's Oracle lacked its blue)."""
    u, c = frozenset("U"), frozenset("C")
    monkeypatch.setattr(optional_pay, "_sources_named", lambda ctx: ([c], [[u]], ["Island"]))
    ok, why = optional_pay.check(NS(), 1, plays_all=[("Thassa's Oracle", [u], 0)])
    assert not ok and "Island" in why
    monkeypatch.setattr(optional_pay, "_sources_named", lambda ctx: ([c], [[u], [u]], ["Island", "Tundra"]))
    assert optional_pay.check(NS(), 1, plays_all=[("Thassa's Oracle", [u], 0)])[0]


@pytest.mark.parametrize("names, prices", [(["Rhystic Study"], [1]), (["Mystic Remora"], [4]), (["Smothering Tithe"], [2]), (["Esper Sentinel"], [1]),
                                           (["Sol Ring", "Orcish Bowmasters", "Grand Arbiter Augustin IV", "Defense Grid"], [])])
def test_the_taxes_are_read_from_the_rules(names, prices):
    seat = NS(name="A", alive=True, hand_size=4, battlefield=perms(names, "A"))
    got = tax_ways.in_play(NS(opponents=[seat]))
    assert [t.price for t in got] == prices
    if prices == [2]:
        assert got[0].draw and got[0].treasure
    if names == ["Esper Sentinel"]:
        assert got[0].first and got[0].noncreature


# ---- nothing is held back -------------------------------------------------------------------------------------------------------
def test_a_step_the_pool_pays_goes_on_without_the_tax(monkeypatch):
    """The engine cannot be turned over again and the pool pays the draw, not Smothering Tithe's {2} on top: the win was dropped for that."""
    p = board(ENGINE + (PROPHET,), pool={"C": 4}, goldfish=False, theirs=["Smothering Tithe"])
    route = W.prove(p)
    assert p.hate.draw_tax == 1 and route is not None and route.steps[1].kind == "draw"
    act, _ = win_exec.next_action(context(p), p, route)
    assert act.step is None and "of 6" in act.why                                       # the loop pays the tax too while it can
    monkeypatch.setattr(win_exec, "tick", lambda *_a: None)
    act, why = win_exec.next_action(context(p), p, route)
    assert act is not None and act.step.kind == "draw", why


def test_no_adviser_holds_a_spell_back_for_an_optional_tax():
    def rec(card, restriction="cast", score=-5.0):
        return NS(score=score, features={"adviser": "opponent_restriction", "restricted_by": card, "restriction": restriction, "tax": 4, "spare": 0})
    seat = NS(name="A", alive=True, hand_size=4, battlefield=perms(["Mystic Remora", "Grand Arbiter Augustin IV"], "A"))
    recs = [rec("Mystic Remora"), rec("Grand Arbiter Augustin IV"), rec("Mystic Remora", "attack"), rec("Mystic Remora", score=2.0)]
    assert tax_ways.unheld(NS(kind="priority", view=NS(opponents=[seat])), recs) == recs[:1]        # what must be paid still counts


# ---- a loop pays ----------------------------------------------------------------------------------------------------------------
def test_the_engine_goes_on_above_the_taxes():
    """tr-r22 ia-fresh-18: 58 cards drawn at once with four floating, 58 Smothering Tithe triggers and 58 Treasures."""
    row = ROWS["triggers"]
    ag = pilot(row)
    plan = coordinator.WinPlan(row["turn"], W.Route([W.Step("engine", BASALT)]))
    ag.memory.__dict__[coordinator.WIN] = plan
    ag.memory.__dict__["csi_win_stats"] = {"committed": 1, "decisions": 0, "replans": 0, "ended": {}}
    name, d, _ = decided("triggers", ag)
    assert name == BASALT and "tax on the stack" in d.rationale, d.rationale
    plan.act = None
    name, d, _ = decided("triggers", ag, lambda row: me(row).update(mana_pool={"C": 9}))
    assert name == "no", d.rationale                                    # enough for this one and the next untap


FINALE = "Finale of Devastation"


@pytest.mark.parametrize("by", ["the committed win", "its attack", "the loop of rogthras"])
def test_no_attacker_pays_a_tax_once_the_finisher_is_cast(by, monkeypatch):
    """tr-r22 ia-seen-05: {G} floated, and the engine tapped Birds of Paradise for Esper Sentinel."""
    ctx = NS(memory=Memory(), view=NS(turn=5), p=lambda _k, d=0: d)
    monkeypatch.setattr(tax_ways, "under_way", lambda ctx: [])
    monkeypatch.setattr(tax_ways, "from_loop", lambda *_a: (True, "loop"))
    ctx.memory.__dict__["csi_loop_running"] = {"turn": 5, "deck": "rogthras", "reserve": {}}
    finish = W.Step("finish", FINALE, x=45)
    plan = coordinator.WinPlan(5, W.Route([finish]))
    plan.act = win_exec.Act({}, "", W.Step("draw", PROPHET))
    ctx.memory.__dict__[coordinator.WIN] = plan
    monkeypatch.setattr("commander_lab.agents.csi.modules.restart_need", lambda *_a: (0, ""))
    assert tax_ways.answer(ctx, 1)[0]                                   # the draws before it are paid for
    if by == "the committed win":
        plan.act = win_exec.Act({}, "", finish)
    elif by == "its attack":
        plan.attacking = True
    else:
        ctx.memory.__dict__["rog_lines"] = {"finale_turn": 5}
    assert not tax_ways.answer(ctx, 1)[0]
    ctx.view.turn = 9                                                   # and that is over with the turn
    ctx.memory.__dict__["csi_loop_running"]["turn"] = 9
    assert tax_ways.answer(ctx, 1)[0]


# ---- the setting ----------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("key", ["win-ritual", "win-engine"])
def test_the_setting_moves_the_one_decision(key):
    first, plain, ag = decided(key)
    assert "win" in plain.rationale and tax_ways.MEM not in ag.memory.__dict__ and "taxes" not in json.loads(plain.plan)
    name, zero, ag = decided(key, ps_set_taxes=0.0)
    assert (name, zero.params, zero.rationale) == (first, plain.params, plain.rationale) and tax_ways.MEM not in ag.memory.__dict__
    name, d, ag = decided(key, ps_set_taxes=1.0)
    got = json.loads(d.plan)
    assert name != first and got["taxes"]["choice"] == "wait" and got["taxes"]["gives"] > got["taxes"]["gives_next"], d.rationale
    assert got["posture"]["taxes"] == 1.0
    again, d, _ = decided(key, ag)                                      # and for the rest of the turn
    assert again == name, d.rationale
    name, d, ag = decided(key, ps_set_taxes=-1.0)
    assert (name, d.params) == (first, plain.params) and tax_ways.stance(NS(memory=ag.memory, view=NS(turn=ROWS[key]["turn"]))) == "keep"


def table(x, hand=3, threat=0.0, goldfish=False, points=None, turn=5):
    memory = Memory()
    if x:
        memory.__dict__[posture.MEM] = posture.Held(posture.Posture(taxes=x), dict.fromkeys(posture.DIMENSIONS, posture.STRENGTH))
    seat = NS(name="A", alive=True, hand_size=hand, battlefield=perms(["Rhystic Study"], "A"))
    ctx = NS(memory=memory, catalogue=CAT, view=NS(turn=turn, my_turn=True, stack=[], opponents=[seat]))
    return NS(goldfish=goldfish, points=points, csi=NS(interact=NS(nearest_win=lambda ctx: threat))), ctx


CASTS = [("Dark Ritual", False, 1), ("Tainted Pact", False, 2)]


def test_what_a_wait_is_weighed_on(monkeypatch):
    monkeypatch.setattr(tax_ways, "mana", lambda ctx: (3, 5))

    def starts(x, **kw):
        player, ctx = table(x, **kw)
        return tax_ways.begins(player, ctx, CASTS, 0)
    assert starts(0.0) and starts(-1.0) and not starts(1.0)
    assert not starts(0.5, hand=0) and starts(0.5, hand=7)              # a full hand has its answer already
    assert starts(0.5, hand=0, threat=0.6) and starts(1.0, threat=1.0)  # and time is dearer the nearer an opponent is
    assert starts(1.0, goldfish=True)
    monkeypatch.setattr(tax_ways, "mana", lambda ctx: (5, 7))
    assert starts(1.0)                                                  # both taxes are paid now
    monkeypatch.setattr(tax_ways, "mana", lambda ctx: (3, 3))
    assert starts(1.0)                                                  # no better next turn


def test_it_waits_once(monkeypatch):
    monkeypatch.setattr(tax_ways, "mana", lambda ctx: (3, 4))
    player, ctx = table(1.0)
    assert not tax_ways.begins(player, ctx, CASTS, 0) and not tax_ways.begins(player, ctx, CASTS, 0)
    ctx.view.turn += 4
    assert tax_ways.begins(player, ctx, CASTS, 0)


def test_what_is_kept_is_not_paid_and_a_loop_pays_all_the_same(monkeypatch):
    ctx = NS(memory=Memory(), view=NS(turn=5), p=lambda _k, d=0: d)
    ctx.memory.__dict__[tax_ways.MEM] = {"turn": 5, "choice": "keep"}
    monkeypatch.setattr(tax_ways, "under_way", lambda ctx: [])
    monkeypatch.setattr(optional_pay, "idle", lambda ctx, n: (True, "idle"))
    assert not tax_ways.answer(ctx, 1)[0]
    monkeypatch.setattr(tax_ways, "from_loop", lambda *_a: (True, "loop"))
    monkeypatch.setattr(win_exec, "runs", lambda pos: True)
    monkeypatch.setattr(win_exec, "_turns_over", lambda pos: 3)
    assert tax_ways.answer(ctx, 1, NS())[0]
    del ctx.memory.__dict__[tax_ways.MEM]
    assert tax_ways.answer(ctx, 1)[0]


def test_the_record_holds_what_a_training_needs(monkeypatch):
    monkeypatch.setattr(tax_ways, "mana", lambda ctx: (3, 5))
    player, ctx = table(0.0, points=object())                           # recording: the pilot plays as ever, and writes down what it gives
    assert tax_ways.begins(player, ctx, CASTS, 0)
    got = tax_ways.table(ctx)
    assert got["in_play"] == [{"seat": "A", "price": 1, "for": "cast", "first": False, "noncreature": False, "gives": "card", "hand": 3}]
    assert got["plan"]["choice"] == "start" and got["plan"]["gives"] == 2 and got["plan"]["gives_next"] == 0 and got["plan"]["price"] == 2
    signals = posture.Signals(player, ctx)
    assert signals["taxes"] == 0.125 and signals["taxhand"] == round(3 / 7, 3)


def test_no_spell_goes_alone_while_the_win_waits():
    cards = {"Rograkh, Son of Rohgahh": ("activate", "Cast Rograkh, Son of Rohgahh"), "Tainted Pact": ("cast", ""), "Mana Vault": ("cast", ""), "Sol Ring": ("activate", "{T}: Add {C}{C}")}
    ctx = NS(kind="priority", memory=Memory(), catalogue=CAT, view=NS(turn=5, stack=[]),
             choices=[{"id": n, "name": n, "action": a, "playable_abilities": [t] if t else []} for n, (a, t) in cards.items()])
    player = NS(csi=NS(rec=lambda action, score, why, **kw: action["choice"]))
    assert tax_ways.held_back(player, ctx) == []
    ctx.memory.__dict__[tax_ways.MEM] = {"turn": 5, "choice": "wait"}
    assert tax_ways.held_back(player, ctx) == ["Rograkh, Son of Rohgahh", "Tainted Pact"]       # a rock is mana for the next turn


@pytest.mark.parametrize("name, comes", [("Tymna the Weaver", False), ("Kraum, Ludevic's Opus", False), ("Trophy Mage", True), ("Diabolic Intent", True)])
def test_only_a_card_that_comes_now_keeps_the_mana(name, comes):
    ctx = NS(catalogue=CAT, view=NS(me=NS(name="A"), stack=[{"name": name, "controller": "A", "owner": "A"}]))
    assert bool(optional_pay._card_comes(ctx)) == comes
