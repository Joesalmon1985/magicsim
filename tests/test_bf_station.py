"""Blue Farm's promised wins that did not finish (tr-r10c): the Breach + Grinding Station loop is played out before it is
promised and played as it was proved, and a win that mostly fails is not called one."""
import json
import random
from dataclasses import replace
from pathlib import Path

import pytest

from commander_lab.agents.csi import bf_model as M, bf_station as B, specialist as S
from commander_lab.agents.csi.model import ORACLE, STATION, Act
from tests.test_bf_tutors import _counted_limits, _play  # noqa: F401
from tests.test_bluefarm_boards import CAT

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-loops.json").read_text(encoding="utf-8"))
ALL = frozenset(B.ARTS) | {ORACLE}


def pos(art, fuel, u=0, size=80, **kw):
    return B.Pos(size, ALL - {art}, frozenset(), fuel, frozenset(), 0, {art: True}, u=u, **kw)


def wins(p, n=60):
    rng, names = random.Random(3), sorted(p.lib)
    return sum(B.play(p.copy(), dict(zip(names, rng.sample(range(p.size), len(names))))) for _ in range(n)) / n


@pytest.mark.parametrize("art", ["Lotus Petal", "Lion's Eye Diamond", "Chrome Mox", "Sol Ring", "Mana Vault", "Mox Opal"])
def test_one_card_of_fuel_to_spare_makes_the_loop(art):
    assert wins(pos(art, 1, u=1)) > 0.95
    assert wins(pos(art, 0, u=2)) < 0.2                 # the Oracle is milled and is no fuel


def test_the_recorded_library_wins():
    # seen-04: two cards left, five colourless floating, no blue, Opal and Signet exiled. The same order, played as proved
    _n, _d, ag = _play(ROWS["station-blue"])
    p = B.from_state(ag.csi_last.state)
    at = {"Arcane Signet": 6, "Lotus Petal": 13, ORACLE: 68, "Mox Opal": 74, "Fellwar Stone": 75, "Chrome Mox": 78,
          "Lion's Eye Diamond": 88}
    assert p.lib == set(at) and p.u == 0
    assert B.play(p, at)
    assert B.chance(ag.csi_last.state) > 0.9


def test_the_loops_blue_is_brought_back_and_kept():
    name, d, _ag = _play(ROWS["station-exile"])
    assert name in ("Sol Ring", "Lotus Petal") and "Station loop" in d.rationale, d.rationale
    p = B.Pos(20, frozenset({ORACLE}), frozenset({"Mox Opal", "Arcane Signet", "Sol Ring"}), 3, frozenset(), 0, {"Mana Vault": False},
              up=False, c=5)
    assert B.step(p) in (("escape", "Mox Opal"), ("escape", "Arcane Signet"))
    n, rest = B.exiled(p, "Mox Opal")
    assert n == 3 and not rest


def test_a_stalled_loop_is_not_promised():
    # fresh-03: Station escaped with exactly three cards left beside the Diamond
    _n, _d, ag = _play(ROWS["stalled"])
    s = ag.csi_last.state
    assert B.chance(s) < 0.2 and M.station_ready(s) is None
    assert B.chance(replace(s, graveyard=s.graveyard | {"Silence"})) > 0.9


def test_the_loop_is_not_promised_where_it_cannot_run():
    _n, _d, ag = _play(ROWS["station-blue"])
    s = ag.csi_last.state
    assert B.chance(s) > 0.9
    for locked in (replace(s, noncreature_left=1), replace(s, noncreature_mv_cap=3), replace(s, main=False), replace(s, breach=False),
                   replace(s, library=s.library - {ORACLE})):
        assert B.chance(locked) == 0.0 and M.station_ready(locked) is None


def test_a_rock_that_taps_for_blue_each_cycle_is_blue_in_reach():
    # strategy: a protected win is played shield first only when the proof carries no risk
    _n, _d, ag = _play(ROWS["station-blue"])
    s = ag.csi_last.state
    assert B.chance(replace(s, graveyard=s.graveyard | {"Mox Opal"}, library=s.library - {"Mox Opal"})) == 1.0


def test_gamble_with_an_empty_hand_discards_what_it_finds():
    _n, _d, ag = _play(ROWS["led-loop"][:1])
    s = replace(ag.csi_last.state, breach=True, hand=("Gamble",), pool=(("R", 3),), graveyard=frozenset({"Silence"}))
    nxt = M.apply(s, Act("cast", "Gamble", STATION), CAT)
    assert nxt.hand == () and STATION in nxt.graveyard
    held = M.apply(replace(s, hand=("Gamble", "Silence")), Act("cast", "Gamble", STATION), CAT)
    assert STATION in held.hand and held.risk > 0


def test_the_proved_breach_loop_is_the_one_played():
    want = ["Underworld Breach", "no", "Lion's Eye Diamond", "Lion's Eye Diamond", "no", "Lion's Eye Diamond"]
    for i, w in enumerate(want):
        if i == 3:
            continue
        name, d, _ag = _play(ROWS["led-loop"][:i + 1])
        assert name == w, (i, d.rationale)
    name, d, _ag = _play(ROWS["led-loop"])
    assert name == "Brain Freeze", d.rationale            # and not Gamble for Grinding Station


def test_a_win_that_mostly_fails_is_not_called_one():
    name, d, _ag = _play(ROWS["nauseam-pick"][:4])
    assert name == "Tundra" and "verified win" not in d.rationale and "fails 83%" in d.rationale, d.rationale
    name, d, _ag = _play(ROWS["nauseam-pick"])
    assert name == "Culling the Weak", d.rationale       # and its value, not another line's hold, decides
    assert S.LONG_SHOT <= 0.5


def test_a_shockland_is_untapped_for_the_win_that_needs_it():
    _n, d, _ag = _play(ROWS["shock"])
    assert d.params["choice"] == "yes" and "this turn's win" in d.rationale, d.rationale
    # the control: no win was found with it, and the general rule keeps its answer at 9 life
    _n, d, _ag = _play(ROWS["shock"][1:])
    assert d.params["choice"] == "no", d.rationale


def test_waiting_for_a_long_shot_promises_nothing():
    _n, d, _ag = _play(ROWS["nauseam-stack"])
    assert d.params["choice"] == "no" and "verified win" not in d.rationale and "fails" in d.rationale, d.rationale


def test_a_few_casts_that_win_as_surely_come_before_the_loop():
    # g01-5190 row 346: Station is ready, and a tutor finds Demonic Consultation. The loop is a card an act, not one step
    from commander_lab.agents.csi.planner import STATION_LOOP, search_win
    from tests import test_oracle_under_teferi as T
    ag = T._agent()
    T._decide(ag, T._row("g01s-346"))
    s = ag.csi_last.state
    assert B.chance(s) == 1.0
    r = search_win(s, ag.catalogue, ag.csi_params)
    assert r.won != STATION_LOOP and r.risk == 0 and r.steps() <= 5, r.sequence
    # the control: without the pieces of the short line the loop is still the win, at its own length
    gone = {"Demonic Consultation", "Tainted Pact"}
    r = search_win(replace(s, library=s.library - gone, exile=s.exile | gone), ag.catalogue, ag.csi_params)
    assert r.won == STATION_LOOP and r.steps() > 5, r.sequence


def test_where_our_artifacts_enter_tapped_the_loop_needs_our_lands_for_the_oracle():
    """Spider-Woman is an opponent's in that row: a tapped artifact still untaps Station, and the Diamond is only sacrificed."""
    from tests import test_oracle_under_teferi as T
    ag = T._agent()
    T._decide(ag, T._row("g01s-346"))
    s = ag.csi_last.state
    assert s.slow and B.chance(s) == 1.0
    assert B.chance(replace(s, sources=tuple(x for x in s.sources if "U" not in x.colours))) == 0.0
