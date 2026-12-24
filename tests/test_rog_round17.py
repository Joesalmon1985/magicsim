"""RogThras in training round 17's interactive games, from its own decision records (tests/fixtures/rog-round17.json: the rows named)."""
import copy
import json

import pytest

from commander_lab.agents.csi import resources, rogthras
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import deck_lines
from tests.test_pact_debt import ROOT, _ctx, _me, _request

ROWS = json.loads((ROOT / "tests/fixtures/rog-round17.json").read_text(encoding="utf-8"))
THRASIOS = "Thrasios, Triton Hero"


def pilot():
    cmd, cards = deck_lines("rogthras")
    p = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic.toml"))
    p.on_game_start(SeatInfo(game_id="t", seat=0, name="RogThras", commander=" + ".join(cmd), decklist=cards))
    return p


def row(name):
    return copy.deepcopy(ROWS[name])


def ours(r, name):
    return next(c for c in _me(r)["battlefield"] if c["name"] == name)


def chosen(p, r):
    c = p.decide(_request(r)).params.get("choice")
    return next((x["name"] for x in r["legal"]["choices"] if x["id"] == c), None)


def land_mana(p, r, name):
    ctx = _ctx(p, r)
    rogthras.correct_view(ctx)
    return max(s.amount for s in resources.read(ctx) if s.name == name)


# ---- 1. mana that a permanent adds to another's

def test_wild_growths_mana_is_counted_on_the_land_it_was_put_on():
    p = pilot()
    assert chosen(p, row("grow")) == "Taiga"
    assert land_mana(p, row("dig"), "Taiga") == 2
    assert p.decide(_request(row("dig"))).params["choice"] == "mana:p9"           # {4}: the Taiga's two, Rograkh's one and his own
    r = row("dig")
    ours(r, THRASIOS)["tapped"], _me(r)["mana_pool"] = True, {"G": 1}
    d = p.decide(_request(r)).params
    assert d["choice"] == "p9" and d["mana_plan"].split(",").count("p37:0") + d["mana_plan"].count("GREEN") >= 1, d


def test_his_own_mana_is_floated_once_a_turn_and_only_when_the_draw_needs_it():
    p = pilot()
    chosen(p, row("grow"))
    assert p.decide(_request(row("dig"))).params["choice"] == "mana:p9"
    assert p.decide(_request(row("dig"))).params["choice"] != "mana:p9"            # the engine did not take it: not again
    p, r = pilot(), row("dig")
    assert p.decide(_request(r)).params["choice"] != "mana:p9"                     # three mana with his own: no draw


@pytest.mark.parametrize("change", ["unknown", "elsewhere", "gone"])
def test_no_mana_from_an_aura_that_is_not_there(change):
    p, r = pilot(), row("dig")
    if change != "unknown":
        chosen(p, row("grow"))
    if change == "elsewhere":
        ours(r, "Taiga")["id"] = "p999"
    if change == "gone":
        _me(r)["battlefield"] = [c for c in _me(r)["battlefield"] if c["name"] != "Wild Growth"]
    assert land_mana(p, r, "Taiga") == 1


# ---- 2. Oboro Breezecaller as mana: the land that makes most untapped for one that has done its work

OBORO, CRADLE = "Oboro Breezecaller", "Gaea's Cradle"


def ask_land(r):
    """The engine's prompt for a land of ours."""
    q = copy.deepcopy(r)
    q["decision_type"], q["message"] = "GAME_TARGET", "Select a land"
    q["observation"]["stack"] = [{"owner": "RogThras", "name": OBORO, "source_card": OBORO, "ability_text": "Untap target land."}]
    q["legal"] = {"response_type": "select", "choices": [dict(id=c["id"], name=c["name"]) for c in _me(r)["battlefield"] if "Land" in str(c.get("types"))
                                                         or c["name"] in (CRADLE, "Forest", "Volcanic Island", "Boseiju, Who Endures")]}
    return q


def test_mana_left_over_untaps_the_cradle_for_another_draw():
    p, r = pilot(), row("oboro147")                                              # two green floating, a draw costs four
    assert chosen(p, r) == OBORO
    assert chosen(p, ask_land(r)) == CRADLE and chosen(p, ask_land(r)) == "Boseiju, Who Endures"      # untapped, then returned
    assert chosen(pilot(), row("oboro142")) == THRASIOS                          # seven mana: the draw first, three stay for Oboro


@pytest.mark.parametrize("change", ["small cradle", "no thrasios", "no land to spare", "no mana"])
def test_no_land_is_returned_for_nothing(change):
    r = row("oboro147")
    bf = _me(r)["battlefield"]
    if change == "small cradle":
        gone = {"Spirit Token", "Birds of Paradise", "Rograkh, Son of Rohgahh"}   # it makes two, what Oboro costs
    else:
        gone = {"no thrasios": {THRASIOS}, "no land to spare": {"Boseiju, Who Endures", "Forest", "Volcanic Island"}, "no mana": set()}[change]
    _me(r)["battlefield"] = [c for c in bf if c["name"] not in gone]
    if change == "no mana":
        _me(r)["mana_pool"] = {}
        ours(r, "Volcanic Island")["tapped"] = ours(r, "Birds of Paradise")["tapped"] = True
    if change == "small cradle":
        ours(r, CRADLE)["rules"] = [x for x in ours(r, CRADLE)["rules"] if "Creatures you control" not in x]
    assert chosen(pilot(), r) != OBORO


# ---- 3. a finisher in every zone: the graveyard by a copy or a return, the hand by a colour from another card

SAMUT, FINALE, WOODLAND, WITNESS = "Samut, Hazoret's Champion", "Finale of Devastation", "Shifting Woodland", "Eternal Witness"
BASE = {"types": ["Instant"], "rules": []}


def board(r, p=None):
    ctx = _ctx(p or pilot(), r)
    rogthras.correct_view(ctx)
    return rogthras.read_board(ctx, 3000)


def graveyard(r, drop=(), add=()):
    me = _me(r)
    me["graveyard"] = [c for c in me["graveyard"] if (c if isinstance(c, str) else c["name"]) not in drop] + [{"name": n} for n in add]
    return r


def test_shifting_woodland_becomes_samut_from_the_graveyard():
    r = row("squirrels383")
    plan = rogthras.simulate(board(r))
    assert (plan.kind, plan.finisher, plan.route) == ("dig", "assemble", WOODLAND), plan
    assert chosen(pilot(), r) == "Earthcraft"                                     # the Squirrels first: they are its mana
    _me(r)["mana_pool"] = {"G": 200}
    for i in range(80):
        _me(r)["battlefield"].append(dict(copy.deepcopy(ours(r, "Squirrel Token")), id=f"s{i}", tapped=False))
    r["legal"]["choices"].append({"id": ours(r, WOODLAND)["id"], "name": WOODLAND, "action": "activate", "playable_abilities": ["{2}{G}{G}: {this} becomes a copy"]})
    step = rogthras.next_step(board(r), rogthras.simulate(board(r)))
    assert (step.kind, step.names) == ("copy", [SAMUT]) and step.payment.plan


@pytest.mark.parametrize("drop", [("Finale of Devastation", "Gamble"), (SAMUT,)])
def test_no_copy_without_delirium_or_without_samut(drop):
    r = graveyard(row("squirrels383"), drop)
    assert not any(w.zone == "copy" for w in rogthras.ways(board(r), SAMUT))
    plan = rogthras.simulate(board(r))
    assert plan.route != WOODLAND


def test_eternal_witness_is_drawn_for_a_finisher_in_the_graveyard():
    r = graveyard(row("squirrels383"), (SAMUT,))
    b = board(r)
    b.library = {WITNESS}
    assert rogthras.finisher_in_library(b) == [WITNESS] and rogthras.returned_finisher(b) == FINALE
    b.gy = b.gy - {FINALE}
    assert rogthras.finisher_in_library(b) == []
    b.gy, b.library, b.hand = b.gy | {FINALE}, set(), {WITNESS: "w1"}
    plan = rogthras.simulate(b)
    assert (plan.finisher, plan.route) == ("assemble", WITNESS)


def test_samut_in_hand_gets_her_red_from_a_card_in_hand():
    r = graveyard(row("squirrels383"), (SAMUT, FINALE))
    for c in _me(r)["battlefield"]:
        if c["name"] in ("City of Brass", "Valley Floodcaller"):
            c["tapped"] = True                                                    # no red on the table
    b = board(r)
    b.library, b.hand = set(), {SAMUT: "h1", "Sol Ring": "h2"}
    b.bf = {n: [p for p in ps] for n, ps in b.bf.items()}
    ready = rogthras.replace(b, taps={}, pool=rogthras.Counter({"G": 3}))
    assert rogthras.assemble(ready, "squirrel_vitality_shangchi") is None                                    # Sol Ring makes no red
    ready.hand["Lotus Petal"] = "h3"
    plan = rogthras.assemble(ready, "squirrel_vitality_shangchi")
    assert plan.route == SAMUT and "Lotus Petal" in plan.reason


def test_without_a_finisher_the_army_is_made_for_the_next_attack_and_not_without_end():
    r = graveyard(row("squirrels383"), (SAMUT, FINALE))
    b = board(r)
    b.library = {"Sol Ring"}
    plan = rogthras.simulate(b)
    assert (plan.kind, plan.finisher) == ("dig", "army") and "next turn" in plan.summary()
    for i in range(400):
        _me(r)["battlefield"].append(dict(copy.deepcopy(ours(r, "Squirrel Token")), id=f"s{i}", tapped=False))
    b = board(r)
    b.library = {"Sol Ring"}
    assert rogthras.simulate(b).kind == "none"


def test_the_last_finisher_is_not_spent_as_a_tutor_at_any_prompt():
    r = row("dryad121")                                                          # our Sol Ring is on the stack, Valley Floodcaller in play
    assert chosen(pilot(), r) != FINALE
    r["active_player"], r["step"] = "Kinnan", "END_TURN"
    for b in r["observation"]["board"]:
        b["is_active"] = b["name"] == "Kinnan"
    assert chosen(pilot(), r) != FINALE


def test_a_finale_that_wins_is_no_vetoed_one():
    r = row("dryad121")
    _me(r)["mana_pool"] = {"G": 60}
    for i in range(12):
        _me(r)["battlefield"].append(dict(copy.deepcopy(ours(r, "Rograkh, Son of Rohgahh")), id=f"t{i}", name="Bear Token", token=True, power="2", toughness="2"))
    from types import SimpleNamespace
    p = pilot()
    ctx = _ctx(p, r)
    ctx.config.params["rog_finale_veto"] = 1
    spec = SimpleNamespace(rec=lambda act, score, why, **k: SimpleNamespace(action=act, score=score))
    assert rogthras.with_finale_veto(spec, ctx, rogthras.read_board(ctx, 0), []) == []


# ---- 4. Gamble's random discard

def test_a_land_the_turn_does_not_need_waits_for_gamble():
    r = row("gamble84")                                                          # Invasion for Oboro and Gamble are paid without a land
    assert chosen(pilot(), r) == "Invasion of Ikoria"


def test_the_land_comes_first_when_the_turn_needs_its_mana_or_without_gamble():
    r = row("gamble84")
    ours(r, "Volcanic Island")["tapped"] = ours(r, "Sisay, Weatherlight Captain")["tapped"] = True       # no {R} beside the Cradle
    assert chosen(pilot(), r) == "Windswept Heath"
    r = row("gamble84")
    me = _me(r)
    me["hand"] = [c for c in me["hand"] if c["name"] != "Gamble"]
    r["legal"]["choices"] = [c for c in r["legal"]["choices"] if c["name"] != "Gamble"]
    assert chosen(pilot(), r) == "Windswept Heath"


# ---- 5. mana left on the last opponent's turn

def before_us(p):
    p.memory.__dict__[rogthras.ORDER] = {"before_us": "RogSi"}
    return p


@pytest.mark.parametrize("beside,toughness,foe,draws", [
    ("", "1", "Orcish Bowmasters", False),                          # a piece of the Cradle line: the first card drawn costs it
    ("", "2", "Orcish Bowmasters", True),
    ("", "1", "Grizzly Bears", True),
    ("Birds of Paradise", "2", "Orcish Bowmasters", True),          # a mana creature is worth the cards
])
def test_a_draw_on_our_own_turn_waits_while_it_would_cost_a_piece_of_the_line(beside, toughness, foe, draws, monkeypatch):
    seen = {}
    monkeypatch.setattr(rogthras, "shot_piece", lambda b, line, was=rogthras.shot_piece: seen.setdefault("shot", was(b, "oboro_talon_cradle")))
    r = row("oboro147")
    ours(r, "Oboro Breezecaller")["toughness"] = toughness
    if beside:
        _me(r)["battlefield"].append(dict(ours(r, "Oboro Breezecaller"), id="b1", name=beside, toughness="1", tapped=True, rules=[]))
    them = next(b for b in r["observation"]["board"] if not b.get("is_you"))
    them["battlefield"].append({"id": "f1", "name": foe, "tapped": False, "types": ["Creature"], "power": "1", "toughness": "1", "rules": []})
    c = chosen(pilot(), r)
    assert "shot" in seen and (seen["shot"] == "") is draws
    assert (c in (THRASIOS, "Oboro Breezecaller")) is draws


def before_bowmasters():
    """Row 233 without RogSi's Orcish Bowmasters."""
    r = row("foe233")
    foe = next(b for b in r["observation"]["board"] if b["name"] == "RogSi")
    foe["battlefield"] = [c for c in foe["battlefield"] if c["name"] != "Orcish Bowmasters"]
    return r


def test_mana_left_draws_over_a_spell_of_the_last_opponent():
    d = before_us(pilot()).decide(_request(before_bowmasters())).params          # Lotus Petal on the stack, Sol Ring for a {2} draw
    assert d["choice"] == next(c["id"] for c in row("foe233")["legal"]["choices"] if c["name"] == THRASIOS) and d["mana_plan"]


@pytest.mark.parametrize("change", ["answer", "ours", "not the last", "main", "bowmasters", "tithe"])
def test_no_draw_that_costs_an_answer_or_comes_too_early(change):
    p, r = before_us(pilot()), before_bowmasters()
    if change == "answer":
        r["legal"]["choices"].append({"id": "a1", "name": "Swan Song", "action": "cast"})
        _me(r)["hand"].append(dict(_me(r)["hand"][0], id="a1", name="Swan Song", mana_cost="{U}"))
    if change == "ours":
        r["observation"]["stack"].insert(0, {"owner": "RogThras", "name": THRASIOS, "ability_text": "Scry 1"})
    if change == "not the last":
        p.memory.__dict__[rogthras.ORDER] = {"before_us": "Kinnan"}
    if change == "bowmasters":              # as recorded: its damage goes to any target, and in the games it took a creature of ours a draw
        r = row("foe233")
    if change == "tithe":
        foe = next(b for b in r["observation"]["board"] if b["name"] == "RogSi")
        foe["battlefield"].append({"id": "t1", "name": "Smothering Tithe", "tapped": False, "types": ["Enchantment"],
                                   "rules": ["Whenever an opponent draws a card, that player may pay {2}. If the player doesn't, you create a Treasure token."]})
    if change == "main":
        r["step"] = "PRECOMBAT_MAIN"
    assert chosen(p, r) != THRASIOS
