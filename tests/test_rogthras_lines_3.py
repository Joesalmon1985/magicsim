"""RogThras lines, round 6 review (tr-r06 RogThras-gf verdicts T1-T5).

Every row is a real decision cut from runs/tr-r06-gf-*/ (tests/fixtures/rogthras-lines-3.json; each row carries its
`source`). Each test states what the recorded pilot did and what the planner does now on the same row.
"""
import copy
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

def test_t1_a_castable_land_tutor_is_cast_for_the_target_line_instead_of_held(monkeypatch):
    """8680 seat 0 rows 29 (T2: a Thrasios activation) and 50 (T3: Elvish Spirit Guide cast as a body) with Sylvan
    Scrying castable in hand: 'no line this turn'. Now Sylvan Scrying is cast, and rog_lines names the target line,
    its missing pieces, the next step and the estimate. (tp-b8 aimed it at Gaea's Cradle for the Witness line; since
    the I-001 estimate the three lines are within a point of each other here (each has one piece only a draw finds):
    row 29 commits to the Squirrel line, which has nothing payable, and Sylvan Scrying is the side step for Talon
    Gates; row 50 commits to the Oboro line and Sylvan Scrying finds Talon Gates for it.)"""
    monkeypatch.setenv("COMMANDER_LAB_PARAMS", "rog_setup=0")      # the development order alone
    for key in ("8680-29", "8680-50"):
        row, d, _ = _decide(key)
        assert row["decision"]["choice"] != _legal(row, "Sylvan Scrying"), key
        assert d.params["choice"] == _legal(row, "Sylvan Scrying"), (key, d.rationale)
        dev = _plan(d)["develop"]
        assert dev["line"] and dev["missing"] and "eta" in dev and dev["commit"], dev
        assert dev["next"].startswith(("tutor Sylvan Scrying -> ", "side tutor Sylvan Scrying -> ")), dev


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

def test_t2_green_suns_zenith_is_paid_and_announced_at_squirrel_girls_mana_value(monkeypatch):
    """c30d RogThras1 rows 107-108: Green Sun's Zenith cast for Squirrel Girl, X announced 3 ('no piece of a line'):
    the payment left Mox Amber out although Thrasios and Kinnan, Bonder Prodigy (coloured legends) were on the
    battlefield, so Squirrel Girl (mana value 4) was out of range and Enduring Vitality was taken (row 112).
    Since the I-001 estimate the Witness line is the nearer one on this board (Witness by Green Sun's Zenith, Snap by
    Spellseeker, Cradle a draw; the Squirrel line has two pieces only a draw finds): Green Sun's Zenith is cast for
    Eternal Witness, paid with Mox Amber (two mana with Kinnan, counted since tr-r10), and X = 3 is announced for it. With Eternal Witness gone (a copy of the row
    with Witness in our graveyard: the Witness line is impossible) it is cast for Squirrel Girl with a four-source
    payment that includes Mox Amber, and X = 4 is announced (the tp-b8 fix)."""
    monkeypatch.setenv("COMMANDER_LAB_PARAMS", "rog_setup=0")      # the development order alone
    row, d, a = _decide("c30d-107")
    assert _name(row, d) == "Green Sun's Zenith"
    assert _mine(row)["Mox Amber"] in d.params["mana_plan"].split(",")
    assert len(d.params["mana_plan"].split(",")) == 3 and "for Eternal Witness (X=3)" in d.rationale, d.rationale
    row2, d2, _ = _decide("c30d-108", agent=a, seq=2)
    assert row2["decision"] == {"amount": 3}
    assert d2.params == {"amount": 3}, d2.rationale
    assert "Eternal Witness" in d2.rationale, d2.rationale

    gone = copy.deepcopy(ROWS["c30d-107"])
    me = next(s for s in gone["observation"]["board"] if s.get("is_you"))
    me.setdefault("graveyard", []).append({"name": "Eternal Witness", "id": "gw1"})
    a = _agent(gone, GOLDFISH)
    d = a.decide(_req(gone))
    assert _name(gone, d) == "Green Sun's Zenith"
    assert _mine(gone)["Mox Amber"] in d.params["mana_plan"].split(",")
    assert len(d.params["mana_plan"].split(",")) == 4 and "(X=4)" in d.rationale, d.rationale
    assert "Green Sun's Zenith for The Unbeatable Squirrel Girl" in d.rationale, d.rationale
    x_row = copy.deepcopy(ROWS["c30d-108"])
    me = next(s for s in x_row["observation"]["board"] if s.get("is_you"))
    me.setdefault("graveyard", []).append({"name": "Eternal Witness", "id": "gw1"})
    d2 = a.decide(_req(x_row, seq=2))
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
    Sun's Zenith and Crop Rotation. 1704-92 since the I-001 estimate (search_pick takes the card after which the
    nearest line is nearest): Green Sun's Zenith, which gives every missing Squirrel-line piece a tutor in hand
    (Chord of Calling, Invasion of Ikoria and it), where Crop Rotation leaves the Oboro line a draw short; either is a
    tutor for a piece no tutor in hand reached, and neither is Snap."""
    for key, want in (("c30d-128", ("Green Sun's Zenith",)), ("65ff-41", ("Crop Rotation",)),
                      ("1704-92", ("Crop Rotation", "Green Sun's Zenith"))):
        row, d, _ = _decide(key)
        assert _name(row, d) in want, (key, d.rationale)
        assert next(c["name"] for c in row["legal"]["choices"] if c["id"] == row["decision"]["choice"]) == "Snap"


def test_t4_the_lines_own_land_goes_down_before_gamble():
    """4705 seat 2 row 42 (T2): City of Brass took the land drop 'first, so Gamble's discard cannot take it', Talon
    Gates stayed in hand, and Gamble's random discard took the Oboro it found (rows 43-46). Now Talon Gates is the
    land drop before Gamble."""
    row, d, _ = _decide("4705-42")
    assert row["decision"]["choice"] == _legal(row, "City of Brass")
    assert _name(row, d) == "Talon Gates of Madara", d.rationale
