"""RogThras lines, round 6 review (tr-r06 RogThras-gf verdicts T1-T5).

Every row is a real decision cut from runs/tr-r06-gf-*/ (tests/fixtures/rogthras-lines-3.json; each row carries its
`source`). Each test states what the recorded pilot did and what the planner does now on the same row.
"""
import json
from pathlib import Path

from tests.test_rogthras_lines import GOLDFISH, _agent, _legal, _mine, _plan, _req

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/rogthras-lines-3.json").read_text(encoding="utf-8"))


def _decide(key, agent=None, seq=1):
    row = ROWS[key]
    a = agent or _agent(row, GOLDFISH)
    return row, a.decide(_req(row, seq=seq)), a


def _name(row, d):
    c = next((c for c in row["legal"]["choices"] if c.get("id") == str(d.params.get("choice"))), None)
    return c.get("name") if c else None


# ---- T1: a development direction every turn ---------------------------------------------------------------------------------

def test_t1_a_castable_land_tutor_is_cast_for_the_target_line_instead_of_held():
    """8680 seat 0 rows 29 (T2: a Thrasios activation) and 50 (T3: Elvish Spirit Guide cast as a body) with Sylvan
    Scrying castable in hand: 'no line this turn'. Now Sylvan Scrying for Gaea's Cradle, and rog_lines names the
    target line, its missing pieces, the next step and the turns left."""
    for key in ("8680-29", "8680-50"):
        row, d, _ = _decide(key)
        assert row["decision"]["choice"] != _legal(row, "Sylvan Scrying"), key
        assert d.params["choice"] == _legal(row, "Sylvan Scrying"), (key, d.rationale)
        dev = _plan(d)["develop"]
        assert dev["line"] == "witness_snap_cradle" and "Gaea's Cradle" in dev["missing"]
        assert dev["next"] == "tutor Sylvan Scrying -> Gaea's Cradle" and dev["turns"] == 2


def test_t1_spare_mana_becomes_a_thrasios_draw_when_nothing_else_is_castable():
    """d1aa seat 1 row 104 (T4): the main phase passed with Thrasios on the battlefield and four mana open, no line
    piece or tutor in hand. Now Thrasios digs."""
    row, d, _ = _decide("d1aa-104")
    assert row["decision"] == {"choice": "no"}
    assert _name(row, d) == "Thrasios, Triton Hero", d.rationale
    assert _plan(d)["develop"]["next"] == "Thrasios draw"


def test_t1_t5_the_land_drop_is_the_coloured_source_the_hand_needs():
    """f8c6 seat 0 row 45 (T2): Deserted Temple (colourless) over Breeding Pool. 9480 seat 1 row 12 (T1): Gaea's
    Cradle is a line piece but makes nothing with no creature; it is not the land drop then."""
    row, d, _ = _decide("f8c6-45")
    assert _name(row, d) == "Breeding Pool", d.rationale
    assert row["decision"]["choice"] == _legal(row, "Deserted Temple")
    row, d, _ = _decide("9480-12")
    assert _name(row, d) != "Gaea's Cradle", d.rationale


# ---- T2: Green Sun's Zenith's X --------------------------------------------------------------------------------------------

def test_t2_green_suns_zenith_is_paid_and_announced_at_squirrel_girls_mana_value():
    """c30d RogThras1 rows 107-108: Green Sun's Zenith cast for Squirrel Girl, X announced 3 ('no piece of a line'):
    the payment left Mox Amber out although Thrasios and Kinnan, Bonder Prodigy (coloured legends) were on the
    battlefield, so Squirrel Girl (mana value 4) was out of range and Enduring Vitality was taken (row 112). Now the
    planner casts it for Squirrel Girl with a five-source payment that includes Mox Amber, and announces X = 4."""
    row, d, a = _decide("c30d-107")
    assert _name(row, d) == "Green Sun's Zenith"
    assert _mine(row)["Mox Amber"] in d.params["mana_plan"].split(",")
    assert len(d.params["mana_plan"].split(",")) == 5 and "for The Unbeatable Squirrel Girl (X=4)" in d.rationale
    row2, d2, _ = _decide("c30d-108", agent=a, seq=2)
    assert row2["decision"] == {"amount": 3}
    assert d2.params == {"amount": 4}, d2.rationale


# ---- T3: the executor keeps what the finish needs ---------------------------------------------------------------------------

def test_t3_no_thrasios_dig_or_army_win_from_mana_the_squirrels_need():
    """f2f4 seat 1 row 154: a Thrasios dig on '-2 mana an iteration' tapped Squirrel Girl's mana; row 166 then
    announced 'wins this turn' (Samut) with nothing untapped and abandoned two rows later. Now row 154 activates
    Squirrel Girl first (the Squirrels grow the mana), and at row 166 the simulation finds no win."""
    row, d, _ = _decide("f2f4-154")
    assert row["decision"]["choice"] == _legal(row, "Thrasios, Triton Hero")
    assert _name(row, d) == "The Unbeatable Squirrel Girl", d.rationale
    row, d, _ = _decide("f2f4-166")
    assert row["decision"]["choice"] == _legal(row, "Samut, Hazoret's Champion")
    assert not _plan(d)["plan"].startswith("wins this turn"), _plan(d)
    assert _name(row, d) != "Samut, Hazoret's Champion"


# ---- T4: Spellseeker and Gamble ---------------------------------------------------------------------------------------------

def test_t4_spellseeker_takes_the_tutor_for_the_unreachable_piece_not_snap():
    """Spellseeker took Snap in c30d RogThras1 row 128 (the Squirrel line missed Squirrel Girl and Shang-Chi), 65ff
    seat 2 row 41 and 1704 seat 2 row 92 (the Oboro line missed Gaea's Cradle, no land tutor in hand). Now Green
    Sun's Zenith and Crop Rotation."""
    for key, want in (("c30d-128", "Green Sun's Zenith"), ("65ff-41", "Crop Rotation"), ("1704-92", "Crop Rotation")):
        row, d, _ = _decide(key)
        assert _name(row, d) == want, (key, d.rationale)
        assert next(c["name"] for c in row["legal"]["choices"] if c["id"] == row["decision"]["choice"]) == "Snap"


def test_t4_the_lines_own_land_goes_down_before_gamble():
    """4705 seat 2 row 42 (T2): City of Brass took the land drop 'first, so Gamble's discard cannot take it', Talon
    Gates stayed in hand, and Gamble's random discard took the Oboro it found (rows 43-46). Now Talon Gates is the
    land drop before Gamble."""
    row, d, _ = _decide("4705-42")
    assert row["decision"]["choice"] == _legal(row, "City of Brass")
    assert _name(row, d) == "Talon Gates of Madara", d.rationale
