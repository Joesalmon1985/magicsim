"""Effects that reach for one card and carry off what lies above it, and the discard at random: what they do if chance is kind."""

from __future__ import annotations

from math import ceil
from typing import TYPE_CHECKING

from ..cards import vocabulary as v
from ..cards.vocabulary import YOU
from . import chance
from .enter import hurt, stop
from .move import exiled_instead, from_library, hand_gone, move, put
from .state import State, replace

if TYPE_CHECKING:
    from .effects import Scene


def exile_until_named(state: State, e: v.ExileUntilNamed, scene: Scene) -> State:
    named = scene.pick("name")
    if named is None:
        return stop(state, "no name chosen")
    if named.word not in state.unseen:
        return no_library(state)
    state = chance.happens(state, chance.below(state, named.word, e.first), chance.DEPTH)
    return state if state.over else _taken(state, named.word, e.first)


def _taken(state: State, name: str, first: int = 0) -> State:
    """To hand, with all exiled that lay above it: at least the ``first`` cards. What went with it nobody knows."""
    above = max(first, 0 if name in state.top else len(state.top))
    state, thing = from_library(state, name)
    state = put(state, (thing,), "hand")
    return replace(state, unseen=frozenset(), top=(), unsure=True, me=replace(state.me, library_size=max(0, state.me.library_size - above)))


def exile_until_repeat(state: State, e: v.ExileUntilRepeat, scene: Scene) -> State:
    """Our decks hold each card once but for basic lands: the whole library can go, or a card we want be taken on the way."""
    pick = scene.pick("search")
    if pick is None:
        return no_library(state)
    name = pick.refs[0].name
    if name not in state.unseen or chance.hidden(state) > len(state.unseen):                     # two basic lands may end it before
        return stop(state, "whether we come to the wanted card")
    state = chance.happens(state, chance.in_library(state, name), chance.MAYBE_DRAWN)
    return state if state.over else _taken(state, name)


def no_library(state: State) -> State:
    return replace(state, me=replace(state.me, library_size=0), unseen=frozenset(), top=(), unsure=False)


def dig_for_life(state: State, e: v.DigForLife, scene: Scene) -> State:
    """The card we want is the next we draw. Each look but the first costs life: as many as it takes on average, and never the last of it."""
    pick, size = scene.pick("search"), state.me.library_size
    if pick is None or size == 0 or pick.refs[0].name not in state.unseen:
        return stop(replace(state, top=()), "what the top cards are")
    name, most = pick.refs[0].name, 1 + max(0, state.me.life - 1) // e.life
    state = chance.happens(state, chance.within(state, name, most * e.look), chance.DEPTH)
    if state.over:
        return state
    if name in state.top:
        paid_for = state.top.index(name) // e.look
    else:
        paid_for = ceil((min(most, ceil(size / e.look)) - 1) / 2)
        state = chance.guess(state, chance.DEPTH) if size > e.look else state
    return hurt(replace(state, top=(name,)), paid_for * e.life)


def at_random(state: State, n: int) -> State:
    """Which card goes is seen only then; until then the hand holds them all, each with the chance that it stays (``chance.used``)."""
    if any(t.when == v.DISCARDED and t.who in (YOU, v.EACH) for b in state.me.battlefield for t in b.card.triggers):
        return stop(state, chance.GIVEN_UP)                                   # what it sets off hangs on which it is
    n = min(n, state.held)
    if n and n == state.held:
        state = chance.all_goes(state)
        return hand_gone(move(state, tuple(t.ref for t in state.hand), "graveyard"))
    return replace(chance.at_random(state, n), milled=state.milled + n * (not exiled_instead(state))) if n else state


__all__ = ["at_random", "dig_for_life", "exile_until_named", "exile_until_repeat", "no_library"]
