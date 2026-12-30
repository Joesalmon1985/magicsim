"""What a permanent brings in time, and that paid mana is worth something: a card that does nothing by itself was as good in hand as in play,
so nobody ever played it (Smothering Tithe, Black Market Connections, The Underworld Cookbook)."""

from __future__ import annotations

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import DECKS, bluefarm, hashaton
from commander_lab.pilot.model.state import Kind, Side, State, Thing, replace
from commander_lab.pilot.strategy import choose, worth
from commander_lab.pilot.tactics import facts, plans
from commander_lab.pilot.tactics.value import in_hand, on_board
from commander_lab.pilot.weights import WEIGHTS

LANDS = "Underground Sea|Tundra|Command Tower|Mana Confluence"
WAITS = Thing("t", find("Island"))


def here(hand: str, field: str = LANDS, busy: int = 6, **more: object) -> State:
    def zone(text: str) -> tuple[Thing, ...]:
        return tuple(Thing(n, find(n)) for n in text.split("|") if n)
    theirs = tuple(replace(WAITS, id=f"t{k}") for k in range(busy))
    others = tuple(Side(n, 40, 0, 80, tuple(replace(t, id=n + t.id) for t in theirs), id=n) for n in "abc")
    return replace(State(Side("me", 40, 0, 60, zone(field), id="me"), zone(hand), others, round=4, active="me", step="PRECOMBAT_MAIN",
                         colours="WUBRG", unseen=frozenset({"Swamp", "Sol Ring"})), **more)


def played(state: State, deck: object) -> list[str]:
    offered = plans(state, deck)
    return [a.source.name for a in offered[choose(offered, WEIGHTS.plan, 0.5)].steps if a.source is not None and a.kind is Kind.CAST]


@pytest.mark.parametrize("name,deck", [("Smothering Tithe", bluefarm.DECK), ("Black Market Connections", hashaton.DECK), ("The Underworld Cookbook", hashaton.DECK)])
def test_it_is_played_when_nothing_better_can_be_done(name: str, deck: object) -> None:
    assert played(here(name), deck) == [name]


@pytest.mark.parametrize("name", ["Thassa's Oracle", "Underworld Breach", "Chrome Mox"])
def test_what_is_used_up_by_playing_it_waits(name: str) -> None:
    assert name not in played(here(name), bluefarm.DECK)


def test_an_answer_that_a_permanent_would_cost_is_worth_more() -> None:
    """The last mana for a counterspell is worth more than a book; that close, the seed may still decide."""
    offered = plans(here("The Underworld Cookbook|Swan Song", field="Underground Sea"), hashaton.DECK)
    assert max(offered, key=lambda p: worth(p, WEIGHTS.plan)).steps[0].source is None


def test_treasures_are_counted_by_the_words() -> None:
    assert facts.treasures_while_here(find("Smothering Tithe")) == (4.0, 4.0)                     # all of them wait for the draws of others
    assert facts.treasures_while_here(find("Black Market Connections")) == (4.0, 0.0)
    assert {n for n in ("Ragavan, Nimble Pilferer", "Magda, Brazen Outlaw", "Dockside Extortionist", "Sol Ring", "Strike It Rich")
            if facts.treasures_while_here(find(n))[0]} == set()                                    # they ask for an attack, for Dwarves, or do it once


def test_a_table_that_does_nothing_brings_fewer() -> None:
    def gain(busy: int) -> float:
        return max(p.features.gain for p in plans(here("Smothering Tithe", busy=busy), bluefarm.DECK))
    assert gain(6) > gain(0) > 0


@pytest.mark.parametrize("deck", DECKS, ids=lambda d: sorted(d.commanders)[0])
def test_a_permanent_is_never_worth_less_for_what_it_cost(deck: object) -> None:
    for name in ("Sol Ring", "Mana Vault", "Rhystic Study", "Mystic Remora", "Arcane Signet"):
        t = Thing("x", find(name))
        assert on_board(t, deck) > in_hand(t, deck)
