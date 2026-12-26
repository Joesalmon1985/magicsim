"""The last cards of a library: a used finisher is brought back by a permanent already in play, and no deck draws more cards than are left."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.agents.csi import combat, kinnan_dev
from commander_lab.agents.csi import win_search as W
from tests import test_r21_planning as planning
from tests.test_kin_returns import ENDURANCE, FINALE, rich
from tests.test_rog_rounds import SPEC, _ctx

ROWS = json.loads((Path(__file__).parent / "fixtures" / "last-cards.json").read_text(encoding="utf-8"))
HORROR, TURTLE, RING = "Hullbreaker Horror", "Colossal Skyturtle", "The One Ring"
RING_TEXT = "{T}: Put a burden counter on {this}, then draw a card for each burden counter on {this}."


@pytest.fixture(autouse=True)
def fixed(monkeypatch):
    monkeypatch.setenv("COMMANDER_LAB_DETERMINISTIC", "1")
    monkeypatch.setattr(planning, "ROWS", ROWS)


def without(*names):
    """These cards are in exile: a card that is nowhere to be seen would count as one of the library."""
    def f(_row, me):
        me["exile"] = (me.get("exile") or []) + [{"name": p["name"]} for p in me["battlefield"] if p["name"] in names]
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] not in names]
    return f


@pytest.mark.parametrize("key", ["giver in play", "ring"])
def test_a_permanent_in_play_brings_the_used_finisher_back(key):
    _name, why = planning.ask(key)
    assert "committed win" in why and "returns a permanent" in why and f"finish {FINALE}" in why, why


def test_the_other_giver_does_it_too():
    why = planning.ask("giver in play", without(TURTLE))[1]
    assert f"cast {ENDURANCE} -> Kinnan" in why and f"finish {FINALE}" in why, why


def test_without_the_creature_that_returns_it_nothing_comes_back():
    assert "returns a permanent" not in planning.ask("giver in play", without(HORROR))[1]
    assert not W._taken_up(rich(hand=("Lotus Petal",), bf=(ENDURANCE,)))


def test_what_gives_it_back_is_taken_up_by_any_spell():
    (st, q), *_ = W._again(rich(hand=("Lotus Petal",), bf=(ENDURANCE, HORROR)))
    assert st.name == "Lotus Petal" and st.clear and ENDURANCE in q.hand and not any(p.name == ENDURANCE for p in q.bf)
    assert W._again(q)[0][0].name == ENDURANCE
    assert not W._again(rich(hand=(), bf=(ENDURANCE, HORROR)))                      # no spell sets the trigger off
    assert not W._again(rich(hand=("Lotus Petal",), bf=(ENDURANCE, HORROR), gy=()))        # nothing was used


@pytest.mark.parametrize("text,counters,n", [
    (RING_TEXT, {"burden": 1}, 2), (RING_TEXT, {}, 1), ("Draw three cards, then put two cards from your hand on top of your library in any order.", {}, 3),
    ("Draw a card.", {}, 1), ("You may draw two cards.", {}, 0), ("Target player draws three cards.", {}, 0),
    ("Each player shuffles their hand and graveyard into their library, then draws seven cards.", {}, 0), ("Choose one &mdash; Draw two cards.", {}, 0),
    ("Scry 1, then reveal the top card of your library.", {}, 0)])
def test_the_cards_a_play_draws_for_sure(text, counters, n):
    assert combat.sure_draws(text, counters) == n


@pytest.mark.parametrize("left,burden,barred", [(1, 1, True), (2, 1, False), (2, 2, True), (1, 0, False), (40, 5, False)])
def test_no_permanent_draws_more_than_the_library_holds(left, burden, barred):
    ctx = _ctx(library=left, main=True, choices=[{"name": RING, "id": "r", "action": "activate", "playable_abilities": [RING_TEXT[:48] + "..."]}])
    ctx.view.me.battlefield = [SimpleNamespace(id="r", name=RING, rules=[RING_TEXT], counters={"burden": burden}, tapped=False)]
    assert bool(combat.empty_library(SPEC, ctx)) is barred


def test_a_spell_is_judged_the_same_way_for_every_deck():
    offers = [{"name": n, "id": n, "action": "cast"} for n in ("Brainstorm", "Sol Ring", "Borne Upon a Wind")]
    assert {r.params["choice"] for r in combat.empty_library(SPEC, _ctx(library=2, choices=offers))} == {"Brainstorm"}
    assert combat.empty_library(SPEC, _ctx(library=3, choices=offers)) == []


@pytest.mark.parametrize("left,ours,barred", [(2, False, True), (2, True, False), (1, True, True), (3, False, False)])
def test_an_optional_draw_keeps_a_card_for_our_draw_step(left, ours, barred):
    ctx = _ctx(library=left, kind="ask", message="You may draw two cards. Use it?")
    ctx.view.my_turn = ours
    assert bool(combat.empty_library(SPEC, ctx)) is barred


def test_a_set_up_leaves_a_card_to_draw():
    ability = SimpleNamespace(effect=RING_TEXT.split(": ", 1)[1])
    leaves = lambda left, burden: kinnan_dev._leaves_one(SimpleNamespace(lib_size=left), SimpleNamespace(counters={"burden": burden}), ability)
    assert leaves(3, 1) and not leaves(2, 1) and not leaves(1, 0)


def test_the_recorded_draw_is_refused_where_no_win_is_left():
    assert planning.ask("ring", without(HORROR))[0] != RING
