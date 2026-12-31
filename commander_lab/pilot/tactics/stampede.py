"""A win by one attack once all our creatures have grown: Craterhoof, Overrun, an ability on the board, or a search that brings one."""

from __future__ import annotations

from functools import lru_cache

from ..cards import find
from ..cards import vocabulary as v
from ..cards.card import Card
from ..model.actions import Refused, Wishes, actions
from ..model.apply import apply
from ..model.rules import matches
from ..model.state import Kind, State, replace
from . import combat, facts, loops
from .search import Line

HERD = 2                                              # creatures that can attack: with fewer, one that grows is no herd
DEEP = 3                                              # plays: a search, what it found, and an ability used once more
TRIED = 60                                            # plays carried out in all
FEW = 8                                               # of one position


@lru_cache(maxsize=None)
def swells(card: Card) -> bool:
    """It lets all our creatures grow until the end of the turn: as it resolves, as it enters, or whenever we pay for it."""
    effects = (*facts.spell_words(card), *(e for t in card.triggers if t.when == v.ENTERS and t.what == v.SELF for e in facts.words(t.effects)),
               *(e for a in card.abilities if not a.is_mana for e in facts.words(a.effects)))
    return any(isinstance(e, v.Boost) and not e.target and isinstance(e.what, v.Filter) and v.CREATURE in e.what.types and e.what.whose == v.YOU
               and not (isinstance(e.power, int) and e.power <= 0) for e in effects)


def pumped(state: State, avoid: Refused) -> Line | None:
    """The plays after which our attack kills everybody, the fewest that do; None if we see none."""
    herd = sum(1 for t in state.me.battlefield if t.card.is_creature and not t.tapped and not t.sick)
    if state.step != "PRECOMBAT_MAIN" or state.stack or herd < HERD:
        return None
    here = [t.card for t in (*state.hand, *state.me.battlefield, *state.me.command) if swells(t.card)]
    afar = frozenset(n for n in state.unseen if swells(find(n)))
    seek = frozenset(t.card.name for t in (*state.hand, *state.me.battlefield, *state.me.command)
                     if any(matches(s.what, find(n)) for s in facts.searches(t.card) if s.to in (v.HAND, v.BATTLEFIELD) for n in afar)) if afar else frozenset()
    if not here and not seek:
        return None
    only = frozenset(c.name for c in here) | seek | afar
    w = Wishes(wants=afar, only=only, payments=1, avoid=avoid, spare=frozenset(t.id for t in state.me.battlefield if t.card.is_creature))
    return _driven(state, w) or _driven(state, replace(w, spare=frozenset()))


def _driven(state: State, w: Wishes) -> Line | None:
    """``w.spare``: who attacks is tapped for mana only if it must be."""
    todo, tried = [Line((), state)], 0
    for _ in range(DEEP):
        later = []
        for line in todo:
            for a in [a for a in actions(line.after, w) if a.source is not None and a.kind is not Kind.MANA][:FEW]:
                if (tried := tried + 1) > TRIED:
                    return None
                end = loops.settled(apply(line.after, a), (*line.steps, a))
                if end.after.stopped or end.after.lost:
                    continue
                if combat.strike(end.after):
                    return Line(end.steps, replace(end.after, won=True))              # but for the attack, which the prompts of combat carry out
                later.append(end)
        todo = later
    return None


__all__ = ["pumped", "swells"]
