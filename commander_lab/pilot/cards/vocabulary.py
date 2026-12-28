"""The words a card is described with. Frozen data only: what a word does is written once, in ``model``.

Four families: filters (which objects), costs, effects (what happens on resolution) and statics (what is true while the
permanent stays). README.md shows how to use them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Union

# ---- plain words -------------------------------------------------------------------------------------------------
COLOURS = "WUBRG"

LAND, CREATURE, ARTIFACT, ENCHANTMENT = "Land", "Creature", "Artifact", "Enchantment"
INSTANT, SORCERY, PLANESWALKER, BATTLE = "Instant", "Sorcery", "Planeswalker", "Battle"
LEGENDARY, BASIC, SNOW = "Legendary", "Basic", "Snow"
PERMANENT_TYPES = frozenset({LAND, CREATURE, ARTIFACT, ENCHANTMENT, PLANESWALKER, BATTLE})

HAND, LIBRARY, TOP, BOTTOM = "hand", "library", "top", "bottom"
BATTLEFIELD, GRAVEYARD, EXILE, COMMAND, STACK = "battlefield", "graveyard", "exile", "command", "stack"

YOU, OPPONENT, OPPONENTS, EACH, ANYONE, CONTROLLER, OWNER = (
    "you", "opponent", "opponents", "each", "anyone", "controller", "owner")

TURN, FOREVER = "turn", "forever"                                    # how long a granted static lasts
CAST, CAST_FROM_ELSEWHERE, ACTIVATE, SEARCH, DRAW_CARDS, ATTACK_WITH = (
    "cast", "cast from elsewhere", "activate", "search", "draw", "attack")   # what a lock can forbid
SELF = "self"                                                         # the permanent or card itself, as a cost


# ---- filters -----------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Filter:
    """Which cards, permanents or spells. Every field given must hold; a tuple or string field holds if one entry does."""
    types: tuple[str, ...] = ()
    without: tuple[str, ...] = ()          # types, subtypes or supertypes it must not have
    subtypes: tuple[str, ...] = ()
    supers: tuple[str, ...] = ()
    colours: str = ""                      # has one of these colours; "C": is colourless
    name: str = ""
    value: Union[int, str, None] = None    # exact mana value; "same": the value of the card that asks
    max_value: Union[int, str, None] = None                          # an int, "X" or "lands" (lands you control)
    min_value: int | None = None
    max_power: int | None = None
    whose: str = ANYONE                    # YOU, OPPONENT or ANYONE controls it
    token: bool | None = None
    tapped: bool | None = None
    makes_mana: bool | None = None         # has a mana ability
    ability: bool = False                  # an ability on the stack, not a spell
    single_target: bool = False            # a spell with exactly one target
    other: bool = False                    # not the object that asks
    either: tuple["Filter", ...] = ()      # or any one of these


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
    """A number read from an object: ``Value("power")``, ``Value("mana value", of="sacrificed")``."""
    what: str
    of: str = SELF                         # SELF, "target", "sacrificed", "found"
    plus: int = 0


Amount = Union[int, str, Count, CardTypes, Devotion, Counters, Value]                       # the string "X": the announced X


@dataclass(frozen=True)
class AtLeast:
    """A condition: ``AtLeast(Count(of(ARTIFACT)), 3)``."""
    amount: Amount
    n: Amount


@dataclass(frozen=True)
class Was:
    """Something said while casting is true: ``Was("bargained")``, ``Was("cast")``, ``Was("kicked")``."""
    word: str


@dataclass(frozen=True)
class TurnIs:
    """``TurnIs(YOU)``; ``TurnIs(YOU, first=3)``: one of our first three turns."""
    whose: str = YOU
    first: int | None = None


Condition = Union[AtLeast, Was, TurnIs]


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


# ---- effects -----------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class AddMana:
    """``AddMana("BBB")``; ``AddMana(any=1)``: one mana of any colour; ``AddMana(any=3)``: three of one colour.

    ``among`` narrows "any": "identity" (commanders' colours), "legends", "imprint", "opponents' lands", "own permanents",
    or colours as text ("UB"). ``split=True``: each mana may differ. ``times`` multiplies the whole.
    """
    mana: str = ""
    any: Amount = 0
    among: str = COLOURS
    split: bool = False
    times: Amount = 1
    only: Filter | None = None             # what this mana may be spent on
    only_spells: bool = False              # not on abilities
    only_abilities: bool = False           # not on spells; ``only`` is then about the permanent whose ability it is


@dataclass(frozen=True)
class Search:
    """Look for ``count`` cards that match ``what`` in our library and put them ``to`` HAND, TOP, BATTLEFIELD, GRAVEYARD or EXILE."""
    what: Filter = ANY
    to: str = HAND
    count: Amount = 1
    tapped: bool = False
    cast_free: Filter | None = None        # it may be cast at once for nothing, if it matches
    cast_if: Condition | None = None
    who: str = YOU


@dataclass(frozen=True)
class Dig:
    """Look at the top ``look`` cards, put up to ``take`` that match ``what`` ``to`` a zone, the rest at ``rest``."""
    look: Amount
    what: Filter = ANY
    to: str = HAND
    take: Amount = 1
    rest: str = BOTTOM


@dataclass(frozen=True)
class Draw:
    n: Amount = 1
    who: str = YOU
    may: bool = False
    unless_paid: str = ""                  # the drawing is prevented by this payment ("{1}")


@dataclass(frozen=True)
class DrawForLife:
    """Take the top card and lose life equal to its mana value, as often as we like."""


@dataclass(frozen=True)
class ExileThenHand:
    """Exile the top ``n`` cards face down; they come to hand at our next end step."""
    n: Amount = 1


@dataclass(frozen=True)
class ExileUntilNamed:
    """Exile the top ``first`` cards, then until the named card appears; that card comes to hand."""
    first: int = 0


@dataclass(frozen=True)
class ExileUntilRepeat:
    """Exile from the top one by one, keep one when we like; ends when a name repeats."""


@dataclass(frozen=True)
class ExileTopToPlay:
    """Exile the top ``n`` cards; we may play them until ``lasts``."""
    n: Amount = 1
    lasts: str = TURN


@dataclass(frozen=True)
class NewHands:
    """``who`` give up their hands (``shuffle``: with the graveyard into the library) and draw ``n`` ("most": as many as the
    largest hand given up). ``may``: each decides for themselves."""
    n: Amount = 7
    who: str = EACH
    shuffle: bool = False
    may: bool = False


@dataclass(frozen=True)
class Discard:
    n: Amount = 1
    who: str = YOU
    random: bool = False


@dataclass(frozen=True)
class Mill:
    n: Amount
    who: str = "target"


@dataclass(frozen=True)
class LoseLife:
    n: Amount
    who: str = YOU


@dataclass(frozen=True)
class GainLife:
    n: Amount
    who: str = YOU


@dataclass(frozen=True)
class Damage:
    n: Amount
    to: Union[Filter, str] = "any target"  # a filter, "any target", "each opponent", YOU


@dataclass(frozen=True)
class Counter:
    """Counter a spell (or ability) that matches; ``unless``: its controller may pay this instead."""
    what: Filter = ANY
    unless: str = ""


@dataclass(frozen=True)
class NewTargets:
    """Choose new targets for a spell or ability; ``control``: it becomes ours; ``copy``: for a copy of it."""
    what: Filter = ANY
    control: bool = False
    copy: bool = False


@dataclass(frozen=True)
class Bounce:
    what: Filter
    count: Amount = 1
    each: bool = False                     # every one that matches, without targets
    to: str = HAND


@dataclass(frozen=True)
class Destroy:
    what: Filter
    count: Amount = 1
    each: bool = False


@dataclass(frozen=True)
class ExileObject:
    """Exile permanents, spells or cards in graveyards (``zone``)."""
    what: Filter
    count: Amount = 1
    zone: str = BATTLEFIELD
    each: bool = False
    returns: str = ""                      # "at once" (blink), "end step", "when this leaves"


@dataclass(frozen=True)
class MakeSacrifice:
    what: Filter
    who: str
    count: Amount = 1


@dataclass(frozen=True)
class GiveItself:
    """An opponent gains control of this permanent."""


@dataclass(frozen=True)
class Untap:
    what: Filter
    count: Amount = 1                      # up to
    each: bool = False


@dataclass(frozen=True)
class Tap:
    what: Filter
    count: Amount = 1
    each: bool = False


@dataclass(frozen=True)
class Return:
    """Take a card out of a zone (graveyard, exile) to another."""
    what: Filter
    zone: str = GRAVEYARD
    to: str = HAND
    count: Amount = 1


@dataclass(frozen=True)
class PutFromHand:
    what: Filter
    to: str = BATTLEFIELD
    count: Amount = 1


@dataclass(frozen=True)
class MakeToken:
    """``token`` is the name of a card in the table (``cards/tokens.py``): "Treasure"."""
    token: str
    count: Amount = 1
    who: str = YOU
    copy_of: Filter | None = None


@dataclass(frozen=True)
class PutCounters:
    kind: str
    n: Amount = 1
    on: Union[Filter, str] = SELF


@dataclass(frozen=True)
class Boost:
    """Power and toughness until end of turn (or while a static)."""
    power: Amount
    toughness: Amount
    what: Union[Filter, str] = SELF
    keywords: tuple[str, ...] = ()


@dataclass(frozen=True)
class Scry:
    n: Amount


@dataclass(frozen=True)
class ExtraTurn:
    lose_after: bool = False


@dataclass(frozen=True)
class WinGame:
    pass


@dataclass(frozen=True)
class LoseGame:
    unless_paid: str = ""                  # "{3}{U}{U}": the pact


@dataclass(frozen=True)
class NextUpkeep:
    """The effects happen at the beginning of our next upkeep."""
    effects: tuple["Effect", ...]


@dataclass(frozen=True)
class If:
    condition: Condition
    then: tuple["Effect", ...]
    otherwise: tuple["Effect", ...] = ()


@dataclass(frozen=True)
class May:
    """We may do ``effects``; with ``cost`` (mana text) or ``giving`` (other costs) if we pay that."""
    effects: tuple["Effect", ...]
    cost: str = ""
    giving: tuple[CostPart, ...] = ()


@dataclass(frozen=True)
class Grant:
    """A static, or an activated ability given to ``what``, for a time: Silence, Rain of Filth, Borne Upon a Wind."""
    gives: Union["Static", "Ability"]
    what: Union[Filter, str] = SELF
    lasts: str = TURN


@dataclass(frozen=True)
class Unsaid:
    """A part of the card the model leaves out. It must be said, so that nobody trusts the model there."""
    text: str


# ---- statics -----------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Forbid:
    """``Forbid(CAST_FROM_ELSEWHERE, who=OPPONENTS)``; ``per_turn``: more than this many each turn; ``during``: whose turn."""
    action: str
    who: str = EACH
    what: Filter = ANY
    per_turn: int | None = None
    during: str = ""                       # "" always, YOU: our turn, OPPONENTS: turns of others, "not theirs"
    mana_abilities_too: bool = False       # for ACTIVATE: mana abilities as well


@dataclass(frozen=True)
class Tax:
    """Spells that match cost ``n`` more (negative: less)."""
    n: Amount
    who: str = EACH
    what: Filter = ANY
    per_earlier_spell: bool = False        # once for each spell this player cast this turn
    during: str = ""
    minimum: int = 0                       # the total cost is at least this (Trinisphere)
    abilities: bool = False                # activated abilities, not spells


@dataclass(frozen=True)
class PayLessMana:
    """Lands tapped for two or more mana make {C} (Damping Sphere), nonbasic lands make only ``mana``."""
    mana: str = "C"
    what: Filter = of(LAND)
    only_if_more_than: int = 0


@dataclass(frozen=True)
class MoreMana:
    """A permanent that matches makes extra mana when tapped for mana: ``mana=""``: one of a type it made."""
    what: Filter
    mana: str = ""
    times: int = 1                         # 3: three times as much instead


@dataclass(frozen=True)
class TakesSearches:
    """Cards the opponents find are exiled and ours to play (Opposition Agent)."""


@dataclass(frozen=True)
class CastFromGraveyard:
    """Cards in our graveyard may be cast; ``exile``: with so many others exiled as a further cost (escape)."""
    what: Filter = NONLAND
    exile: int = 0
    exiled_after: bool = False
    per_turn: int | None = None


@dataclass(frozen=True)
class AsFlash:
    what: Filter = ANY


@dataclass(frozen=True)
class NoCounter:
    """Our spells that match cannot be countered."""
    what: Filter = ANY


@dataclass(frozen=True)
class SkipDraw:
    pass


@dataclass(frozen=True)
class StaysTapped:
    pass


@dataclass(frozen=True)
class MoreLandDrops:
    n: int = 1


@dataclass(frozen=True)
class Protection:
    """``who`` (or ``what`` permanents) cannot be hurt or targeted by opponents."""
    who: str = YOU
    what: Filter | None = None


@dataclass(frozen=True)
class HasAbility:
    """Permanents that match have this ability (Cryptolith Rite, Paradise Mantle: ``what="equipped"``)."""
    what: Union[Filter, str]
    ability: "Ability"


@dataclass(frozen=True)
class CountersFree:
    """A spell for which no mana was spent is countered (Vexing Bauble)."""


Static = Union[Forbid, Tax, PayLessMana, MoreMana, TakesSearches, CastFromGraveyard, AsFlash, NoCounter, SkipDraw, StaysTapped,
               MoreLandDrops, Protection, HasAbility, CountersFree, Boost, Unsaid]


# ---- entering ----------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class EntersTapped:
    """``unless``: a cost we may pay (shock land) or a condition that spares us."""
    unless: Union[CostPart, Condition, None] = None


@dataclass(frozen=True)
class EntersWith:
    kind: str
    n: Amount = 1


@dataclass(frozen=True)
class Imprint:
    """On entering we may exile a card that matches from our hand; its colours are the permanent's."""
    what: Filter


@dataclass(frozen=True)
class EntersOnlyIf:
    """Without this payment it goes to the graveyard instead (Mox Diamond)."""
    cost: CostPart


@dataclass(frozen=True)
class EntersAsCopy:
    what: Filter


Entering = Union[EntersTapped, EntersWith, Imprint, EntersOnlyIf, EntersAsCopy]


# ---- triggers ----------------------------------------------------------------------------------------------------
ENTERS, LEAVES, DIES, UPKEEP, DRAW_STEP, END_STEP, ATTACKS, HITS_PLAYER = (
    "enters", "leaves", "dies", "upkeep", "draw step", "end step", "attacks", "hits a player")
SPELL_CAST, CARD_DRAWN, LAND_PLAYED, TAPPED, SEARCHED = "spell cast", "card drawn", "land played", "tapped", "searched"


@dataclass(frozen=True)
class Trigger:
    """``when`` something happens to an object of ``what`` (default: this permanent), done by ``who``."""
    when: str
    effects: tuple["Effect", ...]
    what: Union[Filter, str] = SELF
    who: str = YOU
    condition: Condition | None = None
    may: bool = False
    first_only: bool = False
    is_mana: bool = False                  # resolves at once, without the stack


Effect = Union[AddMana, Search, Dig, Draw, DrawForLife, ExileThenHand, ExileUntilNamed, ExileUntilRepeat, ExileTopToPlay, NewHands,
               Discard, Mill, LoseLife, GainLife, Damage, Counter, NewTargets, GiveItself, Bounce, Destroy, ExileObject, MakeSacrifice, Untap,
               Tap, Return, PutFromHand, MakeToken, PutCounters, Boost, Scry, ExtraTurn, WinGame, LoseGame, NextUpkeep, If, May,
               Grant, Unsaid]


# ---- abilities ---------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Ability:
    """An activated ability. ``key`` names it in an Action; mana abilities keep the order of the printed card."""
    key: str
    cost: str = ""                         # the mana part, "{1}"
    extra: tuple[CostPart, ...] = ()
    effects: tuple[Effect, ...] = ()
    zone: str = BATTLEFIELD                # where the card must be: HAND for cycling, channel, spirit guides
    sorcery_speed: bool = False
    condition: Condition | None = None
    per_turn: int | None = None
    cheaper_by: Amount = 0

    @property
    def is_mana(self) -> bool:
        """It makes mana, and at most hurts us besides: then it never uses the stack."""
        flat = [x for e in self.effects for x in ((*e.then, *e.otherwise) if isinstance(e, If) else (e,))]
        return any(isinstance(e, AddMana) for e in flat) and all(isinstance(e, (AddMana, Damage, LoseLife)) for e in flat)


@dataclass(frozen=True)
class Way:
    """Another way to cast the card: "pitch", "dash", "free", "flashback". ``cost`` None: the printed cost stays."""
    key: str
    cost: str | None = ""
    extra: tuple[CostPart, ...] = ()
    condition: Condition | None = None
    zone: str = HAND
    then: tuple[Effect, ...] = field(default=())     # what this way adds
