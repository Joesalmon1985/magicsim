"""Blue Farm's development in round 16's goldfish games: a creature given up for mana that buys nothing (gf-seen-02 row 177), a card put on
top of the library that Necropotence never lets us draw (row 208), Sol Ring kept in hand beside Tymna (gf-fresh-03 row 19)."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import specialist
from commander_lab.agents.csi.model import NECRO, TYMNA, Act, Src, apply, draws, never_drawn, next_turn, replace
from commander_lab.agents.csi.planner import Params, Valuer
from tests.test_bf_tutors import _play
from tests.test_bluefarm_boards import CAT, state

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-r16.json").read_text(encoding="utf-8"))
CULLING, RING = "Culling the Weak", "Sol Ring"


@pytest.fixture(autouse=True)
def _exact(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


@pytest.mark.parametrize("key,want", [("culling", "no"), ("end step", "no"), ("sol ring", RING)])
def test_the_recorded_choice(key, want):
    name, d, *_ = _play([ROWS[key]])
    assert name == want, d.rationale[:300]


def necro(**kw):
    s = state((), hand=("Vampiric Tutor", "Thassa's Oracle"))
    return replace(s, **{"battlefield": frozenset({NECRO}), "library": frozenset({"Demonic Consultation", "Ad Nauseam"}), "library_size": 60,
                         "life": 20, "main": True, **kw})


def test_the_top_card_comes_only_when_a_life_is_still_paid_for_it():
    assert draws(necro()) and draws(necro(life=11)) and draws(necro(battlefield=frozenset(), life=5, main=False))
    assert not draws(necro(life=10)) and not draws(necro(main=False))
    assert necro(life=11).key() != necro(life=10).key()                     # the searches keep the two apart


def test_our_next_turn_has_no_draw_under_necropotence():
    end = necro(main=False, top=("Ad Nauseam",))
    nxt = next_turn(end)
    assert "Ad Nauseam" not in nxt.hand and nxt.top == ("Ad Nauseam",) and nxt.library_size == 60
    assert next_turn(necro(), "Demonic Consultation").hand == necro().hand
    bought = next_turn(necro(top=("Ad Nauseam",)))
    assert "Ad Nauseam" in bought.hand and bought.library_size == 59
    free = next_turn(necro(battlefield=frozenset()), "Demonic Consultation")
    assert "Demonic Consultation" in free.hand and free.library_size == 59


def coming(**kw):
    s = necro(hand=("Thassa's Oracle",), sources=tuple(Src(n, "UB", land=True) for n in ("Underground Sea", "Watery Grave", "Volcanic Island")), **kw)
    p, det = Valuer(CAT, Params()).p_next(s)
    return p, det.get("cards_to_come", 0), det["draws_that_win"]


def test_a_card_necropotence_still_takes_a_life_for_may_win():
    # csi_bench gamble_necro: the bought cards were read by the dig's formula alone, waiting fell from 11% to 1% and Gamble was cast
    p, _, wins = coming(life=14)
    assert wins == ["Demonic Consultation"] and p > 0
    assert coming(life=11)[2] == wins
    assert coming(life=10)[2] == []                                        # nothing is bought at the floor
    assert coming(life=14, main=False)[2] == []                            # nor once our main phase is over


def test_tymnas_draws_and_necropotence_pay_with_the_same_life():
    both = {"battlefield": frozenset({NECRO, TYMNA}), "creatures": 2}
    assert coming(life=13, **both)[1] == 3
    assert coming(life=12, **both)[1] == 2                                 # her two leave no life to buy a third with


def test_a_tutor_to_the_top_waits_only_when_nothing_brings_the_card():
    assert never_drawn(necro(life=10)) and not never_drawn(necro())
    assert not never_drawn(necro(life=10, battlefield=frozenset({NECRO, TYMNA}), creatures=1))      # she draws it after combat
    assert not never_drawn(necro(life=10, hand=("Borne Upon a Wind",)))


def offered(*hand):
    s = state((), hand=(CULLING, *hand))
    return replace(s, battlefield=s.battlefield | {TYMNA}, creatures=1, sources=(Src("Swamp", "B", land=True),), land_drop=False, life=30)


def pays(s):
    v, a = Valuer(CAT, Params()), Act("cast", CULLING)
    return specialist._pays_for(v, s, a, apply(s, a, CAT), CAT, frozenset(), v.value(s).value)


def test_a_creature_is_given_up_for_an_engine_and_not_for_a_rock():
    assert not pays(offered("Fellwar Stone"))
    assert pays(offered(NECRO))


def test_a_ritual_that_costs_no_creature_still_pays_for_a_rock():
    s = replace(state((), hand=("Dark Ritual", "Fellwar Stone")), sources=(Src("Swamp", "B", land=True),), land_drop=False)
    a = Act("cast", "Dark Ritual")
    assert specialist._pays_for(Valuer(CAT, Params()), s, a, apply(s, a, CAT), CAT, frozenset(), 99.0)


def test_a_rock_is_worth_the_same_in_play_as_in_hand():
    s = replace(state((), hand=(RING,)), sources=(Src("Swamp", "B", land=True),), land_drop=False)
    out = replace(s, hand=(), battlefield=s.battlefield | {RING}, sources=s.sources + (Src(RING, "C", 2),))
    v = Valuer(CAT, Params())
    assert v.progress(out) == pytest.approx(v.progress(s), abs=0.06)       # the card itself is one less in hand
