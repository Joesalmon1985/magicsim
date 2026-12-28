"""What a search of ours should look for: a few cards for each search we hold, by its own terms. What is not named here is not tried."""

from __future__ import annotations

from ..cards import find
from ..cards import vocabulary as v
from ..cards.card import Card
from ..decks.recipe import Deck
from ..model.mana import abilities_of
from ..model.rules import matches
from ..model.state import State, Thing
from . import facts
from .value import in_hand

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
                out |= _lands(fit, state)
            elif not lands_only:
                out |= {c.name for c in sorted(fit, key=lambda c: (-in_hand(Thing("", c), deck), c.name))[:EACH]}
    return frozenset(out)


def _lands(fit: list[Card], state: State) -> set[str]:
    """First the one that makes most of the colours our hand asks for and we cannot make, then most colours at all; the next one
    for what the first leaves open, since we may have two such searches."""
    here = {m for t in state.me.battlefield for a in abilities_of(state, t) for m in _of(a)}
    asked = {p for t in (*state.hand, *state.me.command) if t.card.cost for pip in t.card.cost.pips for p in pip} - here
    out: set[str] = set()
    for _ in range(EACH):
        left = [c for c in fit if c.name not in out]
        if not left:
            break
        best = min(left, key=lambda c: (-len(_colours(c) & asked), -len(_colours(c)), -facts.makes(c), c.name))
        out.add(best.name)
        asked -= _colours(best)
    return out


def _colours(c: Card) -> set[str]:
    return {m for a in c.abilities if a.is_mana for m in _of(a)}


def _of(a: v.Ability) -> set[str]:
    return {m for e in facts.words(a.effects) if isinstance(e, v.AddMana) for m in (e.mana or ("WUBRG" if e.any else ""))}


__all__ = ["wanted"]
