"""Cards of which an opponent chooses what we get: the spell is worth its worst split, and only a pile that wins in every one of them is a win.
(In recorded games Blue Farm held Intuition from turn 1 to turn 7 and never cast it; the old pilots won with it.)"""

from __future__ import annotations

from pathlib import Path

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import bluefarm
from commander_lab.pilot.model.state import Side, State, Thing, replace
from commander_lab.pilot.tactics import ahead, pile, planner
from commander_lab.pilot.tactics.plan import Plan

LANDS = "Scrubland|Tundra|Mana Confluence|City of Brass"
BACK = "Sevinne's Reclamation"
LIST = {ln[2:].strip() for ln in Path("decks/benchmark/cedh-pod-v1/bluefarm.txt").read_text(encoding="utf-8").splitlines() if ln.startswith("1 ")}


def zone(text: str) -> tuple[Thing, ...]:
    return tuple(Thing(n, find(n), commander=n in bluefarm.DECK.commanders) for n in text.split("|") if n)


def at(hand: str, field: str, grave: str = "", gone: str = "", **more: object) -> State:
    held, here, dead, away = zone(hand), zone(field), zone(grave), zone(gone)
    unseen = frozenset(LIST - {t.card.name for t in (*held, *here, *dead, *away)} - bluefarm.DECK.commanders)
    state = State(Side("me", 38, len(held), len(unseen), here, dead, away, command=zone("|".join(sorted(bluefarm.DECK.commanders))), id="me"), held,
                  tuple(Side(f"o{k}", 38, 3, 85, id=f"o{k}") for k in range(3)), round=5, active="me", colours="WUBR", unseen=unseen)
    return replace(state, **more)


def best(state: State) -> Plan | None:
    return pile.best(state, bluefarm.DECK, frozenset(), planner._Then(), planner._left)


def asked(p: Plan) -> set[str]:
    return {r.name for a in p.steps for k in a.picks if k.what == "search" for r in k.refs}


GRAVE = "Arid Mesa|Windswept Heath|Fierce Guardianship|Marsh Flats"


def test_every_split_wins() -> None:
    """Whatever we are given: Breach is cast, or comes back out of the graveyard."""
    state = at(f"Intuition|{BACK}|Smothering Tithe", f"{LANDS}|Sol Ring|Grinding Station", GRAVE)
    p = best(state)
    assert p is not None and p.features.wins_next + p.features.wins > 0.4 and "Underworld Breach" in asked(p) and len(asked(p)) == 3
    assert not p.certain and not p.after.won


@pytest.mark.parametrize("hand,gone", [
    ("Intuition|Smothering Tithe", BACK),                                 # nothing brings Breach back when they put it into the graveyard
    (f"Intuition|{BACK}|Smothering Tithe", "Underworld Breach|Thassa's Oracle"),
])
def test_one_bad_split_is_no_win(hand: str, gone: str) -> None:
    p = best(at(hand, f"{LANDS}|Sol Ring", GRAVE, gone))
    assert p is None or not p.features.wins and not p.features.wins_next


def test_it_must_be_paid_for() -> None:
    assert best(at(f"Intuition|{BACK}", "Scrubland|Plateau")) is None
    assert best(at(f"Intuition|{BACK}|Tundra", "Scrubland|Island")) is not None                   # with the land of this turn
    assert best(at(f"Intuition|{BACK}|Tundra", "Scrubland|Island", step="END_TURN", active="o2", ours_next=True)) is None


@pytest.mark.parametrize("spell,kept,n", [("Intuition", 1, 3), ("Gifts Ungiven", 2, 6)])
def test_the_splits(spell: str, kept: int, n: int) -> None:
    names = ("Underworld Breach", "Lion's Eye Diamond", "Brain Freeze", "Lotus Petal")[:pile.splits_of(find(spell))[0]]
    state = at("", LANDS)
    found = pile.splits(state, names, kept)
    assert len(found) == n and all(len(s.hand) == kept and len(s.hand) + len(s.me.graveyard) == len(names) and not set(names) & s.unseen for s in found)
    assert all(s.me.library_size == state.me.library_size - len(names) for s in found)


def test_other_searches_are_no_piles() -> None:
    assert not any(pile.splits_of(find(n)) for n in ("Demonic Tutor", "Vampiric Tutor", "Gamble", "Chord of Calling"))


def test_a_returned_engine_is_seen_for_next_turn() -> None:
    """Every piece is at hand, but Breach lies in the graveyard and has to come back first: a longer way than the quick look had room for."""
    state = at(f"Lion's Eye Diamond|{BACK}|Smothering Tithe|Opposition Agent|Borne Upon a Wind", f"{LANDS}|Grinding Station", f"{GRAVE}|Underworld Breach|Lotus Petal|Intuition")
    assert ahead.chance(state, bluefarm.DECK, planner._Then()) > 0.4
    poor = at(f"Lion's Eye Diamond|{BACK}|Smothering Tithe", "Scrubland|Grinding Station", f"{GRAVE}|Underworld Breach|Lotus Petal|Intuition")
    assert not ahead.chance(poor, bluefarm.DECK, planner._Then())
