"""RogThras's missed wins and lost turns of rounds 10 and 11, replayed: each key of rog-rows.json is one seat's recorded
decisions, put through the pilot in order; the last answer is the one checked."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import combat
from commander_lab.agents.csi import rogthras as rog
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/rog-rows.json").read_text(encoding="utf-8"))


def play(key, config="csi-001-basic-goldfish"):
    """(each decision with the name it chose)."""
    rows = ROWS[key]
    ag = CsiPlayer(config=AgentConfig.load(ROOT / f"configs/agents/{config}.toml"))
    cmd, dl = deck_lines("rogthras")
    ag.on_game_start(SeatInfo(game_id="t", seat=rows[0]["seat"], name="RogThras", commander=" + ".join(cmd), decklist=dl))
    out = []
    for k, r in enumerate(rows):
        q = _replay(r)
        q.player_name, q.seq = "RogThras", k
        d = ag.decide(q)
        got = str(d.params.get("choice")).removeprefix("mana:")
        names = {str(c.get("id")): c.get("name") for c in r["legal"].get("choices") or []}
        names.update({str(c.get("id")): c.get("name") for p in r["observation"].get("board", []) for c in p.get("battlefield", [])})
        out.append((names.get(got, got), d))
    return out


# ---- H: a lethal attack is not thrown away -----------------------------------------------------------------------------

@pytest.mark.parametrize("config", ["csi-001-basic-goldfish", "csi-001-basic"])
def test_an_opposing_trigger_does_not_end_a_lethal_attack(config):
    got = play("r11-fresh-02-hold", config)
    assert [n for n, _d in got[1:]] == ["no"] * 3, [d.rationale for _n, d in got[1:]]
    assert "pass until damage" in got[-1][1].rationale


def test_no_draw_from_an_empty_library():
    name, d = play("r11-fresh-02-cycle")[0]
    assert name == "no", d.rationale


def _ctx(stack=(), goldfish=0, library=0, choices=(), kind="priority", message="", main=False, step="DECLARE_ATTACKERS"):
    from tests.test_win_exec import CAT
    me = SimpleNamespace(name="Me", battlefield=[], library_size=library)
    return SimpleNamespace(view=SimpleNamespace(me=me, stack=list(stack), my_turn=True, is_main_phase=main, step=step), kind=kind,
                           choices=list(choices), catalogue=CAT, req=SimpleNamespace(message=message, observation={}),
                           p=lambda k, d=0: goldfish if k == "csi_goldfish" else d)


@pytest.mark.parametrize("item,yes", [
    ({"owner": "Me", "name": "Lightning Bolt"}, False),
    ({"owner": "Them", "name": "Fog"}, True),
    ({"owner": "Them", "name": "X", "ability_text": "Destroy target creature."}, True),
    ({"owner": "Them", "name": "X", "ability_text": "Whenever another creature enters, its controller may draw a card."}, False),
])
def test_what_is_worth_answering_during_a_lethal_attack(item, yes):
    assert combat.answerable(_ctx([item])) is yes
    assert combat.answerable(_ctx([item], goldfish=1)) is False


SPEC = SimpleNamespace(rec=lambda params, score, why, **kw: SimpleNamespace(params=params, score=score, why=why))


def test_the_empty_library_vetoes_draws_only():
    offers = [{"name": n, "id": n, "action": "cast"} for n in ("Cloud of Faeries", "Borne Upon a Wind", "Sol Ring",
                                                               "Birds of Paradise", "Snap")]
    combat_ = {r.params["choice"] for r in combat.empty_library(SPEC, _ctx(choices=offers))}
    assert combat_ == {"Cloud of Faeries", "Borne Upon a Wind"}
    # in the main phase the same offer casts the creature
    assert {r.params["choice"] for r in combat.empty_library(SPEC, _ctx(choices=offers, main=True))} == {"Borne Upon a Wind"}
    assert combat.empty_library(SPEC, _ctx(choices=offers, library=1)) == []
    ask = combat.empty_library(SPEC, _ctx(kind="ask", message="Draw a card?"))
    assert ask[0].params == {"choice": "no"}


# ---- the turns the two reviews named -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("key,name,says", [
    # C and J: wins on the recorded turn that the set-up search did not know the moves for
    ("r10-seen-06-32", "Cloud of Faeries", "set-up for witness_snap_cradle"),
    ("r10-fresh-04-66", "Earthcraft", "tutor Finale of Devastation X=4 -> The Unbeatable Squirrel Girl"),
    ("r10-seen-07-53", "Badgermole Cub", "harmonize Nature's Rhythm X=4 -> The Unbeatable Squirrel Girl"),
    ("r11-fresh-12-44", "Nature's Rhythm", "chatter Chatterstorm"),
    ("r11-fresh-12-73", "Nature's Rhythm", "harmonize Nature's Rhythm X=3 -> Enduring Vitality"),
    ("r11-fresh-01-108", "Sowing Mycospawn", "tutor Sowing Mycospawn -> Gaea's Cradle"),
    ("r11-fresh-09-58", "Vibrance", "tutor Vibrance -> Gaea's Cradle"),
    # A and I: nothing starts this turn, and the engine runs next turn with the cards then in hand
    ("r10-seen-07-16", "Sylvan Scrying", "next turn: squirrel_vitality_shangchi"),
    ("r10-fresh-05-19", "Thrasios, Triton Hero", "next turn: squirrel_vitality_shangchi"),
    ("r10-seen-03-22", "Green Sun's Zenith", "the turn after next turn: squirrel_vitality_shangchi"),
    ("r11-fresh-02-40", "Spellseeker", "next turn: witness_snap_cradle"),
    # D: the fetch takes the basic that Earthcraft untaps
    ("r10-seen-12-19", "Forest", "squirrel_earthcraft"),
    # F, K, L
    ("r10-seen-02-16", "no", "Remora's upkeep"),
    ("r11-seen-06-31", "no", "no other land of ours"),
    ("r11-fresh-05-86", "no", ""),
    ("r11-seen-08-89", "no", ""),
    ("r11-fresh-01-117", "Sowing Mycospawn", "Springheart Nantuko goes on our"),
    ("r10-seen-09-32", "City of Brass", "Wild Growth goes on our"),
    ("r11-fresh-04-73", "0", "evoke"),
    ("r11-fresh-04-74", "4", "{G}{G} was spent"),
])
def test_the_reviewed_turn(key, name, says):
    got, d = play(key)[0]
    assert got == name and says in d.rationale, (got, d.rationale)


@pytest.mark.parametrize("key", ["r10-fresh-07-8", "r10-fresh-06-8"])
def test_crop_rotation_waits_while_it_would_cost_a_colour_or_mana(key):
    """B: turn 1, Gaea's Cradle and Talon Gates both missing, one land in play that makes the hand's colours."""
    assert ROWS[key][0]["decision"]["choice"] != "no"
    name, d = play(key)[0]
    assert name != "Crop Rotation", d.rationale


def test_a_copy_is_not_a_legend_we_control():
    name, d = play("r10-seen-10-86")[0]
    assert name not in ("Kinnan, Bonder Prodigy", "Rograkh, Son of Rohgahh"), d.rationale


# ---- what the engine boards showed (r11rog) ----------------------------------------------------------------------------------

def test_an_ability_is_paid_without_its_own_creature():
    """Thrasios's {2} from Tropical Island and Thrasios himself: the bridge never taps the payer, and the cast was undone. His own mana
    is floated first (tr-r17 ia-seen-03 row 143)."""
    name, d = play("r11-fresh-10-54")[0]
    assert name != "Thrasios, Triton Hero" or d.params["choice"].startswith("mana:"), d.rationale


def test_a_filter_is_fed_with_colourless():
    """Talon Gates's {1} took Dryad Arbor's green, and Sol Ring was left for Vibrance's {R/G}. The filter comes after what pays {3}: while
    generic mana is owed the engine takes its plain {C} (F-177, F-011, seen in the engine)."""
    name, d = play("board-rs03-0")[0]
    row = ROWS["board-rs03-0"][0]
    ids = {p["name"]: p["id"] for s in row["observation"]["board"] if s.get("is_you") for p in s["battlefield"]}
    plan = [e.split(":")[0] for e in d.params["mana_plan"].split(",")]
    assert name == "Vibrance" and plan == [ids["Dryad Arbor"], ids["Sol Ring"], ids["Talon Gates of Madara"], ids["Minamo, School at Water's Edge"]], d.params


def test_squirrel_girls_own_mana_floats_first():
    got = play("board-rs02-19")                 # and of her two abilities the mana one is picked
    assert got[-2][1].params["choice"].startswith("mana:"), got[-2][1].rationale
    assert got[-1][1].params["choice"] == "1", got[-1][1].rationale


def test_nothing_is_cast_over_our_own_trigger_with_the_kill_in_hand():
    """rs03 rows 622-627: Flesh Duplicate copied Badgermole Cub, and over its trigger Wan Shi Tong was cast for X = 352."""
    assert [n for n, _d in play("board-rs03-627")][-1] == "no"


def test_a_large_x_draw_is_not_cast_into_a_small_library():
    offers = [{"name": "Wan Shi Tong, Librarian", "id": "w", "action": "cast", "mana_cost": "{X}{U}{U}"}]
    ctx = _ctx(choices=offers, library=3, main=True)
    ctx.view.me.battlefield = [SimpleNamespace(tapped=False, rules=[]) for _ in range(8)]
    ctx.memory = SimpleNamespace()
    assert combat.empty_library(SPEC, ctx)
    ctx.view.me.library_size = 60
    assert not combat.empty_library(SPEC, ctx)


def test_colourless_mana_does_not_count_as_squirrel_mana():
    """rs06 row 7: with Ancient Tomb ten mana, four of it colourless: the third activation could not be paid, so the land alone is
    no engine; Dryad Arbor or Chatterstorm with it is."""
    _name, d = play("board-rs06-7")[-1]
    assert "land Ancient Tomb; 1 positions" not in d.rationale, d.rationale


def test_a_thin_dig_casts_the_creatures_it_drew(monkeypatch):
    """rs05: one mana an iteration, and Marwyn, Formidable Speaker and Training Grounds stayed in hand for a thousand decisions."""
    from commander_lab.agents.csi import rog_setup
    _name, d = play("board-rs05-dig")[-1]
    assert "Spellseeker -> Finale of Devastation" in d.rationale, d.rationale       # Formidable Speaker in hand finds the kill: no dig
    monkeypatch.setattr(rog_setup, "sure", lambda *_a: ([], "", 0, False))
    _name, d = play("board-rs05-dig")[-1]
    assert "during the dig" in d.rationale, d.rationale


# ---- round 11's replay (tr-r11b) ---------------------------------------------------------------------------------------------

def _mine(key):
    return next(s for s in ROWS[key][-1]["observation"]["board"] if s.get("is_you"))["battlefield"]


def test_the_witness_loop_runs_when_crop_rotation_gives_thrasios_his_blue():
    name, d = play("r11b-fresh-02-55")[0]
    assert name == "Snap" and "witness_snap_cradle" in d.rationale, d.rationale


def _loop_board(monkeypatch, hand, pool):
    """fresh-02 row 55's own board, with this hand and pool."""
    seen = []
    real = rog.simulate
    monkeypatch.setattr(rog, "simulate", lambda b: seen.append(b) or real(b))
    play("r11b-fresh-02-55")
    b = seen[0]
    b.hand = [n for n in b.hand if n != "Crop Rotation"] + (["Crop Rotation"] if "Crop Rotation" in hand else [])
    b.pool = Counter(pool)
    return b


def test_crop_rotation_waits_for_the_pool_then_floats_the_blue_land(monkeypatch):
    b = _loop_board(monkeypatch, ["Crop Rotation"], {})
    assert isinstance(rog.spare_blue(b, "witness_snap_cradle"), str) and rog.spare_blue(b, "witness_snap_cradle")
    b.pool = Counter({"G": 2})
    s = rog.spare_blue(b, "witness_snap_cradle")
    assert s.kind == "float" and s.choice["name"] == "Gemstone Caverns", s
    b.pool = Counter({"G": 2, "U": 1})
    b.choices = list(b.choices) + [{"name": "Crop Rotation", "id": "crop", "action": "cast"}]
    s = rog.spare_blue(b, "witness_snap_cradle")
    assert s.kind == "tutor" and s.give == "Gemstone Caverns" and "U" in rog.land_colours(b, s.names[0]), s
    assert s.payment.pool == Counter({"G": 1, "U": 1})          # Thrasios's {G}{U} is what stays


def test_without_crop_rotation_or_a_blue_land_there_is_no_second_blue(monkeypatch):
    b = _loop_board(monkeypatch, [], {"G": 5})
    assert rog.spare_blue(b, "witness_snap_cradle") == ""
    eng = next(e for e in rog.engines(b) if e.id == "witness_snap_cradle")
    assert "outlet not in place" in rog.outlet_missing(b, eng, "witness_snap_cradle", 8)
    b = _loop_board(monkeypatch, ["Crop Rotation"], {"G": 5})
    b.library = [n for n in b.library if "U" not in rog.land_colours(b, n)]
    assert rog.spare_blue(b, "witness_snap_cradle") == ""


def test_a_blocker_with_lifelink_raises_the_lethal_count():
    """seen-05 row 87: 17 Squirrels at BlueFarm on 15 with two blockers, one of them Tymna: it lived on 2."""
    _name, d = play("r11b-seen-05-87")[0]
    assert "19 at BlueFarm (15)" in d.rationale, d.rationale


@pytest.mark.parametrize("tapped,kw,life", [(False, {"lifelink"}, 17), (True, {"lifelink"}, 15), (False, set(), 15)])
def test_only_an_untapped_lifelink_blocker_counts(tapped, kw, life):
    tymna = SimpleNamespace(tapped=tapped, power=2, name="Tymna the Weaver", keywords=kw, has=lambda k: k in kw)
    assert combat.life_to_kill(SimpleNamespace(life=15, creatures=[tymna])) == life


def test_talon_gates_waits_for_the_main_phase_and_phases_out_none_of_ours():
    talon = next(c["id"] for c in ROWS["r11b-fresh-09-64"][0]["legal"]["choices"] if c["name"] == "Talon Gates of Madara")
    _name, d = play("r11b-fresh-09-64")[0]
    assert d.params["choice"] != talon, d.rationale
    _name, d = play("r11b-fresh-09-66")[0]
    assert d.params["choice"] == "no", d.rationale


def test_a_phased_out_creature_is_not_counted():
    """fresh-09 row 101: Rograkh is listed but phased out; Gaea's Cradle says how many creatures we control."""
    listed = sum("power" in p for p in _mine("r11b-fresh-09-101"))
    said = next(int(r.split(": ")[1]) for p in _mine("r11b-fresh-09-101") for r in p["rules"] if r.startswith("Creatures you control: "))
    assert listed == said + 1
    _name, d = play("r11b-fresh-09-101")[0]
    assert "oboro_talon_cradle + thrasios_dig" not in d.rationale, d.rationale


def _view(*perms):
    return SimpleNamespace(view=SimpleNamespace(me=SimpleNamespace(battlefield=[SimpleNamespace(**dict(
        {"is_creature": True, "summoning_sick": False, "power": 1, "keywords": set(), "rules": []}, id=str(i), **p))
        for i, p in enumerate(perms)])))


def test_the_count_drops_only_what_the_cradle_leaves_out():
    cradle = {"name": "Gaea's Cradle", "is_creature": False}
    for p in (o := [dict(cradle, rules=[f"Creatures you control: {n}"]) for n in (2, 1)]):
        ctx = _view(p, {"name": "Eternal Witness"}, {"name": "Rograkh, Son of Rohgahh"})
        for q in ctx.view.me.battlefield:
            q.has = lambda k, q=q: k in q.keywords
        rog.correct_view(ctx)
        names = [q.name for q in ctx.view.me.battlefield]
        assert ("Rograkh, Son of Rohgahh" in names) == (p is o[0]) and "Eternal Witness" in names


@pytest.mark.parametrize("rule,hasty", [
    ("When {this} enters, earthbend 1. (It becomes a 0/0 creature with haste that's still a land.)", False),
    ("Haste", True), ("Flying, haste", True)])
def test_haste_in_a_reminder_is_not_haste(rule, hasty):
    ctx = _view({"name": "Badgermole Cub", "summoning_sick": True, "keywords": {"haste"}, "rules": [rule]})
    q = ctx.view.me.battlefield[0]
    q.has = lambda k: k in q.keywords
    rog.correct_view(ctx)
    assert q.has("haste") is hasty


@pytest.mark.parametrize("key,bad", [("r11b-fresh-03-77", "Invasion of Ikoria"), ("r11b-seen-07-50", "Biomancer's Familiar")])
def test_a_cast_the_engine_undid_is_not_made_again(key, bad):
    name, d = play(key)[0]
    assert name != bad, d.rationale


def test_a_commander_in_the_command_zone_is_cast_not_activated():
    """seen-07 row 53: 'Cast Thrasios' is offered as an activation; {2} was paid for it with two colourless."""
    _name, d = play("r11b-seen-07-53")[0]
    assert not {"p82:0", "p141:0"} & set(str(d.params.get("mana_plan")).split(",")), d.params


# ---- round 11's second replay (tr-r11d) and round 10's third (tr-r10c) ---------------------------------------------------------

def test_the_caverns_is_asked_for_blue():
    got = play("r11d-fresh-02-77")
    assert "blue floats" in got[0][1].rationale, got[0][1].rationale
    assert got[1][1].params["choice"] == "1", got[1][1].rationale          # White, Blue, ...


def test_a_colour_prompt_of_no_step_of_ours_is_left_alone():
    key = "r11d-fresh-02-77"
    ROWS["alone"] = ROWS[key][1:]
    try:
        assert "the plan taps this" not in play("alone")[0][1].rationale
    finally:
        del ROWS["alone"]


def test_cradle_floats_before_oboro_untaps_it_when_the_pool_pays_too():
    _name, d = play("r11d-fresh-09-335")[0]
    assert d.params["choice"] == "mana:" + next(p["id"] for p in _mine("r11d-fresh-09-335") if p["name"] == "Gaea's Cradle"), d.rationale


def test_a_protected_player_is_no_win_and_gets_no_attacker():
    """fresh-12: Kinnan's The One Ring, cast on its last turn; 36 of 140 Squirrels were sent at it."""
    _name, d = play("r11d-fresh-12-56")[-1]
    assert "wins this turn" not in d.rationale and "kills all but Kinnan" in d.rationale, d.rationale
    _before, split, target = play("r11d-fresh-12-67")
    assert "(Kinnan survives)" in split[1].rationale and "kills every" not in split[1].rationale, split[1].rationale
    assert target[0] != "Kinnan", target[1].rationale


def test_a_ring_of_unknown_age_protects_nobody():
    """The Ring stood on the first board this seat saw: it may have been cast turns ago."""
    ROWS["alone"] = ROWS["r11d-fresh-12-67"][1:2]
    try:
        assert "kills every living opponent" in play("alone")[0][1].rationale
    finally:
        del ROWS["alone"]


def test_without_the_ring_the_same_attack_kills_everyone():
    rows = json.loads(json.dumps(ROWS["r11d-fresh-12-67"][:2]))
    for s in rows[1]["observation"]["board"]:
        s["battlefield"] = [p for p in s["battlefield"] if p["name"] != "The One Ring"]
    ROWS["alone"] = rows
    try:
        assert "kills every living opponent" in play("alone")[1][1].rationale
    finally:
        del ROWS["alone"]


def test_talon_gates_is_the_loops_land_drop():
    name, d = play("r10c-seen-02-95")[0]
    assert name == "Talon Gates of Madara" and "as the land drop" in d.rationale, d.rationale


def test_a_tax_leaves_what_the_loop_needs():
    """seen-02 row 116: four floating with Cradle tapped are Talon Gates' {4}; Rhystic Study's {1} is not paid."""
    got = play("r10c-seen-02-114")
    assert got[-1][1].params["choice"] == "no" and "not paid" in got[-1][1].rationale, got[-1][1].rationale


def test_a_filter_is_not_fed_with_legendary_mana():
    """seen-07 row 55: Talon Gates' {1} from Mox Amber (Rograkh's red), Thrasios's other pip from Delighted Halfling."""
    name, d = play("r11d-seen-07-55")[0]
    ids = {p["name"]: p["id"] for p in _mine("r11d-seen-07-55")}
    want = [ids["Talon Gates of Madara"] + ":1", ids["Mox Amber"], ids["Delighted Halfling"] + ":1"]
    assert name == "Thrasios, Triton Hero" and d.params["mana_plan"].split(",") == want, d.params


def test_without_a_feed_the_filter_pays_nothing():
    rows = json.loads(json.dumps(ROWS["r11d-seen-07-55"]))
    me = next(s for s in rows[0]["observation"]["board"] if s.get("is_you"))
    me["battlefield"] = [p for p in me["battlefield"] if p["name"] != "Mox Amber"]
    ROWS["alone"] = rows
    try:
        assert "cast Thrasios (the outlet" not in play("alone")[0][1].rationale
    finally:
        del ROWS["alone"]


def test_a_spell_an_opponent_returned_is_not_a_failed_payment():
    """A real-game replay of fresh-02: Hullbreaker Horror returned Finale of Devastation with 67 attackers untapped, and the retry
    tapped them all for X = 130."""
    name, d = play("tryrog-fresh-02-693")[-1]
    assert name == "Eternal Witness" and "retry" not in d.rationale, d.rationale


def test_a_failed_payment_is_still_tried_again():
    ROWS["alone"] = [ROWS["tryrog-fresh-02-693"][0], ROWS["tryrog-fresh-02-693"][-1]]
    try:
        name, d = play("alone")[-1]
        assert name == "Finale of Devastation" and "retry" in d.rationale, d.rationale
    finally:
        del ROWS["alone"]


# ---- tr-r11e: blocks, Earthcraft, the army ------------------------------------------------------------------------------

def _changed(key, change):
    """The rows of ``key`` replayed after ``change(row, my seat, opponents)``: the last decision."""
    rows = json.loads(json.dumps(ROWS[key]))
    board = rows[-1]["observation"]["board"]
    change(rows[-1], next(s for s in board if s.get("is_you")), [s for s in board if not s.get("is_you")])
    ROWS["alone"] = rows
    try:
        return play("alone")[-1]
    finally:
        del ROWS["alone"]


def test_a_piece_of_the_lines_does_not_trade_in_a_block_we_do_not_need():
    """fresh-12: at 39 life Samut blocked a 2/2 and both died; the block prompt has to reach RogThras's own rule."""
    _n, d = play("r11e-fresh-12-40")[-1]
    assert d.params.get("choice") == "no" and "a piece of" in d.rationale, d.rationale


@pytest.mark.parametrize("life,extra", [(12, 0), (3, 0), (39, 30)])
def test_a_block_that_life_needs_is_still_made(life, extra):
    """Low life, or what the other opponents' creatures could add before our turn."""
    def change(_row, me, opps):
        me["life"] = life
        if extra:
            next(p for o in opps for p in o["battlefield"] if p["name"] == "Kinnan, Bonder Prodigy")["power"] = str(extra)
    _n, d = _changed("r11e-fresh-12-40", change)
    assert d.params.get("blockers", "").startswith("p29:"), d.rationale


def test_commander_damage_counts_before_a_block_is_refused():
    def change(row, _me, opps):
        tymna = next(p for o in opps for p in o["battlefield"] if p["name"] == "Tymna the Weaver")
        tymna["is_commander"] = True
        tymna.setdefault("rules", []).append("Commander did 19 combat damage to player RogThras.")
    _n, d = _changed("r11e-fresh-12-40", change)
    assert d.params.get("blockers", "").startswith("p29:"), d.rationale


def test_a_recorded_block_for_survival_stands():
    _n, d = play("r10c-seen-09-44")[-1]
    assert d.params.get("blockers") == ROWS["r10c-seen-09-44"][0]["decision"]["blockers"], d.rationale


def test_another_decks_block_prompt_falls_through_to_the_committee():
    from commander_lab.agents.csi import coordinator
    from commander_lab.agents.csi.specialist import CsiSpecialist
    ctx = SimpleNamespace(kind="blockers", choices=[], csi_model_enabled=False, csi_deck=("Sisay", ("Sisay, Weatherlight Captain",)),
                          memory=SimpleNamespace())
    assert [name for _o, name, _f, _g in coordinator._chain(CsiSpecialist(), ctx)] == ["rog_lines"]
    assert coordinator.prompt(CsiSpecialist(), ctx) == []
    ag = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-basic-goldfish.toml"))
    cmd, dl = deck_lines("sisay")
    row = ROWS["r11e-fresh-12-40"][0]
    ag.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name="RogThras", commander=" + ".join(cmd), decklist=dl))
    q = _replay(row)
    q.player_name, q.seq = "RogThras", 0
    d = ag.decide(q)
    assert d.params == {"blockers": row["decision"]["blockers"]} and "rog lines" not in d.rationale, d.rationale


def test_earthcraft_pays_for_a_creature_mana_grant():
    """fresh-03: one colourless floats, Rograkh is idle, and Cryptolith Rite stayed in hand."""
    name, d = play("r11e-fresh-03-17")[-1]
    assert name == "Earthcraft" and "for Cryptolith Rite" in d.rationale, d.rationale


def test_earthcraft_is_not_used_for_what_it_cannot_complete():
    def change(_row, me, _opps):
        me["mana_pool"] = {}                    # {G} from Rograkh alone does not pay {1}{G}
    assert _changed("r11e-fresh-03-17", change)[0] == "no"


def test_the_army_is_found_past_the_engines(monkeypatch):
    """fresh-12 round 4: Squirrel Girl, three untaps of Gaea's Cradle, a Witness for Samut and seven plays more, all this turn."""
    from commander_lab.agents.csi import rog_setup
    monkeypatch.setattr(rog_setup, "solve", lambda *_a, **_k: ([], "", 0))      # (an engine is found first since round 11)
    name, d = play("r11e-fresh-12-82")[-1]
    assert name == "Green Sun's Zenith" and "set-up for attack" in d.rationale, d.rationale


def test_no_army_without_haste_in_reach():
    def change(_row, me, _opps):
        me["graveyard"] = [c for c in me["graveyard"] if not c["name"].startswith("Samut")]
        me.setdefault("exile", []).append({"name": "Samut, Hazoret's Champion"})
    assert "set-up for attack" not in _changed("r11e-fresh-12-82", change)[1].rationale
