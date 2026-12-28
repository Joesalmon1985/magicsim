"""The fit of the weights to pairs (learn/fit.py): made numbers, so that each promise is seen by itself."""

from __future__ import annotations

import pytest

from commander_lab.pilot.learn.fit import CLEAR, Choice, Pair, at_the_edge, beyond_weights, fit, held, lead, left_out, spoken_of, taken, worth

START = {"plan.gain": 1.0, "plan.risk_gain": -0.4, "plan.known_gain": -1.0, "plan.wins": 14.0, "position.board": 1.0, "position.hand": 1.0, "position.life": 0.03}


def pair(id: str, better: dict[str, float], worse: dict[str, float], group: str = "") -> Pair:
    return Pair(id, group or id, "x", (Choice("a", {}, better),), (Choice("b", {}, worse),))


def test_the_slope_is_that_of_the_worth():
    c = Choice("c", {"wins": 0.5}, {"board": 2.0, "hand": -1.0}, saved=0.7, unknown=0.3, known=1.0)
    at, slope = worth(c, START, {"risk_gain": 0.75})
    for k in START:
        near = dict(START, **{k: START[k] + 1e-6})
        assert (worth(c, near, {"risk_gain": 0.75})[0] - at) / 1e-6 == pytest.approx(slope.get(k, 0.0), abs=1e-4)


def test_pairs_move_what_they_speak_of_and_nothing_else():
    pairs = [pair("1", {"board": 1.0}, {"hand": 1.2})]
    w = fit(pairs, START, 0.01)
    assert held(pairs, START) == [False] and held(pairs, w) == [True]
    assert w["position.board"] > 1.0 > w["position.hand"]
    assert all(w[k] == START[k] for k in ("position.life", "plan.wins", "plan.gain"))
    assert spoken_of(pairs, START)["position.life"] == 0


def test_no_weight_changes_its_sign():
    w = fit([pair(str(i), {"hand": -5.0}, {"hand": 1.0}) for i in range(20)], START, 0.001)
    assert w["position.hand"] == 0.0 and "position.hand" in at_the_edge(w, START)


def test_a_strong_pull_keeps_the_present_weights():
    w = fit([pair("1", {"board": 1.0}, {"hand": 1.2})], START, 1e6)
    assert w == pytest.approx(START, abs=1e-4)


def test_what_no_weights_satisfy_is_named():
    same, one, other = pair("same", {"board": 1.0}, {"board": 1.0}), pair("one", {"board": 1.0}, {"hand": 1.0}), pair("other", {"hand": 1.0}, {"board": 1.0})
    said = beyond_weights([same, one, other], START)
    assert said["same"] == "alone" and set(said) & {"one", "other"} and "alone" not in {said.get("one"), said.get("other")}


def test_a_game_is_left_out_whole():
    pairs = [pair("1", {"board": 1.0}, {"hand": 1.2}, "g"), pair("2", {"board": 1.0}, {"hand": 1.2}, "g")]
    assert left_out(pairs, START, 0.01) == pytest.approx([lead(p, START)[0] for p in pairs])        # nothing else speaks, so nothing is learnt


def test_the_strongest_pull_that_is_as_good_is_taken():
    assert taken({0.1: 68, 1.0: 67, 10.0: 50}, 72) == 1.0
    assert CLEAR == __import__("commander_lab.pilot.strategy.choose", fromlist=["NEARLY"]).NEARLY
