"""Drawing the library under Orcish Bowmasters: the engine first brings out the creature whose trigger returns them (tr-r15b ia-seen-01,
Kinnan's fifth turn: Basalt Monolith under Nyxbloom Ancient, Treasure Vault, Hullbreaker Horror and Delighted Halfling in hand)."""
from __future__ import annotations

import json

from commander_lab.agents.csi import win_search as W
from tests.test_kin_turns import replayed
from tests.test_win_exec import BASALT, KINNAN, ROOT, board

ROWS = json.loads((ROOT / "tests/fixtures/kin-painers.json").read_text(encoding="utf-8"))
HORROR, BOWMASTERS = "Hullbreaker Horror", "Orcish Bowmasters"


def table(hand=(HORROR, "Delighted Halfling"), theirs=(BOWMASTERS,), life=31):
    return board([KINNAN, BASALT, "Nyxbloom Ancient", "Treasure Vault", "Forest", "Island"], hand, theirs=theirs, life=life)


def names(p):
    r = W.prove(p)
    return [(s.kind, s.name) for s in r.steps] if r is not None else None


def test_the_recorded_turn_is_won():
    (name, d), = replayed(ROWS["horror"])
    assert name == BASALT and "committed win" in d.rationale


def test_the_horror_comes_first_and_another_spell_returns_them():
    got = names(table())
    assert got is not None and got.index(("cast", HORROR)) < got.index(("cast", "Delighted Halfling")) < got.index(("draw", "Thrasios, Triton Hero"))


def test_without_a_second_spell_nothing_returns_them():
    p = table(hand=(HORROR,))
    p.inf = True
    assert W._clear_the_way(p) == []


def test_it_is_not_cast_for_nothing():
    p = table(theirs=())
    p.inf = True
    assert W._clear_the_way(p) == [] and names(table(theirs=())) is not None
    p = table()
    assert W._clear_the_way(p) == []                                            # no engine runs yet
