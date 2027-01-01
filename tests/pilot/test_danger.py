"""What lies on the other side of the table is a danger by its power against our life: measured on 630 development games, where a point of an
opponent's power cost us 0.6 to 1 card, and the pilot had counted 0.02. So removal stayed in hand until we were dead (40 % of it was cast; the old
pilots cast 80 %). Counterexamples: no danger, no spell; and a creature that cannot attack is none."""

from __future__ import annotations

from test_unwritten import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks.recipe import Deck
from commander_lab.pilot.model.state import State, Thing, replace
from commander_lab.pilot.tactics.features import measure
from commander_lab.pilot.tactics.goodturn import develop
from commander_lab.pilot.tactics.value import value

DECK = Deck("plain", frozenset(), ())


def against(*theirs: str, life: int = 20, hand: str = "Murder", field: str = "Swamp|Swamp|Swamp|Swamp|Swamp") -> State:
    s = at(field, hand=hand)
    foe = replace(s.others[0], battlefield=tuple(Thing(f"t{k}", find(n)) for k, n in enumerate(theirs)))
    return replace(s.with_me(life=life), others=(foe, *s.others[1:]))


def clock(s: State) -> float:
    return measure(s, DECK)["their_clock"]


def test_the_same_creature_is_worse_the_less_life_we_have() -> None:
    assert 0 < clock(against("Steel Golem", "Avenger of Zendikar", life=40)) < clock(against("Steel Golem", "Avenger of Zendikar", life=10))
    assert clock(against()) == 0


def test_a_big_creature_is_killed_when_it_presses_us() -> None:
    plan = develop(against("Abhorrent Overlord", "Avenger of Zendikar", life=14), DECK)
    assert plan is not None and any(a.source is not None and a.source.name == "Murder" for a in plan.steps)


def test_the_bigger_one_is_chosen() -> None:
    plan = develop(against("Llanowar Elves", "Abhorrent Overlord", life=14), DECK)
    assert plan is not None
    [cast] = [a for a in plan.steps if a.source is not None and a.source.name == "Murder"]
    assert [t.name for t in cast.targets] == ["Abhorrent Overlord"]


def test_a_small_one_is_not_worth_the_card() -> None:
    plan = develop(against("Llanowar Elves", life=38), DECK)
    assert plan is None or not any(a.source is not None and a.source.name == "Murder" for a in plan.steps)


def test_what_cannot_attack_is_no_danger() -> None:
    assert clock(against("Wall of Omens")) == clock(against())


def test_who_is_out_is_no_danger() -> None:
    s = against("Abhorrent Overlord")
    gone = replace(s, others=(replace(s.others[0], life=0), *s.others[1:]))
    assert clock(gone) == 0


def test_a_position_without_it_is_better() -> None:
    assert value(against("Abhorrent Overlord"), DECK) < value(against(), DECK) - 1
