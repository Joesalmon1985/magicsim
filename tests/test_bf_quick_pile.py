"""A pile holds mana when mana is what is missing (tr-r15c gf-fresh-01 row 27: Underworld Breach and Lion's Eye Diamond in the graveyard,
Sevinne's Reclamation, Cabal Ritual and Gifts Ungiven in hand; Gifts took four combination pieces and won in no split that turn, Kinnan
won before the next one)."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import bf_model
from commander_lab.agents.csi.model import BREACH, FREEZE, LED, RECLAIM, Act, Src, replace
from commander_lab.agents.csi.planner import Params, Valuer
from tests.test_bf_tutors import _play
from tests.test_bluefarm_boards import CAT, state

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-quick-pile.json").read_text(encoding="utf-8"))
GIFTS = "Gifts Ungiven"
LIB = frozenset({FREEZE, "City of Brass", "Lotus Petal", "Dark Ritual", "Chrome Mox", "Thassa's Oracle", "Demonic Consultation", "Tainted Pact", "Tundra"})


@pytest.fixture(autouse=True)
def _exact(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")


def ready(**kw):
    """The ritual resolved: {B}{B}{B}{C} floating and an Island."""
    s = state((), hand=(GIFTS, RECLAIM, "Rhystic Study"), gy=(BREACH, LED, "Intuition", "Cabal Ritual"), pool=(("B", 3), ("C", 1)))
    return replace(s, library=LIB, sources=(Src("Island", "U", land=True),), land_drop=True, storm=1, **kw)


def fast(p):
    return FREEZE in p and not set(p) & {"Thassa's Oracle", "Demonic Consultation", "Tainted Pact"}


def test_the_ritual_goes_first_for_the_pile_that_may_win_at_once():
    name, d, *_ = _play(ROWS["gifts"])
    assert name == "Cabal Ritual", d.rationale[:300]


def test_that_pile_wins_in_half_of_the_splits_and_next_turn_in_the_others():
    s = ready()
    pile = next(p for p in bf_model.piles(s, 4, lambda c: True) if fast(p))
    v = Valuer(CAT, Params())
    got = bf_model.splits(s, Act("cast", GIFTS, "pile", pile), CAT)
    won = [bool(v.win(x).won) for x in got]
    assert len(got) == 6 and sum(won) == 3
    # the splits that hand over Brain Freeze are the ones a mana short
    assert all((FREEZE in x.hand) != w for x, w in zip(got, won))


def test_no_mana_pile_without_the_diamond_or_a_way_to_breach():
    assert not any(fast(p) for p in bf_model.piles(replace(ready(), graveyard=frozenset({BREACH, "Intuition"})), 4, lambda c: True))
    assert not any(fast(p) for p in bf_model.piles(replace(ready(), hand=(GIFTS,)), 4, lambda c: True))


def test_none_for_another_turn_and_no_land_without_a_drop():
    assert not any(fast(p) for p in bf_model.piles(ready(later=True), 4, lambda c: True))
    s = replace(ready(), land_drop=False)
    assert not any("City of Brass" in p for p in bf_model.piles(s, 4, lambda c: True) if fast(p))
    assert "City of Brass" in bf_model.quick_mana(ready()) and "City of Brass" not in bf_model.quick_mana(s)
