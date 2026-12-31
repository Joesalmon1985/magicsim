"""Loops found from what cards do and never from their names, and near misses that are none."""

from __future__ import annotations

import pytest

from commander_lab.pilot.budget import purse
from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import deck_from, made
from commander_lab.pilot.decks.recipe import Deck, ENGINE, WIN
from commander_lab.pilot.model.state import Side, State, Thing, replace
from commander_lab.pilot.tactics import endless, loops, planner


def at(field: str = "", hand: str = "", grave: str = "", pool: str = "BBGGRRUUWW") -> State:
    def zone(text: str, p: str) -> tuple[Thing, ...]:
        return tuple(Thing(f"{p}{k}", find(n)) for k, n in enumerate(text.split("|")) if n)
    others = tuple(Side(n, 40, 4, 80, id=n) for n in "abc")
    return State(Side("me", 40, 0, 60, zone(field, "f"), zone(grave, "g"), id="me"), zone(hand, "h"), others, round=6, active="me",
                 step="PRECOMBAT_MAIN", colours="WUBRG", pool=pool)


def look(s: State, *names: str) -> endless.Endless | None:
    with purse(60_000):
        return endless.find(s, frozenset(names))


@pytest.mark.parametrize("one,other,each", [("Basalt Monolith", "Kinnan, Bonder Prodigy", 1), ("Basalt Monolith", "Nyxbloom Ancient", 6), ("Grim Monolith", "Nyxbloom Ancient", 5)])
def test_mana_without_end_and_none_with_one_of_the_two(one: str, other: str, each: int) -> None:
    e = look(at(f"{one}|{other}"), one, other)
    assert e is not None and dict(e.gives) == {"mana": each} and not e.eats
    for alone in (one, other):
        less = look(at(alone), alone)
        assert less is None or not less.gives


def test_a_source_that_makes_just_what_it_costs_to_wake_gives_nothing() -> None:
    e = look(at("Grim Monolith|Kinnan, Bonder Prodigy"), "Grim Monolith", "Kinnan, Bonder Prodigy")
    assert e is not None and not e.gives


def test_colours_that_run_out_are_no_loop() -> None:
    """Ten turns could be paid with what floats: that is not without end."""
    s = at("Grim Monolith", pool="C" * 30)
    assert look(s, "Grim Monolith") is None


def test_a_win_at_once_is_found_only_with_both() -> None:
    both = at(hand="Demonic Consultation|Thassa's Oracle")
    e = look(both, "Demonic Consultation", "Thassa's Oracle")
    assert e is not None and e.wins and not e.turn
    assert look(at(hand="Thassa's Oracle"), "Thassa's Oracle") is None
    assert look(at(hand="Demonic Consultation"), "Demonic Consultation") is None


def test_not_enough_mana_to_begin() -> None:
    assert look(at(hand="Demonic Consultation|Thassa's Oracle", pool="B"), "Demonic Consultation", "Thassa's Oracle") is None


def test_what_a_loop_pays_in_life_is_no_loop() -> None:
    assert look(at("Necropotence"), "Necropotence") is None


def test_no_worse_sees_what_is_missing() -> None:
    s = at("Basalt Monolith|Sol Ring", "Brain Freeze")
    assert endless.no_worse(s, s)
    here = s.me.battlefield
    assert not endless.no_worse(replace(s, me=replace(s.me, battlefield=here[:1])), s)
    assert not endless.no_worse(replace(s, me=replace(s.me, battlefield=(replace(here[0], tapped=True), here[1]))), s)
    assert not endless.no_worse(replace(s, hand=()), s) and not endless.no_worse(replace(s, pool="U"), s)
    assert not endless.no_worse(replace(s, me=replace(s.me, battlefield=(replace(here[0], sick=True), here[1]))), s)
    cat = at("Peregrine Drake")                       # it never taps: that it came just now takes nothing from the loop
    assert endless.no_worse(replace(cat, me=replace(cat.me, battlefield=(replace(cat.me.battlefield[0], sick=True),))), cat)


def test_every_made_recipe_is_well_formed() -> None:
    for r in made.known():
        assert r.aim in (WIN, ENGINE) and all(len(g) == 1 for g in r.pieces) and set(r.loop_needs) <= {g[0] for g in r.pieces}
        assert r.aim == WIN or r.loop


def test_a_list_gets_only_what_it_holds_whole_and_the_six_decks_keep_theirs() -> None:
    r = next(r for r in made.known() if len(r.pieces) == 2)
    a, b = r.pieces[0][0], r.pieces[1][0]
    assert r in made.of_list([a, b, "Sol Ring"]) and r not in made.of_list([a, "Sol Ring"])
    assert len(made.of_list([g[0] for r in made.known() for g in r.pieces])) <= made.MOST
    kinnan = deck_from(("Kinnan, Bonder Prodigy",), ["Basalt Monolith"])
    assert kinnan.name != "put together" and not any(x in made.known() for x in kinnan.recipes)


def test_the_planner_plays_a_made_engine() -> None:
    r = next(r for r in made.known() if r.aim == ENGINE and {g[0] for g in r.pieces} == {"Basalt Monolith", "Kinnan, Bonder Prodigy"})
    s = at("Kinnan, Bonder Prodigy", "Basalt Monolith")
    plan = planner.of_recipe(s, Deck("one", frozenset(), (r,)), r)
    assert plan is not None and loops.can_start(plan.after, r) and loops.run(plan.after, r, lambda x: len(x.pool) >= 40) is not None
