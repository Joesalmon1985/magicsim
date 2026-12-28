"""The limits of ``limits.toml``: how far life may be spent on cards. Read once."""

from __future__ import annotations

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType


@dataclass(frozen=True)
class Limit:
    life_left: int = 1                                # what must remain
    hand: int = 1000                                  # cards in hand and on their way, after which no more are bought
    goes_on_above: int = 1000                         # with more life than this one more card is always taken


def load(path: Path = Path(__file__).with_name("limits.toml")) -> Mapping[str, Limit]:
    return MappingProxyType({name: Limit(**t) for name, t in tomllib.loads(path.read_text(encoding="utf-8")).items()})


LIMITS = load()


def limit(card: str) -> Limit:
    return LIMITS.get(card, Limit())
