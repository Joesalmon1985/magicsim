"""Defending our own verified win, and aiming an answer at the stack object it was cast for (training round tr-r02,
interactive mode, Kinnan, pilot csi-001).

D1 (tr-r02-ia-fresh-single g04-2cec, seat 2 Kinnan, rows 212-216): the verified win kinnan_basalt_thrasios played
Ancient Tomb and Green Sun's Zenith for Thrasios; RogThras cast Flare of Denial at the Zenith. The plan monitor
abandoned the plan ('opponent interaction'), the protect executioner did not see the case (a tutor is no line
piece, Flare of Denial was not in the counters table), and 'conserve' cast Into the Flood Maw at Kraum with Pact of
Negation and Force of Negation in hand.

D2 (tr-r02-ia-seen-dup-BlueFarm+Kinnan g01-3c87, seat 1 Kinnan1, rows 317-323): Sink into Stupor was cast 'counter
Commandeer (danger 9.0)' (Commandeer aimed at our Basalt Monolith, the plan's step), and its target prompt took
Kinnan, Bonder Prodigy, a permanent.

Rows are the seats' own decision records (tests/fixtures/tr-r02-protect-own-win.json, nothing privileged). Rows marked
'constructed' are copies of a real row with the stack or the choices edited to the state the test needs; each says
what was edited."""

import pytest
import copy
import json
from pathlib import Path

from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines
from tests.test_csi import _catalogue

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/tr-r02-protect-own-win.json").read_text(encoding="utf-8"))


def _agent(seat, name, cfg_name="csi-001"):
    cfg = AgentConfig.load(ROOT / "configs/agents" / f"{cfg_name}.toml")
    a = CsiPlayer(config=cfg, catalogue=_catalogue())
    a.csi_params.decision_ms = 0
    cmd, decklist = deck_lines("kinnan")
    a.on_game_start(SeatInfo(game_id="t", seat=seat, name=name, commander=" + ".join(cmd), decklist=decklist))
    return a


def _decide(a, row, name):
    req = _replay(row)
    req.player_name = name
    d = a.decide(req)
    names = {str(c["id"]): c["name"] for c in row["legal"].get("choices") or []}
    plan = json.loads(d.plan or "{}")
    return names.get(str(d.params.get("choice")), d.params.get("choice")), d, (plan.get("turn_plan") or {}).get("event") or ""


def _run_2cec(edit=None, cfg_name="csi-001"):
    """Rows 212-215 replayed into one pilot (the plan is made and its two steps taken), then row 216, optionally
    edited. Returns (pilot, pick at 216, decision, plan event)."""
    a = _agent(2, "Kinnan", cfg_name)
    for i in (212, 213, 214, 215):
        _decide(a, ROWS[f"2cec-{i}"], "Kinnan")
    assert a.turn_plan is not None and "kinnan_basalt_thrasios" in a.turn_plan.objective
    row = copy.deepcopy(ROWS["2cec-216"])
    if edit:
        edit(row)
    pick, d, ev = _decide(a, row, "Kinnan")
    return a, pick, d, ev


def _stack(row):
    return row["observation"]["stack"]          # the observation's order: top first


# ---- (a) D1: the counter is cast and the plan kept ------------------------------------------------------------------
@pytest.mark.fallback_loop
def test_flare_of_denial_on_the_plans_zenith_is_countered_and_the_plan_kept():
    a, pick, d, ev = _run_2cec()
    assert ROWS["2cec-216"]["decision"]["choice"] == "p400"            # the record: Into the Flood Maw
    assert pick == "Pact of Negation", d.rationale                     # free: the win completes this turn
    assert "protect our win" in d.rationale and "Flare of Denial" in d.rationale, d.rationale
    assert "abandoned" not in ev and "plan kept" in ev, ev
    assert a.turn_plan is not None and "kinnan_basalt_thrasios" in a.turn_plan.objective
    intent = a.memory.__dict__["csi_answer_intent"]
    assert intent["card"] == "Pact of Negation" and intent["target"] == "Flare of Denial"


@pytest.mark.fallback_loop
def test_the_plan_waits_while_our_answer_is_on_the_stack_then_resumes():
    # constructed from row 215 (stack: Zenith alone): Pact of Negation on top aimed at Flare of Denial, then the
    # stack after the Pact resolves (Flare countered): the plan passes both times and is never dropped
    a, pick, _d, _ev = _run_2cec()
    assert pick == "Pact of Negation"
    row = copy.deepcopy(ROWS["2cec-216"])
    row["observation"]["stack"] = [{"owner": "Kinnan", "name": "Pact of Negation",
                                    "targets": [{"name": "Flare of Denial", "id": "p900"}]}] + _stack(row)
    row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c["name"] != "Pact of Negation"]
    pick, d, ev = _decide(a, row, "Kinnan")
    assert pick == "no" and "waiting for our answer to Flare of Denial" in ev, (d.rationale, ev)
    pick, d, ev = _decide(a, copy.deepcopy(ROWS["2cec-215"]), "Kinnan")
    assert pick == "no" and "waiting for Green Sun's Zenith to resolve" in ev, (d.rationale, ev)
    assert a.turn_plan is not None


@pytest.mark.fallback_loop
def test_the_kinnan_loops_finale_is_defended_too():
    # round 1, tr-r01-ia-fresh-dup-Kinnan+Sisay g01-997c, seat 1 Kinnan2 (register F-022): the Kinnan loop executor
    # cast Finale of Devastation X=24 (row 839, outside a turn plan); Sisay2's An Offer You Can't Refuse went on it
    # and the pilot passed at rows 854-856 with Pact of Negation and Sink into Stupor offered
    a = _agent(1, "Kinnan2")
    a.config.params["csi_cushion"] = 0          # the recorded Finale at X=24 (with the cushion the loop runs on first)
    a.config.params["kinnan_draw_deck"] = 0     # and without Joe's draw-the-deck rule (it digs the library first)
    row = copy.deepcopy(ROWS["997c-839"])
    # tr-r07acc gate fix: Finale needs the lethal split to kill every opponent past untapped blockers (this row has
    # six, four attackers); this test's subject is Finale's defence, so the opposing creatures are tapped
    for pl in row["observation"]["board"]:
        if not pl.get("is_you"):
            for c in pl.get("battlefield") or []:
                c["tapped"] = True
    pick, d, _ev = _decide(a, row, "Kinnan2")
    assert pick == "Finale of Devastation", d.rationale
    _decide(a, ROWS["997c-840"], "Kinnan2")
    pick, d, _ev = _decide(a, ROWS["997c-853"], "Kinnan2")
    assert pick == "no"                                                 # Finale alone on the stack: let it resolve
    for i in (854, 856):                                                # with and without Sisay's harmless triggers
        assert ROWS[f"997c-{i}"]["decision"]["choice"] == "no"
        # row 854's pick was never played (the record passed): forget it, or row 856, with the Pact still in hand and
        # the same mana, reads as the engine having rolled the cast back (tr-r05 B4 rollback guard)
        a.memory.__dict__.pop("csi_cast_try", None)
        pick, d, _ev = _decide(a, ROWS[f"997c-{i}"], "Kinnan2")
        assert pick == "Pact of Negation" and "An Offer You Can't Refuse" in d.rationale, (i, d.rationale)


# ---- (b) D1's target prompt -------------------------------------------------------------------------------------
@pytest.mark.fallback_loop
def test_the_pacts_target_prompt_takes_flare_of_denial():
    # constructed from row 218 (a target prompt of the same turn): Pact of Negation on top with no target yet, and
    # the two spells it can target. Flare's id is not in the record (the observation gives only its target's id):
    # 'p900' stands in for it; the Zenith's id p481 is the record's
    a, pick, _d, _ev = _run_2cec()
    assert pick == "Pact of Negation"
    row = copy.deepcopy(ROWS["2cec-218"])
    row["message"] = "Select a spell"
    row["observation"]["stack"] = [{"owner": "Kinnan", "name": "Pact of Negation"},
                                   {"owner": "RogThras", "name": "Flare of Denial",
                                    "targets": [{"name": "Green Sun's Zenith", "id": "p481"}]},
                                   {"owner": "Kinnan", "name": "Green Sun's Zenith"}]
    row["legal"]["choices"] = [{"name": "Green Sun's Zenith", "target_type": "card", "index": 0, "id": "p481"},
                               {"name": "Flare of Denial", "target_type": "card", "index": 1, "id": "p900"}]
    row["legal"]["required"] = True
    pick, d, _ev = _decide(a, row, "Kinnan")
    assert pick == "Flare of Denial", d.rationale


# ---- (c) D2: Sink into Stupor at Commandeer ---------------------------------------------------------------------
def test_sink_into_stupor_cast_at_commandeer_targets_commandeer():
    a = _agent(1, "Kinnan1")
    for i in range(317, 323):
        # edited: without Misdirection, which is free and so goes first while a win under way needs its mana
        row = copy.deepcopy(ROWS[f"3c87-{i}"])
        row["legal"]["choices"] = [c for c in row["legal"].get("choices") or [] if c["name"] != "Misdirection"]
        pick, d, ev = _decide(a, row, "Kinnan1")
    assert pick == "Sink into Stupor", d.rationale                     # row 322, as recorded
    assert "abandoned" not in ev, ev
    row = ROWS["3c87-323"]
    assert row["decision"]["choice"] == "p10"                          # the record: Kinnan, Bonder Prodigy
    pick, d, _ev = _decide(a, row, "Kinnan1")
    assert pick == "Commandeer", d.rationale


def test_the_stack_specialists_intent_alone_aims_the_target():
    # the intent does not need the plan: a pilot that never saw the plan, given row 322 (the reference's stack
    # specialist names 'counter Commandeer'), still aims row 323 at Commandeer
    a = _agent(1, "Kinnan1")
    pick, d, _ev = _decide(a, ROWS["3c87-322"], "Kinnan1")
    assert pick == "Sink into Stupor", d.rationale
    pick, d, _ev = _decide(a, ROWS["3c87-323"], "Kinnan1")
    assert pick == "Commandeer", d.rationale


def test_a_basic_pilot_aims_the_same_way():
    # csi-001-basic (RogThras, Sisay: no card model, the reference pilot with the shared experts) on the same rows:
    # the reference's stack specialist casts Sink into Stupor at Commandeer, and the target follows it
    for deck in ("rogthras", "sisay"):
        cfg = AgentConfig.load(ROOT / "configs/agents/csi-001-basic.toml")
        a = CsiPlayer(config=cfg, catalogue=_catalogue())
        a.csi_params.decision_ms = 0
        cmd, decklist = deck_lines(deck)
        a.on_game_start(SeatInfo(game_id="t", seat=1, name="Kinnan1", commander=" + ".join(cmd), decklist=decklist))
        pick, d, _ev = _decide(a, ROWS["3c87-322"], "Kinnan1")
        assert pick == "Sink into Stupor", (deck, d.rationale)
        pick, d, _ev = _decide(a, ROWS["3c87-323"], "Kinnan1")
        assert pick == "Commandeer", (deck, d.rationale)


def test_a_redirect_takes_the_spell_then_a_new_target_that_is_not_ours():
    # row 324 as recorded (Sink into Stupor went at Kinnan, so Commandeer is still uncovered over our Basalt
    # Monolith): the plan's defence casts Misdirection at Commandeer. The two target prompts are constructed (the
    # engine's wording of Misdirection's prompts is not in any record): first the spell to redirect, then its new
    # target, offered our Basalt Monolith and an opposing spell (Kinnan2's Mystical Tutor, id 'p902')
    a = _agent(1, "Kinnan1")
    for i in range(317, 324):
        _decide(a, ROWS[f"3c87-{i}"], "Kinnan1")
    pick, d, ev = _decide(a, ROWS["3c87-324"], "Kinnan1")
    assert pick == "Misdirection" and "Commandeer" in d.rationale, d.rationale
    base = ROWS["3c87-323"]
    first = copy.deepcopy(base)
    first["message"] = "Select target spell with a single target"
    first["observation"]["stack"] = [{"owner": "Kinnan1", "name": "Misdirection"}] + _stack(ROWS["3c87-324"])
    first["legal"]["choices"] = [{"name": "Sink into Stupor", "target_type": "card", "index": 0, "id": "p235"},
                                 {"name": "Commandeer", "target_type": "card", "index": 1, "id": "p557"}]
    pick, d, _ev = _decide(a, first, "Kinnan1")
    assert pick == "Commandeer", d.rationale
    second = copy.deepcopy(first)
    second["message"] = "Select a new target"
    second["observation"]["stack"][0]["targets"] = [{"name": "Commandeer", "id": "p557"}]
    second["observation"]["stack"].insert(1, {"owner": "Kinnan2", "name": "Mystical Tutor"})
    second["legal"]["choices"] = [{"name": "Basalt Monolith", "target_type": "card", "index": 0, "id": "p555"},
                                  {"name": "Mystical Tutor", "target_type": "card", "index": 1, "id": "p902"}]
    pick, d, _ev = _decide(a, second, "Kinnan1")
    assert pick == "Mystical Tutor", d.rationale


# ---- (d) negative: the opposing spell is not aimed at our win step -----------------------------------------------
def _flare_at_another_players_spell(row):
    # constructed: Flare of Denial aimed at Sisay's Mystical Tutor below it, not at our Zenith
    row["observation"]["stack"] = [{"owner": "RogThras", "name": "Flare of Denial",
                                    "targets": [{"name": "Mystical Tutor", "id": "p901"}]},
                                   {"owner": "Sisay", "name": "Mystical Tutor"},
                                   {"owner": "Kinnan", "name": "Green Sun's Zenith"}]


@pytest.mark.fallback_loop
def test_an_opposing_spell_aimed_elsewhere_still_abandons_the_plan():
    a, pick, d, ev = _run_2cec(_flare_at_another_players_spell)
    assert ev.startswith("abandoned: opponent interaction:"), ev
    assert pick == "Into the Flood Maw", d.rationale                   # as the record (and the code before the fix)
    assert "protect our win" not in d.rationale, d.rationale
    assert a.turn_plan is None


# ---- (e) no answer castable: unchanged -------------------------------------------------------------------------
def _no_counters(row):
    # constructed: Pact of Negation and Force of Negation neither in hand nor offered
    row["legal"]["choices"] = [c for c in row["legal"]["choices"]
                               if c["name"] not in ("Pact of Negation", "Force of Negation")]
    for pl in row["observation"]["board"]:
        if pl.get("is_you"):
            pl["hand"] = [h for h in pl["hand"] if h.get("name") not in ("Pact of Negation", "Force of Negation")]


@pytest.mark.fallback_loop
def test_no_answer_castable_abandons_as_recorded():
    a, pick, d, ev = _run_2cec(_no_counters)
    assert ev == "abandoned: opponent interaction: Flare of Denial on the stack", ev
    assert pick == "Into the Flood Maw", d.rationale                   # the record's choice
    assert a.turn_plan is None


# ---- (f) goldfish configs unchanged -----------------------------------------------------------------------------
@pytest.mark.fallback_loop
def test_goldfish_mode_never_defends_and_the_veto_still_stops_a_protect_counter():
    # goldfish opponents cast no interaction, so the case never arises; if it did, the plan is abandoned as before
    # and no counter is cast (the goldfish veto on counters is not weakened)
    a, pick, d, ev = _run_2cec(cfg_name="csi-001-goldfish")
    assert "abandoned: opponent interaction" in ev, ev
    assert pick not in ("Pact of Negation", "Force of Negation"), d.rationale
    # the veto itself: a level-2 'protect our win' recommendation for Pact of Negation is vetoed in goldfish mode
    from commander_lab.agents.csi.goldfish import goldfish_vetoes
    choices = ROWS["2cec-216"]["legal"]["choices"]
    pact = next(c for c in choices if c["name"] == "Pact of Negation")
    rec = a.csi.rec({"choice": pact["id"]}, 900.0, "protect our win", csi_level=2, target="Flare of Denial")
    vetoes = goldfish_vetoes(choices, [rec], a.csi, "priority")
    assert any(v.action.get("choice") == pact["id"] and v.score < 0 for v in vetoes)


@pytest.mark.fallback_loop
def test_interactive_rows_outside_the_defence_are_unchanged():
    # the earlier rows of both cases replay exactly as recorded
    a = _agent(2, "Kinnan")
    for i in (212, 213, 214, 215):
        r = ROWS[f"2cec-{i}"]
        _pick, d, _ev = _decide(a, r, "Kinnan")
        assert {k: v for k, v in d.params.items() if k != "mana_plan"} == \
            {k: v for k, v in r["decision"].items() if k != "mana_plan"}, (i, d.rationale)
