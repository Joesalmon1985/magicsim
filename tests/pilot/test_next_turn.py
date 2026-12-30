"""A win that the search finds in our next turn, if nobody does anything until then, counts now: for every deck and every kind of recipe."""

import pytest
import test_riches as kinnan
from places import PLACES

from commander_lab.pilot.cards.card import Card
from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.decks.recipe import Deck, ENGINE
from commander_lab.pilot.model.state import Ref, State, Thing, replace
from commander_lab.pilot.tactics import ahead, plans

TURNS = 3                                             # plans one after the other in that turn, as the pilot makes them


def evening(state: State) -> State:
    """The same cards at the end of our turn before: all is tapped, the land is played."""
    return replace(state, pool="", lands_played=1, me=replace(state.me, battlefield=tuple(replace(t, tapped=True) for t in state.me.battlefield)))


def wins_then(state: State, deck: Deck, certain: bool = True) -> bool:
    """The pilot at work in that turn: a win, or a certain plan and then a win; or, not ``certain``, one that hangs on a card not yet seen."""
    there = [state]
    for _ in range(TURNS):
        offered = [p for s in there for p in plans(s, deck)]
        if any((p.certain or not certain) and p.after.won for p in offered) or not certain and any(p.name == "all it can find" for p in offered):
            return True                                                            # a dig with endless mana is counted for the part of games it wins
        there = [p.after for p in offered if (p.certain or not certain) and p.steps[0].kind.name != "PASS" and not p.after.over and not p.after.stopped and not p.after.stack]
    return False


@pytest.mark.parametrize("place", PLACES)
def test_a_win_of_next_turn_counts_now(place: str) -> None:
    state, deck = PLACES[place]()
    before = evening(state)
    then = ahead.next_turn(before, deck)
    offered = plans(before, deck)
    if then is None or any(p.certain and p.after.won for p in offered):
        pytest.skip("won now, or no next turn")
    if offered[-1].features.wins_next > 0.0:
        assert wins_then(then, deck, certain=False), "nothing is promised that is not there"
    else:
        assert not wins_then(then, deck)


def test_the_law_is_asked_of_every_deck_with_an_engine() -> None:
    asked = {PLACES[n]()[1].name for n in PLACES}
    assert {d.name for d in DECKS if any(r.aim == ENGINE for r in d.recipes)} <= asked


def test_an_engine_without_a_finish_is_no_win_of_next_turn() -> None:
    state, deck = kinnan.position((), (*kinnan.ENGINE, *kinnan.LANDS))
    assert plans(evening(state), deck)[-1].features.wins_next == 0.0


@pytest.mark.parametrize("place", PLACES)
def test_what_was_refused_today_is_not_counted_on_tomorrow(place: str) -> None:
    """Else the pilot waits for ever for a win the engine of the game does not let it have."""
    state, deck = PLACES[place]()
    before = evening(state)
    refused = frozenset(t.ref for t in (*before.me.battlefield, *before.hand, *before.me.command, *before.me.graveyard))
    assert isinstance(next(iter(refused)), Ref)
    assert plans(before, deck, refused)[-1].features.wins_next == 0.0


@pytest.mark.parametrize("place", PLACES)
def test_a_refused_card_without_a_part_in_the_win_takes_nothing_away(place: str) -> None:
    """Only what was refused is left out, not the engine and its finish."""
    state, deck = PLACES[place]()
    before = evening(state)
    before = replace(before, hand=(*before.hand, Thing("idle", Card("a blank", None, frozenset()))))
    assert plans(before, deck, frozenset({Ref("idle", "a blank")}))[-1].features.wins_next == plans(before, deck)[-1].features.wins_next
