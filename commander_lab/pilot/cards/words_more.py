"""Further words, mostly asked for by commanders. As ``vocabulary``: frozen data only, what a word does is written once, in ``model``.
Several are a narrower kind of a word there, so that whoever does not know the difference still sees what it is."""

from __future__ import annotations

from dataclasses import dataclass

from .vocabulary import (Amount, CastFromGraveyard, Effect, Filter, HasAbility, LandsFromGraveyard, Search, Tax, Trigger)
from .words import ANY

COUNTERED = "countered"                 # an event: a spell or ability of ours counters these
MANA_SPENT = "mana spent"               # ``Value(MANA_SPENT)``: the mana that was paid to cast this spell


# ---- conditions ----------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class FirstOf:
    """The spell just cast is our first this turn that matches (``has_x``: with {X} in its cost). Only if all our casts are known."""
    what: Filter = ANY
    has_x: bool = False


# ---- statics -------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class FromCommandToo(Tax):
    """A tax or reduction that works from the command zone too."""


@dataclass(frozen=True)
class CheaperByCounters:
    """Our spells that match cost {1} less for each such counter on this permanent. ``first_x``: only the first spell with {X} each turn."""
    what: Filter
    kind: str = "+1/+1"
    first_x: bool = False


@dataclass(frozen=True)
class ComesWith:
    """Our permanents that match (``other``: not this one) enter with so many counters more."""
    what: Filter
    kind: str = "+1/+1"
    n: Amount = 1


@dataclass(frozen=True)
class OneMoreCounter:
    """Each time counters are put on a permanent of ours, one more of that kind."""


@dataclass(frozen=True)
class GivesStorm:
    """Our spells that match have storm."""
    what: Filter


@dataclass(frozen=True)
class ToughnessInCombat:
    """Our creatures that match deal combat damage by their toughness."""
    what: Filter


@dataclass(frozen=True)
class DefendersAttack:
    """Our creatures that match may attack though they have defender."""
    what: Filter


@dataclass(frozen=True)
class AreLands(HasAbility):
    """Our permanents that match are lands of a kind too: each enters as one and taps for its mana."""


@dataclass(frozen=True)
class OnceEachTurn(CastFromGraveyard):
    """One such card in each of our turns; ``each_type``: one for each permanent type."""
    each_type: bool = False


@dataclass(frozen=True)
class SomeLandsFromGraveyard(LandsFromGraveyard):
    """Only lands that match may be played from there; ``once``: one in each of our turns."""
    what: Filter = ANY
    once: bool = False


class EminenceTrigger(Trigger):
    """It is watched for in the command zone too."""


# ---- effects -------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class DamageOne:
    """So much damage to one opponent chosen at random."""
    n: Amount


@dataclass(frozen=True)
class DoubleOwnPower:
    """This creature's power is doubled until end of turn."""


@dataclass(frozen=True)
class NthThisTurn:
    """The first of these the first time this resolves in a turn, the second the second time ...; after the last nothing."""
    each: tuple[tuple[Effect, ...], ...]


@dataclass(frozen=True)
class SearchToSelf(Search):
    """What is found comes onto the battlefield attached to this permanent."""
