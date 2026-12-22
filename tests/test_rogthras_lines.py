"""RogThras goal-directed lines (commander_lab/agents/csi/rogthras.py, data/csi/rogthras-lines.toml).

Rows are real decisions cut from the training records (tests/fixtures/rogthras-lines.json; each row carries its
`source`). The executor rows are boards where the recorded pilot did something else with a line's pieces in place:
tr-r02 0706 RogThras1 row 668 (Eternal Witness, Snap in hand, Gaea's Cradle, six creatures, Thrasios on the
battlefield: the pilot cast Delighted Halfling), a8d6 seat 1 row 331 (Squirrel Girl, Enduring Vitality, Samut,
Hazoret's Champion: the pilot cast Rhystic Study), 7ee3 seat 3 row 364 (Oboro, Talon Gates, Gaea's Cradle: the
pilot passed). Prompt rows are the engine's real prompts for the same cards (Snap's 'Select a creature', the
'Select land(s) to untap' prompt, Eternal Witness's trigger and graveyard pick, a Chord of Calling X prompt).
"""
import copy
import json
from pathlib import Path

from commander_lab.agents.competitive.combo import INTENT, intent
from commander_lab.agents.csi import rogthras as rog
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_competitive import _replay, deck_lines

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/rogthras-lines.json").read_text(encoding="utf-8"))
GOLDFISH = "csi-001-basic-goldfish.toml"
INTERACTIVE = "csi-001-basic.toml"


def _agent(row, config=GOLDFISH):
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / config))
    cmd, decklist = deck_lines("rogthras")
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=" + ".join(cmd),
                             decklist=decklist))
    return a


def _req(row, seq=1):
    req = _replay(row)
    req.player_name = row["player"]
    req.seq = seq
    return req


def _mine(row):
    me = next(s for s in row["observation"]["board"] if s.get("is_you"))
    return {p["name"]: p["id"] for p in me["battlefield"]}


def _legal(row, name, action=None):
    return next(c["id"] for c in row["legal"]["choices"]
                if c.get("name") == name and (action is None or c.get("action") == action))


def _plan(d):
    return json.loads(d.plan or "{}").get("rog_lines") or {}


def _prime(agent, row, kind, targets=(), names=(), card="", ability=""):
    """The executor's memory as it stands right after it took a step (the state a live game reaches between the
    step's priority decision and the step's prompts)."""
    mem = agent.memory.__dict__
    mem[rog.MEM] = {"key": [row["turn"], row["active_player"]], "seq0": 0, "n": 0, "steps": 1, "log": [],
                    "active": True, "plan": "digs (not a verified win)",
                    "step": {"kind": kind, "targets": list(targets), "names": list(names), "x": 0, "colours": [],
                             "ability": ability, "card": card, "n": 0}}
    mem[INTENT] = dict(intent(card, ability), by=rog.MEM, step=1, turn=row["turn"])


# ---- the executor -------------------------------------------------------------------------------------------------------

def test_0706_witness_snap_cradle_takes_the_first_loop_step_in_goldfish_and_interactive():
    """0706 RogThras1 row 668: the recorded pilot cast Delighted Halfling. With Witness on the battlefield, Snap in
    hand, Gaea's Cradle and a blue land the executor casts Snap on Witness, paying {U} from the blue land and {1}
    from Gaea's Cradle (Snap untaps both). In goldfish mode Snap is an interaction card; the level-3 line step is
    the veto's exemption."""
    row = ROWS["0706-668"]
    assert row["decision"]["choice"] == _legal(row, "Delighted Halfling")
    mine = _mine(row)
    for config in (GOLDFISH, INTERACTIVE):
        a = _agent(row, config)
        d = a.decide(_req(row))
        assert d.params.get("choice") == _legal(row, "Snap", "cast"), (config, d.rationale)
        assert "rog lines: Snap our Eternal Witness" in d.rationale, d.rationale
        plan = d.params.get("mana_plan", "").split(",")
        assert mine["Gaea's Cradle"] in plan, plan
        assert any(e.split(":")[0] == mine["Volcanic Island"] for e in plan), plan
        rec = _plan(d)
        assert rec["step"] == "snap" and rec["line"] == "witness_snap_cradle", rec
        assert rec["finisher"] == "thrasios_dig" and "not a verified win" in rec["plan"], rec
        step = a.memory.__dict__[rog.MEM]["step"]
        assert step["targets"][:2] == [mine["Eternal Witness"], mine["Gaea's Cradle"]], step


def test_snap_and_witness_prompts_follow_the_plan_not_the_reference():
    """Follow-up prompts of the loop, on the engine's real prompt rows. ede0 seat 3 row 270 'Select a creature' (the
    reference bounced Wan Shi Tong): with our step planned on our own creature the executor picks that creature.
    b6c1 row 211 'Select land(s) to untap' (the reference untapped two of an opponent's lands): the planned lands,
    in order. 19b8 rows 152/150: Witness's trigger is accepted and the planned card is returned."""
    row = ROWS["ede0-270"]
    a = _agent(row)
    mine = _mine(row)
    _prime(a, row, "snap", targets=[mine["Spellseeker"], "x1", "x2"], card="Snap")
    d = a.decide(_req(row))
    assert row["decision"]["choice"] != mine["Spellseeker"]
    assert d.params == {"choice": mine["Spellseeker"]}, d.rationale

    row = ROWS["b6c1-211"]
    a = _agent(row)
    mine = _mine(row)
    assert row["decision"]["choice"] not in mine.values()          # the reference untapped an opponent's Taiga
    _prime(a, row, "snap", targets=["w", mine["Taiga"], mine["Tropical Island"]], card="Snap")
    d = a.decide(_req(row))
    assert d.params == {"choice": mine["Taiga"]}, d.rationale
    d = a.decide(_req(row))
    assert d.params == {"choice": mine["Tropical Island"]}, d.rationale

    row = ROWS["19b8-152"]
    a = _agent(row)
    _prime(a, row, "witness", names=["Louisoix's Sacrifice"], card="Eternal Witness")
    assert a.decide(_req(row)).params == {"choice": "yes"}
    row = ROWS["19b8-150"]
    a = _agent(row)
    _prime(a, row, "witness", names=["Louisoix's Sacrifice"], card="Eternal Witness")
    d = a.decide(_req(row))
    assert row["decision"]["choice"] != "p27"
    assert d.params == {"choice": "p27"}, d.rationale


def test_a8d6_squirrel_girl_doubles_for_the_hasty_army_instead_of_rhystic_study():
    """a8d6 seat 1 row 331: Squirrel Girl, Enduring Vitality and Samut, Hazoret's Champion (haste) on the
    battlefield; the recorded pilot cast Rhystic Study. One activation makes the Squirrels lethal: the executor
    activates Squirrel Girl first."""
    row = ROWS["a8d6-331"]
    assert row["decision"]["choice"] == _legal(row, "Rhystic Study")
    d = _agent(row).decide(_req(row))
    assert d.params.get("choice") == _legal(row, "The Unbeatable Squirrel Girl", "activate"), d.rationale
    rec = _plan(d)
    assert rec["finisher"] == "samut_squirrel_army" and rec["plan"].startswith("wins this turn"), rec


def test_7ee3_oboro_returns_talon_gates_and_untaps_cradle():
    """7ee3 seat 3 row 364: Oboro, Talon Gates and Gaea's Cradle with 21 creatures; the recorded pilot passed. The
    executor activates Oboro, its target Gaea's Cradle and its returned land Talon Gates."""
    row = ROWS["7ee3-364"]
    assert row["decision"] == {"choice": "no"}
    a = _agent(row)
    d = a.decide(_req(row))
    assert d.params.get("choice") == _legal(row, "Oboro Breezecaller", "activate"), d.rationale
    mine = _mine(row)
    step = a.memory.__dict__[rog.MEM]["step"]
    assert step["kind"] == "oboro" and step["targets"] == [mine["Gaea's Cradle"], mine["Talon Gates of Madara"]]


# ---- negative tests ------------------------------------------------------------------------------------------------------

def test_opponents_turn_and_an_incomplete_line_take_no_step(monkeypatch):
    """0706 RogThras1 row 667 (an opponent's turn, the same pieces): nothing. Row 668 without Gaea's Cradle: the
    Witness line is incomplete, so no Snap from the executor (and no line record of a step)."""
    monkeypatch.setenv("COMMANDER_LAB_PARAMS", "rog_setup=0")      # the development order alone
    row = ROWS["0706-opp"]
    assert row["active_player"] != row["player"]
    d = _agent(row).decide(_req(row))
    assert "rog lines" not in d.rationale and not _plan(d).get("step"), d.rationale

    row = copy.deepcopy(ROWS["0706-668"])
    me = next(s for s in row["observation"]["board"] if s.get("is_you"))
    me["battlefield"] = [p for p in me["battlefield"] if p["name"] != "Gaea's Cradle"]
    d = _agent(row).decide(_req(row))
    assert "rog lines: Snap" not in d.rationale, d.rationale
    assert not _plan(d).get("step"), _plan(d)


def test_simulation_counts_witness_net_mana_as_creatures_minus_four(monkeypatch):
    """The arithmetic on 0706 row 668: Witness + Snap + Cradle nets N - 4 an iteration (Cradle's N, less Snap's
    {1} and Witness's {1}{G}{G}); with Cradle's creature count lowered to 4 it is no engine and the reason says so."""
    seen = []
    real = rog.read_board
    monkeypatch.setattr(rog, "read_board", lambda ctx, left: seen.append(real(ctx, left)) or seen[-1])
    row = ROWS["0706-668"]
    _agent(row).decide(_req(row))
    b = seen[0]
    eng = next(e for e in rog.engines(b) if e.id == "witness_snap_cradle")
    assert b.creatures == 6 and eng.ready and eng.net == 2, (b.creatures, eng)
    b.creatures = 4
    eng = next(e for e in rog.engines(b) if e.id == "witness_snap_cradle")
    assert not eng.ready and "nets 0" in eng.why, eng


# ---- the development planner -------------------------------------------------------------------------------------------

def test_a8d6_planner_casts_chord_for_the_missing_piece_and_announces_its_mana_value():
    """a8d6 seat 1 row 121: Squirrel Girl on the battlefield, Enduring Vitality and Shang-Chi missing, Chord of
    Calling in hand; the recorded pilot made one Squirrel. The planner casts Chord with an explicit payment, X = the
    piece's mana value, and records the line and its missing pieces. Row 126 (the same game's real X prompt for
    Chord, where the recorded pilot announced 5): that X. Since tr-r08 (c11b row 259) the tutor goes to the slot
    the estimate assigned it: Shang-Chi (X = 2), whose draw has fewer outs than Enduring Vitality's (Pia also
    finds Vitality); tp-b9 took the first slot, Enduring Vitality at X = 3."""
    row = ROWS["a8d6-121"]
    a = _agent(row)
    d = a.decide(_req(row))
    assert d.params.get("choice") == _legal(row, "Chord of Calling", "cast"), d.rationale
    assert d.params.get("mana_plan"), d.params
    assert "Chord of Calling for Shang-Chi, Master of Kung Fu (X=2)" in d.rationale, d.rationale
    dev = _plan(d)["develop"]
    assert dev["line"] == "squirrel_vitality_shangchi", dev
    assert dev["missing"] == ["Enduring Vitality", "Shang-Chi, Master of Kung Fu"], dev
    row = ROWS["a8d6-126"]
    assert row["decision"] == {"amount": 5}
    d = a.decide(_req(row, seq=6))
    assert d.params == {"amount": 2}, d.rationale


def test_tutor_prompt_takes_the_missing_piece_and_sylvan_scrying_goes_for_cradle():
    """1fea seat 3 row 232 (Invasion of Ikoria's 'Select up to one non-Human creature card ...'): the nearest line's
    missing piece, Enduring Vitality, picked by the planner. 4911 seat 3 row 85: Talon Gates on the battlefield,
    Oboro and Gaea's Cradle missing, Sylvan Scrying in hand; the recorded pilot played a land first and never
    searched. The planner casts Sylvan Scrying for Gaea's Cradle (the land drop still free to play it)."""
    row = ROWS["1fea-232"]
    d = _agent(row).decide(_req(row))
    assert d.params == {"choice": _legal(row, "Enduring Vitality")}, d.rationale
    assert "rog lines: squirrel_vitality_shangchi is missing Enduring Vitality" in d.rationale, d.rationale

    row = ROWS["4911-85"]
    assert row["decision"]["choice"] != _legal(row, "Sylvan Scrying", "cast")
    d = _agent(row).decide(_req(row))
    assert d.params.get("choice") == _legal(row, "Sylvan Scrying", "cast"), d.rationale
    assert "Sylvan Scrying for Gaea's Cradle" in d.rationale, d.rationale


# ---- X-cost tutors (F-079) ----------------------------------------------------------------------------------------------

def test_x_tutor_casts_carry_an_explicit_payment_and_a_payable_x():
    """ca4a seat 2 rows 81-82: the reference cast Chord of Calling and announced X = 4 ('mana 7'), counting
    Shang-Chi's creature-only mana; the engine rolled the cast back. 93e0 seat 3 rows 268-269: Finale of Devastation
    X = 11 'from exact mana (13 available)' counted Mox Diamond, switched off by an opponent's Collector Ouphe;
    rolled back. Now the cast carries an explicit mana_plan without those sources and the X it pays is announced.

    M2 (round 9 fresh-08): Finale at X >= 10 is no longer exempt from the finisher veto unless a payment that leaves
    the attackers kills. 93e0 row 268 (X = 10 against 19 and 32 life, seven blockers, seven attackers for nine needed)
    does not: Finale is kept for the finish, and the payment check runs with the veto off (rog_finale_veto = 0)."""
    row = ROWS["93e0-268"]
    d = _agent(row, INTERACTIVE).decide(_req(row))
    assert "tutor Finale of Devastation X=3 -> Spellseeker [set-up for squirrel_vitality_shangchi" in d.rationale, d.rationale
    a = _agent(row, INTERACTIVE)
    a.config.params["rog_setup"] = 0          # without the set-up search (Finale X = 3 starts an engine) the veto decides
    d = a.decide(_req(row))
    assert d.params.get("choice") != _legal(row, "Finale of Devastation", "cast"), d.rationale
    for cast, amount, old_x, card, bad in (("ca4a-81", "ca4a-82", 4, "Chord of Calling", ("Shang-Chi, Master of Kung Fu", "Mox Amber")),
                                           ("93e0-268", "93e0-269", 11, "Finale of Devastation", ("Mox Diamond", "Shang-Chi, Master of Kung Fu"))):
        row = ROWS[cast]
        a = _agent(row, INTERACTIVE)
        if card == "Finale of Devastation":
            a.config.params["rog_finale_veto"] = 0
            a.config.params["rog_setup"] = 0
        d = a.decide(_req(row))
        assert d.params.get("choice") == _legal(row, card, "cast"), d.rationale
        plan = d.params.get("mana_plan", "")
        mine = _mine(row)
        assert plan and not any(e.split(":")[0] == mine[n] for e in plan.split(",") for n in bad if n in mine), plan
        x = _plan(d)["x_cast"]
        row2 = ROWS[amount]
        assert row2["decision"] == {"amount": old_x}
        d2 = a.decide(_req(row2, seq=2))
        assert 0 < d2.params["amount"] < old_x, d2.rationale
        assert f"X={d2.params['amount']}" in x, x
    assert d2.params["amount"] == 10          # Finale: twelve usable mana (Gaea's Cradle 7), {G}{G} + X


def test_a_rolled_back_x_tutor_is_retried_once_with_a_fresh_payment(monkeypatch):
    """The retry path: an X tutor of ours whose X was announced and that is back in hand on the same turn is cast
    again once with an explicit payment, never twice. a8d6 row 121's Chord stands in for the rolled-back cast."""
    row = ROWS["a8d6-121"]
    a = _agent(row)
    a.decide(_req(row))
    a.decide(_req(ROWS["a8d6-126"], seq=6))               # X announced
    mem = a.memory.__dict__[rog.MEM]
    assert mem["xcast"]["announced"] and mem["xcast"]["tries"] == 1
    d = a.decide(_req(row, seq=7))                         # Chord back in hand, same turn
    assert d.params.get("choice") == _legal(row, "Chord of Calling", "cast"), d.rationale
    assert "retry Chord of Calling X=2" in d.rationale and d.params.get("mana_plan"), d.rationale
    a.decide(_req(ROWS["a8d6-126"], seq=8))
    d = a.decide(_req(row, seq=9))
    assert "retry" not in d.rationale and "Chord of Calling for" not in d.rationale, d.rationale
    assert any("rolled back twice" in x for x in a.memory.__dict__[rog.MEM]["log"])
