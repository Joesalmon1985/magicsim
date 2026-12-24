"""Who gets a card with us (csi/gift.py): Wishclaw Talisman's next owner, Scheming Symmetry's second searcher."""
import copy
import json

import pytest

from commander_lab.agents.csi import skips
from tests.test_pact_debt import ROOT, _pilot, _request

ROWS = json.loads((ROOT / "tests/fixtures/gift.json").read_text(encoding="utf-8"))
OTHERS = ["Hashaton", "RogThras", "Sisay"]


def _who(deck, key, turns=None, seen=None, last=None, row=None, before=None):
    """The answer; without ``turns`` the clock's own."""
    p, row = _pilot(deck), row or copy.deepcopy(ROWS[key])
    if turns is not None:
        def helped(ctx, names, cost=0):
            seen is None or seen.append(cost)
            return [(turns[n], n) for n in names if n in turns]
        p.csi.interact.helped = helped
    if last:
        p.memory.__dict__.setdefault(skips.MEM, {})["before_us"] = last
    if before:
        before(p, row)
    got = p.decide(_request(row))
    return next(c["name"] for c in row["legal"]["choices"] if c.get("id") == got.params["choice"])


@pytest.mark.parametrize("deck, key", [("RogSi", "talisman"), ("Hashaton", "symmetry")])
def test_the_furthest_from_a_win_gets_the_card(deck, key):
    others = [c["name"] for c in ROWS[key]["legal"]["choices"]]
    for far in others:
        assert _who(deck, key, {n: 3.0 if n == far else 0.5 for n in others}) == far


def test_the_talismans_cost_is_told_to_the_clock():
    seen = []
    _who("RogSi", "talisman", {"Hashaton": 0.0, "RogThras": 2.0, "Sisay": 1.0}, seen)
    assert set(seen) == {1}


def test_of_equal_ones_the_last_to_play_gets_it():
    for last in OTHERS:
        assert _who("RogSi", "talisman", dict.fromkeys(OTHERS, 1.0), last=last) == last
        assert _who("RogSi", "talisman", {n: 0.0 if n == last else 1.0 for n in OTHERS}, last=last) != last       # not when it is nearer a win


@pytest.mark.parametrize("turns", [{}, {"RogThras": 9.0}])
def test_a_clock_that_does_not_say_of_everyone_is_not_asked(turns):
    row = copy.deepcopy(ROWS["talisman"])
    for b in row["observation"]["board"]:
        if b["name"] == "Sisay":
            b["hand_size"], b["battlefield"] = 0, []
    assert _who("RogSi", "talisman", turns, row=row) == "Sisay"


@pytest.mark.parametrize("level", [1, 2, 3, 4])
def test_what_a_plan_says_of_that_prompt_goes_first(level):
    def plan(p, row):
        inner = p.csi._evaluate
        p.csi._evaluate = lambda ctx: inner(ctx) + [p.csi.rec({"choice": "p1"}, 5.0, "the plan's own", csi_level=level)]
    assert _who("RogSi", "talisman", {"Hashaton": 0.0, "RogThras": 2.0, "Sisay": 1.0}, before=plan) == "Hashaton"
