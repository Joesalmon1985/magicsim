"""21 combat damage from one commander kills, whatever life is left. The pilot did not count it at all: one loss in fifteen, and one of them at 42
life to its own stolen commander, after an attack with every creature."""

from __future__ import annotations

from test_unwritten import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks.recipe import Deck
from commander_lab.pilot.model.read import _dealt
from commander_lab.pilot.model.state import Assault, State, Thing, replace
from commander_lab.pilot.tactics.combat import strike
from commander_lab.pilot.tactics.defence import _deadly, fought
from commander_lab.pilot.tactics.features import measure

DECK = Deck("plain", frozenset(), ())


def facing(dealt: int | None, field: str = "Swamp", power: int = 6, life: int = 40) -> State:
    """An opponent's creature that did us so much combat damage as a commander; None: it is none."""
    s = at(field, life=life)
    it = Thing("x", find("Steel Golem"), power=power, toughness=6, dealt=None if dealt is None else (("me", dealt),) if dealt else ())
    return replace(s, others=(replace(s.others[0], battlefield=(it,)), *s.others[1:]))


def hit(s: State) -> State:
    return fought(s, (Assault(s.others[0].battlefield[0].ref, "me"),))


def test_it_is_read_where_the_engine_writes_it() -> None:
    rules = ("Flying", "Commander 1 time played from the command zone.", "Commander did 15 combat damage to player me.", "Commander did 3 combat damage to player a b.")
    assert _dealt(rules) == (("a b", 3), ("me", 15))
    assert _dealt(("Commander 2 times played from the command zone.",)) == ()
    assert _dealt(("Flying", "Commander creatures you own have haste.")) is None


def test_the_blow_that_makes_21_kills() -> None:
    assert hit(facing(15)).lost
    assert not hit(facing(14)).lost
    assert not hit(facing(None)).lost


def test_an_open_board_is_deadly_and_a_blocker_is_enough() -> None:
    assert _deadly(facing(15))
    assert not _deadly(facing(15, "Swamp|Steel Golem"))
    assert not _deadly(facing(0)) and not _deadly(facing(None))
    assert _deadly(facing(11))                                     # two more blows: an effect may double the next


def test_it_is_a_danger_before_it_kills() -> None:
    clock = [measure(facing(n), DECK)["their_clock"] for n in (None, 9, 15)]
    assert clock[0] < clock[1] < clock[2]


def test_ours_kills_too() -> None:
    chief = replace(at("Steel Golem").me.battlefield[0], power=5, commander=True, dealt=(("a", 16), ("b", 16), ("c", 3)))
    s = at("Swamp").with_me(battlefield=(chief,))
    only = replace(s, others=s.others[:1])
    assert strike(only)
    assert not strike(replace(s, others=s.others[2:]))
    wall = replace(only.others[0], battlefield=(Thing("w", find("Steel Golem")),))
    assert not strike(replace(only, others=(wall,)))
