"""Words that only some commanders need: attaching and bringing equipment to themselves, and life lost by the empty-handed."""

from __future__ import annotations

from dataclasses import dataclass

from .words import Filter


@dataclass(frozen=True)
class Gather:
    """Up to one permanent of ours that matches is attached to this one."""
    what: Filter


@dataclass(frozen=True)
class Bring:
    """A card that matches, from our hand or graveyard, enters attached to this permanent."""
    what: Filter


@dataclass(frozen=True)
class DrainEmptyHands:
    """Each opponent with no card in hand loses ``n`` life."""
    n: int


__all__ = ["Bring", "DrainEmptyHands", "Gather"]
