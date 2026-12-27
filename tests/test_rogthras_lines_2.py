"""RogThras lines, round 4 review (tr-r04 RogThras-gf / RogThras-ia verdicts R1-R8).

Every row is a real decision cut from runs/tr-r04-*/ (tests/fixtures/rogthras-lines-2.json; each row carries its
`source`). Each test states what the recorded pilot did and what the planner does now on the same row.
"""
import copy
import json
from pathlib import Path

from tests.test_rogthras_lines import GOLDFISH, INTERACTIVE, _agent, _legal, _mine, _plan, _req

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/rogthras-lines-2.json").read_text(encoding="utf-8"))


def _decide(key):
    row = ROWS[key]
    return row, _agent(row, INTERACTIVE if "-ia-" in row["source"] else GOLDFISH).decide(_req(row))


def _entries(d):
    return [e.split(":")[0] for e in (d.params.get("mana_plan") or "").split(",") if e]


# ---- R1: Oboro + Talon Gates + Gaea's Cradle ------------------------------------------------------------------------------

def test_r1_oboro_taps_talon_gates_for_its_colourless_before_returning_it():
    """77bb RogThras1 row 189 (T5): the dig loop spent the pool on Thrasios with Talon Gates untapped on the
    battlefield, and abandoned three rows later ('Oboro's {2} cannot be paid'). Talon's '{T}: Add {C}' was never in
    the payer (a land with a filter ability besides its plain one is left out of competitive.mana._taps whole). Now
    the next step is Oboro, paid with Talon's {C} plus one floating, and the rest of the pool is kept for the
    Talon {4} that follows."""
    row, d = _decide("77bb-189")
    talon = _mine(row)["Talon Gates of Madara"]
    assert row["decision"]["choice"] == _legal(row, "Thrasios, Triton Hero")
    assert d.params["choice"] == _legal(row, "Oboro Breezecaller"), d.rationale
    assert talon in _entries(d), d.params


def test_r1_oboro_taps_an_untapped_cradle_rather_than_wasting_the_untap():
    """6076 seat 3 rows 544 and 552 (T4): Oboro was paid from the pool ('GREEN') while Talon Gates (and at row 552
    Gaea's Cradle) stood untapped, so Oboro untapped an untapped Cradle and the loop made no progress (abandoned at
    row 643, 'no progress in 24 steps'). Now Talon's {C} pays, and an untapped Cradle is tapped in the same payment."""
    row = ROWS["6076-544"]
    a = _agent(row, INTERACTIVE)
    d = a.decide(_req(row))
    mine = _mine(row)
    assert row["decision"]["mana_plan"] == "GREEN"
    # wip/rog-routes (interactive, Kinnan's rule): Veil of Summer, in hand, is cast first as the kill's protection,
    # and the verified kill (Finale) is preceded by the draw-the-deck dig, whose first draw the floating pool pays.
    # With the dig switched off (rog_draw_deck = 0) the same agent's next decision is the loop's Oboro step
    assert d.params["choice"] == _legal(row, "Veil of Summer"), d.rationale
    a.config.params["rog_draw_deck"] = 0
    d = a.decide(_req(row, seq=2))
    assert d.params["choice"] == _legal(row, "Oboro Breezecaller"), d.rationale
    assert mine["Talon Gates of Madara"] in _entries(d), d.params
    row = ROWS["6076-552"]
    a = _agent(row, INTERACTIVE)
    a.config.params.update(rog_protect=0, rog_draw_deck=0)     # Veil of Summer and the dig first (as at row 544)
    d = a.decide(_req(row))
    assert row["decision"]["mana_plan"] == "GREEN"
    # Talon's {C} pays the whole {1}, and the engine leaves an entry it does not need: Cradle is tapped by itself first
    # (bench rp08)
    assert d.params["choice"] == "mana:" + mine["Gaea's Cradle"], d.params


# ---- R2: Finale of Devastation is the finisher ------------------------------------------------------------------------------

def test_r2_finale_is_not_spent_as_a_small_development_tutor():
    """The reference cast Finale of Devastation at X = 1 (5b36 seat 2 row 105), X = 3 (6ae9 seat 0 row 245, 8a16
    seat 1 row 121) and X = 4 (45b7 seat 3 row 255) for Squirrel Girl or a lesser piece. Now a level-2 veto keeps
    Finale unless the planner chose it (the last missing creature of the nearest line, no other tutor) or X >= 10
    is payable."""
    for key in ("5b36-105", "6ae9-245", "8a16-121", "45b7-255"):
        row, d = _decide(key)
        finale = _legal(row, "Finale of Devastation", "cast")
        assert row["decision"]["choice"] == finale, key
        assert d.params.get("choice") != finale, (key, d.rationale)


# ---- R3: an X tutor's payment and Springleaf Drum -----------------------------------------------------------------------------

def test_r3_springleaf_drum_is_not_paid_with_every_creature_already_tapped_for_mana():
    """b074 RogThras1 rows 115 and 153: Nature's Rhythm's plan tapped every creature through Cryptolith Rite and also
    Springleaf Drum, whose cost taps an untapped creature: none was left, and the cast was cancelled after its X
    (rows 116-117, 154-155). Now Drum is left out when no creature is free for its cost; Talon Gates' {C} pays."""
    for key in ("b074-115", "b074-153"):
        row, d = _decide(key)
        mine = _mine(row)
        assert mine["Springleaf Drum"] in row["decision"]["mana_plan"].split(",")
        assert d.params["choice"] == _legal(row, "Nature's Rhythm"), d.rationale
        creatures = {"Rograkh, Son of Rohgahh", "Eternal Witness", "Thrasios, Triton Hero"}
        tapped = sum(1 for n in creatures if mine.get(n) in _entries(d))
        if mine["Springleaf Drum"] in _entries(d):          # Squirrel Girl at X=4 needs it (row 153): a creature stays free for it
            assert tapped < sum(1 for n in creatures if n in mine), d.params
        else:
            assert len(_entries(d)) == len(row["decision"]["mana_plan"].split(",")), d.params


# ---- R4: opposing lock pieces -------------------------------------------------------------------------------------------------

def test_r4_deafening_silence_stops_the_witness_loop_from_being_planned():
    """e665 RogThras1 row 328 (abandoned 'Snap is not offered': Sisay1's Deafening Silence) and row 696 (the plan
    played a land 'first' for the Witness loop, cast one Snap at row 710 and stalled). Now the Witness line is not
    ready under Deafening Silence; with no Boseiju or Cyclonic Rift in hand the planner does not drive a loop."""
    for key in ("e665-328", "e665-696"):
        row, d = _decide(key)
        rec = _plan(d)
        if "next turn: oboro_talon_cradle" in rec.get("text", ""):
            # since round 13: Vibrance finds Minamo, which untaps Gaea's Cradle, and Oboro's loop (abilities only) runs next turn;
            # Snap is the one noncreature spell of this turn
            this = rec["text"].split("[next turn")[0]
            assert this.count("snap Snap") == 1 and not any(n in this for n in ("tutor Chord", "tutor Finale", "tutor Sylvan")), rec
        else:
            assert "Deafening Silence" in rec.get("plan", ""), rec
        assert "abandoned" not in rec and not rec.get("line"), rec
    assert ROWS["e665-696"]["decision"]["choice"] == _legal(ROWS["e665-696"], "Sokenzan, Crucible of Defiance")


# ---- R5, R6: Gamble ----------------------------------------------------------------------------------------------------------

def test_r6_gamble_waits_for_the_line_pieces_it_could_discard(monkeypatch):
    """b5cf RogThras1 row 257: Gamble for Eternal Witness with Samut, Hazoret's Champion in hand; Samut was
    discarded. Now Samut is cast first (Gamble's {R} and Witness stay payable). 0a8b seat 2 row 19 (T1, land drop
    used): Gamble for Oboro with Talon Gates in hand; Talon was discarded. Now Gamble waits for the land drop.
    R5: the plan no longer says 'no finisher' with Finale in hand; Squirrel Girl is a dig target for Finale."""
    monkeypatch.setenv("COMMANDER_LAB_PARAMS", "rog_setup=0")      # the development order alone: rog_setup wins from here
    row, d = _decide("b5cf-257")
    assert row["decision"]["choice"] == _legal(row, "Gamble")
    # tp-b8 development order: free Rograkh first (the record shows it castable from the command zone), then Samut
    assert d.params["choice"] == _legal(row, "Rograkh, Son of Rohgahh"), d.rationale
    row2 = copy.deepcopy(row)
    row2["legal"]["choices"] = [c for c in row2["legal"]["choices"] if c.get("name") != "Rograkh, Son of Rohgahh"]
    d = _agent(row2).decide(_req(row2))
    assert d.params["choice"] == _legal(row, "Samut, Hazoret's Champion"), d.rationale
    row, d = _decide("0a8b-19")
    assert row["decision"]["choice"] == _legal(row, "Gamble")
    assert d.params.get("choice") != _legal(row, "Gamble"), d.rationale
    row2 = copy.deepcopy(row)
    row2["legal"]["choices"] = [c for c in row2["legal"]["choices"] if c.get("name") != "Rograkh, Son of Rohgahh"]
    d = _agent(row2).decide(_req(row2))
    assert d.params.get("choice") != _legal(row, "Gamble"), d.rationale
    assert "Talon Gates of Madara" in _plan(d)["develop"]["gamble_held"]


# ---- R7: mana outside the line ------------------------------------------------------------------------------------------------

def test_r7_ragavan_is_hard_cast_not_dashed():
    """06ff RogThras1 row 88 and b5cf RogThras1 row 261: Ragavan dashed for {1}{R} ('free alternative'), back to
    hand each end step. Now the plain {R} cast is chosen unless the line's finisher is an attack this turn."""
    for key in ("06ff-88", "b5cf-261"):
        row, d = _decide(key)
        assert row["decision"] == {"choice": "0"}
        assert "Dash" in row["legal"]["choices"][0]["description"]
        assert d.params == {"choice": "1"}, d.rationale


# ---- R8: the land drop ------------------------------------------------------------------------------------------------------

def test_r8_an_untapped_land_over_a_tapped_one_when_a_spell_wants_the_mana():
    """06ff RogThras1 row 3 (T1): Shifting Woodland (enters tapped without a Forest) with Deserted Temple and Sol
    Ring in hand. Woodland first casts Sol Ring and Birds of Paradise on turn 2; Temple first casts Sol Ring now, has no
    green on turn 2 and Birds on turn 3 (land_choice.py). Without a green one-drop it is Deserted Temple."""
    row, d = _decide("06ff-3")
    assert row["decision"]["choice"] == _legal(row, "Shifting Woodland")
    assert d.params["choice"] == _legal(row, "Shifting Woodland"), d.rationale
    row = copy.deepcopy(ROWS["06ff-3"])
    for q in row["observation"]["board"]:
        if q.get("is_you"):
            q["hand"] = [h for h in q["hand"] if h["name"] != "Birds of Paradise"]
    d = _agent(row).decide(_req(row))
    assert d.params["choice"] == _legal(row, "Deserted Temple"), d.rationale
