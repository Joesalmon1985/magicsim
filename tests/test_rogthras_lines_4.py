"""RogThras lines, round 7 review (I-001 / F-119: the planner flips its target line, holds lines no tutor reaches,
leaves tutors uncast, and an assembled Gaea's Cradle loop that nets 0 gets no step to add creatures).

Every row is a real decision cut from runs/tr-r07-gf-*/ (tests/fixtures/rogthras-lines-4.json; each row carries its
`source` and the recorded `plan`). Each test states what the recorded pilot (build tp-b8) did and what the planner
does now on the same row. Design: docs/cedh/training/ROGTHRAS-LINES.md, 'Round 7 (tr-r07)'.
"""
import json
from pathlib import Path

from commander_lab.agents.csi import rogthras as rog
from tests.test_rogthras_lines import GOLDFISH, _agent, _legal, _plan, _req

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/rogthras-lines-4.json").read_text(encoding="utf-8"))


def _recorded(key):
    return (json.loads(ROWS[key]["plan"] or "{}").get("rog_lines") or {}).get("develop") or {}


def _name(row, d):
    c = next((c for c in row["legal"]["choices"] if c.get("id") == str(d.params.get("choice"))), None)
    return c.get("name") if c else None


def _decide(key, agent=None, seq=1):
    row = ROWS[key]
    a = agent or _agent(row, GOLDFISH)
    return row, a.decide(_req(row, seq=seq)), a


# ---- the commitment survives the turn ----------------------------------------------------------------------------------------

def test_the_target_line_is_kept_across_turns():
    """1264 seat 1 (gf-seen-single): the recorded target went squirrel_vitality_shangchi (T1 row 3) ->
    witness_snap_cradle (T2 row 30) -> squirrel (T3): the turn's memory, target included, was cleared at each turn
    change, so every turn chose afresh. Now the same agent fed T1's row and then T2's keeps T1's line."""
    assert _recorded("1264-3")["line"] != _recorded("1264-30")["line"]
    row, d1, a = _decide("1264-3")
    first = _plan(d1)["develop"]["line"]
    row, d2, _ = _decide("1264-30", agent=a, seq=30)
    dev = _plan(d2)["develop"]
    assert dev["line"] == first, dev
    assert dev["commit"].startswith("held"), dev


def test_the_commitment_is_left_for_a_line_clearly_nearer(monkeypatch):
    """dff9 seat 0 row 247 (T7): with the Oboro line committed (missing Talon Gates, which no tutor in hand finds),
    the Squirrel line has every piece within reach (Squirrel Girl in hand and castable, Nature's Rhythm for
    Shang-Chi, Pia for Enduring Vitality). The commitment moves by the margin rule and the record says why."""
    monkeypatch.setenv("COMMANDER_LAB_PARAMS", "rog_setup=0")      # the development order alone: rog_setup wins from here
    row = ROWS["dff9-247"]
    a = _agent(row, GOLDFISH)
    a.memory.__dict__[rog.MEM] = {"key": [row["turn"] - 1, row["active_player"]], "target": "oboro_talon_cradle"}
    d = a.decide(_req(row))
    dev = _plan(d)["develop"]
    assert dev["line"] == "squirrel_vitality_shangchi", dev
    assert dev["commit"].startswith("switched from oboro_talon_cradle"), dev


# ---- ranking by reach, not by count ---------------------------------------------------------------------------------------------

def test_reachable_line_over_a_line_whose_piece_no_tutor_finds(monkeypatch):
    """dff9 seat 0 row 247: the recorded pilot cast Nature's Rhythm X=3 for Eternal Witness 'towards
    witness_snap_cradle (missing Eternal Witness, Snap)' with Snap in no tutor's reach, and left Squirrel Girl
    (castable) in hand. Now the Squirrel line is the target and Squirrel Girl is cast."""
    monkeypatch.setenv("COMMANDER_LAB_PARAMS", "rog_setup=0")      # the development order alone: rog_setup wins from here
    assert _recorded("dff9-247")["next"] == "tutor Nature's Rhythm -> Eternal Witness"
    row, d, _ = _decide("dff9-247")
    assert _name(row, d) == "The Unbeatable Squirrel Girl", d.rationale
    dev = _plan(d)["develop"]
    assert dev["line"] == "squirrel_vitality_shangchi" and dev["next"] == "cast The Unbeatable Squirrel Girl", dev


# ---- the assembled Cradle loop short of creatures -------------------------------------------------------------------------------

def test_an_assembled_cradle_loop_short_of_creatures_stays_the_target(monkeypatch):
    """a374 RogThras1 rows 56/58 (Oboro + Talon + Cradle with 2-3 creatures: 'an iteration nets -3'), e90e RogThras1
    row 216 (the same loop after Nature's Rhythm found Oboro, 4 creatures), c548 RogThras1 row 190 (Witness + Snap +
    Cradle with 4 creatures, 'nets 0'): the recorded planner switched to another line every time. Now the assembled
    line stays the target and the record says how many creatures it is short."""
    monkeypatch.setenv("COMMANDER_LAB_PARAMS", "rog_setup=0")      # the development order alone
    for key, line in (("a374-56", "oboro_talon_cradle"), ("a374-58", "oboro_talon_cradle"),
                      ("e90e-216", "oboro_talon_cradle"), ("c548-190", "witness_snap_cradle")):
        assert _recorded(key)["line"] != line, key
        row, d, _ = _decide(key)
        dev = _plan(d)["develop"]
        assert dev["line"] == line and dev["missing"] == [] and dev["creatures_short"] >= 1, (key, dev)


def test_a_creature_is_the_step_for_a_loop_short_of_creatures():
    """a374 RogThras1 row 56: the recorded planner cast Shang-Chi as 'mana for the line' towards witness_snap_cradle
    (missing Eternal Witness, which nothing reached). Now Shang-Chi is cast as a body for the assembled Oboro loop."""
    assert _recorded("a374-56")["line"] == "witness_snap_cradle"
    row, d, _ = _decide("a374-56")
    assert _name(row, d) == "Shang-Chi, Master of Kung Fu", d.rationale
    assert "a creature for Gaea's Cradle" in d.rationale
    assert _plan(d)["develop"]["next"] == "body Shang-Chi, Master of Kung Fu"


def test_body_actions_leave_out_creatures_that_do_not_stay_ours(monkeypatch):
    """e90e RogThras1 row 216: Gilded Drake (exchanges control as it enters, an interaction card in goldfish) is
    the only creature in hand: no body step; the loop's line still holds."""
    monkeypatch.setenv("COMMANDER_LAB_PARAMS", "rog_setup=0")      # the development order alone
    row = ROWS["e90e-216"]
    d = _agent(row, GOLDFISH).decide(_req(row))
    assert _plan(d)["develop"]["next"] != "body Gilded Drake"


# ---- the turn's mana goes to a line -----------------------------------------------------------------------------------------------

def test_a_tutor_that_finds_a_tutor_is_a_step_of_the_committed_line():
    """77b9 RogThras1 row 168 (T5): the Squirrel line misses only Shang-Chi (Human: Invasion of Ikoria cannot find
    it, no other tutor in hand); the recorded pilot cast Thrasios with Invasion of Ikoria castable and left it for
    two more turns. Invasion of Ikoria finds Formidable Speaker, which finds Shang-Chi (round 11, cause I); before that
    step existed it was cast for the Oboro line's Oboro Breezecaller."""
    assert not _recorded("77b9-168")["next"].startswith("tutor Invasion of Ikoria")
    row, d, _ = _decide("77b9-168")
    assert _name(row, d) == "Invasion of Ikoria", d.rationale
    dev = _plan(d)["develop"]
    assert dev["line"] == "squirrel_vitality_shangchi" and "side" not in dev, dev
    assert dev["next"] == "tutor Invasion of Ikoria -> Formidable Speaker"


def test_the_dig_comes_before_casts_that_serve_no_line_when_every_missing_piece_is_a_draw(monkeypatch):
    """1264 seat 1 row 100 (T4): the Squirrel line misses pieces no tutor in hand finds; the recorded pilot cast
    Mockingbird (serves no line). Now Thrasios digs. Cloud of Faeries comes before the dig since round 13: the two lands it
    untaps pay for it, so the four mana of the dig are still there."""
    row = ROWS["1264-100"]
    assert row["decision"]["choice"] == _legal(row, "Mockingbird")
    row, d, _ = _decide("1264-100")
    assert _name(row, d) == "Cloud of Faeries" and "0 more than it costs" in d.rationale, d.rationale
    monkeypatch.setattr(rog, "untap_body", lambda b: None)
    row, d, _ = _decide("1264-100")
    assert _name(row, d) == "Thrasios, Triton Hero", d.rationale
    dev = _plan(d)["develop"]
    assert dev["next"] == "Thrasios draw" and set(dev["unreachable"]) == set(dev["missing"]), dev


# ---- the estimate itself ------------------------------------------------------------------------------------------------------------

def test_one_tutor_serves_one_slot_and_the_cheapest_assignment_wins():
    """_assign: a tutor that could serve two slots is given to the one it serves directly (cost 1) rather than by a
    chain (cost 2), and the other slot is a draw."""
    opts = {"Eternal Witness": [(2.0, "Spellseeker", "chain", 0)], "Snap": [(1.0, "Spellseeker", "direct", 0)]}
    picks = rog._assign(opts)
    assert picks == {"Snap": (1.0, "Spellseeker", "direct", 0)}


# ---- a tie within the margin: reachable over draw-blocked, table priority over hysteresis (tr-r07rp c548) -----------------

def _primed(key, target):
    row = ROWS[key]
    a = _agent(row, GOLDFISH)
    a.memory.__dict__[rog.MEM] = {"key": [row["turn"] - 1, row["active_player"]], "target": target}
    return row, a


def test_a_tie_on_the_same_draw_goes_to_the_table_priority(monkeypatch):
    """c548 seat 2 row 103 (T4; gf-seen-dup-RogThras+Sisay, the recorded game RogThras2 won on its turn 9 through the
    Witness line). At 4a38b11 the replay of this seed had held oboro_talon_cradle since T1. Witness and Oboro lines
    both estimated 6.0, each missing its creature (Formidable Speaker in hand finds either) and Gaea's Cradle, which
    no tutor in hand reaches. The hold kept oboro, Speaker fetched Oboro, Cradle never came and Sisay2 won on its turn
    10. Now, both lines waiting on the same draw, the table's priority (witness 3 over oboro 2) decides."""
    monkeypatch.setenv("COMMANDER_LAB_PARAMS", "rog_setup=0")      # the development order alone
    row, a = _primed("c548-103", "oboro_talon_cradle")
    row = json.loads(json.dumps(row))           # without Badgermole Cub's mana (counted since tr-r10) the two lines tie
    for p in next(p for p in row["observation"]["board"] if p.get("is_you"))["battlefield"]:
        p["rules"] = [r for r in p.get("rules") or [] if "tap a creature for mana" not in r]
    dev = _plan(a.decide(_req(row, seq=103)))["develop"]
    assert dev["line"] == "witness_snap_cradle", dev
    assert dev["commit"].startswith("switched from oboro_talon_cradle"), dev
    assert "both wait on Gaea's Cradle" in dev["commit"], dev
    assert dev["next"] == "tutor Formidable Speaker -> Eternal Witness", dev


def test_formidable_speaker_follows_the_tie_rule():
    """c548 seat 2 row 109: Formidable Speaker's search, with the committed line still oboro_talon_cradle in memory
    (the replay at 4a38b11 took Oboro Breezecaller here; the recorded game took Eternal Witness). The search scores
    each offer by the line the planner would develop afterwards, starting from the line it develops now."""
    row, a = _primed("c548-109", "oboro_talon_cradle")
    d = a.decide(_req(row, seq=109))
    assert _name(row, d) == "Eternal Witness", d.rationale


def _dist(line, eta, unreachable, priority):
    return rog.Distance(line=line, missing=list(unreachable) or ["x"], have=[], actions=[], score=(eta, -priority),
                        eta=eta, unreachable=list(unreachable))


def test_no_first_commitment_to_a_draw_blocked_line_beside_a_reachable_one(monkeypatch):
    """The first commitment: a line blocked on a draw-only piece is not chosen while a line within the margin has
    every missing piece reachable by a tutor in hand; nor is a committed line held against one."""
    ds = [_dist("oboro_talon_cradle", 6.0, ["Gaea's Cradle"], 2), _dist("squirrel_vitality_shangchi", 6.5, [], 4),
          _dist("witness_snap_cradle", 9.0, [], 3)]
    monkeypatch.setattr(rog, "distances", lambda b, offered=True: ds)
    t = rog.target_line(None, "")
    assert t.line == "squirrel_vitality_shangchi", t.why
    assert t.why.startswith("committed"), t.why
    t = rog.target_line(None, "oboro_talon_cradle")
    assert t.line == "squirrel_vitality_shangchi", t.why
    assert "blocked on a draw" in t.why, t.why
    # outside the margin the nearer line still wins, blocked or not
    ds[1] = _dist("squirrel_vitality_shangchi", 7.5, [], 4)
    assert rog.target_line(None, "").line == "oboro_talon_cradle"


def test_a_line_assembled_this_turn_beats_the_margin(monkeypatch):
    """69d3 seat 1 row 162 (gf-seen-single g06, T5; the recorded tp-b8 game cast Samut, Hazoret's Champion here,
    then Formidable Speaker for Squirrel Girl, and won on its turn 6). Enduring Vitality is in play, Samut in hand
    fills Shang-Chi's slot and Speaker finds Squirrel Girl: the Squirrel line is assembled this turn (estimate 1.5).
    The c848047 replay held witness_snap_cradle (missing Snap, a draw; estimate 2.0, inside the margin), cast Speaker
    as a side tutor, discarded Samut to it and lost. A line that every missing piece can reach now, within this
    turn's mana, beats the hysteresis."""
    monkeypatch.setenv("COMMANDER_LAB_PARAMS", "rog_setup=0")      # the development order alone: rog_setup wins from here
    row, a = _primed("69d3-162", "witness_snap_cradle")
    d = a.decide(_req(row, seq=162))
    dev = _plan(d)["develop"]
    assert dev["line"] == "squirrel_vitality_shangchi", dev
    assert "assembled this turn" in dev["commit"], dev
    assert _name(row, d) == "Samut, Hazoret's Champion", d.rationale
