"""Down to seven cards at the end of our turn. The seven are chosen together: our next turn is played with the whole hand, and what its best line
uses is kept. Card by card, tutors nobody can pay for stay and the mana goes."""

from __future__ import annotations

from collections.abc import Iterable
from functools import lru_cache

from ..decks.recipe import Deck
from ..model.state import State, Tap, Thing, replace
from ..weights import WEIGHTS
from . import ahead
from .plan import Aim, Plan
from .planner import plans
from .riches import _Place
from .small import least


def to_keep(state: State, deck: Deck, n: int) -> tuple[str, ...]:
    """The ids of the ``n`` cards to keep of our hand, the most needed first."""
    return _kept(_Place(state), deck, n)


@lru_cache(maxsize=16)
def _kept(place: _Place, deck: Deck, n: int) -> tuple[str, ...]:
    state = place.state
    needed = [t.id for t in reversed(least(state.hand, deck, state))]
    there = ahead.next_turn(state, deck, whole=True)
    if there is None or len(needed) <= n:
        return tuple(needed[:n])
    plain, others = tuple(needed[:n]), list[tuple[str, ...]]()
    for p in sorted((p for p in plans(there, deck) if p.aim is not Aim.HOLD), key=_worth, reverse=True):
        used = used_of(state.hand, p)
        if len(used) > n:
            continue
        kept = (*(i for i in needed if i in used), *(i for i in needed if i not in used))[:n]
        if set(kept) == set(plain):
            return kept
        if not p.features.wins:
            others = [kept]
            break
        if _best(there, needed, kept, deck).features.wins >= p.features.wins:
            return kept
    return max((plain, *others), key=lambda kept: _worth(_best(there, needed, kept, deck))) if others else plain


def used_of(hand: Iterable[Thing], p: Plan) -> frozenset[str]:
    """The cards of this hand that the plan plays, pays with or gives up."""
    named: set[str] = set()
    for a in p.steps:
        named |= {r.id for r in (a.source, *a.payment.sacrificed, *a.payment.discarded, *a.payment.exiled, *a.targets, *(r for q in a.picks for r in q.refs)) if r is not None}
        named |= {s.source.id for s in a.payment.steps if isinstance(s, Tap)}
    return frozenset(t.id for t in hand if t.id in named)


def _worth(p: Plan) -> float:
    return sum(WEIGHTS.plan[k] * getattr(p.features, k) for k in ("wins", "wins_next", "gain"))


def _best(there: State, held: list[str], kept: tuple[str, ...], deck: Deck) -> Plan:
    """What our next turn is with these cards only, and what it draws."""
    return max(plans(replace(there, hand=tuple(t for t in there.hand if t.id in kept or t.id not in held)), deck), key=_worth)


__all__ = ["to_keep", "used_of"]
