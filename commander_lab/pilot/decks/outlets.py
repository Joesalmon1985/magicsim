"""Cards that turn an endless loop into a win, told by what they do and not by their names: something of the loop happens, and an opponent
loses life or cards of the library for it; or it does that itself for a price that a loop pays. Whether one does with a given loop is asked
on the board (tactics/unwritten.py)."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from functools import lru_cache

from ..cards import find
from ..cards import vocabulary as v
from ..cards.card import Card

OFTEN = frozenset({v.DIES, v.ENTERS, v.SACRIFICED, v.SPELL_CAST})   # what a loop does again and again


@lru_cache(maxsize=None)
def by_itself(card: Card) -> bool:
    """It hurts each time, unasked and unpaid: what a loop needs that leaves nothing behind."""
    return any(t.when in OFTEN and any(map(_hurts, _parts(t.effects))) for t in card.triggers)


@lru_cache(maxsize=None)
def is_outlet(card: Card) -> bool:
    return by_itself(card) or any(
        any(map(_hurts, _parts(a.effects))) and not card.is_land for a in card.abilities if not a.is_mana)


def _parts(effects: Iterable[object]) -> Iterator[object]:
    for e in effects:
        yield e
        match e:
            case v.If():
                yield from _parts((*e.then, *e.otherwise))
            case v.May():
                yield from _parts(e.effects)
            case v.Choose():
                yield from _parts(x for m in e.modes for x in m)


def _hurts(e: object) -> bool:
    match e:
        case v.Damage():
            return e.to != v.YOU
        case v.LoseLife() | v.Mill():
            return e.who != v.YOU
    return False


def of_list(names: Iterable[str]) -> frozenset[str]:
    return frozenset(n for n in names if is_outlet(find(n)))


__all__ = ["by_itself", "is_outlet", "of_list"]
