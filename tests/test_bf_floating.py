"""Mana already floating pays in full before a land is tapped, and what it paid is gone (tr-r15 gf-fresh-01 row 33: Gifts Ungiven, {3}{U},
from {B}{B}{B}{C} and Mistrise Village. The model named the Village and the {C} only, kept all three {B}, and called every split of the
pile a win; the engine tapped Starting Town for the rest and Underworld Breach could not be cast)."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import bf_model as B, specialist as S
from commander_lab.agents.csi.model import POOL, Act, AState, Src, apply, parse, pay
from commander_lab.agents.csi.planner import Params, Valuer, search_win
from tests.test_bf_tutors import _play
from tests.test_bluefarm_boards import CAT

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-floating.json").read_text(encoding="utf-8"))
GIFTS, RITUAL = "Gifts Ungiven", "Cabal Ritual"
PILE = ("Brain Freeze", "Lion's Eye Diamond", "Sevinne's Reclamation", "Underworld Breach")
VILLAGE, TOWN = Src("Mistrise Village", "U", land=True), Src("Starting Town", "WUBRG", land=True, pain=1)


@pytest.fixture(scope="module")
def played():
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
        return {k: _play(r) for k, r in ROWS.items()}


def paid(pool, cost, *sources):
    trace = []
    s = pay(AState(hand=(), sources=sources, pool=pool, library_size=60), parse(cost), trace=trace)
    return s, trace


def test_every_unit_of_the_payment_is_named_and_spent():
    s, trace = paid((("B", 3), ("C", 1)), "{3}{U}", VILLAGE, TOWN)
    assert sorted(trace) == sorted([("Mistrise Village", "U"), (POOL, "C"), (POOL, "B"), (POOL, "B")])
    assert s.pool == (("B", 1),) and [x.name for x in s.sources] == ["Starting Town"]


@pytest.mark.parametrize("pool,cost,left", [
    ((("B", 3), ("C", 1)), "{4}", ()), ((("B", 3), ("C", 1)), "{2}", (("B", 2),)), ((("C", 3), ("U", 2)), "{3}", (("U", 2),)),
    ((("B", 1), ("C", 1), ("R", 2)), "{3}", 1), ((("B", 3),), "{2}{B}", ())])
def test_what_was_paid_has_left_the_pool(pool, cost, left):
    s, trace = paid(pool, cost)
    assert sum(v for _c, v in s.pool) == sum(v for _c, v in pool) - parse(cost).total == (left if isinstance(left, int) else sum(v for _c, v in left))
    assert len(trace) == parse(cost).total and (isinstance(left, int) or s.pool == left)


def test_the_pool_does_not_pay_twice():
    assert paid((("B", 3), ("C", 1)), "{5}")[0] is None
    s, trace = paid((("B", 3), ("C", 1)), "{5}", TOWN)
    assert s.pool == () and s.sources == () and len(trace) == 5


def test_the_recorded_cast_leaves_starting_town_for_breach(played):
    name, d, ag = played["gifts"]
    assert name == GIFTS and sorted(d.params["mana_plan"].split(","))[:3] == ["BLACK", "BLACK", "COLORLESS"] and d.params["mana_plan"].count(",") == 3
    s = ag.csi_last.state
    after = apply(s, Act("cast", GIFTS, "pile", PILE), CAT)
    assert after.pool == (("B", 1),) and [x.name for x in after.sources] == ["Starting Town"]


def splits(s):
    return {frozenset(c for c in PILE if c in x.hand): search_win(x, CAT, Params()) for x in B.splits(s, Act("cast", GIFTS, "pile", PILE), CAT)}


def test_five_splits_of_six_win_this_turn_and_the_sixth_does_not(played):
    got = splits(played["gifts"][2].csi_last.state)
    assert [set(k) for k, r in got.items() if not r.won] == [{"Brain Freeze", "Sevinne's Reclamation"}]
    assert all(r.risk == 0 for r in got.values() if r.won)
    assert got[frozenset({"Lion's Eye Diamond", "Underworld Breach"})].won             # the one Kinnan chose


def test_a_pile_that_fails_one_split_is_not_called_a_sure_win(played):
    assert "verified win" not in played["ritual"][1].rationale and "verified win" not in played["gifts"][1].rationale


def test_the_ritual_is_cast_for_the_pile_that_mostly_wins_now(played):
    name, d, ag = played["ritual"]
    assert name == RITUAL and "csi: L3 execution" in d.rationale, d.rationale


def test_a_ritual_is_worth_its_pile_and_no_more(played):
    ag = played["ritual"][2]
    s, V = ag.csi_last.state, Valuer(CAT, Params())
    V.pile_mean = 0.5
    a, piles = Act("cast", RITUAL), {}
    after = apply(s, a, CAT)
    end = S.CsiSpecialist._ritual_follow_up(a, after, V, CAT, piles)
    was, pile = piles[id(end)]
    assert was is after and pile.card == GIFTS
    whole = S._pile_worth(V, was, pile, CAT, True)[0]
    assert V.value(end).value < whole.value < V.p.win_now * 0.9                         # more than the worst split, less than a win
    # against opponents who know what we need the worst split is all it is worth
    V.pile_mean = 0.0
    assert S._pile_worth(V, was, pile, CAT, True)[0].value == pytest.approx(V.value(S._pile_worth(V, was, pile, CAT, True)[1]).value)
    # without a pile to pay for, nothing is noted
    piles = {}
    bare = apply(S._replace(s, hand=(RITUAL,)), a, CAT)
    assert S.CsiSpecialist._ritual_follow_up(a, bare, V, CAT, piles) is bare and piles == {}


def test_the_turn_goes_on_after_the_split(played):
    """Row 42 with the mana the right payment leaves: the plan ended at the pile, and is made again from the hand it brought."""
    s = S._replace(played["split"][2].csi_last.state, pool=(("B", 1),), sources=(TOWN,))
    r = search_win(s, CAT, Params())
    assert r.won and r.risk == 0 and r.acts[0].card == "Underworld Breach"
    s = played["split"][2].csi_last.state                                               # with {B}{B} alone, as it was played:
    back = "Sevinne's Reclamation"                                                      # the Diamond pays its flashback, which returns Breach and the Diamond
    assert any("flashback" in x for x in search_win(s, CAT, Params()).sequence)
    assert not search_win(S._replace(s, hand=tuple(h for h in s.hand if h != back), graveyard=s.graveyard - {back}), CAT, Params()).won


def test_the_pilot_casts_breach_with_what_the_right_payment_left(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    row = json.loads(json.dumps(ROWS["split"][0]))
    me = row["observation"]["board"][0]
    me["mana_pool"] = {"B": 1}
    next(p for p in me["battlefield"] if p["name"] == "Starting Town")["tapped"] = False
    row["legal"]["choices"].append({"mana_cost": "{1}{R}", "name": "Underworld Breach", "index": 1, "action": "cast", "id": "breach"})
    name, d, _ = _play([row])
    assert name in ("Underworld Breach", "Lion's Eye Diamond") and "verified win" in d.rationale, d.rationale
