"""The same plays done better: with another land, before what chance decides, with what lasts first, paid otherwise. No new plays are found here."""

from __future__ import annotations

from collections.abc import Callable

from ..decks.recipe import Deck
from ..model.actions import Wishes, actions
from ..model.apply import apply
from ..model.legal import refused
from ..model.move import put
from ..model.state import Action, Kind, PASS, State, Thing, replace
from .search import Line
from .value import value


def other_land(state: State, line: Line, deck: Deck, w: Wishes, done: Callable[[State], bool] = lambda s: True) -> Line:
    """The same plays with another land from our hand, if that reaches the goal too and leaves us better off. A search ends with its
    first few lines, and the shortest use the land that gives its mana at once, though a fetch land would do."""
    first = next((k for k, a in enumerate(line.steps) if a.kind is Kind.LAND), None)
    if first is None or line.after.stopped or line.after.stack:
        return line
    before, best = state, line
    for a in line.steps[:first]:
        before = apply(before, a)
    names = frozenset(t.card.name for t in before.hand if t.card.is_land) - {line.steps[first].source.name}           # type: ignore[union-attr]
    for b in actions(before, replace(w, only=names)):
        if b.kind is not Kind.LAND or b.source is None:
            continue
        there = resolved(Line((*line.steps[:first], b), apply(before, b)))             # what it sets off too: it may take a land back to hand
        used = [resolved(Line((*there.steps, a), apply(there.after, a))) for a in actions(there.after, replace(w, only=frozenset({b.source.name})))
                if a.kind is Kind.ACTIVATE and a.source is not None and a.source.id == b.source.id and a.payment.sacrificed]
        for start in (there, *used):
            other = replayed(start, line.steps[first + 1:], w)
            if other is not None and done(other.after) and other.after.won == line.after.won and value(other.after, deck) > value(best.after, deck) + 0.01:
                best = other
    return best


def replayed(line: Line, rest: tuple[Action, ...], w: Wishes) -> Line | None:
    """The line with these plays after it, paid for with what is there now; None if one of them cannot be done."""
    for a in rest:
        if a.kind is Kind.PASS:
            continue                                                  # another source may set off a trigger: we pass as often as it takes
        again = next(iter(paid_otherwise(line.after, a, w)), None) if a.payment.steps else a
        if again is None or refused(line.after, again):
            return None
        line = resolved(Line((*line.steps, again), apply(line.after, again)))
    return None if line.after.stopped else line


def before_luck(state: State, line: Line, w: Wishes, done: Callable[[State], bool]) -> Line:
    """What we hold is played before cards are given up at random, if the same plays can be paid in that order: then it cannot be lost."""
    if line.after.chance >= state.chance:
        return line
    before = state
    for k, a in enumerate(line.steps):
        after = resolved(Line((), apply(before, a))).after if a.kind is Kind.CAST else before
        if len(after.lots) > len(before.lots):
            break
        before = apply(before, a)
    else:
        return line
    held, start = {t.id for t in before.hand} - {a.source.id if a.source else ""}, Line(line.steps[:k], before)
    for b in [b for b in line.steps[k + 1:] if b.kind is Kind.CAST and b.source is not None and b.source.id in held]:
        rest = tuple(x for x in line.steps[k:] if x is not b)
        first = replayed(start, (b,), w)
        other = replayed(first, rest, w) if first is not None else None
        if other is not None and done(other.after) and other.after.chance > line.after.chance:
            return before_luck(state, other, w, done)
    return line


def lasting_first(state: State, line: Line, deck: Deck, w: Wishes) -> Line:
    """The same plays with less used up for the first of them, if the rest can still be paid and it ends no worse: stopped half way we
    have more left."""
    first = next((k for k, a in enumerate(line.steps) if a.payment.steps), None)
    if first is None or not line.steps[first].payment.sacrificed or line.after.stopped or line.after.stack:
        return line
    before = state
    for a in line.steps[:first]:
        before = apply(before, a)
    for b in paid_otherwise(before, line.steps[first], w):
        if len(b.payment.sacrificed) >= len(line.steps[first].payment.sacrificed):
            continue
        other = resolved(Line((*line.steps[:first], b), apply(before, b)))
        for a in line.steps[first + 1:]:
            if a.kind is Kind.PASS or other is None:
                continue                                              # another source may set off a trigger: we pass as often as it takes
            again = next(iter(paid_otherwise(other.after, a, w)), None) if a.payment.steps else a
            other = resolved(Line((*other.steps, again), apply(other.after, again))) if again is not None else None
        if other is not None and value(other.after, deck) > value(line.after, deck) - 0.01 and other.after.won == line.after.won:
            return other
    return line


def resolved(line: Line) -> Line:
    while line.after.stack and not line.after.over:
        line = Line((*line.steps, PASS), apply(line.after, PASS))
    return line


def stopped(state: State, steps: tuple[Action, ...], k: int, w: Wishes) -> State:
    """Where these plays lead if the spell of step ``k`` is countered: it is paid for and gone, and the others go on as far as they still can."""
    for a in steps[:k]:
        state = apply(state, a)
    state = apply(state, steps[k])
    at = next((i for i, item in enumerate(state.stack) if item.mine and item.is_spell and item.action == steps[k]), None)
    if at is not None:
        thing, card = state.stack[at].thing, state.stack[at].card
        state = replace(state, stack=state.stack[:at] + state.stack[at + 1:])
        state = put(state, (thing or Thing(steps[k].source.id if steps[k].source else "", card),), "graveyard")
    line = resolved(Line((), state))
    for a in steps[k + 1:]:
        line = replayed(line, (a,), w) or line
    return line.after


def paid_otherwise(state: State, a: Action, w: Wishes) -> list[Action]:
    """This play with each way to pay for it."""
    only = frozenset({a.source.name}) if a.source is not None else None
    return [b for b in actions(state, replace(w, only=only, reserve=(), payments=4)) if replace(b, payment=a.payment) == a]


__all__ = ["before_luck", "lasting_first", "other_land", "replayed", "resolved", "stopped"]
