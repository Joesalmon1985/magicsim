"""The turns after this one, played on with what is known now.

A turn is worth what it leads to: a rock now may be a dearer spell next turn, a land kept may be a wasted one. Each candidate for this turn
is followed for some turns by the search that found it, with the cards we hold and those known on top. A card we shall draw and do not know
counts for nothing, and opponents do nothing in between: both stand in ``discount``. No plan is bound by it: the next turn is
planned again from what is there then."""

from __future__ import annotations

import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ..decks.recipe import Deck
from ..model.state import Action, State
from ..weights import WEIGHTS
from . import ahead
from .plan import Plan
from .value import value

Turn = Callable[[State, int], Plan | None]            # a good turn from there, with so many plays tried


@dataclass(frozen=True)
class Horizon:
    turns: int = 0
    width: int = 4
    work: int = 150
    share: float = 0.5
    discount: float = 0.7


def load(path: Path = Path(__file__).parents[1] / "horizon.toml") -> Horizon:
    return Horizon(**tomllib.loads(path.read_text(encoding="utf-8")))


HORIZON = load()


@dataclass(frozen=True)
class Later:
    """What came of it: ``worth`` in the measure of ``value``, and what would be done, turn by turn."""
    worth: float = 0.0
    turns: tuple[tuple[Action, ...], ...] = ()


def follow(after: State, deck: Deck, h: Horizon, turn: Turn, finds: ahead.Finds) -> Later:
    """What the next turns add to a position at the end of ours. The chance to win in the very next one is counted by whoever asks."""
    worth, done, now, weight = 0.0, list[tuple[Action, ...]](), after, 1.0
    for n in range(h.turns):
        weight *= h.discount
        there = ahead.next_turn(now, deck)
        if there is None:
            break
        plan = turn(there, h.work)
        if plan is not None and plan.after.stopped:                        # a card not known yet: so far it can be followed
            plan = None
        then = plan.after if plan is not None else there
        done.append(plan.steps if plan is not None else ())
        if then.won:
            return Later(worth + (weight * WEIGHTS.plan["wins_next"] * then.chance if n else 0.0), tuple(done))
        worth += weight * (value(then, deck) - value(now, deck))
        if n + 1 < h.turns:
            worth += weight * WEIGHTS.plan["wins_next"] * ahead.chance(then, deck, finds)
        now = then
    return Later(worth, tuple(done))


__all__ = ["HORIZON", "Horizon", "Later", "follow", "load"]
