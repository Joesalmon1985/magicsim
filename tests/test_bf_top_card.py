"""Necropotence with a card known on top of the library (tr-r15 gf-fresh-06 row 45: Imperial Seal had put Underworld Breach there, {B}{B}{B}
was floating, and Necropotence was vetoed as if it lost the Breach; Ragavan exiled it from the library before it was drawn)."""
import json
from pathlib import Path

import pytest

from commander_lab.agents.csi import planner as P
from commander_lab.agents.csi.model import BREACH, Act, apply, replace
from commander_lab.agents.csi.planner import Params, Valuer
from tests.test_bf_tutors import _play
from tests.test_bluefarm_boards import CAT

ROWS = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/bf-top-card.json").read_text(encoding="utf-8"))
NECRO = "Necropotence"


@pytest.fixture(scope="module")
def played():
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
        yield _play(ROWS["seal"])


@pytest.fixture
def after(played):
    s = played[2].csi_last.state
    if not s.pool:                                                 # the ritual and Necropotence are one plan now: the state it was made in is the one before the ritual
        s = apply(s, Act("cast", "Dark Ritual"), CAT)
    assert s.top == (BREACH,) and s.pool == (("B", 3),)
    return Valuer(CAT, Params())._end_of_turn(apply(s, Act("cast", NECRO), CAT))


def p_next(s):
    return Valuer(CAT, Params()).p_next(s)[0]


def test_necropotence_is_cast_with_the_breach_on_top(played):
    name, d, _ = played
    assert name == NECRO and "drops the plan value" not in d.rationale, d.rationale


def test_the_known_card_is_counted_with_the_cards_paid_for(after):
    assert p_next(after) > 0.9
    # the same library with the Breach somewhere in it: what the cards promise without it
    assert p_next(replace(after, top=())) < 0.6


def test_a_known_card_that_does_nothing_promises_no_win(after):
    assert "Mental Misstep" in after.library
    assert p_next(replace(after, top=("Mental Misstep",))) < 0.6


def test_no_card_is_paid_for_at_the_life_floor(after):
    V = Valuer(CAT, Params())
    low = replace(after, life=Params().necro_life_floor)
    assert V._dig(low) is None                                     # no card, the known one included
    asked = []
    V._dealt = lambda s, n: asked.append(n) or 0.0
    V._dig(after)
    assert asked == [min(after.life - Params().necro_life_floor, Params().necro_hand - len(after.hand))]
    V._dig(replace(after, life=12))
    assert asked[-1] == 2


def test_a_hand_may_not_use_more_than_cleanup_leaves(after, monkeypatch):
    whole = Valuer(CAT, Params())._dealt(after, 10)
    monkeypatch.setattr(P, "SEVEN", 0)
    assert whole > 0.9 and Valuer(CAT, Params())._dealt(after, 10) == 0.0


def test_the_hands_are_dealt_from_the_names_alone(after):
    lib = sorted(after.library)
    a, b = (Valuer(CAT, Params())._dealt(replace(after, library=frozenset(x)), 10) for x in (lib, reversed(lib)))
    assert a == b


def test_a_card_in_hand_is_safer_than_one_on_top(played):
    s = Valuer(CAT, Params())._end_of_turn(played[2].csi_last.state)
    top = p_next(s)
    held = p_next(replace(s, hand=(*s.hand, BREACH), top=(), library=s.library - {BREACH}))
    assert held == 1.0 and top == pytest.approx(1 - P.EXPOSED)
    # a win that does not need the card on top is not the less sure for it
    other = replace(s, hand=(*s.hand, BREACH), library=s.library - {BREACH}, top=("Mental Misstep",))
    assert p_next(other) == 1.0


def test_a_card_on_top_is_exposed_though_no_step_names_it():
    """An escaped Gamble may discard the Lion's Eye Diamond we drew: the win counts on it and no step says so."""
    from tests.test_bf_tutors import ROWS as T, _play
    from commander_lab.agents.csi import planner as P
    seen, real = {}, P.Valuer.p_next

    def look(self, s):
        out = real(self, s)
        if s.top:
            seen[s.top[0]] = out[0]
        return out
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
        mp.setattr(P.Valuer, "p_next", look)
        name, d, _ = _play(T["seal-pick"])
    assert name == "Grinding Station", d.rationale
    assert seen["Lion's Eye Diamond"] == seen["Grinding Station"] == pytest.approx(1 - P.EXPOSED)
