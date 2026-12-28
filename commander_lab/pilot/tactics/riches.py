"""With a loop that makes mana without end: make what the best use of it costs, and use it."""

from __future__ import annotations

from ..cards import vocabulary as v
from ..cards.card import Card, cost_of
from ..decks.recipe import Deck, ENGINE, Recipe
from ..model.actions import Refused, Wishes, casts
from ..model.apply import apply
from ..model.state import State, Thing, replace
from . import combat, facts, loops
from .search import Line
from .wanted import wanted

MOST_X = 20                                           # what an X spell gets when nothing says how much is enough
FINISH = 60                                           # the largest X tried for a finish


def endless(deck: Deck, state: State) -> Recipe | None:
    """The engine that stands."""
    return next((r for r in deck.recipes if r.aim == ENGINE and loops.can_start(state, r)), None)


def rich(state: State, r: Recipe, avoid: Refused = frozenset()) -> Line | None:
    """Mana for the dearest thing we could do now."""
    costs = [cost_of(a.cost).value for t in state.me.battlefield for a in t.card.abilities if not a.is_mana and a.cost]
    costs += [c.value + MOST_X * bool(c.xs) for t in (*state.hand, *state.me.command) if (c := t.card.cost) is not None]
    need = max(costs, default=0)
    return loops.run(state, r, lambda s: len(s.pool) >= need, avoid)


def finish(state: State, r: Recipe | None, deck: Deck, avoid: Refused = frozenset()) -> Line | None:
    """A spell that lets our creatures grow by X, with the least X that makes the attack after it kill everybody."""
    if state.step != "PRECOMBAT_MAIN":
        return None
    for t in (t for t in state.hand if combat.grows(t)):
        base = t.card.cost
        assert base is not None
        for x in _enough(state, t):
            need = base.value + x * base.xs
            start = loops.run(state, r, lambda s: len(s.pool) >= need, avoid, most=2 * need) if r is not None else Line((), state)
            line = _cast(start, t, x, deck, avoid) if start is not None else None
            if line is not None:
                return line
    return None


def _enough(state: State, t: Thing) -> list[int]:
    """The least X with the creature the spell brings along, and the least without it."""
    boards = [state]
    if any(s.to == v.BATTLEFIELD for s in facts.searches(t.card)):
        guest = Thing("guest", Card("a creature", None, types=frozenset({v.CREATURE})), power=0)
        boards.insert(0, state.with_me(battlefield=(*state.me.battlefield, guest)))
    least = (next((x for x in range(1, FINISH + 1) if combat.strike(b, combat.growth(b, t, x))), 0) for b in boards)
    return sorted({x for x in least if x})


def _cast(start: Line, t: Thing, x: int, deck: Deck, avoid: Refused) -> Line | None:
    for a in casts(start.after, t, None, Wishes(wants=wanted(start.after, deck), payments=2, avoid=avoid), x=x):
        if a in avoid or a.source in avoid:
            continue
        line = loops.settled(apply(start.after, a), (*start.steps, a))
        if not line.after.stopped and combat.strike(line.after, combat.growth(start.after, t, x)):
            return Line(line.steps, replace(line.after, won=True))                   # but for the attack, which the prompts of combat carry out
    return None


__all__ = ["endless", "finish", "rich"]
