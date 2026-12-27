"""Regressions found by the v4 goldfish acceptance gate tr-r07acc (candidate tp-b9rc3 vs accepted tp-b8det; the
investigation is runs/tr-r07acc-investigation.md). Rows are replayed from tests/fixtures/tr-r07acc-gate.json, keyed
'<cell>-<game>-<seat>-<row>' (rows 1-based per seat, as scripts/rec_view.py numbers them).

1. Kinnan kill turn (gf-seen-single g01, Kinnan rows 499-682): Finale of Devastation cast at X=59 with 'four hasty
   attackers for three opponents' into five untapped blockers; Drum and later Endurance tapped attackers; the split
   killed two of three. Rule: Finale only when the lethal split kills every opponent; attackers (and the colours they
   need) first; no creature or Drum pays the monolith; the cushion stops at a lethal X with enough attackers.
2. Protect-first vs a just-tutored win (gf-seen-single g02, BlueFarm rows 143-150).
3. Tax reserve (gf-fresh-single g01, Kinnan rows 106-110).
4. Fetch tie-break (gf-seen-single g03, RogThras row 9).
"""

import pytest
import copy
import json
import time
from pathlib import Path

from tests.test_competitive import _replay
from tests.test_csi_pods import kinnan_agent

FIX = Path(__file__).parent / "fixtures" / "tr-r07acc-gate.json"


def _rows():
    return json.loads(FIX.read_text(encoding="utf-8"))


def _row(key):
    return copy.deepcopy(_rows()[key])


def _me(row):
    return next(b for b in row["observation"]["board"] if b.get("is_you"))


def _opp(row, name):
    return next(b for b in row["observation"]["board"] if b.get("name") == name)


def _decide(row, agent):
    req = _replay(row)
    req.player_name = row.get("player")
    return agent.decide(req)


def _name_of(row, d):
    names = {c.get("id"): c.get("name") for c in row["legal"]["choices"]}
    return names.get(d.params.get("choice"))


def _action_of(row, d):
    acts = {c.get("id"): c.get("action") for c in row["legal"]["choices"]}
    return acts.get(d.params.get("choice"))


# ---- 1. Kinnan kill turn ---------------------------------------------------------------------------------------------

def _kinnan(row, cut=False, **params):
    """The Kinnan agent on the kill turn as the game had it: the deck dig stopped (turn length), Finale in hand. With
    ``cut`` the turn-length bound has passed (row 676: 'Finale goes at the X the pool holds')."""
    a = kinnan_agent(seat=row["seat"])
    a.config.params["csi_goldfish"] = 1
    a.config.params["kinnan_turn_interactions"] = 0.5 if cut else 10 ** 6
    a.config.params["kinnan_turn_seconds"] = 0.001 if cut else 10 ** 6
    a.config.params.update(params)
    a.memory.__dict__["csi_kinnan"] = {"turn": row["turn"], "pools": [], "draws": 24, "steps": 300,
                                       "t0": time.monotonic() - (10 ** 4 if cut else 0),
                                       "dig_stop": "turn length: 301 interactions of this turn used"}
    return a


@pytest.mark.fallback_loop
def test_kinnan_finale_is_not_cast_into_blockers_it_cannot_pass():
    """Row 676 (the turn-length cut, pool 62): Birds, Kinnan, Prophet and Thrasios untapped, Finale's {G}{G} from
    Mana Confluence and Springleaf Drum (an attacker fewer), five untapped opposing blockers. The old build cast
    Finale X=59 ('4 hasty attackers for 3 opponents'). Now an attacker comes first: the land drop or a rock that
    makes the colour Elvish Mystic / Llanowar Elves / Endurance lack, never Finale."""
    row = _row("gf-seen-single-g01-Kinnan-676")
    d = _decide(row, _kinnan(row, cut=True))
    name = _name_of(row, d)
    assert name != "Finale of Devastation", d.rationale
    assert name in ("Yavimaya Coast", "Mox Opal", "Arcane Signet", "Fellwar Stone"), (name, d.rationale)
    assert "attacker" in d.rationale, d.rationale


@pytest.mark.fallback_loop
def test_kinnan_casts_a_body_once_a_colour_is_spare():
    """Row 676 with Yavimaya Coast and a Forest untapped: two lands pay Finale's {G}{G}, the third land's green and
    the pool cast Elvish Mystic or Llanowar Elves (never with Drum or Birds), not Finale."""
    row = _row("gf-seen-single-g01-Kinnan-676")
    me = _me(row)
    coast = {"id": "p144", "name": "Yavimaya Coast", "tapped": False, "types": ["Land"],
             "rules": ["{T}: Add {C}.", "{T}: Add {G}. {this} deals 1 damage to you.",
                       "{T}: Add {U}. {this} deals 1 damage to you."]}
    me["battlefield"].append(coast)
    me["battlefield"].append({"id": "p900", "name": "Forest", "tapped": False, "types": ["Land"],
                              "rules": ["{T}: Add {G}."]})
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") != "Yavimaya Coast"]
    row["observation"]["land_drops_used"] = 1
    d = _decide(row, _kinnan(row, cut=True))
    assert _name_of(row, d) in ("Elvish Mystic", "Llanowar Elves"), (_name_of(row, d), d.rationale)
    plan = str(d.params.get("mana_plan") or "").split(",")
    assert {e.split(":")[0] for e in plan} & {"p144", "p105", "p900"}, d.params  # a spare land's green
    assert "p50" not in plan and "p70" not in plan, d.params                # never Drum or Birds (attackers)


def test_kinnan_finale_held_when_nothing_adds_an_attacker():
    """Row 676 with no body, land or colour rock in hand: Finale is vetoed (held), not cast for 'kills 2 of 3'."""
    row = _row("gf-seen-single-g01-Kinnan-676")
    keep = {"Finale of Devastation", "Basalt Monolith", "Thrasios, Triton Hero", "Kinnan, Bonder Prodigy",
            "Prophet of Distortion", "Soporific Springs"}
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("name") in keep or not c.get("action")]
    _me(row)["hand"] = [h for h in _me(row).get("hand") or [] if (h.get("name") if isinstance(h, dict) else h)
                        in ("Finale of Devastation", "Pongify", "Swan Song")]
    d = _decide(row, _kinnan(row, cut=True))
    assert _name_of(row, d) != "Finale of Devastation", d.rationale


@pytest.mark.fallback_loop
def test_kinnan_cushion_stops_once_x_is_lethal_and_attackers_suffice():
    """Row 676 with every opposing creature tapped (no blockers) and plenty of turn left: four attackers for three
    opponents kill, the pool (62) pays the lethal X (37), so Finale is cast now instead of looping on to X=100."""
    row = _row("gf-seen-single-g01-Kinnan-676")
    for o in row["observation"]["board"]:
        if not o.get("is_you"):
            for p in o["battlefield"]:
                p["tapped"] = True
    d = _decide(row, _kinnan(row, cut=False))
    assert _name_of(row, d) == "Finale of Devastation", d.rationale
    assert "cushion stopped" in d.rationale, d.rationale


@pytest.mark.fallback_loop
def test_kinnan_monolith_untap_never_taps_an_attacker():
    """Row 499 (Basalt tapped) with one colourless floating, two spare Forests (Finale's {G}{G}) and no opposing
    blockers: the old build paid the untap with Mana Confluence and Birds of Paradise (p70). An attacker never pays
    it, nor Springleaf Drum (p50, which taps one)."""
    row = _row("gf-seen-single-g01-Kinnan-499")
    me = _me(row)
    me["mana_pool"] = {"C": 1}
    for i in (900, 901):
        me["battlefield"].append({"id": f"p{i}", "name": "Forest", "tapped": False, "types": ["Land"],
                                  "rules": ["{T}: Add {G}."]})
    for o in row["observation"]["board"]:
        if not o.get("is_you"):
            for p in o["battlefield"]:
                p["tapped"] = True
    d = _decide(row, _kinnan(row, cut=False))
    plan = str(d.params.get("mana_plan") or "").split(",")
    assert "p70" not in plan and "p50" not in plan, (d.params, d.rationale)


def test_kinnan_after_finale_no_creature_is_cast_with_an_attackers_mana():
    """Row 682: Finale resolved, Sisay's Selvala trigger on the stack; in the game the old build cast Endurance with
    Birds of Paradise's mana (no haste, an attacker lost); replayed it activates Basalt Monolith. Now it passes."""
    row = _row("gf-seen-single-g01-Kinnan-682")
    a = _kinnan(row, cut=False)
    a.memory.__dict__["csi_kinnan"].update(finale_cast=True, x=59)
    d = _decide(row, a)
    assert d.params.get("choice") == "no", (_name_of(row, d), d.rationale)
    a = _kinnan(row, cut=False, csi_goldfish=0)            # interactive: no creature spell, no creature ability
    a.memory.__dict__["csi_kinnan"].update(finale_cast=True, x=59)
    d = _decide(row, a)
    assert _name_of(row, d) not in ("Endurance", "Elvish Mystic", "Llanowar Elves", "Hullbreaker Horror",
                                    "Birds of Paradise", "Springleaf Drum", "Prophet of Distortion"), d.rationale


# replay of g01 on the first fix build (887762a): Sisay's Spider-Woman, Stunning Savior ('artifacts and creatures your
# opponents control enter tapped') made every body cast before Finale, and Finale's own creature, enter tapped; the plan
# still counted them, and Rhystic Study's tax after Finale was paid by the engine tapping Prophet of Distortion. The
# split at combat killed two of three.

def test_no_body_is_cast_for_an_attacker_while_our_creatures_enter_tapped():
    row = _row("gf1-gf-seen-single-g01-Kinnan-856")
    d = _decide(row, _kinnan(row))
    assert _action_of(row, d) != "cast" or _name_of(row, d) not in ("Fyndhorn Elves", "Spellskite",
                                                                    "Stonework Packbeast"), d.rationale
    assert "hasty attacker" not in d.rationale, d.rationale


@pytest.mark.fallback_loop
def test_finales_creature_is_no_attacker_while_our_creatures_enter_tapped():
    row = _row("gf1-gf-seen-single-g01-Kinnan-987")
    d = _decide(row, _kinnan(row))
    assert _name_of(row, d) == "Finale of Devastation", d.rationale
    # six untapped creatures: the plan counts them and not Finale's creature (the record said seven)
    assert "6 hasty attackers" in d.rationale, d.rationale


def test_the_tax_is_not_paid_after_finale_is_cast():
    row = _row("gf1-gf-seen-single-g01-Kinnan-990")
    a = _kinnan(row)
    a.memory.__dict__["csi_kinnan"].update(finale_cast=True, x=30)
    # the loop's run record, as the game had it (the loop-time rule paid 'from the floating pool')
    a.memory.__dict__["csi_loop_running"] = {"turn": row["turn"], "deck": "kinnan", "reserve": {}}
    d = _decide(row, a)
    assert d.params.get("choice") == "no", d.rationale


# ---- 2. Protect-first vs a just-tutored win ------------------------------------------------------------------------

def _bluefarm():
    from commander_lab.agents.generalist.core import AgentConfig
    from tests.test_csi import ROOT, csi_agent
    a = csi_agent()
    a.config = AgentConfig.load(ROOT / "configs/agents/csi-001-goldfish.toml")
    return a


def test_bluefarm_tutor_takes_the_target_its_cast_was_committed_to():
    """Rows 143-147: Diabolic Intent was cast for 'Intent -> Grinding Station' (breach_grinding_station). Grinding
    Station missed the search's shortlist, so Ad Nauseam ('verified win' at risk 0.975, value 40 against Grinding
    Station's 108) was taken, and the line lock then vetoed it at row 150. The committed target is always valued now:
    row 147 takes Grinding Station, inside the line under way.

    Brain Freeze is put in exile, so that the cast is committed to Grinding Station again: with it the line is Breach, Intent for Brain Freeze,
    Intent escaped for the Diamond, and that wins with fewer spells (the test below)."""
    a = _bluefarm()
    for i in (143, 147):
        row = _row(f"gf-seen-single-g02-BlueFarm-{i}")
        _me(row).setdefault("exile", []).append({"name": "Brain Freeze"})
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Brain Freeze"]
        d = _decide(row, a)
    assert _name_of(row, d) == "Grinding Station", d.rationale
    assert "Grinding Station" in a.memory.__dict__["csi_line"]["cards"]


def test_bluefarm_lock_moves_to_the_line_a_tutor_pick_verifies(monkeypatch):
    """The same rows with the cast's planned target forgotten: the lock moves to the line the pick verifies, whichever it is.
    Until round 11 the pick was Ad Nauseam (risk 0.975), then Grinding Station; now it is Brain Freeze, whose loop needs fewer spells.
    Counted: Breach ({1}{R}) from the floating {B} and Command Tower; Intent escaped ({1}{B}) from two of the three lands left, exiling the
    three cards that lie there, Tymna sacrificed, for the Diamond; the Diamond discards four cards, Brain Freeze among them, and Intent lies
    there too: four to exile. Brain Freeze (storm 4) mills 15, then, for six cards each, 21, 27 and the rest of the 83; the Oracle escapes on the
    last Diamond's blue."""
    # the Station line pays its Oracle here with a Petal or a Diamond it mills (bench bp02), so it needs no other line
    from commander_lab.agents.csi import model
    monkeypatch.setattr(model, "milled_blue", lambda *_a: 0.0)
    a = _bluefarm()
    d = None
    for i in (143, 147):
        row = _row(f"gf-seen-single-g02-BlueFarm-{i}")
        if i == 147:
            a.memory.__dict__.get("csi_pending", {}).pop("Diabolic Intent", None)
        d = _decide(row, a)
    assert _name_of(row, d) == "Brain Freeze" and "verified win this turn" in d.rationale, d.rationale
    line = a.memory.__dict__["csi_line"]
    assert line.get("win") == "breach_led_brainfreeze" and line["found"] == "Brain Freeze" in line["cards"], line


# ---- 3. Tax reserve -------------------------------------------------------------------------------------------------

def _tax_answer(row):
    a = kinnan_agent(seat=row["seat"])
    a.config.params["csi_goldfish"] = 0
    return _decide(row, a)


def test_kinnan_tithe_tax_keeps_mana_for_its_dig():
    """Row 106 (our draw step, 6 untapped, a land drop in hand: 7 this turn): Kinnan's dig ({5}{G}{U}, the engine
    not assembled) needs all 7, so Smothering Tithe's {2} is declined (the old count kept 2 for Simic Signet and
    paid; the dig never happened)."""
    row = _row("gf-fresh-single-g01-Kinnan-106")
    d = _tax_answer(row)
    assert d.params.get("choice") == "no", d.rationale
    assert "cannot be paid" in d.rationale, d.rationale


def test_kinnan_remora_tax_is_not_paid_out_of_the_plan():
    """Row 110 (4 untapped, 5 with the land drop, Thrasios on the battlefield): the old rule paid Mystic Remora's
    {4} with '0 kept for nothing planned'. A Thrasios draw ({4}) is planned, so only 1 is left over: declined."""
    row = _row("gf-fresh-single-g01-Kinnan-110")
    d = _tax_answer(row)
    assert d.params.get("choice") == "no", d.rationale
    assert "Kinnan's dig" in d.rationale, d.rationale


def test_the_planned_plays_are_the_engine_plays_of_our_own_turn():
    from types import SimpleNamespace as NS
    from commander_lab.agents.csi import cushion
    perms = [NS(name="Sisay, Weatherlight Captain", tapped=False), NS(name="Thrasios, Triton Hero", tapped=False)]
    ctx = NS(catalogue=None, view=NS(my_turn=True, me=NS(battlefield=perms), hand=[]))
    s = NS(deck="sisay")
    assert [n for _c, n, _t in cushion.planned_plays(ctx, s, 9)] == ["Sisay's search", "a Thrasios draw"]
    ctx.view.my_turn = False                         # engine activations count on our turn only
    assert cushion.planned_plays(ctx, s, 9) == []


# ---- 4. Fetch tie-break -------------------------------------------------------------------------------------------

def test_rogthras_fetch_takes_tropical_island_over_breeding_pool():
    """Row 9 (turn 1, Verdant Catacombs: 'Select a Swamp or Forest card'): witness_snap_cradle needs a blue land and
    both Tropical Island and Breeding Pool give it; the old pick took Breeding Pool (first by name: 2 life or
    tapped). Tropical Island is untapped and free."""
    from tests.test_csi_pods import _catalogue
    from commander_lab.agents.csi.player import CsiPlayer
    from commander_lab.players.base import SeatInfo
    from tests.test_competitive import deck_lines
    row = _row("gf-seen-single-g03-RogThras-9")
    a = CsiPlayer(catalogue=_catalogue())
    a.csi_params.decision_ms = 0
    cmd, decklist = deck_lines("rogthras")
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name="RogThras", commander=" + ".join(cmd),
                             decklist=decklist))
    a.config.params["csi_goldfish"] = 1
    d = _decide(row, a)
    assert _name_of(row, d) == "Tropical Island", d.rationale


def test_land_cost_rank_and_fetch_targets_prefer_true_duals():
    from types import SimpleNamespace as NS
    from commander_lab.agents.csi.model import fetch_targets, land_cost_rank
    from tests.test_csi_pods import _catalogue
    cat = _catalogue()
    assert land_cost_rank("Tropical Island", cat) == 0
    assert land_cost_rank("Breeding Pool", cat) == 1 and land_cost_rank("Watery Grave", cat) == 1
    assert land_cost_rank("Breeding Pool") == 1                       # without the catalogue too
    s = NS(library=frozenset({"Breeding Pool", "Tropical Island", "Forest"}))
    assert set(fetch_targets("Misty Rainforest", s, cat)) == {"Tropical Island", "Forest"}
    s = NS(library=frozenset({"Breeding Pool", "Forest"}))           # the shock when only it gives the colours
    assert set(fetch_targets("Misty Rainforest", s)) == {"Breeding Pool", "Forest"}


def test_fetch_tie_break_keeps_colours_before_life_cost():
    """tr-r07acc2 gate (tp-b9rc4) seen-dup BlueFarm+Kinnan, Kinnan1 row 48: Scalding Tarn's targets valued alike;
    the life-cost tie-break alone took a basic Island (tp-b8det, by name: Breeding Pool). More colours first, then the life
    cost among lands with the same colours: Tropical Island."""
    row = _row("acc2-gf-seen-dup-BlueFarm+Kinnan-Kinnan1-48")
    d = _decide(row, kinnan_agent(seat=row["seat"]))
    assert _name_of(row, d) == "Tropical Island", d.rationale


# ---- the Kinnan+Sisay stall (tr-r07acc2 tp-b9rc5 gf-fresh-dup-Kinnan+Sisay, Kinnan1 turn 5) --------------------------
# The dig stopped at its 300-interaction budget after 20 draws with Finale still in the library; the general loop
# adviser then ran Basalt Monolith and Thrasios on (row 464 on), surveilled Finale into the graveyard (row 630) and
# looped until the engine's 20-minute stall watchdog ended the game with no winner.

def _used(a, row, n):
    """This turn's interactions so far, as cushion.budget_left counts them."""
    from commander_lab.agents.csi import coordinator
    coordinator.seed_budget(a.memory, row["turn"], str(row.get("active_player") or ""), n, seq0=1 - n)


@pytest.mark.fallback_loop
def test_the_loop_stop_is_final_for_the_turn():
    row = _row("rc5-gf-fresh-dup-Kinnan+Sisay-Kinnan1-464")
    a = _kinnan(row)
    a.memory.__dict__["csi_kinnan"].update(draws=20, dig_stop="turn length: 321 interactions of this turn used")
    d = _decide(row, a)
    # one untap with mana that is gone otherwise leaves the Monolith ready for the next turn; the loop does not go on (tr-r23 gf-fresh-05 row 82)
    assert _name_of(row, d) != "Thrasios, Triton Hero" and (_name_of(row, d) != "Basalt Monolith" or "the floating mana untaps" in d.rationale), d.rationale


@pytest.mark.fallback_loop
def test_the_dig_has_its_own_budget_while_finale_is_in_the_library():
    row = _row("rc5-gf-fresh-dup-Kinnan+Sisay-Kinnan1-464")
    a = _kinnan(row)
    a.memory.__dict__["csi_kinnan"].update(draws=20)
    a.memory.__dict__["csi_kinnan"].pop("dig_stop", None)
    _used(a, row, 325)                       # past the 300 of the plain dig, inside the find budget (900)
    d = _decide(row, a)
    assert "Kinnan loop (kinnan_basalt)" in d.rationale and "Thrasios draw" in d.rationale, d.rationale
    assert not a.memory.__dict__["csi_kinnan"].get("dig_stop")


def test_surveil_keeps_finale_on_top():
    row = _row("rc5-gf-fresh-dup-Kinnan+Sisay-Kinnan1-630")
    d = _decide(row, _kinnan(row))
    assert d.params.get("choice") == "no", d.rationale
