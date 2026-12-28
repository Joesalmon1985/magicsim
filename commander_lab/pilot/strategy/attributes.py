"""How a pilot is inclined. Weights on numbers; no cards, no rules."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Attributes:
    aggression: float = 1.0            # worth of a chance to win now
    daring: float = 0.5                # 0: a risk counts in full, 1: not at all
    patience: float = 0.3              # worth of answers held back
    readiness: float = 1.0             # to answer others
    commitment: float = 1.0            # worth of cards and mana gained now, against waiting


TURBO = Attributes(aggression=1.3, daring=0.65, patience=0.2)
ENGINE = Attributes(aggression=1.0, daring=0.45, patience=0.4)
