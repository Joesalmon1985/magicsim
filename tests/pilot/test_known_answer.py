"""One answer that we know of stops one spell: not the abilities, not what it does not fit, not the rest of the turn."""

from __future__ import annotations

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import bluefarm, sisay
from commander_lab.pilot.model.state import Kind, Side, State, Thing
from commander_lab.pilot.strategy import choose
from commander_lab.pilot.tactics import plans
from commander_lab.pilot.weights import WEIGHTS

THEIRS = tuple(Thing(f"t{k}", find("Island")) for k in range(5))


def here(hand: str, field: str, unseen: str, shown: str = "", theirs: tuple[Thing, ...] = THEIRS) -> State:
    def zone(text: str) -> tuple[Thing, ...]:
        return tuple(Thing(n, find(n)) for n in text.split("|") if n)
    known = tuple(find(n) for n in shown.split("|") if n)
    others = (Side("a", 40, 3, 80, theirs, known_hand=known, id="a"), *(Side(n, 40, 0, 80, id=n) for n in "bc"))
    return State(Side("me", 40, 0, 60, zone(field), id="me"), zone(hand), others, round=4, active="me", step="PRECOMBAT_MAIN", colours="WUBRG",
                 unseen=frozenset(unseen.split("|")))


def chosen(state: State, deck: object) -> set[str]:
    offered = plans(state, deck)
    return {a.source.name for a in offered[choose(offered, WEIGHTS.plan, 0.5, deck.aim if hasattr(deck, "aim") else None)].steps if a.source is not None}


SISAY = ("Chrome Mox|Ertai Resurrected", "Bayou|City of Brass|Mana Confluence|Taiga|Tundra|Tataru Taru|Esper Sentinel|Sisay, Weatherlight Captain", "Magda, Brazen Outlaw|Forest|Sol Ring")


def test_an_ability_goes_on_though_a_spell_would_be_stopped() -> None:
    offered = plans(here(*SISAY, shown="Pact of Negation"), sisay.DECK)
    bare = [p for p in offered if p.steps[0].source is not None and not p.features.known and any(a.kind is Kind.ACTIVATE for a in p.steps)]
    assert bare and max(p.features.gain for p in bare) > 1.0


@pytest.mark.parametrize("shown,known", [("Pact of Negation", 1.0), ("Swords to Plowshares", 0.0), ("", 0.0)])
def test_only_what_stops_a_spell_counts(shown: str, known: float) -> None:
    offered = plans(here("Rhystic Study|Mystic Remora", "Island|Tundra|Underground Sea|Command Tower", "Swamp|Sol Ring", shown=shown), bluefarm.DECK)
    turn = next(p for p in offered if p.name == "a good turn")
    assert turn.features.known == known


def test_two_spells_and_one_answer() -> None:
    """It costs us one card of the two, and with a land that nobody can stop not all of the gain."""
    offered = plans(here("Rhystic Study|Mystic Remora|Polluted Delta", "Island|Tundra|Underground Sea|Command Tower", "Swamp|Sol Ring", shown="Pact of Negation"), bluefarm.DECK)
    turn = next(p for p in offered if p.name == "a good turn")
    assert turn.features.spent == 1.0 and len([a for a in turn.steps if a.kind is Kind.CAST]) == 2 and 0.4 < turn.features.stake < 1.0
    assert turn.features.terms()["known_gain"] < turn.features.gain


def test_one_spell_and_one_answer() -> None:
    """All of it goes, and the card as well: that stays as it was."""
    offered = plans(here("Rhystic Study", "Island|Tundra|Underground Sea", "Swamp|Sol Ring", shown="Pact of Negation"), bluefarm.DECK)
    turn = next(p for p in offered if p.name == "a good turn")
    assert turn.features.stake == 1.0


def test_a_win_that_one_answer_stops_is_no_less_feared() -> None:
    hand, field = "Thassa's Oracle|Demonic Consultation", "Island|Underground Sea|Command Tower"
    won = [p for p in plans(here(hand, field, "Swamp|Sol Ring", shown="Force of Will"), bluefarm.DECK) if p.features.wins]
    assert won and all(p.features.known == 1.0 and p.features.terms()["known_wins"] == p.features.wins for p in won)
