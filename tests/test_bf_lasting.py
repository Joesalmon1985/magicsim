"""A land sacrificed to Rain of Filth makes no mana next turn (tr-r15 ia-fresh-02 rows 113-119: three lands went into Necropotence for a
37% chance to win next turn, counted with the mana of those very lands; it was 12%, and one land was left)."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi.model import SACRIFICE, Act, AState, Src, apply, dig_probability, lasting, next_turn, replace
from commander_lab.agents.csi.planner import Params, Valuer, colour_fit, uncastable_next
from tests.test_bf_payoff import interactive
from tests.test_bluefarm_boards import CAT

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-lasting.json").read_text(encoding="utf-8"))
NECRO = "Necropotence"


@pytest.fixture(scope="module")
def played():
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
        return interactive(ROWS["lands"])


def test_the_lands_are_not_given_for_necropotence(played):
    name, d, _ = played
    assert name != NECRO, d.rationale


def test_what_the_sacrifice_leaves(played):
    s = played[2].csi_last.state
    assert len([x for x in s.sources if x.name.endswith(SACRIFICE)]) == 3 and len(lasting(s)) == 3
    after = apply(s, Act("cast", NECRO), CAT)
    assert lasting(after) == () and next_turn(after).sources == ()
    # the same cards in the same life total, with the lands still there
    kept = replace(after, sacrificed=frozenset())
    assert dig_probability(after, 10, CAT) < dig_probability(kept, 10, CAT) / 2
    assert colour_fit(after) == 0.0 < colour_fit(kept)
    assert uncastable_next(after, CAT) > uncastable_next(kept, CAT)


def test_necropotence_paid_with_a_ritual_keeps_its_worth():
    # nothing sacrificed: the lands that paid are untapped next turn
    s = AState(hand=(NECRO, "Dark Ritual"), sources=(Src("Swamp", "B", land=True),), tapped=(Src("Underground Sea", "UB", land=True),),
               library=frozenset({"Thassa's Oracle", "Demonic Consultation", "Lotus Petal"}), library_size=60, life=40)
    after = apply(apply(s, Act("cast", "Dark Ritual"), CAT), Act("cast", NECRO), CAT)
    assert [x.name for x in lasting(after)] == ["Underground Sea", "Swamp"]


def test_a_sacrificed_land_alone_is_gone():
    lands = (Src("Swamp", "B", land=True), Src("Badlands", "BR", land=True))
    s = AState(hand=(), sources=(Src("Sol Ring", "C", 2),), tapped=lands, sacrificed=frozenset({"Badlands"}), library_size=60)
    assert [x.name for x in lasting(s)] == ["Sol Ring", "Swamp"]
    assert Valuer(CAT, Params()).progress(s) < Valuer(CAT, Params()).progress(replace(s, sacrificed=frozenset()))
