"""The end of the turn before ours: what we spend there is back in our turn. When it is, what is done in it, and how we come to be asked."""

from __future__ import annotations

from typing import Any

import pytest

from commander_lab.decisions import DecisionRequest, LegalSpec
from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import bluefarm, rogsi
from commander_lab.pilot.execute.memory import Memory
from commander_lab.pilot.execute.pilot import Pilot
from commander_lab.pilot.model.state import Kind, Side, State, Thing, replace
from commander_lab.pilot.tactics import plans
from commander_lab.pilot.tactics.ahead import next_turn
from commander_lab.pilot.wire.stops import AGAIN, END

LANDS = "Underground Sea|Command Tower|City of Brass|Mana Confluence"


def end(hand: str, field: str = LANDS, unseen: str = "", grave: str = "", **more: Any) -> State:
    def zone(text: str) -> tuple[Thing, ...]:
        return tuple(Thing(n, find(n)) for n in text.split("|") if n)
    left = frozenset(filter(None, unseen.split("|")))
    here = {"step": "END_TURN", "active": "o2", "ours_next": True} | more
    return State(Side("me", 40, 0, len(left), zone(field), zone(grave), id="me"), zone(hand), tuple(Side(f"o{k}", 40, 0, 80, id=f"o{k}") for k in range(3)),
                 round=4, colours="WUBR", unseen=left, **here)


def cast(state: State) -> list[list[str]]:
    return [[a.source.name for a in p.steps if a.source is not None and a.kind is Kind.CAST] for p in plans(state, bluefarm.DECK)]


def test_a_tutor_to_the_top_finds_what_wins_next_turn() -> None:
    state = end("Vampiric Tutor|Demonic Consultation", unseen="Thassa's Oracle|Swamp|Rhystic Study|Sol Ring")
    best = max(plans(state, bluefarm.DECK), key=lambda p: p.features.wins_next)
    assert [a.source.name for a in best.steps if a.source is not None][0] == "Vampiric Tutor" and best.after.top[0] == "Thassa's Oracle"
    assert best.features.wins_next > 0.8                          # nobody has a turn before ours
    earlier = max(plans(replace(state, active="me", step="PRECOMBAT_MAIN", ours_next=False), bluefarm.DECK), key=lambda p: p.features.wins_next)
    assert best.features.wins_next > earlier.features.wins_next


@pytest.mark.parametrize("more", [{"ours_next": False, "active": "o0"}, {"step": "POSTCOMBAT_MAIN"}, {"step": "UPKEEP"}])
def test_at_no_other_time(more: dict[str, Any]) -> None:
    assert cast(end("Vampiric Tutor|Demonic Consultation", unseen="Thassa's Oracle|Swamp|Rhystic Study|Sol Ring", **more)) == [[]]


def test_what_is_slow_waits() -> None:
    assert cast(end("Demonic Tutor|Rhystic Study", unseen="Thassa's Oracle|Swamp|Sol Ring")) == [[]]


def test_mana_is_not_made_for_nothing() -> None:
    """A ritual at that time is gone by our turn."""
    assert not any("Dark Ritual" in c for c in cast(end("Dark Ritual|Force of Will", unseen="Swamp|Sol Ring")))


def test_our_next_turn_is_ours() -> None:
    then = next_turn(end("Vampiric Tutor", unseen="Swamp|Sol Ring"), rogsi.DECK)
    assert then is not None and then.main_phase and not then.ours_next


def asked(who: str, step: str = "UPKEEP", turn: int = 1, gone: str = "", stack: tuple = ()) -> DecisionRequest:
    board = [{"name": n, "is_you": n == "me", "life": 0 if n == gone else 40, "library_size": 80, "hand_size": 7, "battlefield": []} for n in ("me", "a", "b", "c")]
    return DecisionRequest("t", 0, "me", turn, "GAME_SELECT", "Play instants and activated abilities", "", 5, step, who, {"board": board, "stack": list(stack)},
                           LegalSpec("select", [{"id": "p1", "name": "Vampiric Tutor", "index": 0}]))


def seen(*turns: str, gone: str = "") -> bool:
    memory, said = Memory.new("me", ["Swamp"], ["Rograkh, Son of Rohgahh"]), False
    for n, who in enumerate(turns):
        said = memory.see(asked(who, turn=n, gone=gone)).ours_next
    return said


@pytest.mark.parametrize("turns, gone, ours", [
    (("me", "a", "b", "c", "me", "a", "b", "c"), "", True),
    (("me", "a", "b", "c", "me", "a", "b"), "", False),
    (("me", "a", "b", "c", "me", "a", "b"), "c", True),                      # who came before us has left the game
    (("a", "b", "c"), "", False),                                             # not known yet
    (("me", "a", "b", "c"), "", False),
])
def test_whose_turn_comes_before_ours(turns: tuple[str, ...], gone: str, ours: bool) -> None:
    assert seen(*turns, gone=gone) == ours


@pytest.mark.parametrize("step, offered, stop", [("POSTCOMBAT_MAIN", True, END), ("POSTCOMBAT_MAIN", False, None), ("PRECOMBAT_MAIN", True, None), ("END_TURN", True, None)])
def test_the_window_is_asked_for(step: str, offered: bool, stop: Any) -> None:
    pilot = Pilot("me", ["Swamp"], ["Rograkh, Son of Rohgahh"])
    for n, who in enumerate(("me", "a", "b", "c", "me", "a", "b")):
        pilot.memory.see(asked(who, turn=n))
    pilot.memory.see(asked("c", step, 7))
    assert pilot.stop(offered) == stop
    assert AGAIN.params()["mode"] == "stack_resolved" and END.params() == {"mode": "end_of_turn", "guard": "own,board,life,stack,ask"}
