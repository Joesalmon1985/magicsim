"""RogThras routes (wip/rog-routes): I-030, the Candelabra untappers, Chatterstorm, draw-the-deck parity and the
Squirrel Girl + Earthcraft finding (I-043; docs/cedh/training/ROGTHRAS-LINES.md, 'wip/rog-routes').

Rows are real decisions cut from the round 7 interactive records (tests/fixtures/rogthras-lines-5.json; each row
carries its `source` and the recorded `plan`):

* tr-r07-ia-fresh-dup-RogThras+Sisay g01-13f8 RogThras1 rows 465/471/476 (own turn 7): the plan said 'wins this turn:
  Finale X=27: 8 attackers for 8 needed' at row 471 (Eternal Witness on the battlefield, Snap cast on it); once Snap
  resolved Witness was in hand, the count was 7 and row 476 dug instead ('digs (not a verified win)'). RogThras1 never
  cast Finale; RogThras2 won the game on turn 35.
* tr-r07-ia-seen-single g04-846b RogThras rows 196/206/209 (own turn 4): Finale had gone at X=2 for Oboro (rows
  122-127); the Oboro loop dug, Samut, Hazoret's Champion was drawn (row 208) and at row 209 the plan said 'no
  finisher left in the library' and the reference cast Shang-Chi, then Green Sun's Zenith X=2 for Dryad Arbor, with
  Squirrel Girl in the library. BlueFarm won that game.

Variants (copy.deepcopy of a recorded row, edits named in each test) stand in where no record holds the position.
"""
import copy
import json
from pathlib import Path

from commander_lab.agents.csi import rogthras as rog
from tests.test_rogthras_lines import GOLDFISH, INTERACTIVE, ROWS as ROWS1, _agent, _legal, _mine, _plan, _req

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/rogthras-lines-5.json").read_text(encoding="utf-8"))


def _me(row):
    return next(s for s in row["observation"]["board"] if s.get("is_you"))


def _name(row, d):
    c = next((c for c in row["legal"]["choices"] if c.get("id") == str(d.params.get("choice"))), None)
    return c.get("name") if c else None


def _recorded(row):
    return json.loads(row["plan"] or "{}").get("rog_lines") or {}


def _spy_board(a, row, seq=1):
    seen = {}
    orig = rog.read_board

    def spy(ctx, budget):
        b = orig(ctx, budget)
        seen.setdefault("b", b)
        return b

    rog.read_board = spy
    try:
        d = a.decide(_req(row, seq=seq))
    finally:
        rog.read_board = orig
    return seen["b"], d


MAGUS_PERM = {"tapped": False, "name": "Magus of the Candelabra", "rules": ["{X}, {T}: Untap X target lands."],
              "id": "p901", "power": "1", "toughness": "2", "summoning_sick": False}
MAGUS_CHOICE = {"name": "Magus of the Candelabra", "index": 98, "action": "activate",
                "playable_abilities": ["{X}, {T}: Untap X target lands."], "id": "p901"}


# ---- I-030: a verified kill is finished, not dropped for a dig ----------------------------------------------------------------

def test_13f8_476_the_bounced_witness_keeps_the_verified_finale_kill():
    """Row 476: Snap had resolved, Eternal Witness was in hand, and the recorded plan became 'digs (not a verified
    win)' with Finale of Devastation in hand. The bounced Witness is the loop's next cast and an attacker under Finale's
    haste, so the kill stays verified (8 attackers for 8 needed). With the draw-the-deck dig switched off the next
    step is the Witness recast, never a draw or a development play."""
    row = ROWS["13f8-476"]
    assert "not a verified win" in _recorded(row)["plan"]
    a = _agent(row, INTERACTIVE)
    d = a.decide(_req(row))
    plan = _plan(d)
    assert "not a verified win" not in plan["plan"] and "finale_haste verified" in plan["plan"], plan
    assert "8 attackers for 8 needed" in plan["plan"], plan
    a = _agent(row, INTERACTIVE)
    a.config.params["rog_draw_deck"] = 0
    d = a.decide(_req(row))
    plan = _plan(d)
    assert plan["plan"].startswith("wins this turn") and plan["finisher"] == "finale_haste", plan
    assert _name(row, d) == "Eternal Witness" and plan["step"] == "witness", (d.rationale, plan)


def test_13f8_a_latched_kill_survives_a_re_check_that_misses_it():
    """The executor remembers a verified kill (row 471) for the turn; if a later re-check inside the loop's iteration
    does not see it (here the kill search is forced to miss), the loop's own step is taken, recorded as latched, for
    at most LATCH_STEPS steps, before any dig or development play."""
    a = _agent(ROWS["13f8-471"], INTERACTIVE)
    a.config.params["rog_draw_deck"] = 0
    d = a.decide(_req(ROWS["13f8-471"], seq=1))
    assert _plan(d)["plan"].startswith("wins this turn"), _plan(d)
    orig = rog._kill_plan
    rog._kill_plan = lambda *args, **kw: None
    try:
        row = ROWS["13f8-476"]
        d = a.decide(_req(row, seq=2))
    finally:
        rog._kill_plan = orig
    plan = _plan(d)
    assert "latched" in plan and _name(row, d) == "Eternal Witness", (d.rationale, plan)


def test_846b_209_samut_drawn_green_suns_zenith_finds_squirrel_girl():
    """Row 209: the Oboro loop running, Samut, Hazoret's Champion just drawn, Green Sun's Zenith in hand and Squirrel
    Girl in the library. The record says 'no finisher left' and the reference cast Shang-Chi. Now the plan assembles
    the finisher: Green Sun's Zenith X=4 for Squirrel Girl, paid outside the loop's sources where it can be."""
    row = ROWS["846b-209"]
    assert "no finisher left" in _recorded(row)["plan"]
    assert row["decision"]["choice"] == _legal(row, "Shang-Chi, Master of Kung Fu")
    a = _agent(row, INTERACTIVE)
    d = a.decide(_req(row))
    plan = _plan(d)
    assert _name(row, d) == "Green Sun's Zenith", (d.rationale, plan)
    assert plan["finisher"] == "assemble" and "Squirrel Girl" in plan["text"], plan
    mem = a.memory.__dict__[rog.MEM]
    assert mem["xcast"]["x"] == 4 and mem["tutor"]["want"] == ["The Unbeatable Squirrel Girl"], mem["xcast"]


def test_finisher_in_library_counts_squirrel_girl_once_samut_is_drawn():
    a = _agent(ROWS["846b-209"], INTERACTIVE)
    b, _ = _spy_board(a, ROWS["846b-209"])
    assert rog.SAMUT in b.hand and rog.GIRL in b.library
    assert rog.GIRL in rog.finisher_in_library(b)


# ---- draw-the-deck parity ---------------------------------------------------------------------------------------------------

def test_13f8_471_a_verified_kill_draws_the_deck_first():
    """Kinnan's rule for RogThras: the Witness loop is unbounded, Thrasios is on the battlefield and Finale verifies
    the kill: the plan digs the deck first (the library is 65), then the kill. The record names the kill it keeps."""
    row = ROWS["13f8-471"]
    d = _agent(row, INTERACTIVE).decide(_req(row))
    plan = _plan(d)
    assert plan["plan"].startswith("digs the deck first, then wins this turn (finale_haste verified)"), plan
    assert plan["finisher"] == "thrasios_dig" and "Finale X=27" in plan["plan"], plan


def _library(row, n):
    r = copy.deepcopy(row)
    _me(r)["library_size"] = n
    return r


def test_the_dig_stops_at_an_empty_library_then_the_kill():
    row = _library(ROWS["13f8-471"], 0)
    d = _agent(row, INTERACTIVE).decide(_req(row))
    plan = _plan(d)
    assert plan["plan"].startswith("wins this turn") and plan["finisher"] == "finale_haste", plan
    assert plan["dig"]["stop"] == "library empty" and plan["dig"]["stopped_now"], plan


def test_the_dig_stops_on_the_interaction_budget_keeping_the_kill():
    row = ROWS["13f8-471"]
    a = _agent(row, INTERACTIVE)
    a.config.params["sisay_convert_budget"] = 120
    a.config.params["kill_turn_budget"] = 120  # no verified-kill extra (csi/killbudget.py)
    d = a.decide(_req(row))
    plan = _plan(d)
    assert plan["plan"].startswith("wins this turn"), plan
    assert plan["dig"]["stop"].startswith("interaction budget"), plan


def test_the_dig_stops_on_wall_time(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "0")        # an exact replay counts decisions instead of seconds
    row = ROWS["13f8-471"]
    a = _agent(row, INTERACTIVE)
    a.decide(_req(row, seq=1))
    a.memory.__dict__[rog.MEM]["dig"]["t0"] -= 1000.0
    d = a.decide(_req(row, seq=2))
    plan = _plan(d)
    assert plan["plan"].startswith("wins this turn") and plan["dig"]["stop"].startswith("wall time"), plan


def test_no_verified_kill_keeps_five_cards():
    """0706 row 668 (no Finale, no Samut): the dig is 'not a verified win' and stops DIG_RESERVE cards above an empty
    library (the library is never emptied without a kill this turn)."""
    row = copy.deepcopy(ROWS1["0706-668"])
    _me(row)["library_size"] = rog.DIG_RESERVE
    d = _agent(row, GOLDFISH).decide(_req(row))
    plan = _plan(d)
    assert "Thrasios" not in (_name(row, d) or ""), (d.rationale, plan)


def test_bodies_before_finale_keep_its_green_and_lethal_x():
    """The deck drawn (library 0) and the cushion reached (60 green floating): Shang-Chi is cast from the pool before
    Finale (one more hasty +X/+X attacker), and only while Finale's {G}{G} and X stay payable without attackers."""
    row = _library(ROWS["13f8-471"], 0)
    _me(row)["mana_pool"] = {"G": 60}
    a = _agent(row, INTERACTIVE)
    d = a.decide(_req(row))
    plan = _plan(d)
    assert plan["step"] == "body" and _name(row, d) == "Shang-Chi, Master of Kung Fu", (d.rationale, plan)
    d = a.decide(_req(row, seq=2))                   # the same board again: each body is tried once a turn
    assert _plan(d)["step"] != "body" or _name(row, d) != "Shang-Chi, Master of Kung Fu", _plan(d)


def test_protection_first_only_in_interactive_games():
    """Veil of Summer in hand with the Oboro loop's kill verified (tr-r04 6076 seat 3 row 544): cast first in an
    interactive game, never in goldfish (and never twice a turn)."""
    from tests.test_rogthras_lines_2 import ROWS as ROWS2
    row = ROWS2["6076-544"]
    a = _agent(row, INTERACTIVE)
    d = a.decide(_req(row))
    assert _plan(d)["step"] == "protect" and _name(row, d) == "Veil of Summer", d.rationale
    d = a.decide(_req(row, seq=2))
    assert _name(row, d) != "Veil of Summer", d.rationale
    d = _agent(row, GOLDFISH).decide(_req(row))
    assert _name(row, d) != "Veil of Summer", d.rationale


# ---- Candelabra of Tawnos / Magus of the Candelabra ---------------------------------------------------------------------------

def _with_magus(row, sick=False):
    r = copy.deepcopy(row)
    p = dict(MAGUS_PERM, summoning_sick=sick)
    _me(r)["battlefield"].append(p)
    r["legal"]["choices"].append(dict(MAGUS_CHOICE))
    return r


def test_magus_untaps_cradle_in_the_mana_count_and_the_oboro_estimate():
    """846b row 206 (Gaea's Cradle, eight creatures with Magus): Magus untapping Cradle adds N - 1 to the turn's mana
    (mana_per_turn), and nothing when summoning sick without Shang-Chi or Samut."""
    row = ROWS["846b-206"]
    b0, _ = _spy_board(_agent(row, INTERACTIVE), row)
    b1, _ = _spy_board(_agent(_with_magus(row), INTERACTIVE), _with_magus(row))
    assert rog.untap_bonus(b1) == b1.creatures - 1 >= 4
    assert rog.mana_per_turn(b1) >= rog.mana_per_turn(b0) + b1.creatures - 1 - 1
    b2, _ = _spy_board(_agent(_with_magus(row, sick=True), INTERACTIVE), _with_magus(row, sick=True))
    assert rog.untap_bonus(b2) == (b2.creatures - 1 if b2.ability_haste else 0)


def test_candelabra_under_collector_ouphe_is_not_counted():
    row = copy.deepcopy(ROWS["13f8-476"])
    _me(row)["battlefield"].append({"tapped": False, "name": "Candelabra of Tawnos", "id": "p902", "modified": True,
                                    "rules": ["{X}, {T}: Untap X target lands.", ": ",
                                              "ICON_RESTRICTCan't use activated abilities (Collector Ouphe)"]})
    b, _ = _spy_board(_agent(row, INTERACTIVE), row)
    assert rog.untap_bonus(b) == 0


def test_the_dig_takes_magus_before_a_loop_iteration_when_the_pool_is_short():
    """13f8 row 476 with Magus of the Candelabra (not summoning sick) and an empty pool: the dig needs {4}; Magus with
    X = 1 aimed at Gaea's Cradle, paid by tapping Cradle itself (N green, one pays X, N - 1 float), is one activation
    for what a Witness iteration nets in two casts. Its X and target prompts follow the plan."""
    row = _with_magus(ROWS["13f8-476"])
    _me(row)["mana_pool"] = {}
    a = _agent(row, INTERACTIVE)
    d = a.decide(_req(row))
    plan = _plan(d)
    mine = _mine(row)
    assert plan["step"] == "untap" and _name(row, d) == "Magus of the Candelabra", (d.rationale, plan)
    assert d.params["mana_plan"] == mine["Gaea's Cradle"], d.params
    un = a.memory.__dict__[rog.MEM]["untap"]
    assert un["target"] == mine["Gaea's Cradle"]
    # the X prompt and the target prompt (the engine's real prompt rows, message and choices adapted)
    xrow = copy.deepcopy(next(r for r in ROWS1.values() if r["decision_type"] == "GAME_GET_AMOUNT"))
    xrow["message"] = "Announce the value for {X} (source: Magus of the Candelabra)"
    xrow["turn"], xrow["active_player"] = row["turn"], row["active_player"]
    d = a.decide(_req(xrow, seq=2))
    assert d.params == {"amount": 1}, d.rationale
    trow = copy.deepcopy(ROWS1["b6c1-211"])
    trow["turn"], trow["active_player"] = row["turn"], row["active_player"]
    trow["message"] = "Select target lands (selected 0 of 1)"
    trow["legal"]["choices"] = [{"name": "Gaea's Cradle", "id": mine["Gaea's Cradle"]},
                                {"name": "Taiga", "id": mine["Taiga"]}]
    d = a.decide(_req(trow, seq=3))
    assert d.params == {"choice": mine["Gaea's Cradle"]}, d.rationale


# ---- Chatterstorm ---------------------------------------------------------------------------------------------------------------

def _tapped(row, names):
    r = copy.deepcopy(row)
    for p in _me(r)["battlefield"]:
        if p["name"] in names:
            p["tapped"] = True
    return r


def test_chatterstorm_fills_finales_attacker_shortfall_from_the_witness_loops_storm():
    """13f8 row 471 with three of our creatures tapped (three attackers short of the eight Finale needs past the
    blockers): Chatterstorm with two storm copies makes the three, Finale's haste lets them attack. The loop runs
    until our own casts this turn reach the storm, then Chatterstorm is cast."""
    row = _tapped(ROWS["13f8-471"], {"Badgermole Cub", "Faerie Mastermind", "Sowing Mycospawn"})
    a = _agent(row, INTERACTIVE)
    a.config.params["rog_draw_deck"] = 0
    d = a.decide(_req(row))
    plan = _plan(d)
    assert plan["plan"].startswith("wins this turn") and "Chatterstorm with 2 storm copies" in plan["plan"], plan
    assert _name(row, d) == "Snap" and "storm 0 of 2" in plan["text"], (d.rationale, plan)
    a.memory.__dict__["csi_casts"] = (row["turn"], 2)
    d = a.decide(_req(row, seq=2))
    assert _name(row, d) == "Chatterstorm" and _plan(d)["step"] == "chatter", (d.rationale, _plan(d))


def test_chatterstorm_with_samut_on_the_battlefield_is_a_storm_army():
    """13f8 row 471 without Finale and with Samut, Hazoret's Champion on the battlefield: the Witness loop's storm
    and Chatterstorm make enough hasty 1/1 Squirrels for every opponent past their blockers."""
    row = copy.deepcopy(ROWS["13f8-471"])
    _me(row)["hand"] = [h for h in _me(row)["hand"] if h["name"] != "Finale of Devastation"]
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Finale of Devastation"]
    _me(row)["battlefield"].append({"tapped": False, "name": "Samut, Hazoret's Champion", "id": "p903", "power": "5",
                                    "toughness": "5", "summoning_sick": True,
                                    "rules": ["Flash", "Haste", "Creatures you control have haste."]})
    a = _agent(row, INTERACTIVE)
    a.config.params["rog_draw_deck"] = 0
    d = a.decide(_req(row))
    plan = _plan(d)
    assert plan["finisher"] == "chatter_army" and plan["plan"].startswith("wins this turn"), plan
    assert _name(row, d) == "Snap", d.rationale


# ---- Squirrel Girl + Earthcraft --------------------------------------------------------------------------------------------

def test_squirrel_earthcraft_is_a_line_that_wants_the_forest():
    """The bridge taps the basic at priority since patch 0017 and the executor plays the line (earth_step), so it is developed
    towards like the others (round 10 seen-12: Earthcraft and Squirrel Girl held all game). An Island makes no green."""
    lines, _ = rog.table()
    ec = lines["squirrel_earthcraft"]
    assert ec.steps and ec.slot_cards("basic land") == ("Forest",)
    a = _agent(ROWS["846b-206"], INTERACTIVE)
    b, _ = _spy_board(a, ROWS["846b-206"])
    assert any(d.line == "squirrel_earthcraft" for d in rog.distances(b))


def _perm(i, name, power=None, sick=False, rules=None, tapped=False):
    d = {"tapped": tapped, "name": name, "id": i, "rules": rules or []}
    if power is not None:
        d.update(power=str(power), toughness="2", summoning_sick=sick)
    return d


GIRL_RULE = "{1}{G}{G}{G}: Create X 1/1 green Squirrel creature tokens, where X is the number of Squirrels you control."


def _candelabra_army(life=3):
    """13f8 row 476's game with our board replaced (scenarios/rogthras/untap-candelabra-army.toml): Gaea's Cradle,
    Candelabra of Tawnos, Samut, Hazoret's Champion, Squirrel Girl, Thrasios, Rograkh (five creatures, 7 hasty power),
    opponents at ``life`` with no creatures. Cradle alone pays one activation (8 power); Candelabra's untap pays a
    second (10 power)."""
    row = copy.deepcopy(ROWS["13f8-476"])
    me = _me(row)
    me["battlefield"] = [
        _perm("p334", "Gaea's Cradle", rules=["{T}: Add {G} for each creature you control."]),
        _perm("p902", "Candelabra of Tawnos", rules=["{X}, {T}: Untap X target lands."]),
        _perm("p903", "Samut, Hazoret's Champion", 2, rules=["Creatures you control have haste."]),
        _perm("p904", "The Unbeatable Squirrel Girl", 4, rules=[GIRL_RULE]),
        _perm("p5", "Thrasios, Triton Hero", 1),
        _perm("p6", "Rograkh, Son of Rohgahh", 0),
        _perm("p905", "Birds of Paradise", 0, tapped=True, rules=["{T}: Add one mana of any color."]),
    ]
    me["mana_pool"], me["hand"] = {}, []
    for s in row["observation"]["board"]:
        if not s.get("is_you"):
            s["life"], s["battlefield"] = life, []
    row["legal"]["choices"] = [
        {"name": "The Unbeatable Squirrel Girl", "action": "activate", "id": "p904", "index": 1,
         "playable_abilities": [GIRL_RULE]},
        {"name": "Candelabra of Tawnos", "action": "activate", "id": "p902", "index": 2,
         "playable_abilities": ["{X}, {T}: Untap X target lands."]}]
    return row


def test_candelabra_pays_the_second_squirrel_girl_activation_for_the_army():
    row = _candelabra_army()
    a = _agent(row, INTERACTIVE)
    d = a.decide(_req(row))
    plan = _plan(d)
    assert plan["finisher"] == "samut_squirrel_army" and plan["plan"].startswith("wins this turn"), plan
    assert _name(row, d) == "The Unbeatable Squirrel Girl" and d.params["mana_plan"] == "p334", d.params
    me = _me(row)
    me["battlefield"][0]["tapped"] = True
    me["battlefield"].append(_perm("p906", "Squirrel Token", 1, sick=True))
    me["mana_pool"] = {"G": 1}
    d = a.decide(_req(row, seq=2))
    assert _plan(d)["step"] == "untap" and _name(row, d) == "Candelabra of Tawnos", (d.rationale, _plan(d))
    # without Candelabra the army is one activation short: no win is claimed
    row = _candelabra_army()
    _me(row)["battlefield"].pop(1)
    row["legal"]["choices"].pop(1)
    d = _agent(row, INTERACTIVE).decide(_req(row))
    assert not _plan(d)["plan"].startswith("wins this turn"), _plan(d)


# ---- bench rog-routes-1 (live, 19 Dec 2026): the dig's progress guard and Chatterstorm's copies -----------------------------

def test_the_dig_progress_measure_is_the_library():
    """drawall-witness-magus row 289: 'no progress in 24 steps' fired mid-dig (14 draws made) because the general
    measure's first element (hand + pool / 4) fell while the dig spent a pool built earlier. A Thrasios dig is measured
    by the library: every draw is progress; 24 loop steps without a draw is a stall."""
    a = _agent(ROWS["13f8-471"], INTERACTIVE)
    b, _ = _spy_board(a, ROWS["13f8-471"])
    plan = rog.Plan("dig", "witness_snap_cradle", "thrasios_dig", "", then="finale_haste")
    step = rog.Step("snap", None, None, "")
    mem = {}
    for i in range(60):
        b.library_size = 65 - i // 3                # one draw every three loop steps
        b.pool = rog.Counter({"G": max(0, 200 - 4 * i)})
        assert rog._stalled(mem, b, plan, step) == "", i
    mem = {}
    out = [rog._stalled(mem, b, plan, step) for _ in range(26)]
    assert out[-1] == "no progress in 24 steps"


def test_a_dig_that_cannot_go_on_hands_over_to_the_verified_kill():
    """When the dig before a verified kill has no next step (or stalls), the dig stops and the kill goes now, never a
    development play (in the bench game the reference cast Mockingbird with the loop's mana and Finale was discarded at
    cleanup)."""
    row = ROWS["13f8-471"]
    a = _agent(row, INTERACTIVE)
    orig = rog.next_step
    rog.next_step = lambda b, plan: "test: no dig step" if plan.kind == "dig" else orig(b, plan)
    try:
        d = a.decide(_req(row))
    finally:
        rog.next_step = orig
    plan = _plan(d)
    assert plan["plan"].startswith("wins this turn") and plan["finisher"] == "finale_haste", plan
    assert plan["dig"]["stop"].startswith("dig abandoned: test"), plan
    assert _name(row, d) == "Snap", d.rationale


def test_chatterstorm_goes_before_the_dig_once_the_storm_covers_the_shortfall():
    """chatterstorm-finale-blockers: cast after the dig at storm ~210, Chatterstorm's copies took 280 s to resolve.
    Now, with the dig on, it is cast as soon as our casts this turn reach the storm Finale's shortfall needs."""
    row = _tapped(ROWS["13f8-471"], {"Badgermole Cub", "Faerie Mastermind", "Sowing Mycospawn"})
    a = _agent(row, INTERACTIVE)
    a.config.params["rog_protect"] = 0
    a.memory.__dict__["csi_casts"] = (row["turn"], 2)
    d = a.decide(_req(row))
    plan = _plan(d)
    assert plan["plan"].startswith("digs the deck first"), plan
    assert _name(row, d) == "Chatterstorm" and plan["step"] == "chatter", (d.rationale, plan)


def test_snap_taps_gaeas_cradle_first():
    """drawall-witness-magus (bench rog-routes-2, rows 274-303): Snap's payment 'Tropical Island, Gaea's Cradle' tapped
    only Tropical Island; Cradle stayed untapped, Snap's untap was wasted and the loop stalled at net zero. Cradle's
    entry now comes first (its green pays the {1}; the blue land the {U})."""
    row = ROWS["13f8-471"]
    a = _agent(row, INTERACTIVE)
    a.config.params["rog_draw_deck"] = 0
    d = a.decide(_req(row))
    mine = _mine(row)
    assert _name(row, d) == "Snap", d.rationale
    assert d.params["mana_plan"].split(",")[0] == mine["Gaea's Cradle"], d.params


def test_talon_gates_does_not_phase_out_our_dig_outlet():
    """bench rog-routes-3 drawall-witness-magus row 151: Thrasios's draw put Talon Gates of Madara onto the battlefield;
    its own enter trigger on the stack counted as a threat and the Staple adviser phased out Thrasios ('to dodge the
    object on the stack'). Thrasios was never offered again, the dig stalled after 14 draws. Our own trigger is no
    threat: no creature is phased out."""
    row = ROWS["5541-151"]
    assert row["decision"]["choice"] == _legal(row, "Thrasios, Triton Hero")
    d = _agent(row, GOLDFISH).decide(_req(row))
    assert d.params.get("choice") in ("no", None), d.params


# ---- bench rog-routes-4 (rebuilt engine, patch 0013) -------------------------------------------------------------------------

def test_our_trigger_above_snap_does_not_hand_priority_to_the_reference():
    """chatterstorm-finale-blockers row 659: with Snap on the stack under one of our own triggers (the records list
    the top first), the reference cast Nature's Rhythm mid-loop. Every object on the stack is ours and one is the
    loop's: pass."""
    row = ROWS["13f8-471"]
    a = _agent(row, INTERACTIVE)
    a.config.params["rog_draw_deck"] = 0
    a.decide(_req(row, seq=1))
    r = copy.deepcopy(row)
    me = _me(r)["name"] if "name" in _me(r) else r["player"]
    r["message"] = "Play instants and activated abilities"
    r["observation"]["stack"] = [
        {"owner": me, "name": "Valley Floodcaller", "source_card": "Valley Floodcaller",
         "ability_text": "Whenever you cast a noncreature spell, ..."},
        {"owner": me, "name": "Snap", "source_card": "Snap"}]
    d = a.decide(_req(r, seq=2))
    assert d.params.get("choice") == "no" and "let Valley Floodcaller resolve" in d.rationale, d.rationale


def test_the_army_stops_looping_when_squirrel_girl_is_not_offered():
    row = _candelabra_army()
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if "Squirrel Girl" not in c["name"]]
    _me(row)["mana_pool"] = {"G": 100}
    b, _ = _spy_board(_agent(row, INTERACTIVE), row)
    plan = rog.Plan("win", "witness_snap_cradle", "samut_squirrel_army", "", doublings=2)
    out = rog.next_step(b, plan)
    assert isinstance(out, str) and "not offered" in out, out


def test_finale_with_zero_iterations_runs_the_engine_when_unpayable():
    """chatterstorm-finale-blockers row 614: the Finale plan counted 0 iterations (its mana included the attackers'),
    Finale could not be paid without them, and the step said 'no engine runs' with the Witness loop on the battlefield;
    the reference then spent Finale at X=41 for Shang-Chi. The loop on the battlefield makes the mana."""
    row = ROWS["13f8-471"]
    b, _ = _spy_board(_agent(row, INTERACTIVE), row)
    b.cushion = {"off": True}
    b.dig = None
    orig = rog.finale_payment
    rog.finale_payment = lambda *a, **k: None
    try:
        out = rog.next_step(b, rog.Plan("win", "", "finale_haste", "", x=27))
    finally:
        rog.finale_payment = orig
    assert not isinstance(out, str) and out.kind in ("snap", "witness"), out


def test_the_dig_keeps_one_card_for_the_next_draw():
    """bench rog-routes-5 chatterstorm-finale-blockers: the dig drew the whole deck, Finale X=73 resolved, the attack
    dealt no damage and RogThras lost drawing from its empty library on its next turn. Every RogThras kill is a combat
    kill, so the dig keeps one card (rog_dig_keep = 1; 0 draws every card)."""
    row = _library(ROWS["13f8-471"], 1)
    d = _agent(row, INTERACTIVE).decide(_req(row))
    plan = _plan(d)
    assert plan["plan"].startswith("wins this turn") and plan["dig"]["stop"].startswith("library down to 1"), plan
    a = _agent(row, INTERACTIVE)
    a.config.params["rog_dig_keep"] = 0
    plan = _plan(a.decide(_req(row)))
    assert plan["plan"].startswith("digs the deck first"), plan


def test_no_card_draw_from_the_empty_library_during_the_attack():
    """bench rog-routes-5 chatterstorm-finale-blockers rows 1100-1101: the deck drawn, Finale X=73 resolved and 21
    attackers declared; with the Squirrel Girl attack trigger on the stack the reference flashed Valley Floodcaller,
    then cycled Cloud of Faeries, and RogThras lost to the empty library before combat damage. Outside the main phase,
    with only our objects on the stack and an empty library: pass."""
    for key in ("1d38-1100", "1d38-1101"):
        row = ROWS[key]
        assert row["decision"]["choice"] != "no"
        d = _agent(row, GOLDFISH).decide(_req(row))
        assert d.params.get("choice") == "no", (key, d.rationale)
