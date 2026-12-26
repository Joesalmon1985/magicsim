"""What a win attempt that fails leaves of the game.

A long shot was weighed against waiting by turns alone: when it fails the win comes "later". But the attempt may have spent what a later
win is made of: Tainted Pact and Demonic Consultation exile the library with its pieces in it, Lion's Eye Diamond discards the hand, Rain of
Filth sacrifices the lands. (tr-v9 ia-fresh-11 s3 rows 50 to 131: Tainted Pact for Ad Nauseam, 82% to fail, was "sooner on average than
waiting"; it exiled 77 cards with Thassa's Oracle, Demonic Consultation and Brain Freeze among them, and no win was left in the deck.)

``left`` answers in two shares: the failures after which a route to a win is still open, and the cards and lasting mana they leave us, of
what we have now. ``Valuer._better_later`` counts both. Arithmetic on the names of the unknown cards; nothing knows the library's order."""
from __future__ import annotations

from typing import Any, Callable

from . import bf_dig
from .model import BREACH, CONSULT, FREEZE, LED, ORACLE, PACT, RECLAIM, STATION, Act, AState, discarded, lasting, replace

SEVEN = 7                       # what cleanup leaves of a hand
# the wins as sets of cards: all of one set must still be ours to find. Without Thassa's Oracle the Breach loop mills the opponents
WINS = ((ORACLE, CONSULT), (ORACLE, PACT), (BREACH, LED, FREEZE), (BREACH, ORACLE, FREEZE), (BREACH, STATION))
PIECES = frozenset(p for w in WINS for p in w)


def open_route(s: AState) -> bool:
    """Whether a win can still be put together: each of its cards in hand, in play, in the library, or in the graveyard with something
    that takes it back. An empty library loses at the next draw."""
    if s.library_size <= 0 and not s.top:
        return False
    there = {*s.hand, *s.library, *s.top, *(s.battlefield - {ORACLE}), *(s.maybe or ())}
    back = {RECLAIM} & (there | s.graveyard) or {BREACH} & there
    if back:
        there |= s.graveyard
    return any(all(p in there for p in w) for w in WINS)


def _goods(s: AState) -> int:
    return min(SEVEN, len(s.hand)) + sum(x.amount for x in lasting(s))


def _cleaned(s: AState) -> AState:
    """The hand cut to seven, the pieces of a win kept first."""
    keep = sorted(s.hand, key=lambda c: c not in PIECES)
    return replace(s, hand=tuple(keep[:SEVEN]), graveyard=s.graveyard | set(keep[SEVEN:]))


def _ends(s: AState, acts: tuple[Act, ...], catalogue: Any, apply: Callable, floor: float) -> list[AState]:
    """The positions after ``acts`` failed: for Ad Nauseam as its cards may fall, else the last one before the win."""
    x = bf_dig.on_the_stack(s, acts, catalogue, apply) if acts and acts[-1].card == bf_dig.AD_NAUSEAM else None
    if x is not None:
        return [bf_dig.drawn(x, o, catalogue, floor) for o in (bf_dig.below(x, bf_dig.DEALS) if x.gone else bf_dig.deals(x.library, bf_dig.DEALS))]
    for a in acts:
        y = apply(s, a, catalogue)
        if y is None or y.won:
            break
        s = y
    if s.gone:                  # our Pact looked for a card, and the line fails when the others lay above it
        return [replace(s, library=frozenset(), library_size=0, maybe=frozenset())]
    return [discarded(s, s.at_risk) if s.at_risk and s.at_risk in s.hand else s]


def left(s: AState, acts: tuple[Act, ...], catalogue: Any, apply: Callable, floor: float) -> tuple[float, float]:
    """(the share of failures that leave a route open, the share of our cards and lasting mana they leave), 1.0 for as much as now. Where no
    route is open now nothing is lost with it."""
    ends = [_cleaned(x) for x in _ends(s, acts, catalogue, apply, floor)]
    routes = sum(x.life > 0 and open_route(x) for x in ends) / len(ends) if open_route(s) else 1.0
    return routes, min(1.0, sum(map(_goods, ends)) / len(ends) / max(1, _goods(s)))


__all__ = ["left", "open_route"]
