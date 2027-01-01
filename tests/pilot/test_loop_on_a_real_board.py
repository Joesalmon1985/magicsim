"""A loop that the model has proven on a board of its own must be found on one the engine describes: with the numbers it gives for power,
with the outlet in play already, and among the tokens the loop makes. Found with Ultron's combination in XMage."""

import pytest
from test_unwritten import at

from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.choices import given_up
from commander_lab.pilot.model.state import State, Thing, replace
from commander_lab.pilot.cards import find
from commander_lab.pilot.tactics import endless

LOOP = ("Scrap Trawler", "Myr Retriever", "Ugin, the Ineffable", "Ashnod's Altar")
OUTLET = "Glaring Fleshraker"


def told(s: State) -> State:
    """As the engine tells it: every creature with its power as a number."""
    return s.with_me(battlefield=tuple(replace(t, power=t.card.power, toughness=t.card.toughness) if t.card.is_creature else t for t in s.me.battlefield))


def board(*more: str) -> State:
    s = told(at("|".join((*(n for n in LOOP if n != "Scrap Trawler"), *more))))
    return s.with_me(graveyard=(Thing("gone", find("Scrap Trawler")),))


def hurts(e: endless.Endless) -> bool:
    return e.wins or "damage" in dict(e.gives)


def test_a_creature_cast_again_is_as_good_as_the_one_the_engine_described() -> None:
    e = endless.find(board(), frozenset(LOOP))
    assert e is not None and dict(e.gives)["mana"] >= 2


def test_the_outlet_in_play_is_not_fed_to_the_loop() -> None:
    e = endless.find(board(OUTLET), frozenset({*LOOP, OUTLET}), wanted=hurts, spared=frozenset({OUTLET}))
    assert e is not None and dict(e.gives)["damage"] >= 2
    assert not any(r.name == OUTLET for a in (*e.start, *e.turn) for r in a.payment.sacrificed)


def test_and_it_goes_on_when_the_board_is_full_of_its_tokens() -> None:
    s, w = board(OUTLET), frozenset({*LOOP, OUTLET})
    e = endless.find(s, w, wanted=hurts, spared=frozenset({OUTLET}))
    for _ in range(4):
        for a in (*e.start, *e.turn):
            s = apply(s, a)
        assert not s.stopped
        e = endless.find(s, w, wanted=hurts, spared=frozenset({OUTLET}))
        assert e is not None
    assert sum(t.token for t in s.me.battlefield) >= 4


@pytest.mark.parametrize("n", (1, 2, 3))
def test_tokens_that_are_alike_do_not_hide_a_card(n: int) -> None:
    s = at("Myr Retriever")
    spawn = find("token|Eldrazi Spawn|0/1||Eldrazi Spawn|creature||C")
    fit = [*(Thing(f"t{k}", spawn, token=True) for k in range(9)), s.me.battlefield[0]]
    sets = given_up(s, fit, n)
    assert any(s.me.battlefield[0] in g for g in sets) and all(len(g) == n for g in sets)


def test_one_that_became_smaller_is_worse() -> None:
    a = at("Myr Retriever").me.battlefield[0]
    assert endless._as_good(replace(a, power=None), replace(a, power=3))
    assert not endless._as_good(replace(a, power=0), replace(a, power=1))
