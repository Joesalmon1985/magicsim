"""What a position is worth to us: one number, in cards. Used at the leaves of the search and for the gain of a plan."""

from __future__ import annotations

from ..decks.recipe import Deck
from ..model.mana import sources
from ..model.state import State, Thing, replace
from ..weights import WEIGHTS, total
from . import facts, features

WON = 1000.0                                          # the end of the game is no judgement: more than any sum of features


def value(state: State, deck: Deck, *, ends: bool = True) -> float:
    if state.won:
        return WON
    if state.lost:
        return -2 * WON                                                                             # worse than what loses with the next draw
    if state.me.library_size <= 0 and not _wins_empty(state):
        return -WON
    worth = total(features.measure(state, deck, ends=ends), WEIGHTS.position)
    if not ends or not features.doomed(state):
        return worth
    # our own permanents kill us, next turn or the turn after: a loss. Of two such positions the better one still counts, or we would wait for it.
    return worth - (1.5 if features.life_to_come(state) <= 0 else 1.0) * WON


def hoped(after: State, before: State, deck: Deck, start: float) -> float:
    """What a plan is worth that ends there: where chance decides on the way, what it gains counts as often as it comes to that.
    ``start``: the value before."""
    p = after.chance / before.chance
    return value(after, deck) if p == 1.0 else start + p * (value(after, deck) - start)


def _wins_empty(state: State) -> bool:
    """We hold what may win now that nothing is left to draw."""
    return any(facts.wins(t.card) for t in (*state.hand, *state.me.battlefield, *state.me.command))


def in_hand(t: Thing, deck: Deck) -> float:
    return total(features.in_hand(t, deck), WEIGHTS.position)


def on_board(t: Thing, deck: Deck) -> float:
    return total(features.on_board(t, deck), WEIGHTS.position)


def untapped(state: State) -> State:
    """Our permanents as they stand when our next turn begins: what was here for this turn only is gone, a copy for this turn is itself again."""
    me = state.me
    there = [replace(t, card=t.again, again=None, power=None, toughness=None) if t.again is not None else t for t in me.battlefield if not facts.goes(t)]
    dead = tuple(Thing(t.id, t.card) for t in me.battlefield if facts.goes(t) and not (t.until or t.token or t.commander))
    return replace(state, pool="", me=replace(me, graveyard=(*me.graveyard, *dead), battlefield=tuple(
        replace(t, sick=False, tapped=t.tapped and features.stays_tapped(t)) for t in there)))


def mana_next_turn(state: State) -> int:
    """Mana our lasting sources make once untapped."""
    fresh = untapped(state)
    best: dict[str, int] = {}
    for s in sources(fresh):
        best[s.ref.id] = max(best.get(s.ref.id, 0), len(s.makes[0]) - s.cost.value)
    return sum(best.values())
