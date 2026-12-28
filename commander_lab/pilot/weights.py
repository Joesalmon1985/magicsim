"""The weights of ``weights.toml``, read once. Whoever fits them writes that file."""

from __future__ import annotations

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

Table = Mapping[str, float]


@dataclass(frozen=True)
class Weights:
    position: Table
    plan: Table
    threat: Table
    stake: Table
    rates: Table
    style: Mapping[str, Table]


def load(path: Path = Path(__file__).with_name("weights.toml")) -> Weights:
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    style = MappingProxyType({k: MappingProxyType(t) for k, t in raw.pop("style").items()})
    return Weights(style=style, **{k: MappingProxyType(t) for k, t in raw.items()})


def total(terms: Table, weights: Table) -> float:
    """The plain weighted sum. A feature without a weight is a mistake, not a zero."""
    return sum(weights[k] * n for k, n in terms.items() if n)


WEIGHTS = load()
