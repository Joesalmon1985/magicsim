"""The work of one decision, counted: every search a decision starts draws on one allowance.

Each search has a bound of its own; a decision may start many (one for each creature a dig finds, one for each answer of a prompt,
one for each card a tutor may take), and on a full table one took ninety seconds. A unit is about a millisecond on the machine the
games run on, but it is a count (payments looked for, boards read, positions opened), never the clock: a replay stops where the
game did. A search that finds the allowance spent answers with the best it has. Blue Farm's planner counts here too, but only its
looks at the next turn stop: a search for a win this turn keeps its own bound of nodes, or wins that are found would be lost.
"""
from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Any, Iterator

LIMIT = 6500.0
PAY, BOARD, READ, STATE = 0.16, 0.2, 0.05, 0.25     # a payment looked for, a board made, a permanent read for its mana, a planner's state


class _Work(threading.local):               # the pilots of a game decide in threads of their own
    def __init__(self) -> None:
        self.spent, self.limit = 0.0, LIMIT
        self.asked: Any = None              # the view the decision reads, held, so that no other takes over its id
        self.seen: set = set()


NOW = _Work()


def begin(view: Any) -> None:
    """A decision reads its view: a new allowance, unless it has read it before."""
    if view is None or view is not NOW.asked:
        NOW.asked, NOW.spent, NOW.limit, NOW.seen = view, 0.0, LIMIT, set()


def spend(n: float) -> None:
    NOW.spent += n


def out() -> bool:
    return NOW.spent >= NOW.limit


def met(question: Any) -> bool:
    """Whether this decision has asked this before (and from now on it has)."""
    was = question in NOW.seen
    NOW.seen.add(question)
    return was


@contextmanager
def share(n: int) -> Iterator[None]:
    """One of ``n`` answers still to be compared: a part of what is left; what it does not use is there for the others."""
    whole = NOW.limit
    NOW.limit = min(whole, NOW.spent + max(0.0, whole - NOW.spent) / max(1, n))
    try:
        yield
    finally:
        NOW.limit = whole


__all__ = ["LIMIT", "NOW", "begin", "spend", "out", "met", "share"]
