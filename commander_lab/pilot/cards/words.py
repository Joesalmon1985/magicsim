"""The plain words of the vocabulary: zones and players, filters (which objects), amounts, conditions and costs.

Everybody imports them from ``vocabulary``, which adds effects, statics and triggers.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Union

# ---- plain words -------------------------------------------------------------------------------------------------
COLOURS = "WUBRG"

LAND, CREATURE, ARTIFACT, ENCHANTMENT = "Land", "Creature", "Artifact", "Enchantment"
INSTANT, SORCERY, PLANESWALKER, BATTLE = "Instant", "Sorcery", "Planeswalker", "Battle"
LEGENDARY, BASIC, SNOW = "Legendary", "Basic", "Snow"
PERMANENT_TYPES = frozenset({LAND, CREATURE, ARTIFACT, ENCHANTMENT, PLANESWALKER, BATTLE})

HAND, LIBRARY, TOP, BOTTOM = "hand", "library", "top", "bottom"
BATTLEFIELD, GRAVEYARD, EXILE, COMMAND, STACK = "battlefield", "graveyard", "exile", "command", "stack"

BASICS = frozenset({"Plains", "Island", "Swamp", "Mountain", "Forest"})               # the kinds of land every deck may have
NO_CREATURE_KINDS = BASICS | {"Equipment", "Aura", "Vehicle", "Saga", "Treasure", "Food", "Clue", "Blood"}     # changeling gives none of these
YOU, OPPONENT, OPPONENTS, EACH, ANYONE, CONTROLLER, OWNER = (
    "you", "opponent", "opponents", "each", "anyone", "controller", "owner")

TURN, FOREVER = "turn", "forever"                                    # how long a granted static lasts
CAST_FROM_GRAVE = "cast from a graveyard or library"
CAST, CAST_FROM_ELSEWHERE, ACTIVATE, SEARCH, DRAW_CARDS, ATTACK_WITH = (
    "cast", "cast from elsewhere", "activate", "search", "draw", "attack")   # what a lock can forbid
SELF = "self"                                                         # the permanent or card itself
IT = "it"                                                             # the object a trigger speaks of: what entered, was discarded ...
SLOW = "not when a sorcery could be cast"                             # Forbid.during: instant speed is forbidden


# ---- filters -----------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Filter:
    """Which cards, permanents or spells. Every field given must hold; a tuple or string field holds if one entry does."""
    types: tuple[str, ...] = ()
    without: tuple[str, ...] = ()          # types, subtypes, supertypes or colours ("B") it must not have
    subtypes: tuple[str, ...] = ()
    supers: tuple[str, ...] = ()
    colours: str = ""                      # has one of these colours; "C": is colourless
    name: str = ""
    value: Union[int, str, None] = None    # exact mana value; "same": the value of the card that asks
    max_value: Union["Amount", None] = None                          # any amount: 3, "X", Value("power", plus=-1)
    min_value: Union["Amount", None] = None
    max_power: int | None = None
    whose: str = ANYONE                    # YOU, OPPONENT or ANYONE controls it
    token: bool | None = None
    tapped: bool | None = None
    makes_mana: bool | None = None         # has a mana ability
    ability: bool = False                  # an ability on the stack, not a spell
    single_target: bool = False            # a spell with exactly one target
    other: bool = False                    # not the object that asks
    counter: str = ""                      # has a counter of this kind
    either: tuple["Filter", ...] = ()      # or any one of these
    min_power: int | None = None
    both: tuple[str, ...] = ()             # and each of these types too: an artifact creature
    many_coloured: bool = False
    max_toughness: int | None = None
    fell: bool = False                     # a card put into the graveyard from the battlefield this turn
    keyword: str = ""                      # has this keyword
    hardy: bool = False                    # its toughness is greater than its power


ANY = Filter()


def of(*types: str, **more: object) -> Filter:
    """``of(CREATURE)``, ``of(INSTANT, SORCERY)``, ``of(whose=YOU)``."""
    return Filter(types=types, **more)  # type: ignore[arg-type]


def either(*filters: Filter) -> Filter:
    return Filter(either=filters)


NONCREATURE = Filter(without=(CREATURE,))
NONLAND = Filter(without=(LAND,))
INSTANT_OR_SORCERY = of(INSTANT, SORCERY)


# ---- amounts and conditions --------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Count:
    """How many objects: ``Count(of(CREATURE), whose=YOU)``; ``Count(ANY, zone=HAND, whose=OPPONENT)``."""
    what: Filter = ANY
    zone: str = BATTLEFIELD
    whose: str = YOU
    times: int = 1
    plus: int = 0


@dataclass(frozen=True)
class CardTypes:
    """The number of different card types in your graveyard (delirium)."""


@dataclass(frozen=True)
class Devotion:
    colour: str


@dataclass(frozen=True)
class Counters:
    """Counters of this kind on the permanent itself."""
    kind: str


@dataclass(frozen=True)
class Value:
    """A number read from an object: ``Value("power")``, ``Value("mana value", of="sacrificed")``; ``of`` a filter: the greatest
    among the permanents that match. ``Value("X", half=True)`` and ``Value("X", times=-1)`` are made from the announced X."""
    what: str                              # "power", "mana value", "X"
    of: Union[str, Filter] = SELF          # SELF, "target", "sacrificed", IT, or a filter
    plus: int = 0
    times: int = 1
    half: bool = False                     # rounded down


@dataclass(frozen=True)
class Colours:
    """The number of colours among our permanents that match."""
    what: Filter = ANY


Amount = Union[int, str, Count, CardTypes, Devotion, Counters, Value, Colours]              # the string "X": the announced X


@dataclass(frozen=True)
class AtLeast:
    """A condition: ``AtLeast(Count(of(ARTIFACT)), 3)``."""
    amount: Amount
    n: Amount


@dataclass(frozen=True)
class Was:
    """Something said while casting is true: "cast", "cast from a graveyard", "cast without mana", "{G}{G} spent", "a target is
    ours", "their second this turn", "attached" (this is attached to something of ours), or the key of the way or option used ("bargained", "kicked", "overload")."""
    word: str


@dataclass(frozen=True)
class TurnIs:
    """``TurnIs(YOU)``; ``TurnIs(YOU, first=3)``: one of our first three turns."""
    whose: str = YOU
    first: int | None = None


@dataclass(frozen=True)
class IsA:
    """The object it was aimed at ("target") or the trigger speaks of (IT) matches."""
    what: Filter
    of: str = IT


@dataclass(frozen=True)
class All:
    """Each of these holds."""
    of: tuple["Condition", ...]


Condition = Union[AtLeast, Was, TurnIs, IsA, All]


# ---- costs -------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class TapSelf:
    pass


@dataclass(frozen=True)
class UntapSelf:
    pass


@dataclass(frozen=True)
class TapOther:
    what: Filter
    count: Amount = 1


@dataclass(frozen=True)
class Sacrifice:
    what: Union[Filter, str] = SELF
    count: Amount = 1


@dataclass(frozen=True)
class PayLife:
    n: Amount


@dataclass(frozen=True)
class DiscardCost:
    """Discard ``count`` cards; ``SELF``: this card; ``"hand"``: the whole hand."""
    what: Union[Filter, str] = ANY
    count: Amount = 1


@dataclass(frozen=True)
class ExileCost:
    """Exile cards as a cost: from hand (pitch), graveyard (escape, delve), or ``SELF``."""
    what: Union[Filter, str] = ANY
    zone: str = HAND
    count: Amount = 1


@dataclass(frozen=True)
class ReturnCost:
    what: Filter
    count: int = 1


@dataclass(frozen=True)
class RemoveCounters:
    kind: str
    count: Amount = 1


@dataclass(frozen=True)
class AddCounters:
    kind: str
    count: Amount = 1


CostPart = Union[TapSelf, UntapSelf, TapOther, Sacrifice, PayLife, DiscardCost, ExileCost, ReturnCost, RemoveCounters, AddCounters]
TAP, UNTAP = TapSelf(), UntapSelf()


# ---- how a permanent enters ---------------------------------------------------------------------------------------
@dataclass(frozen=True)
class EntersTapped:
    """``unless``: a cost we may pay (shock land) or a condition that spares us."""
    unless: Union[CostPart, Condition, None] = None


@dataclass(frozen=True)
class EntersWith:
    kind: str
    n: Amount = 1


@dataclass(frozen=True)
class ChoosesType:
    """On entering we name a creature type, or one of the card types ``among``; ``Filter(subtypes=(CHOSEN,))`` (``types``) speaks of it."""
    among: tuple[str, ...] = ()


CHOSEN = "the chosen type"


@dataclass(frozen=True)
class EntersOnlyIf:
    """Without this payment it goes to the graveyard instead (Mox Diamond, Lotus Vale)."""
    cost: CostPart


# ---- statics that need nothing but these words -------------------------------------------------------------------
@dataclass(frozen=True)
class Free:
    """Spells of ``who`` that match may be cast without their mana cost."""
    what: Filter = ANY
    who: str = YOU


@dataclass(frozen=True)
class KeptTapped:
    """Permanents that match, whoever has them, do not untap in the untap step."""
    what: Filter


@dataclass(frozen=True)
class MoreMilled:
    """An opponent of ours who mills, mills so many times as many."""
    times: int = 2
