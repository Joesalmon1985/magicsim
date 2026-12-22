"""A land or a rock is worth the tutor or draw engine it makes castable this turn (tr-r11e fresh-11: three mana went to Tymna,
and the land played after her would have made four for Gifts Ungiven, which wins the next turn against five splits in six)."""
import json
from dataclasses import replace
from pathlib import Path

from commander_lab.agents.csi import specialist as S
from commander_lab.agents.csi.bf_model import apply
from commander_lab.agents.csi.model import Act
from tests.test_bf_tutors import _counted_limits, _play  # noqa: F401
from tests.test_bluefarm_boards import CAT

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-follow.json").read_text(encoding="utf-8"))
GIFTS, LAND = "Gifts Ungiven", Act("land", "Tundra")


def _state():
    name, d, ag = _play(ROWS["land-then-gifts"])
    return name, d, ag, ag.csi_last.state


def test_the_land_comes_first_for_the_spell_it_pays_for():
    name, d, _ag, _s = _state()
    assert name == "Tundra" and "progress" in d.rationale, d.rationale


def test_the_spell_is_valued_after_the_land():
    _n, _d, ag, s = _state()
    V, more = ag.csi_valuer, {"Underworld Breach", "Lion's Eye Diamond", "Brain Freeze", "Sevinne's Reclamation"}
    V.start_decision(whole=False)
    nxt = apply(s, LAND, CAT)
    val, end = S._spell_follow_up(V, s, LAND, nxt, CAT, more, 8.0)
    assert val.p_next > 0.3 and GIFTS in end.graveyard          # the split that is worst for us
    # a next turn that already wins as often is no reason to choose the land for it
    assert S._spell_follow_up(V, s, LAND, nxt, CAT, more, 8.0, val.p_next - 0.1) is None
    # nothing better than the play it competes with, nothing newly castable, and no mana play: no follow-up
    assert S._spell_follow_up(V, s, LAND, nxt, CAT, more, 1000.0) is None
    bare = replace(s, hand=tuple(h for h in s.hand if h != GIFTS))
    assert S._spell_follow_up(V, bare, LAND, apply(bare, LAND, CAT), CAT, more, 0.0) is None
    paid = replace(s, sources=s.sources + nxt.sources[-1:])     # four mana already: Gifts is a choice of its own
    assert S._spell_follow_up(V, paid, LAND, apply(paid, LAND, CAT), CAT, more, 0.0) is None
