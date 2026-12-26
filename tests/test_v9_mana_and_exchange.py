"""Two findings of the review before round 23: the colours a source makes for legendary spells alone are the card model's too, and hands are
compared only until the answer is certain."""
import random

import pytest

from commander_lab.agents.csi import exchange as X
from commander_lab.agents.csi import model as M
from commander_lab.agents.csi import resources
from tests.test_win_exec import CAT

HALFLING = "Delighted Halfling"
TWO = M.Src("Mana Confluence", "WUBRG", 1, land=True)


def halfling():
    return M.as_src(HALFLING, [resources.Source(id="p1", name=HALFLING, entry="p1", units=(frozenset("C"),)),
                               resources.Source(id="p1", name=HALFLING, entry="p1", units=(frozenset("WUBRG"),), spend="legendary")])


def test_colours_for_legends_pay_for_a_legend_and_for_nothing_else():
    src = halfling()
    assert src.colours == "C" and set(src.legend) == set("WUBRG")
    s = M.AState(hand=("Kinnan, Bonder Prodigy", "Growth Spiral"), sources=(src, TWO), life=40)
    cost = M.parse("{G}{U}")
    assert M.pay_typed(s, cost, ()) is None
    paid = M.pay_typed(s, cost, (), legend=True)
    assert paid is not None and not paid.sources and src in paid.tapped          # as it was: next turn it makes the same again
    assert M.apply(s, M.Act("cast", "Kinnan, Bonder Prodigy"), CAT) is not None
    assert M.cast_from_command(s, "Kinnan, Bonder Prodigy", "{G}{U}") is not None


def test_a_payment_that_needs_no_such_colour_is_the_plain_one():
    s = M.AState(hand=(), sources=(halfling(), TWO), life=40)
    assert M.pay_typed(s, M.parse("{1}{U}"), (), legend=True) == M.pay_typed(s, M.parse("{1}{U}"), ())


@pytest.mark.parametrize("seed", range(40))
def test_hands_are_compared_only_until_the_answer_is_certain(monkeypatch, seed):
    """The same answer as from all the deals, with fewer of them."""
    rng = random.Random(seed)
    p_old, p_new, theirs = rng.choice((0, .1, .4)), rng.choice((0, .2, .5, .9)), rng.choice((0, .3, .86, .97))
    wins = [(rng.random() < p_old, rng.random() < p_new) for _ in range(X.DEALS)]
    asked = []

    def _wins(_V, s, _cat, _later):
        asked.append(s)
        return wins[(len(asked) - 1) // 2][(len(asked) - 1) % 2]
    monkeypatch.setattr(X, "_wins", _wins)
    names = frozenset(f"card {i}" for i in range(60))
    s = M.AState(hand=("Windfall",), sources=(), library=names, library_size=60, life=40)
    old, new = X.shares(None, s, s, 7, None, theirs)
    all_old, all_new = (sum(w[k] for w in wins) / X.DEALS for k in (0, 1))
    half = sum(w[1] for w in wins[:X.DEALS // 2]) <= sum(w[0] for w in wins[:X.DEALS // 2])
    assert (new * (1 - theirs) >= old + X.GAIN) == (not half and all_new * (1 - theirs) >= all_old + X.GAIN) or half and new <= old
    assert len(asked) <= 2 * X.DEALS and (theirs < .8 or len(asked) < 2 * X.DEALS)
