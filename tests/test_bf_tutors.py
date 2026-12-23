"""Blue Farm's early tutors (tr-r10b fresh-08, seen-12, seen-06; tr-r11 seen-08, fresh-05, fresh-04): the target is the card
that wins soonest over the next turns, valued with the tutor in the graveyard, and a second tutor to the top waits."""
import json
from dataclasses import replace
from pathlib import Path

import pytest

from commander_lab.agents.csi import bf_far, bf_model as B, specialist as S
from commander_lab.agents.csi.model import Act
from commander_lab.agents.csi.player import CsiPlayer
from commander_lab.agents.generalist.core import AgentConfig
from commander_lab.players.base import SeatInfo
from tests.test_bluefarm_boards import CAT
from tests.test_competitive import _replay, deck_lines

ROOT = Path(__file__).resolve().parents[1]
ROWS = json.loads((ROOT / "tests/fixtures/bf-tutors.json").read_text(encoding="utf-8"))

@pytest.fixture(autouse=True)
def _counted_limits(monkeypatch):
    """Decisions are counted, not timed, as in the rounds: a busy machine must not change the answer."""
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def _play(rows):
    """One pilot through the rows: the last choice's name, the decision, the pilot."""
    ag = CsiPlayer(config=AgentConfig.load(ROOT / "configs/agents/csi-001-goldfish.toml"))
    cmd, dl = deck_lines("bluefarm")
    ag.on_game_start(SeatInfo(game_id="t", seat=rows[0]["seat"], name="BlueFarm", commander=" + ".join(cmd), decklist=dl))
    for k, r in enumerate(rows):
        q = _replay(r)
        q.player_name, q.seq = "BlueFarm", k
        d = ag.decide(q)
    names = {str(c.get("id")): c.get("name") for c in rows[-1]["legal"].get("choices") or []}
    got = str(d.params.get("choice"))
    return names.get(got, got), d, ag


def play(key, upto=None):
    return _play(ROWS[key][:upto])


STATION = ("Grinding Station", "Demonic Tutor")             # the same turn-3 win, the tutor on turn 2 leaves the choice open


@pytest.mark.parametrize("key,want", [
    ("station-early", STATION), ("station-early-r10", STATION),                            # Thassa's Oracle, twice
    ("necro-early", ("Necropotence",)),                                                     # Thassa's Oracle, twice
    # Orcish Bowmasters next turn, then Culling the Weak and Gifts Ungiven: every split wins on turn 3, Necropotence about 30%
    ("necro-no-w", ("Gifts Ungiven",))])
def test_the_target_wins_soonest(key, want):
    name, d, ag = play(key)
    assert name in want, d.rationale


def test_the_tutor_counts_in_the_graveyard_at_its_own_search(monkeypatch):
    seen, real = [], S._after_pick
    monkeypatch.setattr(S, "_after_pick", lambda s, *a: seen.append(s) or real(s, *a))
    name, d, ag = play("seal-pick")
    # sure but for the card on top, which others can still take from us (planner.EXPOSED)
    assert "next-turn win p=0.98" in d.rationale and name in ("Gifts Ungiven", "Grinding Station"), d.rationale
    # the row shows the tutor on the stack, not in the graveyard; the state the target is valued in has it there
    s = ag.csi_last.state
    assert "Imperial Seal" not in s.graveyard
    assert "Imperial Seal" in seen[-1].graveyard


def test_a_spell_that_exiles_itself_is_not_in_the_graveyard():
    class C(dict):
        pass
    cat = C({"X": {"rules": ["Search your library for a card. Exile X."]}, "Y": {"rules": ["Exile target creature."]}})
    assert S._exiles_itself("X", cat) and not S._exiles_itself("Y", cat) and not S._exiles_itself("Imperial Seal", CAT)


def test_a_second_tutor_to_the_top_waits_for_the_draw():
    name, d, _ag = play("two-tutors", 2)
    assert name in ("Demonic Consultation", "Tainted Pact"), d.rationale
    _name, d, ag = play("two-tutors")
    assert d.params.get("choice") == "no", d.rationale
    # the control: with nothing known on top the same tutor is cast at that moment
    name, d, _ag = _play(ROWS["two-tutors"][2:])
    assert name == "Enlightened Tutor", d.rationale


def test_the_top_card_is_shuffled_away_by_the_next_tutor():
    _n, _d, ag = play("seal-pick", 1)
    s = replace(ag.csi_last.state, top=("Lion's Eye Diamond",), library=ag.csi_last.state.library - {"Lion's Eye Diamond"})
    nxt = B.apply(s, Act("cast", "Imperial Seal", "Grinding Station"), CAT)
    assert nxt.top == ("Grinding Station",) and "Lion's Eye Diamond" in nxt.library


def station(hand, library_size=88):
    _n, _d, ag = play("station-early")
    s = ag.csi_last.state
    return replace(s, breach=True, sorcery=True, main=True, my_turn=True, hand=tuple(hand), pool=(), sources=(), tapped=(),
                   battlefield=frozenset({"Grinding Station", "Chrome Mox", "Underworld Breach"}), top=(),
                   graveyard=frozenset({"Vampiric Tutor"}), library_size=library_size,
                   library=s.library - {"Grinding Station"})


def test_the_station_loop_needs_one_card_of_fuel_to_spare():
    # the Oracle is milled and is no fuel: without a spare card the next escape is one short (bf_station)
    assert B.station_ready(station([])) == "Chrome Mox"
    assert B.station_ready(replace(station([]), graveyard=frozenset())) is None


def test_a_look_that_runs_out_of_nodes_decides_nothing():
    _n, _d, ag = play("station-early")
    V, s = ag.csi_valuer, ag.csi_last.state
    x = S._after_pick(replace(s, graveyard=s.graveyard | {"Vampiric Tutor"}), "Grinding Station", "top")
    v = V.value(x)
    assert S._far_values(V, [(x, v)], 3) is None
    assert S._far_values(V, [(x, v)], 24000)[0] > v.value + 20
    two, _three = bf_far.Far(V).turns(V._end_of_turn(x))
    assert two > 0.9


def test_a_line_whose_card_never_came_holds_nothing():
    """The search's card is still in the library with nothing of ours on the stack: the lock on that line is dropped."""
    _n, _d, ag = play("seal-pick", 1)
    s = ag.csi_last.state
    lock = {"turn": ROWS["seal-pick"][0]["turn"], "cards": {"Grinding Station"}, "win": "x", "source": "Diabolic Intent",
            "found": "Grinding Station"}
    assert "Grinding Station" in s.library
    ag.memory.__dict__["csi_line"] = lock
    q = _replay(ROWS["seal-pick"][0])
    q.player_name, q.seq = "BlueFarm", 7
    d = ag.decide(q)
    assert "outside it" not in d.rationale and not ag.memory.__dict__["csi_line"].get("found"), d.rationale
