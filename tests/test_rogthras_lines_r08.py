"""RogThras lines, round 8 review (tr-r08 RogThras verdicts: F-119 digs and tutor order, F-075 X spells, F-074
Chatterstorm).

Every row is a real decision cut from runs/tr-r08-*/ (tests/fixtures/rogthras-lines-r08.json; each row carries its
`source` and the recorded decision of build tp-b9). Each test states what the recorded pilot did and what the planner
does now on the same row. Design: docs/cedh/training/ROGTHRAS-LINES.md, 'Round 8 (tr-r08)'.
"""
import copy
import json
from pathlib import Path

from commander_lab.agents.csi import rogthras as rog
from tests.test_rogthras_lines import GOLDFISH, INTERACTIVE, _agent, _legal, _plan, _req

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/rogthras-lines-r08.json").read_text(encoding="utf-8"))


def _name(row, d):
    c = next((c for c in row["legal"]["choices"] if c.get("id") == str(d.params.get("choice"))), None)
    return c.get("name") if c else None


def _decide(key, config=GOLDFISH, agent=None, seq=1, row=None):
    row = row or ROWS[key]
    a = agent or _agent(row, config)
    return row, a.decide(_req(row, seq=seq)), a


def _recorded_name(row):
    ch = str((row["decision"] or {}).get("choice"))
    return next((c.get("name") for c in row["legal"]["choices"] if str(c.get("id")) == ch), ch)


# ---- F-119: each tutor serves the slot the estimate counted it against ---------------------------------------------------

def test_c11b_each_tutor_goes_to_the_slot_it_was_assigned(monkeypatch):
    """c11b seat 0 row 259 (T7): Squirrel Girl on the battlefield, Enduring Vitality and Shang-Chi missing; Pia finds
    Vitality, Nature's Rhythm finds either. The recorded pilot cast Nature's Rhythm for Vitality (first by name), so
    Shang-Chi had no tutor left. The estimate (1.5) assigned Pia to Vitality and Nature's Rhythm to Shang-Chi: the
    step now follows it."""
    monkeypatch.setenv("COMMANDER_LAB_PARAMS", "rog_setup=0")      # the development order alone: rog_setup wins from here
    row, d, _ = _decide("c11b-259")
    assert row["decision"]["choice"] == _legal(row, "Nature's Rhythm")
    assert "Enduring Vitality" in json.dumps(json.loads(row["plan"])["rog_lines"]["develop"]["next"])
    assert _name(row, d) == "Nature's Rhythm", d.rationale
    assert "Nature's Rhythm for Shang-Chi, Master of Kung Fu (X=2)" in d.rationale, d.rationale


# ---- F-119: spare mana digs before casts that serve no line ---------------------------------------------------------------

def test_c11b_ecdf_the_dig_comes_before_off_line_casts():
    """c11b seat 0 row 115 (T5): the Oboro line one draw short (Talon Gates, no tutor in hand); the recorded pilot
    cast Rhystic Study and then Elvish Spirit Guide as a body, and the turn had no dig. ecdf seat 0 row 144 (T4):
    the same line one draw short; the recorded pilot cast Flesh Duplicate (a four-mana body with the loop not short
    of creatures). Now Thrasios digs, with an explicit payment."""
    for key in ("c11b-115", "ecdf-144"):
        row, d, _ = _decide(key)
        assert _recorded_name(row) in ("Rhystic Study", "Flesh Duplicate"), key
        assert _name(row, d) == "Thrasios, Triton Hero", (key, d.rationale)
        assert d.params.get("mana_plan"), d.params
        assert _plan(d)["develop"]["next"] == "Thrasios draw", key


def test_off_line_dig_rule_can_be_switched_off():
    row, d, _ = _decide("c11b-115", row=None)
    assert _name(row, d) == "Thrasios, Triton Hero"
    a = _agent(ROWS["c11b-115"], GOLDFISH)
    a.config.params["rog_dig_first"] = 0
    d = a.decide(_req(ROWS["c11b-115"]))
    assert _name(ROWS["c11b-115"], d) != "Thrasios, Triton Hero", d.rationale


def _untapped(row, names):
    row = copy.deepcopy(row)
    me = next(s for s in row["observation"]["board"] if s.get("is_you"))
    for p in me["battlefield"]:
        if p["name"] in names:
            p["tapped"] = False
    return row


LANDS_59FB = ("Gaea's Cradle", "Island", "Tropical Island", "Shifting Woodland")


def test_59fb_mana_left_open_on_an_opponents_turn_becomes_thrasios_draws_in_goldfish():
    """59fb seat 0 row 183 (BlueFarm's T5 main phase), the same board in goldfish with our lands untapped: tp-b9's
    planner looked only at our own turn, so the mana went unused until our untap step. Now Thrasios digs. With an
    opposing Orcish Bowmasters (extra draws ping us, F-009) it does not."""
    row = _untapped(ROWS["59fb-183"], LANDS_59FB)
    _, d, _ = _decide("", row=row)
    assert _name(row, d) == "Thrasios, Triton Hero", d.rationale
    assert d.params.get("mana_plan"), d.params
    assert "mana left open on BlueFarm's turn" in d.rationale
    bow = copy.deepcopy(row)
    opp = next(s for s in bow["observation"]["board"] if s.get("name") == "BlueFarm")
    opp["battlefield"].append({"name": "Orcish Bowmasters", "id": "pbow", "tapped": False, "power": "1",
                               "toughness": "1", "rules": ["Flash", "Whenever an opponent draws a card except the "
                                                                    "first one they draw in each of their draw steps, "
                                                                    "Orcish Bowmasters deals 1 damage to any target."]})
    _, d, _ = _decide("", row=bow)
    assert _name(bow, d) != "Thrasios, Triton Hero", d.rationale


def test_59fb_interactive_digs_only_on_the_turn_before_ours():
    """59fb seat 0 row 190 (BlueFarm's T5 postcombat main; Sisay's turn follows, then ours), interactive, lands
    untapped: the dig waits for the turn just before ours (the mana is held for interaction until then)."""
    row = _untapped(ROWS["59fb-190"], LANDS_59FB)
    a = _agent(row, INTERACTIVE)
    a.memory.__dict__[rog.ORDER] = {"before_us": "Sisay", "last": "BlueFarm"}
    d = a.decide(_req(row))
    assert _name(row, d) != "Thrasios, Triton Hero", d.rationale
    a = _agent(row, INTERACTIVE)
    a.memory.__dict__[rog.ORDER] = {"before_us": "BlueFarm", "last": "BlueFarm"}
    d = a.decide(_req(row))
    assert _name(row, d) == "Thrasios, Triton Hero", d.rationale


def test_turn_order_is_learned_from_the_active_player():
    class V:
        pass
    a = _agent(ROWS["59fb-190"], GOLDFISH)
    ctx = V()
    ctx.memory = a.memory
    ctx.view = V()
    ctx.view.me = V()
    ctx.view.me.name = "RogThras"
    ctx.req = V()
    for act in ("Kinnan", "Sisay", "RogThras", "RogThras", "BlueFarm"):
        ctx.req.active_player = act
        rog._note_order(ctx)
    assert a.memory.__dict__[rog.ORDER]["before_us"] == "Sisay"


# ---- F-075: X spells get an explicit payment and a payable X, or are not cast --------------------------------------------

def test_6068_wan_shi_tong_is_paid_explicitly_and_announced_at_the_x_that_payment_covers():
    """6068 RogThras1 row 155 (T5): the reference cast Wan Shi Tong with the plan 'p67' (one colourless source for
    {U}{U}) and row 156 announced X = 4 ('mana 6'); the engine undid the cast with no event, on four turns. Now the
    cast carries the planner's explicit payment (both blue sources) and the X prompt announces the X it covers.
    In the record our Gilded Drake is still on the stack: the mana waits for it (waiting.py) and the cast follows."""
    row, d, _ = _decide("6068-155", INTERACTIVE)
    assert d.params == {"choice": "no"}, d.rationale
    there = ROWS["6068-155"]["observation"]
    drake, there["stack"] = there["stack"], []
    try:
        row, d, a = _decide("6068-155", INTERACTIVE)
    finally:
        there["stack"] = drake
    assert row["decision"]["mana_plan"] == "p67"
    assert _name(row, d) == "Wan Shi Tong, Librarian"
    assert d.params["mana_plan"] != "p67" and "p218" in d.params["mana_plan"], d.params
    x = a.memory.__dict__[rog.MEM]["xcast"]["x"]
    assert x == 1
    row2 = ROWS["6068-156"]
    assert row2["decision"] == {"amount": 4}
    d2 = a.decide(_req(row2, seq=2))
    assert d2.params == {"amount": x}, d2.rationale


def test_60c6_an_x_spell_nothing_pays_is_not_cast():
    """60c6 RogThras1 row 53 (T3): Wan Shi Tong's {U}{U} from Minamo and Talon Gates (whose any-colour mana costs {1}
    more): unpayable, the engine undid the cast every time. Now it is vetoed and something else is chosen."""
    row, d, _ = _decide("60c6-53")
    assert row["decision"]["choice"] == _legal(row, "Wan Shi Tong, Librarian")
    assert _name(row, d) != "Wan Shi Tong, Librarian", d.rationale


# ---- F-074: Chatterstorm ------------------------------------------------------------------------------------------------

def test_e91e_cleanup_keeps_chatterstorm_and_the_tutors():
    """e91e RogThras1 row 189 (T5 cleanup, eight cards): the recorded pilot discarded Chatterstorm as 'the least
    useful'. Now a line piece, tutor or finisher is never the discard while another card can go; in goldfish an
    interaction card (never cast there) goes first."""
    row, d, _ = _decide("e91e-189")
    assert _recorded_name(row) == "Chatterstorm"
    got = _name(row, d)
    assert got not in ("Chatterstorm", "Chord of Calling", "Nature's Rhythm"), d.rationale
    assert got in ("Cyclonic Rift", "Fierce Guardianship", "Flare of Denial"), d.rationale


def test_chatterstorm_starts_the_squirrel_doubling_when_its_squirrels_make_it_run():
    """chatter_kick: Squirrel Girl, Enduring Vitality and Shang-Chi on the battlefield, no Squirrel yet and seven mana:
    Squirrel Girl's activations ({1}{G}{G}{G}) stop after two. Chatterstorm with
    three spells already cast this turn makes four Squirrels, and the doubling runs away."""
    from collections import Counter
    from types import SimpleNamespace as NS

    class Cat:
        def get(self, n):
            return {"Chatterstorm": {"mana_cost": "{1}{G}", "types": ["Sorcery"], "mana_value": 2}}.get(n)
    unit = NS(colors=frozenset("G"), restricted="")
    taps = {f"s{i}": [NS(source_id=f"s{i}", index=0, n_abilities=1, units=[unit], pain=False)] for i in range(7)}
    perms = {"g": NS(name=rog.GIRL, is_creature=True), "v": NS(name=rog.VITALITY, is_creature=True),
             "s": NS(name=rog.SHANGCHI, is_creature=True)}
    b = rog.Board(bf={rog.GIRL: [perms["g"]], rog.VITALITY: [perms["v"]], rog.SHANGCHI: [perms["s"]]},
                  hand={rog.CHATTERSTORM: "c1"}, gy=set(), command=set(), library=set(), library_size=80,
                  creatures=3, squirrels=0, pool=Counter(), taps=taps, perms=perms, lives=[40, 40, 40],
                  blockers=[0, 0, 0], land_drop=False, haste_all=False, ability_haste=True, budget=400,
                  choices=[{"name": rog.CHATTERSTORM, "action": "cast", "id": "c1"}], catalogue=Cat(), storm=3)
    assert not rog.squirrel_runs(b)[0]
    step = rog.chatter_kick(b)
    assert step is not None and step.kind == "chatter", step
    b.storm = 0
    assert rog.chatter_kick(b) is None          # one Squirrel from 5 mana: still stops


def test_e91e_candelabra_untaps_cradle_before_the_digs():
    """e91e RogThras2 row 251 (T6): the Oboro line one draw short, Candelabra of Tawnos untapped beside a tapped Gaea's
    Cradle with six creatures, four mana floating. The recorded pilot dug once and never used Candelabra (the planner
    untapped Cradle only to pay a line piece, and Boseiju's channel counted as a 'useful' cast, so the planner left
    the turn to the reference). Now Candelabra untaps Cradle first (X = 1 from the pool), for more digs."""
    row, d, a = _decide("e91e2-251")
    assert _recorded_name(row) == "Thrasios, Triton Hero"
    assert _name(row, d) == "Candelabra of Tawnos", d.rationale
    assert _plan(d)["develop"]["next"] == "untap for digs"
    assert a.memory.__dict__[rog.MEM]["untap"]["card"] == "Candelabra of Tawnos"


def test_cf0c_the_planner_casts_the_development_permanent_before_the_reference_strays():
    """cf0c seat 2 row 162 (the c11b seed replayed on c66d467, T6): the Oboro line one draw short, Wild Growth (ramp)
    castable beside Rhystic Study and Elvish Spirit Guide. The dig waited for the 'useful' Wild Growth, the planner
    left the choice to the reference, and it cast Rhystic Study. Now the planner casts Wild Growth itself."""
    row, d, _ = _decide("cf0c-162")
    assert _recorded_name(row) == "Rhystic Study"
    assert _name(row, d) == "Wild Growth", d.rationale


def test_a6ac_a_library_search_counts_as_development_before_the_dig():
    """a6ac seat 2 row 122 (the 8de6 seed, RogThras's one tr-r08 goldfish win, replayed on c66d467, T4): the Oboro
    line missing Talon Gates. tp-b9's reference cast Vibrance here, whose land search found Talon Gates (win on T5);
    the first dig-first rule did not count Vibrance as development and dug instead, and the seat lost the win.
    A card that searches the library now goes before the dig. (Regression guard for the intermediate build: tp-b9
    already chose Vibrance.)"""
    row, d, _ = _decide("a6ac-122")
    assert _recorded_name(row) == "Thrasios, Triton Hero"
    assert _name(row, d) == "Vibrance", d.rationale
