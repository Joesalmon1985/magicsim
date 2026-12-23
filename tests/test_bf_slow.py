"""What a choice costs on a full board, and that asking less of a win that is only weighed changes no answer (tr-r15 ia-fresh-05 row 148:
twenty seconds, for 755 proofs of the Grinding Station loop in one choice)."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import bf_station as BS, planner as P, work
from commander_lab.agents.csi.model import CONSULT, ORACLE, Act, AState, replace
from commander_lab.agents.csi.planner import Params, search_win
from tests.test_bf_gamble import RED, UB, UB2
from tests.test_bf_tutors import _play
from tests.test_bluefarm_boards import CAT

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-slow.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def played():
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
        count, old = [0], BS.play

        def play(*a):
            count[0] += 1
            return old(*a)
        mp.setattr(BS, "play", play)
        out = {}
        for k, r in ROWS.items():
            BS._chance.cache_clear(), BS._chance_dug.cache_clear()
            count[0] = 0
            out[k] = (*_play(r), count[0], work.NOW.spent)
        return out


def test_a_loop_that_wins_anyway_is_not_proved_hundreds_of_times(played):
    assert played["loop"][3] < 9000                       # orders played out: 35,000 before


def test_the_choice_with_random_discards_stays_within_its_work(played):
    name, d, *_ = played["discard"]
    assert name == "Gifts Ungiven" and "verified win" in d.rationale
    assert played["discard"][4] < 19000


@pytest.mark.parametrize("key", ["loop", "discard"])
def test_a_win_only_weighed_is_the_win_searched_in_full(played, key):
    s = played[key][2].csi_last.state
    for c in sorted(s.library)[:40]:
        x = replace(s, hand=(*s.hand, c), library=s.library - {c})
        full, sure = (search_win(x, CAT, Params(), 600, sure=q) for q in (False, True))
        assert bool(full.won) == bool(sure.won) and sure.risk <= full.risk + 0.1 and full.risk <= sure.risk + 0.1, c
        assert sure.nodes <= full.nodes


def test_a_win_that_may_fail_does_not_end_the_search():
    # Demonic Consultation by Gamble may be discarded; Vampiric Tutor, further down the list, finds it for certain
    s = AState(hand=("Gamble", ORACLE, "Force of Will", "Demonic Tutor"), sources=(RED, UB, UB2, *(replace(UB, name=n) for n in "abc")),
               library=frozenset({CONSULT, "Sol Ring"}), library_size=60, life=30)
    r = search_win(s, CAT, Params(), sure=True)
    assert r.won and r.risk == 0.0 and "Gamble" not in [a.card for a in r.acts]
    r = search_win(replace(s, hand=s.hand[:3]), CAT, Params(), sure=True)
    assert r.won and r.risk > 0 and r.nodes > 5


def key_of(s):
    p = BS.from_state(s)
    return p.key()


def test_ten_orders_are_enough_only_for_a_loop_that_wins_them_all(played, monkeypatch):
    size, lib = 60, frozenset(BS.ARTS) | {ORACLE}
    n = [0]
    monkeypatch.setattr(BS, "play", lambda p, order: n.__setitem__(0, n[0] + 1) or n[0] % every != 0)
    for every, few, orders, chance in ((1000, 0, 43, 1.0), (1000, 10, 13, 1.0), (10, 10, 40, 0.9), (11, 10, 13, 0.99)):
        n[0] = 0
        p = BS.Pos(size, lib, frozenset(), 5, frozenset(), 7, {}, others=every)
        assert BS._chance.__wrapped__(p.key(), (), few) == pytest.approx(chance), every
        assert n[0] == orders if every != 11 else n[0] < orders + 1


def test_a_glance_ends_with_the_question():
    with BS.glance():
        assert BS.FEW.orders == 10
        with BS.glance():
            pass
        assert BS.FEW.orders == 10
    assert BS.FEW.orders == 0
    with pytest.raises(ValueError):
        with BS.glance():
            raise ValueError
    assert BS.FEW.orders == 0


def test_a_line_that_cannot_reach_the_best_one_is_dropped_early():
    s = AState(hand=("Gamble", ORACLE, "Lotus Petal", "Force of Will"), sources=(RED, UB, UB2), library=frozenset({CONSULT, "Sol Ring"}),
               library_size=60, life=30)
    early = (Act("cast", "Gamble", CONSULT), Act("cast", "Lotus Petal"), Act("cast", ORACLE), Act("cast", CONSULT))
    ch = P._Chances(CAT, Params(), {CONSULT}, None, True)
    p = ch.line(s, early, 6)
    assert p == pytest.approx(1 / 4)
    assert ch.line(s, early, 6, p) == p                   # as good as the best: read to the end
    assert ch.line(s, early, 6, p + 0.01) == 0.0
    late, risk = ch.best(s, early, False)
    assert ch.best(s, early, False, 1 - risk) == (late, risk)


def test_a_dig_whose_odds_are_uncertain_is_played_over_every_order(monkeypatch):
    """After Tainted Pact to Underworld Breach ten orders read 0.7 where forty read 0.45."""
    n = [0]
    monkeypatch.setattr(BS, "play", lambda *a: n.__setitem__(0, n[0] + 1) or True)
    s = BS.Pos(50, frozenset(BS.ARTS) | {ORACLE}, frozenset(), 5, frozenset(), 7, gone=20)
    BS._chance_dug.cache_clear()
    monkeypatch.setattr(BS, "from_state", lambda s: s)
    with BS.glance():
        BS.chance(s)
    BS._chance_dug.cache_clear()
    assert n[0] == BS.SAMPLES
