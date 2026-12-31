"""A good turn: plays that leave us better off, for no win in particular."""

from __future__ import annotations

from heapq import nlargest

from ..budget import part
from ..decks.recipe import Deck
from ..model.actions import Refused, Wishes
from ..model.apply import apply
from ..model.state import Kind, State
from ..weights import WEIGHTS
from . import ahead, loops, risk
from .numbers import by_draw, needed, plan_of
from .plan import Aim, Plan
from .rewrite import other_land
from .search import Line
from .turns import answer_left, of_several, some_of_each, while_here
from .value import hoped, value
from .wanted import wanted

DEPTH = 6                                             # of the search for a good turn
BEYOND = 4                                            # and for what is ours for this turn only, and would be left unused
WORK = 500                                            # plays tried in it at most; what a full hand leaves out comes after the next replan
FINAL = 3                                             # good turns of which we ask what they leave for the next


def develop(state: State, deck: Deck, planned: frozenset[str] = frozenset(),
            avoid: Refused = frozenset(), rich: Line | None = None, finds: ahead.Finds | None = None) -> Plan | None:
    """Plays that leave us better off, found step by step with a narrow beam. ``rich``: the mana of an endless loop, made first."""
    if finds is None:
        from .planner import _Then
        finds = _Then(avoid)
    wants = wanted(state, deck, without=planned)
    wishes = Wishes(wants=wants, keep=needed(deck), payments=1, avoid=avoid)
    start = value(state, deck)
    first = rich or Line((), state)
    beam, seen = [first], {first.after.key: first.after.chance}
    good: list[tuple[float, int, Line]] = []
    tried = 0
    with part(0.6):                                                    # what was found by then is good all the same
        for depth in range(DEPTH + BEYOND):
            if depth >= DEPTH:
                beam = [line for line in beam if while_here(line.after, deck) > 0][:1]
            layer: list[tuple[float, int, Line]] = []
            for line in beam:
                if tried > WORK:
                    break
                for a in some_of_each(line.after, wishes):
                    tried += 1
                    now = loops.settled(apply(line.after, a), (*line.steps, a))
                    if seen.get(now.after.key, -1.0) >= now.after.chance or now.after.lost:
                        continue
                    seen[now.after.key] = now.after.chance
                    worth = hoped(now.after, state, deck, start)
                    layer.append((worth + 0.4 * len(now.after.pool) + while_here(now.after, deck), -len(layer), now))
                    worth += WEIGHTS.plan["wins"] * by_draw(now.after, state)
                    if worth > start + 0.05:
                        good.append((worth, -len(good), now))
            beam = of_several([line for _, _, line in sorted(layer, reverse=True, key=lambda e: e[:2]) if not line.after.over])
            if not beam:
                break
    if not good:
        return None
    then = sorted(((e[0] + _next(e[2].after, deck, finds), e[1], e[2]) for e in nlargest(FINAL, good, key=lambda e: e[:2])), key=lambda e: e[:2], reverse=True)
    for _, _, best in then:                                            # one that its own proof refuses costs that turn, not the others
        plan = plan_of(state, deck, Aim.WIN if best.after.won else Aim.DEVELOP, "a good turn",
                       best if rich else answer_left(state, other_land(state, best, deck, wishes), deck, wishes))
        if plan is not None:
            return plan
    return next((p for _, _, line in sorted(good, key=lambda e: e[:2], reverse=True)[FINAL:3 * FINAL] if (p := plan_of(state, deck, Aim.DEVELOP, "a good turn", line)) is not None), None)


def around(state: State, deck: Deck, turn: Plan | None, avoid: Refused, finds: ahead.Finds, glance: bool) -> Plan | None:
    """A good turn without the spells that an answer we know of stops: abilities and what it does not fit go on."""
    if glance or turn is None or turn.after.won or not turn.features.known:
        return None
    bare = frozenset(s for k in risk.exposed(state, turn.steps) if (s := turn.steps[k].source) is not None)
    return develop(state, deck, avoid=avoid | bare, finds=finds) if bare else None


def begun(state: State, deck: Deck, turn: Plan | None) -> Plan | None:
    """The first play of a good turn that leaves us better off by itself. An answer takes one play, not the turn: who fears for all of it can
    still make this one, and think again."""
    if turn is None or turn.after.won or not turn.features.risk:
        return None
    here, now = value(state, deck), state
    for k, a in enumerate(turn.steps[:-1], 1):
        now = apply(now, a)
        if now.over:
            return None
        if not now.stack and a.kind is not Kind.LAND and value(now, deck) > here + 0.05 and any(b.payment.steps for b in turn.steps[k:]):
            return plan_of(state, deck, Aim.DEVELOP, "the first of a good turn", Line(turn.steps[:k], now))
    return None


def _next(after: State, deck: Deck, finds: ahead.Finds) -> float:
    """What a chance to win next turn is worth, in the measure of ``value``."""
    if after.won or after.stopped:
        return 0.0
    with part(0.3):
        return WEIGHTS.plan["wins_next"] * ahead.chance(after, deck, finds)
    return 0.0


__all__ = ["around", "begun", "develop"]
