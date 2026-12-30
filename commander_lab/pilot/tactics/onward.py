"""A win that lies behind the first plays of a good turn. With a full hand a search ends at its limit among the orders of free mana, and
says so; from the position after that mana the same search is short. No other search and no larger limit: another place to start."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from ..decks.recipe import Recipe
from ..model.state import State
from .plan import Plan
from .search import Line, _after, mana_at_hand

STARTS = 3                                            # positions it is looked for from, the richest first

Wins = Callable[[State, Recipe], Plan | None]


def heads(state: State, turn: Plan) -> list[Line]:
    """The positions the turn passes through while it only makes us richer in mana, nothing left on the stack."""
    out, now = [], Line((), state)
    for a in turn.steps:
        now = Line((*now.steps, a), _after(now.after, a))
        if now.after.over or now.after.stopped:
            break
        if now.after.stack:
            continue
        if mana_at_hand(now.after) <= mana_at_hand(out[-1].after if out else state):
            break
        out.append(now)
    return out


def won(state: State, turn: Plan | None, cut: Iterable[Recipe], wins: Wins) -> tuple[Recipe, Line] | None:
    """The first win found from there. ``cut``: the recipes whose search ended at its limit."""
    recipes = list(cut)
    for head in heads(state, turn)[::-1][:STARTS] if turn is not None and recipes else ():
        for r in recipes:
            if (p := wins(head.after, r)) is not None and p.after.won:
                return r, Line(head.steps + p.steps, p.after)
    return None


__all__ = ["heads", "won"]
