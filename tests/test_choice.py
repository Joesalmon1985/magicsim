"""The one choosing place: today's rule untouched, an even and reproducible coin, attributes that move a choice (brief v10, sections 6 and 8)."""
from collections import Counter
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import choice
from commander_lab.agents.csi.choice import Option, ask, worth_a_coin

WIN = [Option("now", {"daring": 1, "immediacy": 1}), Option("shield", {"daring": -1, "immediacy": .5}), Option("wait", {"daring": -1, "immediacy": -1})]


@pytest.fixture
def run(monkeypatch):
    def start(policy, seed="7"):
        monkeypatch.setenv(choice.VARIABLE, policy)
        monkeypatch.setenv(choice.SEED, seed)
        return NS()
    return start


def never():
    raise AssertionError("the options were worked out")


def test_baseline_is_the_default_and_works_nothing_out(monkeypatch):
    monkeypatch.delenv(choice.VARIABLE, raising=False)
    m = NS()
    a = ask(m, "win", "now", never, seat=0, turn=3)
    assert (a.name, a.policy, a.offered) == ("now", "baseline", ()) and not m.__dict__


def test_the_coin_is_even_over_two_and_over_three(run):
    m = run("explore")
    for options in (WIN[:2], WIN):
        n = Counter(ask(m, "win", "now", lambda: options, seat=s, turn=t, matters=len(options)).name for t in range(1500) for s in range(4))
        assert len(n) == len(options) and all(abs(v / 6000 - 1 / len(options)) < .03 for v in n.values())


def test_the_same_position_is_never_rolled_again(run):
    m = run("explore")
    first = ask(m, "win", "now", lambda: WIN, seat=1, turn=4, matters=("hand", 5))
    again = ask(m, "win", "now", never, seat=1, turn=4, matters=("hand", 5))
    assert again.name == first.name and again.held and not first.held
    assert ask(run("explore"), "win", "now", lambda: WIN[::-1], seat=1, turn=4, matters=("hand", 5)).name == first.name     # nor by another run or order


def test_another_seed_is_another_game(run):
    def games(seed):
        m = run("explore", seed)
        return [ask(m, "win", "now", lambda: WIN, seat=0, turn=t).name for t in range(40)]
    assert games("1") == games("1") != games("2")


def test_one_sound_option_is_no_choice(run):
    a = ask(run("explore"), "win", "now", lambda: WIN[2:], seat=0, turn=1)
    assert (a.name, a.chance) == ("wait", 1.0)
    assert ask(run("explore"), "win", "now", list, seat=0, turn=1).name == "now"


@pytest.mark.parametrize("posture,name", [({}, "shield"), ({"daring": 1}, "now"), ({"daring": -1}, "shield"), ({"daring": -1, "immediacy": -1}, "wait"),
                                          ({"immediacy": 1}, "now")])
def test_attributes_move_the_choice_and_a_neutral_posture_is_today(run, posture, name):
    assert ask(run("posture"), "win", "shield", lambda: WIN, seat=0, turn=1, posture=posture).name == name


def test_an_attempt_needs_one_chance_in_four_unless_waiting_does_not_better_it():
    assert worth_a_coin(.25, .9) and not worth_a_coin(.2, .5) and worth_a_coin(.1, .1) and not worth_a_coin(.1, None) and not worth_a_coin(0, 0)


def test_what_nobody_defined_is_refused(run):
    with pytest.raises(KeyError):
        ask(run("explore"), "gloat", "now", never, seat=0, turn=1)
    with pytest.raises(ValueError):
        ask(run("explore"), "win", "now", lambda: [Option("dance"), Option("now")], seat=0, turn=1)
    with pytest.raises(ValueError):
        ask(run("dice"), "win", "now", never, seat=0, turn=1)
    with pytest.raises(ValueError):
        ask(run("posture"), "win", "now", lambda: [Option("now", {"charm": 1}), Option("wait")], seat=0, turn=1)


def test_the_same_deal_gives_the_same_calls_and_another_deal_others(run):
    def calls(game_seed):
        m = run("explore")
        m.__dict__[choice.OWN] = choice.seed_of(game_seed)
        return [ask(m, "win", "now", lambda: WIN, seat=0, turn=t).name for t in range(40)]
    assert calls(1740) == calls(1740) != calls(1741)
    assert "1740" not in choice.seed_of(1740)


def test_a_pilot_is_given_the_seed_of_its_game():
    from commander_lab.players.base import SeatInfo
    from tests.test_win_commit import ROWS
    from tests.rogsi_rows import agent
    a = agent(next(iter(ROWS.values())))
    a.on_game_start(SeatInfo(game_id="g", seat=0, name="RogSi", commander=a.info.commander, decklist=a.info.decklist, choice_seed="abc"))
    assert a.memory.__dict__[choice.OWN] == "abc"
