"""Words for fights, attacks on the fighting, creatures here for a turn and a few conditions. As ``vocabulary``: frozen data only;
``model/acts.py`` says what they do."""

from __future__ import annotations

from dataclasses import dataclass

from .vocabulary import Damage, PutFromHand
from .words import Filter


# ---- conditions ----------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class TheirLifeAtMost:
    """Some opponent has ``n`` life or less."""
    n: int


@dataclass(frozen=True)
class CameThisTurn:
    """The permanent that asks entered this turn."""


@dataclass(frozen=True)
class MadeToken:
    """We created a token this turn: one of ours on the battlefield is new."""


@dataclass(frozen=True)
class Attacking:
    """``n`` or more of our creatures are attacking."""
    n: int


Conditions = (TheirLifeAtMost, CameThisTurn, MadeToken, Attacking)


# ---- effects -------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class AtCombatant(Damage):
    """Damage to a creature that is attacking or blocking."""


@dataclass(frozen=True)
class Bite:
    """A creature of ours (``by_self``: this one, if the card that says it is a creature; else the strongest) deals damage equal to its power to a target ``what`` of theirs.
    ``fight``: that one deals its power back. ``up_to``: no target will do."""
    what: Filter
    fight: bool = False
    by_self: bool = False
    up_to: bool = False


@dataclass(frozen=True)
class ForATurn(PutFromHand):
    """The creature put down from our hand has haste and is gone at the next end step."""


@dataclass(frozen=True)
class AttachToNew:
    """This Equipment goes on the creature token just made."""


__all__ = ["TheirLifeAtMost", "CameThisTurn", "MadeToken", "Attacking", "Conditions", "AtCombatant", "Bite", "ForATurn", "AttachToNew"]
