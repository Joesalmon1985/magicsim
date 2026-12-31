"""Cards that are worth more together (data/pool/combos.toml): for decks without recipes. It says which cards to bring together, and
proves nothing: whether a game is won by them the engine alone decides."""

from __future__ import annotations

import tomllib
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path

from .recipe import Together

DATA = Path(__file__).resolve().parents[3] / "data" / "pool" / "combos.toml"
ENDS = frozenset({"win", "mill", "damage", "turns", "triggers", "tokens"})      # what all but ends a game; the rest brings us on: mana, cards, a lock
HELPS = 0.5


@lru_cache(maxsize=1)
def known() -> tuple[tuple[str, tuple[tuple[str, ...], ...], float], ...]:
    if not DATA.exists():
        return ()
    said = tomllib.loads(DATA.read_text(encoding="utf-8"))["combos"]
    return tuple((c["id"], tuple(tuple(g.split("|")) for g in c["pieces"]), 1.0 if c["gives"] in ENDS else HELPS) for c in said)


def of_list(names: Iterable[str]) -> tuple[Together, ...]:
    """Those of two or more pieces that this list has whole, each group narrowed to its cards."""
    own = frozenset(names)
    fits = ((n, tuple(frozenset(g) & own for g in groups), w) for n, groups, w in known() if len(groups) > 1)
    return tuple(Together(n, groups, w) for n, groups, w in fits if all(groups))


__all__ = ["known", "of_list"]
