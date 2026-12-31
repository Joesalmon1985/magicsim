"""What a search of ours should look for: a few cards for each search we hold, by its own terms. What is not named here is not tried."""

from __future__ import annotations

from ..cards import find
from ..cards import vocabulary as v
from ..cards.card import Card
from ..decks.recipe import Deck
from ..model.rules import matches
from ..model.state import State, Thing, replace
from ..weights import WEIGHTS
from . import facts
from .features import life_to_come, usable
from .value import in_hand, value

EACH = 2                                              # cards tried for one search


def wanted(state: State, deck: Deck, *, without: frozenset[str] = frozenset(), lands_only: bool = False) -> frozenset[str]:
    """``without``: names another plan takes care of. ``lands_only``: of the searches that take nothing but lands."""
    out: set[str] = set()
    done: set[object] = set()
    for t in (*state.hand, *state.me.battlefield, *state.me.command):
        for s in facts.searches(t.card):
            if s.who != v.YOU or s.what in done:
                continue
            done.add(s.what)
            fit = [c for n in state.unseen - without if matches(s.what, c := find(n), x=99, asker=t.card)]
            if fit and all(c.is_land for c in fit):
                out |= _lands(fit, state, deck)
            elif not lands_only:
                ways = sorted(((_leads_to(c, state, deck, s.to), c.name) for c in fit), key=lambda w: (-w[0][0], w[1]))
                free = [x for x in ways if s.cast_free is not None and matches(s.cast_free, find(x[1]))]       # what may be cast for nothing is tried as well
                out |= {n for (_, then), name in (*ways[:EACH], *free[:EACH]) for n in (name, then) if n}
    return frozenset(out)


def _leads_to(c: Card, state: State, deck: Deck, to: str) -> tuple[float, str]:
    """Its worth, with that of the best card it finds in turn, and which that is: the way to a piece may be two searches long. ``to``:
    where it goes; put into play it is not cast, and what it does from the hand is lost."""
    life = life_to_come(state)

    ours = frozenset(t.card.name for z in (state.hand, state.me.battlefield, state.me.command) for t in z) if deck.together else frozenset()

    def worth(card: Card) -> float:
        nearer = WEIGHTS.position["pieces_together"] * (deck.on(ours | {card.name}) - deck.on(ours)) if deck.together else 0.0
        return (in_hand(Thing("", card), deck) if usable(card, life) else 1.0) + nearer
    here = worth(c)
    further = [] if c.is_land else [s for s in facts.searches(c) if to != v.BATTLEFIELD or s in facts.finds_in_play(c)]
    there = [(worth(card), n) for n in sorted(state.unseen) if n != c.name and any(matches(s.what, card := find(n), x=99, asker=c) for s in further)]
    best, name = max(there, key=lambda x: x[0], default=(0.0, ""))
    return here + best, name


def _lands(fit: list[Card], state: State, deck: Deck) -> set[str]:
    """The one that leaves us best off in play, by the value of the position, of equals one that enters without conditions; then the best beside it, since we may have two such searches."""
    out: set[str] = set()
    for _ in range(min(EACH, len(fit))):
        there = [(value(after := replace(state, me=replace(state.me, battlefield=(*state.me.battlefield, Thing(f"found:{c.name}", c)))), deck), not c.enters, c.name, after)
                 for c in fit if c.name not in out]
        _, _, name, state = max(there, key=lambda x: x[:3])
        out.add(name)
    return out


__all__ = ["wanted"]
