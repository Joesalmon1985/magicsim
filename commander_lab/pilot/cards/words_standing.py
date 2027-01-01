"""Words for what holds only while a card is there: counters, damage, draws and life made larger, statics under a condition, costs that
shrink with what we have, and a few spells that ask something of the whole board. As ``vocabulary``: frozen data only."""

from __future__ import annotations

from dataclasses import dataclass

from .vocabulary import Condition, Filter, MoreTokens, Static
from .words import ANY


# ---- conditions that the words of ``vocabulary`` cannot say ------------------------------------------------------
@dataclass(frozen=True)
class LifeAtLeast:
    """We have so much life or more."""
    n: int


@dataclass(frozen=True)
class DevotionBelow:
    """Our permanents have fewer than ``n`` mana symbols of any of these colours in their costs."""
    colours: str
    n: int


# ---- statics -----------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class While:
    """``gives`` holds while ``condition`` does, asked of the permanent that says it. ``from_grave``: it says it in our graveyard."""
    condition: Condition | LifeAtLeast | None
    gives: Static
    from_grave: bool = False


@dataclass(frozen=True)
class NoCreatureWhile:
    """The permanent is no creature while this holds: it does not attack."""
    condition: DevotionBelow


@dataclass(frozen=True)
class MoreCounters:
    """Counters of ``kind`` ("": any) put on our permanents that match: ``plus`` more, then ``times`` as many.
    ``effects_only``: not those paid as a cost."""
    what: Filter = ANY
    kind: str = "+1/+1"
    plus: int = 0
    times: int = 1
    effects_only: bool = False


@dataclass(frozen=True)
class MoreOfTheSame(MoreTokens):
    """One token more of the kind named in ``also``, however many are made."""


@dataclass(frozen=True)
class DamageTimes:
    """Damage of our sources that match: ``plus`` more, then ``times`` as much. ``noncombat``: not in combat; ``ourselves``:
    also what they deal to us."""
    times: int = 1
    plus: int = 0
    what: Filter = ANY
    noncombat: bool = False
    ourselves: bool = False


@dataclass(frozen=True)
class DrawsTwice:
    """Each card we draw outside our draw step is two."""


@dataclass(frozen=True)
class MoreLife:
    """The life we gain: ``plus`` more, then ``times`` as much."""
    plus: int = 0
    times: int = 1


@dataclass(frozen=True)
class CheaperSelf:
    """This spell costs {1} less for each: of our permanents that match, their "count", their "greatest power", their "power"
    together, or their mana "value" together."""
    what: Filter
    measure: str = "count"


@dataclass(frozen=True)
class ZoneTax:
    """Our spells cast from these zones cost ``n`` more (negative: less)."""
    n: int
    zones: tuple[str, ...]


@dataclass(frozen=True)
class EquipFor:
    """Our equip abilities cost no mana."""


@dataclass(frozen=True)
class ChoosesColour:
    """On entering we name a colour: that of our commanders."""


# ---- effects -------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class OfOneType:
    """We name the creature type that serves best. "draw": a card for each permanent of ours of that type; "destroy others",
    "bounce others": every creature that is not of it."""
    does: str


@dataclass(frozen=True)
class Ignite:
    """The creature aimed at deals damage equal to its power to each other creature and each opponent."""


@dataclass(frozen=True)
class CopyOurTokens:
    """For each token we control, one more like it."""


@dataclass(frozen=True)
class HalfCopies:
    """The creature aimed at dies; if it was ours we get two tokens of it with half its size, rounded up."""


@dataclass(frozen=True)
class EachHurtsItsOwner:
    """Each creature deals 1 damage to its controller."""


__all__ = ["CheaperSelf", "ChoosesColour", "CopyOurTokens", "DamageTimes", "DevotionBelow", "DrawsTwice", "EachHurtsItsOwner", "EquipFor", "HalfCopies", "Ignite",
           "LifeAtLeast", "MoreCounters", "MoreLife", "MoreOfTheSame", "NoCreatureWhile", "OfOneType", "While", "ZoneTax"]
