"""What a position is worth to us: one number, in cards. Used at the leaves of the search and for the gain of a plan."""

from __future__ import annotations

from ..decks.recipe import Deck
from ..model.mana import sources
from ..model.state import State, Thing, replace
from ..weights import WEIGHTS, total
from . import features

WON = 1000.0                                          # the end of the game is no judgement: more than any sum of features


def value(state: State, deck: Deck, *, ends: bool = True) -> float:
    if state.won:
        return WON
    if state.lost or ends and state.me.library_size <= 0:                                         # the next draw loses the game
        return -WON
    return total(features.measure(state, deck, ends=ends), WEIGHTS.position)


def in_hand(t: Thing, deck: Deck) -> float:
    return total(features.in_hand(t, deck), WEIGHTS.position)


def on_board(t: Thing, deck: Deck) -> float:
    return total(features.on_board(t, deck), WEIGHTS.position)


def mana_next_turn(state: State) -> int:
    """Mana our lasting sources make once untapped."""
    fresh = replace(state, pool="", me=replace(state.me, battlefield=tuple(
        replace(t, sick=False, tapped=t.tapped and features.stays_tapped(t)) for t in state.me.battlefield)))
    best: dict[str, int] = {}
    for s in sources(fresh):
        best[s.ref.id] = max(best.get(s.ref.id, 0), len(s.makes[0]) - s.cost.value)
    return sum(best.values())
