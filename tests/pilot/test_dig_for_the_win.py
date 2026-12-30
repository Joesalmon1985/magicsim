"""What we draw next is chosen by the win it brings, too: Lim-Dûl's Vault was cast to find the missing half of a win and stopped at a rock."""

from __future__ import annotations

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import rogsi
from commander_lab.pilot.model.state import Item, Side, State, Thing, replace
from commander_lab.pilot.tactics.planner import later
from commander_lab.pilot.tactics.small import look_again, on_top

FIELD = "Badlands|Underground Sea|Watery Grave|Grim Monolith"
LIBRARY = ("Demonic Consultation|Tainted Pact|Lion's Eye Diamond|Sol Ring|Mox Opal|Arid Mesa|Command Tower|Flashback|Strike It Rich|Snap|Chain of Vapor|"
           "Swan Song|Mental Misstep|Springleaf Drum|Rite of Flame|Lotus Petal|Mox Amber|Steam Vents|Polluted Delta|Pact of Negation")
ROCKS = ("Flashback", "Lion's Eye Diamond", "Strike It Rich", "Arid Mesa", "Command Tower")


def digging(hand: str, life: int = 35, field: str = FIELD, library: str = LIBRARY) -> State:
    def zone(text: str) -> tuple[Thing, ...]:
        return tuple(Thing(n, find(n)) for n in text.split("|") if n)
    left = frozenset(library.split("|"))
    vault = Item("stack:0:v", find("Lim-Dûl's Vault"), True, owner="me")
    return State(Side("me", life, 0, len(left), zone(field), id="me"), zone(hand), tuple(Side(f"o{k}", 40, 0, 80, id=f"o{k}") for k in range(3)),
                 round=2, active="me", step="PRECOMBAT_MAIN", colours="UBR", unseen=left, stack=(vault,))


def test_we_go_on_for_the_other_half_of_a_win() -> None:
    assert look_again(digging("Thassa's Oracle"), rogsi.DECK, ROCKS, 1, later(rogsi.DECK))


@pytest.mark.parametrize("half", ["Demonic Consultation", "Tainted Pact"])
def test_we_stop_when_it_is_there_and_put_it_on_top(half: str) -> None:
    state, seen = digging("Thassa's Oracle"), (half, *ROCKS[1:])
    assert not look_again(state, rogsi.DECK, seen, 1, later(rogsi.DECK))
    assert on_top(state, rogsi.DECK, seen, later(rogsi.DECK))[0] == half


def test_not_for_a_half_that_nothing_completes() -> None:
    """Without the Oracle the Consultation wins nothing next turn."""
    with_it, without = digging("Thassa's Oracle"), digging("Snap")
    gap = [later(rogsi.DECK)(replace(s, stack=(), top=("Demonic Consultation",))) for s in (with_it, without)]
    assert gap[0] > 3.0 and gap[1] == 0.0


def test_not_with_the_last_life() -> None:
    assert not look_again(digging("Thassa's Oracle", life=1), rogsi.DECK, ROCKS, 1, later(rogsi.DECK))


def test_not_when_nothing_better_is_left() -> None:
    assert not look_again(digging("Thassa's Oracle", library="|".join(("Snap", *ROCKS, "Mox Amber", "Steam Vents", "Swan Song", "Rite of Flame", "Polluted Delta"))),
                          rogsi.DECK, ("Lion's Eye Diamond", *ROCKS[2:], "Mox Amber"), 1, later(rogsi.DECK))


def test_not_for_a_win_that_we_cannot_pay() -> None:
    state = digging("Thassa's Oracle", field="Badlands|Underground Sea|Grim Monolith")               # one blue source, and the Oracle asks for two
    assert later(rogsi.DECK)(replace(state, stack=(), top=("Demonic Consultation",))) == 0.0
