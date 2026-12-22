"""Blue Farm's piles and the Breach loop that still mills its own Oracle (tr-r10b seen-10 and seen-05)."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import bf_model as B, model as M, planner as P
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_bluefarm_boards import CAT, LIB, state
from tests.test_competitive import _replay, deck_lines

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/bf-rows.json").read_text(encoding="utf-8"))


def play(key, rows=None, cfg="csi-001-goldfish"):
    """(decision, name chosen) for each recorded row of `key`, one pilot through all of them."""
    rows = rows or ROWS[key]
    ag = CsiPlayer(config=AgentConfig.load(ROOT / f"configs/agents/{cfg}.toml"))
    cmd, dl = deck_lines("bluefarm")
    ag.on_game_start(SeatInfo(game_id="t", seat=rows[0]["seat"], name="BlueFarm", commander=" + ".join(cmd), decklist=dl))
    out = []
    for k, r in enumerate(rows):
        q = _replay(r)
        q.player_name, q.seq = "BlueFarm", k
        d = ag.decide(q)
        names = {str(c.get("id")): c.get("name") for c in r["legal"].get("choices") or []}
        got = str(d.params.get("choice"))
        out.append((d, names.get(got, got)))
    return out


PACKAGE = {M.BREACH, M.RECLAIM, M.LED}


def test_the_breach_package_wins_next_turn():
    (cast, name), (_pick, first) = play("intuition-next-turn")
    assert name == "Intuition" and "next-turn win p=1.00" in cast.rationale and M.RECLAIM in cast.rationale
    assert first in PACKAGE


def test_the_station_package_wins_this_turn():
    (cast, name), (_pick, first) = play("intuition-now")
    assert name == "Intuition" and "verified win (pile (breach_grinding_station))" in cast.rationale
    assert first in PACKAGE


LANDS = ("Plateau", "Starting Town", "Underground Sea")
HAND = (M.FREEZE, "City of Traitors", "Deflecting Swat", "Intuition")


def next_wins(s, pile):
    p = P.Params()
    act = M.Act("cast", "Intuition", "pile", pile)
    return [bool(P.search_win(M.next_turn(x), CAT, p).won) for x in B.splits(s, act, CAT)]


def test_a_pile_is_only_as_good_as_its_worst_split():
    s = state(LANDS, HAND, ("Marsh Flats", "Mystic Remora"), 88)
    assert next_wins(s, (M.BREACH, M.RECLAIM, M.LED)) == [True] * 3
    assert sum(next_wins(s, (M.BREACH, M.RECLAIM, "Lotus Petal"))) == 1      # won only when the Petal is handed over
    poor = state(LANDS, (M.FREEZE, "Deflecting Swat", "Intuition"), (), 88)    # three mana: no flashback, no Freeze
    assert not all(next_wins(poor, (M.BREACH, M.RECLAIM, M.LED)))


def test_the_packages_come_first_and_the_list_is_bounded():
    s = state(LANDS, HAND, (), 88)
    got = B.piles(s, 3, lambda c: True)
    assert set(got[0]) == PACKAGE and len(got) == len({frozenset(p) for p in got}) <= B.MAX_PILES
    half = B.piles(state(LANDS, (M.ORACLE, "Intuition"), (), 88), 3, lambda c: True)
    assert {M.CONSULT, M.PACT} < set(half[0])
    assert all(M.BREACH not in p for p in B.piles(M.replace(s, library=s.library - {M.BREACH}), 3, lambda c: True))


GY = ["Marsh Flats", "Mystic Remora", "Intuition", M.RECLAIM, "Swan Song", "Silence"]


@pytest.mark.parametrize("gy,hand,kw,ok", [
    (GY + [M.LED, M.FREEZE], (), {}, True),
    (GY[:5] + [M.LED, M.FREEZE], (), {}, False),                 # five to exile: the two escapes take six
    (GY[:3] + [M.LED], (M.FREEZE, "Silence", "Swan Song", "Flusterstorm"), {}, True),   # the crack discards the rest
    (GY + [M.LED, M.FREEZE], (), dict(exile=frozenset({M.ORACLE})), False),
    (GY + [M.LED, M.FREEZE], (), dict(artifact_lock=True), False),
    (GY + [M.LED, M.FREEZE], (), dict(noncreature_left=1), False),
    (GY + [M.LED], (), {}, False),                                # no Brain Freeze
])
def test_the_diamond_loop_is_counted_with_the_oracle_in_the_library(gy, hand, kw, ok):
    s = state([M.BREACH], hand, gy, 80, breach=True, storm=1, **kw)
    if "exile" in kw:
        s = M.replace(s, library=s.library - {M.ORACLE})
    assert B.led_loop(s) is ok


def test_necropotence_exiles_the_loop():
    s = state([M.BREACH, M.NECRO], (), GY + [M.LED, M.FREEZE], 80, breach=True)
    assert not B.led_loop(s)


def test_the_station_route_is_searched_through_a_tutor():
    bf = ["Tundra", "Badlands", "Watery Grave", "Command Tower", "City of Traitors", "Sol Ring", M.STATION]
    s = state(bf, ("Demonic Tutor",))
    assert not M.may_win(M.replace(s, library=s.library - {M.FREEZE}), CAT)
    assert B.may_win(M.replace(s, library=s.library - {M.FREEZE}), CAT)
    assert P.search_win(s, CAT, P.Params()).won == "breach_grinding_station"
    assert not B.may_win(M.replace(s, hand=(), library=LIB - set(bf)), CAT)
