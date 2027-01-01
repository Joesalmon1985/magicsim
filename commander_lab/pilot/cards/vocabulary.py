"""The words a card is described with. Frozen data only: what a word does is written once, in ``model``.

Four families: filters (which objects) and costs, both in ``words``; effects (what happens on resolution) and statics (what is
true while the permanent stays). README.md shows how to use them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
from typing import Union

from .words import *  # noqa: F403 - one language, two files
from .words import (ANY, AddCounters, BATTLEFIELD, BOTTOM, COLOURS, CREATURE, EACH, EXILE, EntersOnlyIf, EntersTapped, EntersWith, GRAVEYARD,  # noqa: F401
                    HAND, LAND, LIBRARY, NONLAND, OPPONENTS, RemoveCounters, SELF, TURN, YOU, Amount, Condition, CostPart, Filter, of)


# ---- effects -----------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class But:
    """How something comes in or is copied, where it differs from the card: ``But(pt="4/4", types=("Zombie",), tapped=True)``."""
    types: tuple[str, ...] = ()            # types and subtypes it has besides
    no_creature: bool = False              # it loses the type creature
    pt: str = ""
    keywords: tuple[str, ...] = ()
    colours: str = ""                      # its colours besides, if the cost does not show them
    tapped: bool = False
    until: str = ""                        # "end step": then it is gone; "sacrificed": it dies
    counters: tuple[str, ...] = ()         # one counter of each of these kinds
    if_noncreature: bool = False           # the types and size only for what is no creature
    not_legendary: bool = False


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
    each: bool = False                     # one mana of every colour ``among`` names, not one in all
    times: Amount = 1
    only: Filter | None = None             # what this mana may be spent on
    only_spells: bool = False              # not on abilities
    only_abilities: bool = False           # not on spells; ``only`` is then about the permanent whose ability it is


@dataclass(frozen=True)
class Search:
    """Look for ``count`` cards that match ``what`` in our library and put them ``to`` HAND, TOP, BATTLEFIELD, GRAVEYARD or EXILE.

    ``to_grave``: so many of them, chosen by an opponent, go to our graveyard instead. ``pay_above``: a card worth more than this
    comes only if we pay the difference, else it goes to the graveyard. ``within``: any number of them, of this total mana value or less.
    """
    what: Filter = ANY
    to: str = HAND
    count: Amount = 1
    tapped: bool = False
    cast_free: Filter | None = None        # it may be cast at once for nothing, if it matches
    cast_if: Condition | None = None
    who: str = YOU
    zones: tuple[str, ...] = (LIBRARY,)    # where it may be found
    to_grave: int = 0
    pay_above: Amount | None = None
    within: int | None = None


@dataclass(frozen=True)
class Dig:
    """Look at the top ``look`` cards, put up to ``take`` that match ``what`` ``to`` a zone, the rest at ``rest``: BOTTOM, HAND ..."""
    look: Amount
    what: Filter = ANY
    to: str = HAND
    take: Amount = 1
    rest: str = BOTTOM
    tapped: bool = False


@dataclass(frozen=True)
class DigForLife:
    """Look at the top ``look`` cards; for ``life`` each time put them on the bottom and see the next; the last ones stay on top."""
    look: int
    life: int = 1


@dataclass(frozen=True)
class RevealUntil:
    """Reveal cards until ``count`` match; those enter the battlefield, the rest is shuffled back. ``given_away``: each opponent
    then gains control of one of them; what they do on entering is still ours."""
    what: Filter
    count: Amount
    given_away: bool = False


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
    half: str = ""                         # "up" or "down": half that player's library instead of ``n``
    exile: bool = False                    # the cards are exiled, not milled


@dataclass(frozen=True)
class LoseLife:
    n: Amount
    who: str = YOU
    ours: bool = False                     # and we gain as much as was lost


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
    """Choose new targets for a spell or ability; ``control``: it becomes ours; ``copy``: for a copy of it. SELF: this very spell."""
    what: Union[Filter, str] = ANY
    control: bool = False
    copy: bool = False
    itself: bool = False                   # the only new target it gives is the permanent it belongs to


@dataclass(frozen=True)
class ChangePlaces:
    """For every player: what lies in the graveyard comes into play, and what is in play goes there."""
    what: Filter


@dataclass(frozen=True)
class Bounce:
    """To its owner's hand, or ``to`` TOP. ``zones``: STACK for a spell, which is no counterspell."""
    what: Filter
    count: Amount = 1
    each: bool = False                     # every one that matches, without targets
    to: str = HAND
    zones: tuple[str, ...] = (BATTLEFIELD,)
    up_to: bool = False                    # fewer targets or none will do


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
    up_to: bool = False


@dataclass(frozen=True)
class MakeSacrifice:
    what: Filter
    who: str
    count: Amount = 1


@dataclass(frozen=True)
class GiveItself:
    """An opponent gains control of this permanent."""


@dataclass(frozen=True)
class GainControl:
    """We gain control of a target. ``giving``: in exchange for this permanent, which is sacrificed if there is no exchange."""
    what: Filter
    lasts: str = FOREVER
    giving: bool = False
    but: But = But()


@dataclass(frozen=True)
class BecomeCopy:
    """This permanent becomes a copy of a target until end of turn."""
    what: Filter
    zone: str = BATTLEFIELD
    but: But = But()


@dataclass(frozen=True)
class Attach:
    """Equip: this permanent is attached to a target."""
    what: Filter


@dataclass(frozen=True)
class Untap:
    what: Filter
    count: Amount = 1                      # up to
    each: bool = False
    exactly: bool = False                  # it needs as many targets as ``count``


@dataclass(frozen=True)
class Tap:
    what: Filter
    count: Amount = 1
    each: bool = False


@dataclass(frozen=True)
class Return:
    """Take a card out of a zone (graveyard, exile) to another. ``top``: no choice, the topmost one that matches."""
    what: Filter
    zone: str = GRAVEYARD
    to: str = HAND
    count: Amount = 1
    top: bool = False
    but: But = But()
    each: bool = False                     # every one that matches, without targets
    theirs: bool = False                   # "from a graveyard": those of the opponents too
    up_to: bool = False                    # no target will do


@dataclass(frozen=True)
class PutFromHand:
    what: Filter
    to: str = BATTLEFIELD
    count: Amount = 1
    tapped: bool = False


@dataclass(frozen=True)
class MakeToken:
    """``token`` is the name of a card in the table: "Treasure". ``copy_of``: of a target that matches, of IT, or of what this is
    "attached" to."""
    token: str = ""
    count: Amount = 1
    who: str = YOU
    copy_of: Union[Filter, str, None] = None
    but: But = But()


@dataclass(frozen=True)
class Amass:
    """Our Army gets ``n`` +1/+1 counters; without one this token is made first."""
    token: str
    n: Amount = 1


@dataclass(frozen=True)
class PutCounters:
    """``on``: SELF, IT, or a target that matches."""
    kind: str
    n: Amount = 1
    on: Union[Filter, str] = SELF


@dataclass(frozen=True)
class Boost:
    """Power and toughness until end of turn (or while a static), of all that match or of one ``target``."""
    power: Amount
    toughness: Amount
    what: Union[Filter, str] = SELF
    keywords: tuple[str, ...] = ()
    target: bool = False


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


def promised(effects: tuple[object, ...]) -> int:
    """The cards that these make us draw in the next upkeep."""
    return sum(d.n for e in effects if isinstance(e, NextUpkeep) for d in e.effects if isinstance(d, Draw) and d.who == YOU and isinstance(d.n, int))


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
    otherwise: tuple["Effect", ...] = ()   # what happens if we do not
    times: Amount = 1                      # so many times the cost


@dataclass(frozen=True)
class Choose:
    """From ``least`` to ``most`` of these modes, in an ability or trigger (a spell has ``modes`` of its own)."""
    modes: tuple[tuple["Effect", ...], ...]
    least: int = 1
    most: int = 1


@dataclass(frozen=True)
class Grant:
    """A static, or an activated ability given to ``what``, for a time: Silence, Rain of Filth, Borne Upon a Wind. ``what`` "target":
    a static about cards is then about the one card it was aimed at."""
    gives: Union["Static", "Ability", "Trigger"]     # a trigger: of the permanent ``what`` names, once
    what: Union[Filter, str] = SELF
    lasts: str = TURN
    by: str = ""                                    # whose trigger it is, if not that of the permanent itself: SELF, then the name of the card


@dataclass(frozen=True)
class ShuffleItself:
    """The spell goes back into its owner's library instead of the graveyard: it can be found and drawn again."""


@dataclass(frozen=True)
class Unsaid:
    """A part of the card the model leaves out. It must be said, so that nobody trusts the model there: as an effect it ends what
    can be foreseen. ``trifle``: it does not matter for our plays, and the model goes on."""
    text: str
    trifle: bool = False
    helps: bool = False                    # it can only help whoever controls it: ours may be used without it, theirs is not known


# ---- statics -----------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Forbid:
    """``Forbid(CAST_FROM_ELSEWHERE, who=OPPONENTS)``; ``per_turn``: more than this many each turn; ``during``: whose turn. An amount
    in ``what`` is that of the player it concerns ("more than the lands they control")."""
    action: str
    who: str = EACH
    what: Filter = ANY
    per_turn: int | None = None
    during: str = ""                       # "" always, YOU: our turn, OPPONENTS: turns of others, "not theirs", SLOW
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
    not_mana: bool = False                 # not mana abilities (``what`` "attached": of what this is attached to)


@dataclass(frozen=True)
class PayLessMana:
    """Lands tapped for two or more mana make {C} (Damping Sphere), nonbasic lands make only ``mana``."""
    mana: str = "C"
    what: Filter = of(LAND)
    only_if_more_than: int = 0


@dataclass(frozen=True)
class MoreMana:
    """A permanent that matches (or what this is "attached" to) makes extra mana when tapped for mana: ``mana=""``: one of a type it
    made; "any": one of any colour, "imprint": of the colour chosen for it."""
    what: Union[Filter, str]
    mana: str = ""
    times: int = 1                         # 3: three times as much instead


@dataclass(frozen=True)
class TakesSearches:
    """Cards the opponents find are exiled and ours to play (Opposition Agent)."""


@dataclass(frozen=True)
class LandsFromGraveyard:
    """We may play lands from our graveyard."""


@dataclass(frozen=True)
class WinsOnEmptyDraw:
    """Drawing from an empty library wins instead."""


@dataclass(frozen=True)
class MoreTokens:
    """So many times as many tokens are created under our control; ``also``: one of each of these comes with them, or with ``each``
    one for every token. ``only``: tokens of these names, which are then among those that come instead."""
    times: int = 2
    also: tuple[str, ...] = ()
    each: bool = False
    only: tuple[str, ...] = ()
    instead: str = ""                      # creature tokens are this token instead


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
    """``who`` (or ``what`` permanents) cannot be hurt or targeted by opponents; ``colours``: only by cards of these."""
    who: str = YOU
    what: Filter | None = None
    colours: str = ""


@dataclass(frozen=True)
class HasAbility:
    """Permanents that match have this ability (Cryptolith Rite; Paradise Mantle: "attached", what it is attached to; or SELF)."""
    what: Union[Filter, str]
    ability: "Ability"


@dataclass(frozen=True)
class AbilitiesOf:
    """``given_to`` has all activated abilities of the cards that match: of permanents, or of the cards "exiled with this"."""
    what: Filter
    given_to: Union[Filter, str] = SELF
    zone: str = BATTLEFIELD


@dataclass(frozen=True)
class ActsAsHasty:
    """Abilities with {T} of our permanents that match may be used at once; they still cannot attack."""
    what: Filter


@dataclass(frozen=True)
class AnyColour:
    """Mana of any colour pays for the activated abilities of our permanents that match."""
    what: Filter


@dataclass(frozen=True)
class EnterTapped:
    """Permanents of ``who`` that match enter tapped."""
    what: Filter
    who: str = OPPONENTS


@dataclass(frozen=True)
class ExtraTrigger:
    """Triggered abilities of our permanents that match trigger once more; with ``when`` only those set off by that, happening to
    a permanent (or spell) that matches ``cause``."""
    what: Filter = ANY
    when: str = ""
    cause: Filter = ANY


@dataclass(frozen=True)
class CannotLose:
    """We cannot lose, and damage leaves us at 1 life."""


@dataclass(frozen=True)
class NoTriggers:
    """When this happens to permanents that match, no ability triggers (Torpor Orb)."""
    what: Filter
    when: tuple[str, ...] = ("enters",)


@dataclass(frozen=True)
class StaysOut:
    """Cards that match do not enter unless they are cast: from these zones (none named: from anywhere) they stay there, or are exiled."""
    what: Filter
    zones: tuple[str, ...] = ()
    exiled: bool = False


@dataclass(frozen=True)
class ExiledInstead:
    """Cards of ``who`` that would go to the graveyard are exiled."""
    who: str = EACH


@dataclass(frozen=True)
class CountersFree:
    """A spell of ``who`` for which no mana was spent is countered (Vexing Bauble)."""
    who: str = EACH


Static = Union[Forbid, Tax, PayLessMana, MoreMana, TakesSearches, CastFromGraveyard, AsFlash, NoCounter, SkipDraw, StaysTapped,
               MoreLandDrops, Protection, HasAbility, AbilitiesOf, ActsAsHasty, AnyColour, EnterTapped, ExtraTrigger, CannotLose,
               CountersFree, Free, KeptTapped, MoreMilled, NoTriggers, StaysOut, ExiledInstead, LandsFromGraveyard, WinsOnEmptyDraw, MoreTokens, Boost, Unsaid]


# ---- entering ----------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Imprint:
    """On entering we may exile a card that matches from our hand; its colours are the permanent's."""
    what: Filter


@dataclass(frozen=True)
class EntersAsCopy:
    """We may have it enter as a copy; without one it is what is printed."""
    what: Filter
    but: But = But()


Entering = Union[EntersTapped, EntersWith, Imprint, EntersOnlyIf, EntersAsCopy]


# ---- triggers ----------------------------------------------------------------------------------------------------
ENTERS, LEAVES, DIES, UPKEEP, DRAW_STEP, END_STEP, ATTACKS, HITS_PLAYER = (
    "enters", "leaves", "dies", "upkeep", "draw step", "end step", "attacks", "hits a player")
SPELL_CAST, CARD_DRAWN, LAND_PLAYED, TAPPED, SEARCHED = "spell cast", "card drawn", "land played", "tapped", "searched"
DISCARDED, SACRIFICED = "discarded", "sacrificed"
LIFE_GAINED, LIFE_LOST = "life gained", "life lost"    # we gain; an opponent loses. In the effects ``Value(THAT_MUCH, of=IT)`` is how much
THAT_MUCH = "that much"
OWN_LIFE_LOST, NONCOMBAT_DAMAGE, LEFT_GRAVEYARD, DAMAGES = "own life lost", "noncombat damage", "left graveyard", "damages outside combat"   # the last: of our cards


@dataclass(frozen=True)
class Trigger:
    """``when`` something happens to an object of ``what`` (default: this permanent), done by ``who``. In its effects that object
    is IT."""
    when: str
    effects: tuple["Effect", ...]
    what: Union[Filter, str] = SELF
    who: str = YOU
    condition: Condition | None = None
    may: bool = False
    first_only: bool = False
    once: bool = False                     # it triggers only once each turn
    is_mana: bool = False                  # resolves at once, without the stack


Effect = Union[AddMana, Search, Dig, DigForLife, RevealUntil, Imprint, Draw, DrawForLife, ExileThenHand, ExileUntilNamed,
               ExileUntilRepeat, ExileTopToPlay, NewHands, Discard, Mill, LoseLife, GainLife, Damage, Counter, NewTargets,
               GiveItself, GainControl, BecomeCopy, Attach, Bounce, ChangePlaces, Destroy, ExileObject, MakeSacrifice, Untap, Tap, Return,
               PutFromHand, MakeToken, Amass, PutCounters, Boost, Scry, ExtraTurn, WinGame, LoseGame, NextUpkeep, If, May, Choose,
               Grant, ShuffleItself, Unsaid]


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

    @cached_property
    def is_mana(self) -> bool:
        """It makes mana, and at most hurts us besides: then it never uses the stack, unless a planeswalker does it."""
        flat = self._flat
        return not any(isinstance(c, (AddCounters, RemoveCounters)) and c.kind == "loyalty" for c in self.extra) and any(isinstance(e, AddMana) for e in flat) and all(isinstance(e, (AddMana, Damage, LoseLife)) for e in flat)

    @property
    def _flat(self) -> list[Effect]:
        return [x for e in self.effects for x in ((*e.then, *e.otherwise) if isinstance(e, If) else (e,))]

    @cached_property
    def bound(self) -> bool:
        """What its mana may be spent on is limited."""
        return any(isinstance(e, AddMana) and (e.only is not None or e.only_spells or e.only_abilities) for e in self._flat)


@dataclass(frozen=True)
class Way:
    """Another way to cast the card: "pitch", "dash", "free", "flashback". ``cost`` None: the printed cost stays."""
    key: str
    cost: str | None = ""
    extra: tuple[CostPart, ...] = ()
    condition: Condition | None = None
    zone: str = HAND
    then: tuple[Effect, ...] = field(default=())     # what this way adds, before the card's own effects
    instead: bool = False                            # it also replaces the additional costs ``extra`` of the card
