"""Turns of round 20 that a pilot planned badly, asked again as they were recorded: lands, mana, tutors, searches for a win."""
import copy
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import win_loops
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_bf_payoff import CAT
from tests.test_competitive import _replay

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((Path(__file__).parent / "fixtures" / "r21-planning.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def ask(key, change=None):
    """(the card or answer chosen at the case's last row, why). ``change`` edits each row, given our own part of the board too."""
    case = copy.deepcopy(ROWS[key])
    a = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents" / f"{case['agent']}.toml"), catalogue=CAT)
    a.csi_params.decision_ms = 0
    row = case["rows"][0]
    a.on_game_start(SeatInfo(game_id="t", seat=row["seat"], name=row["player"], commander=case["commander"], decklist=case["decklist"],
                             opponents=case["opponents"]))
    for row in case["rows"]:
        if change:
            change(row, next(q for q in row["observation"]["board"] if q.get("is_you")))
        req = _replay(row)
        req.player_name = row["player"]
        a.on_prompt(req)
        d = a.decide(req)
    pick = str(d.params.get("choice"))
    return next((c["name"] for c in row["legal"].get("choices") or [] if str(c.get("id")) == pick), pick), d.rationale or ""


def plans(monkeypatch):
    """The win searches' plans, as they are found."""
    got, plain = [], win_loops.solve

    def watch(pos, *a, **k):
        out = plain(pos, *a, **k)
        got.append(out)
        return out
    monkeypatch.setattr(win_loops, "solve", watch)
    return got


def test_a_land_card_in_a_graveyard_pays_deathrite_shaman_once(monkeypatch):
    got = plans(monkeypatch)
    ask("one land card")
    assert got[-1] is not None and sum(a.kind == "grave" for a in got[-1].acts) <= 1       # F-172


def test_with_a_second_land_card_the_untapped_shaman_pays_again():
    pos = []
    plain = win_loops.solve

    def keep(p, *a, **k):
        pos.append(p.copy())
        return plain(p, *a, **k)
    win_loops.solve = keep
    try:
        ask("one land card")
    finally:
        win_loops.solve = plain
    for lands in (1, 2):
        p = pos[-1].copy()
        p.graves = ("Verdant Catacombs",) * lands
        s = win_loops.Sim(p)
        shaman = s.b.grave[0]
        s.sick.clear()
        for n in range(1, 3):
            src = next((x for x in s.ones() if x.group == shaman), None)
            assert (src is not None) == (n <= lands)
            if src is not None:
                s.one(src, "G")
                s.tapped.discard(shaman)


def test_ioreth_then_marvin_wins_from_one_fetch(monkeypatch):
    """F-173: Shang-Chi's two green pay {G} of Sisay's search and Selvala, the lands the rest."""
    got = plans(monkeypatch)
    name, why = ask("Ioreth")
    assert name == "Shang-Chi, Master of Kung Fu" and "win" in why
    acts = [a for a in got[-1].acts]
    assert any("Ioreth of the Healing House" in a.picks for a in acts)
    assert not any(a.kind == "loyalty" for a in acts)           # Tyvar was used this turn: the engine offers it no more


# ---- F-111: the land a search brings ----------------------------------------------------------------------------------------

def hand(*names, gone=()):
    """Our hand without ``gone`` and with ``names``."""
    def change(_row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] not in gone] + [{"name": n, "id": f"p99{i}"} for i, n in enumerate(names)]
    return change


def test_a_fetched_land_casts_the_card_that_brings_its_mana_back():
    """RogSi with black from Chrome Mox and Strike It Rich in hand."""
    assert ask("Badlands")[0] == "Badlands"
    assert ask("Badlands", hand(gone=("Strike It Rich",)))[0] == "Underground Sea"


def test_a_fetched_land_casts_this_turns_creature():
    """Sisay's Marsh Flats was cracked for Tataru Taru and brought Underground Sea; blue and the rest are for later."""
    assert ask("Savannah")[0] in ("Savannah", "Plateau")
    assert ask("Savannah", hand(gone=("Tataru Taru", "Gleaming Splendor")))[0] in ("Underground Sea", "Bayou")     # nothing to cast now: her search's black


def test_a_fetched_land_is_no_second_white_and_blue():
    assert ask("black")[0] in ("Underground Sea", "Watery Grave")
    assert ask("black", hand("Scrubland"))[0] == "Tundra"               # black is in hand already


# ---- turn_order.py: the right play at its time ------------------------------------------------------------------------------

def test_a_land_that_enters_tapped_goes_down_on_the_turn_without_a_use_for_its_mana():
    """F-112, Kinnan's first turn: Into the Flood Maw has nothing to return yet. With a mana creature in hand the untapped land comes first."""
    assert ask("Woodland")[0] == "Shifting Woodland"
    assert ask("Woodland", hand("Birds of Paradise"))[0] == "Yavimaya Coast"


def test_a_land_goes_down_before_gaeas_cradle_with_no_creature():
    assert ask("Cradle")[0] == "Shifting Woodland"

    def creature(_row, me):
        me["battlefield"].append({"name": "Birds of Paradise", "id": "p998", "tapped": True, "types": ["Creature"], "power": 0, "toughness": 1, "rules": ["Flying", "{T}: Add one mana of any color."]})
    assert "enters tapped" not in ask("Cradle", creature)[1]


def no_attack(_row, me):
    for p in me["battlefield"]:
        if p["name"] in ("Tymna the Weaver", "Kraum, Ludevic's Opus"):
            p["tapped"] = True


def test_the_land_waits_for_what_tymna_draws():
    """F-099: nothing to cast with it before combat, three different lands in hand."""
    assert ask("Tymna, land")[0] == "no"
    assert ask("Tymna, land", no_attack)[0] != "no"


def test_the_mana_waits_for_what_tymna_draws():
    assert ask("Tymna, spell")[0] == "no"
    assert ask("Tymna, spell", no_attack)[0] == "Valley Floodcaller"


def test_a_draw_for_no_mana_comes_before_the_commander():
    """F-124."""
    assert ask("free draw")[0] in ("Gitaxian Probe", "The One Ring")


def test_the_land_goes_down_before_birgi_and_the_one_ring_takes_the_mana():
    """F-128."""
    assert ask("land first")[0] in ("Wooded Foothills", "Watery Grave")

    def played(row, me):
        me["hand"] = [c for c in me["hand"] if c["name"] != "Watery Grave"]
        me["battlefield"].append({"name": "Watery Grave", "id": "p25", "tapped": False, "types": ["Land"], "rules": ["{T}: Add {U} or {B}."]})
        row["legal"]["choices"] = [c for c in row["legal"]["choices"] if c.get("action") != "land"] + \
            [{"id": "p24", "name": "The One Ring", "action": "cast", "mana_cost": "{4}"}]
    assert ask("land first", played)[0] == "The One Ring"


def test_the_commander_waits_for_necropotence_where_opponents_answer():
    """F-164: one of the two is paid for this turn. With a source more, or little life, the commander comes first as ever."""
    assert ask("engine first")[0] == "Necropotence"

    def richer(_row, me):
        for i, n in enumerate(("Tundra", "Swamp")):
            me["battlefield"].append({"name": n, "id": f"p99{i}", "tapped": False, "types": ["Land"], "rules": ["{T}: Add {W} or {U}." if i == 0 else "{T}: Add {B}."]})
    assert "its mana is for Necropotence" not in ask("engine first", richer)[1]
