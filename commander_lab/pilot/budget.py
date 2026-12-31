"""How much thinking one decision may cost, shared by everything it asks. Searches run inside searches, so a limit of each is no limit of
the whole. Counted are units of work and not seconds: the same position gets the same answer on any machine; the clock only stops what
the units misjudge. Without a purse nothing is limited.

    with purse(units): ...           one decision; ``Spent`` leaves it when nothing is left
    with part(0.5) as p: ...         at most that share of what is left; when it is used up what follows goes on, with ``p.spent`` set
"""

from __future__ import annotations

from math import inf
from time import perf_counter
from types import TracebackType

SECOND = 20_000                                       # units in about a second of thinking
CLOCK = 4096                                          # units between two looks at the clock
SLOW = 4.0                                            # times the planned time after which the clock ends it


class Spent(Exception):
    """The purse, or the part of it we are in, is empty."""


class _Purse:
    used = 0.0
    limit = inf
    looks = inf                                       # when the clock is looked at next
    until = inf


_now = _Purse()


def tick(n: float = 1) -> None:
    _now.used += n
    if _now.used > _now.limit:
        raise Spent
    if _now.used > _now.looks:
        _now.looks = _now.used + CLOCK
        if perf_counter() > _now.until:
            _now.limit = -inf
            raise Spent


def left() -> float:
    return _now.limit - _now.used


class purse:
    """The whole of one decision. Inside another it takes nothing more than that one has left."""

    def __init__(self, units: float, bank: Bank | None = None) -> None:
        self.units, self.bank = units, bank
        self.used = 0.0
        self.empty = False                                # it was used up, wherever in it that was noticed

    def __enter__(self) -> purse:
        self.before = (_now.used, _now.limit, _now.looks, _now.until)
        if _now.limit is not inf:
            self.units = min(self.units, left())
        _now.used, _now.limit, _now.looks = 0.0, self.units, CLOCK
        _now.until = min(self.before[3], perf_counter() + SLOW * self.units / SECOND)
        return self

    def __exit__(self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None) -> None:
        self.used, self.empty = _now.used, _now.used > self.units or _now.limit == -inf
        if self.bank is not None:
            self.bank.used += self.used
        used, _now.limit, _now.looks, _now.until = self.before
        _now.used = used + self.used


class part:
    """``spent``: it did not come to its end."""

    def __init__(self, share: float) -> None:
        self.share, self.spent = share, False

    def __enter__(self) -> part:
        self.whole = _now.limit
        if self.whole is not inf:
            _now.limit = _now.used + self.share * max(0.0, self.whole - _now.used)
        return self

    def __exit__(self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None) -> bool:
        stopped = _now.limit == -inf                  # by the clock: nothing goes on
        if not stopped:
            _now.limit = self.whole
        self.spent = kind is Spent
        return self.spent and not stopped and _now.used <= self.whole


def least(share: float, units: float) -> part:
    """That share of what is left, but so many units if there are: late in a long turn a share of little finds nothing any more."""
    return part(min(0.9, max(share, units / max(1.0, left()))))


class Bank:
    """What a turn may cost. A decision gets at most ``most``; the more a turn has used, the less, but never under ``least``."""

    def __init__(self, turn: float = 45 * SECOND, most: float = 15 * SECOND, least: float = 0.5 * SECOND) -> None:
        self.turn, self.most, self.least = turn, most, least
        self.now: object = None
        self.used = 0.0

    def purse(self, turn: object) -> purse:
        if turn != self.now:
            self.now, self.used = turn, 0.0
        return purse(min(self.most, max(self.least, (self.turn - self.used) / 3)), self)


__all__ = ["Bank", "SECOND", "Spent", "least", "left", "part", "purse", "tick"]
