"""A loop put together by what dies: first the card that brings its pieces from the library (Protean Hulk) has to lie on the battlefield beside
something that gives it up. It is mostly too dear to cast, so it goes to the graveyard first, by whatever we have that puts it there, and
comes back from it. The loop itself is found by unwritten.py."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from itertools import islice

from ..budget import part
from ..cards import find
from ..decks.recipe import Deck, Recipe
from ..model.actions import Refused, Wishes, actions
from ..model.apply import apply
from ..model.state import PASS, State
from . import facts, unwritten
from .search import Line, mana_at_hand
from .wanted import wanted

WAYS = 4                                              # of getting rid of it looked at
ALL = 12                                              # cards of a hand that one may be discarded from

Stand = Callable[[State, Recipe], Line | None]


def line(state: State, deck: Deck, avoid: Refused, stand: Stand) -> Line | None:
    """``stand``: how the pieces of a recipe come to lie there."""
    for r in deck.piles:
        for first in (Line((), state), *_buried(state, r.pieces[-1][0], deck, avoid)):
            with part(0.5):
                stands = stand(first.after, r)
                then = unwritten.line(stands.after, deck, avoid) if stands is not None else None
            if stands is not None and then is not None and then.after.won:
                return Line(first.steps + stands.steps + then.steps, then.after)
    return None


def _buried(state: State, name: str, deck: Deck, avoid: Refused) -> Iterator[Line]:
    """The ways in which it gets from our hand, or from the library by way of our hand, to the graveyard, where something of ours brings it back."""
    ours = (*state.hand, *state.me.battlefield, *state.me.command)
    if name in {t.card.name for t in (*state.me.graveyard, *state.me.battlefield)} or find(name).value <= mana_at_hand(state) or not any(facts.returns(t.card, name) for t in ours):
        return
    able = frozenset(t.card.name for t in ours)
    starts = [Line((), state)]
    if not any(t.card.name == name for t in state.hand):
        seekers = frozenset(t.card.name for t in ours if facts.finds(t.card, name))
        starts = [x for x in _plays(state, Wishes(wants=frozenset({name}), only=seekers, keep=frozenset({name}), avoid=avoid)) if any(t.card.name == name for t in x.after.hand)][:WAYS]
    for s in starts:
        w = Wishes(wants=wanted(s.after, deck), only=able, victims=ALL, payments=1, avoid=avoid)
        out = (x for x in _plays(s.after, w) if any(t.card.name == name for t in x.after.me.graveyard))
        yield from (Line(s.steps + x.steps, x.after) for x in islice(out, WAYS))


def _plays(state: State, w: Wishes) -> Iterator[Line]:
    for a in actions(state, w):
        steps, after = (a,), apply(state, a)
        while after.stack and not after.over and not after.stopped:
            steps, after = (*steps, PASS), apply(after, PASS)
        if not after.stopped and not after.over:
            yield Line(steps, after)


__all__ = ["line"]
