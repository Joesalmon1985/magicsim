"""Words for triggered and activated abilities that many decks play. As ``vocabulary``: frozen data only; ``model/deeds.py`` says what they do.
Several are a narrower kind of a word there, so that whoever asks for targets knows them."""

from __future__ import annotations

from dataclasses import dataclass

from .vocabulary import Attach, But, Effect, MoreMana, PutCounters
from .words import Amount, Condition, Filter

THEIR_GRAVE = "their grave"                       # cards are put into an opponent's graveyard; THAT_MUCH: how many


def counters_on(kind: str) -> str:
    """The occasion: we put counters of this kind ("any": of any kind) on a permanent; THAT_MUCH: how many."""
    return f"counters:{kind}"


# ---- conditions and statics --------------------------------------------------------------------------------------
@dataclass(frozen=True)
class AtMost:
    """The number is ``n`` or less."""
    amount: Amount
    n: int


@dataclass(frozen=True)
class BehindOnLands:
    """Some opponent controls more lands than we do."""


@dataclass(frozen=True)
class MoreForColorless(MoreMana):
    """Only mana with {C} in it gets the extra: "whenever you tap a permanent for {C}"."""


Conditions = (AtMost, BehindOnLands)


# ---- effects -----------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class AttachIt(Attach):
    """The Equipment that has just entered goes on a target creature of ours."""


@dataclass(frozen=True)
class IfSpentOverPower:
    """``then`` if more mana was spent on the spell just cast than this permanent's power."""
    then: tuple[Effect, ...]


@dataclass(frozen=True)
class LoseTheDifference:
    """One opponent loses life equal to the mana value of the spell just cast less the mana spent on it."""


@dataclass(frozen=True)
class Adapt:
    """``n`` +1/+1 counters, if this has none."""
    n: int


@dataclass(frozen=True)
class CommanderToHand:
    """Our commander goes from the command zone to our hand."""


@dataclass(frozen=True)
class ThatPlayerMills:
    """The opponent who has just lost life mills so many cards."""
    n: Amount


@dataclass(frozen=True)
class ThatPlayerLoses:
    """The opponent the trigger speaks of loses life (``times`` the number the trigger speaks of, if ``n`` is 0)."""
    n: int = 0
    times: int = 1


@dataclass(frozen=True)
class MillThem:
    """Opponents mill, never we: every one, or (``one``) the one with the fewest cards left. ``hand``: as many as that player holds."""
    n: Amount = 0
    one: bool = False
    hand: bool = False


@dataclass(frozen=True)
class ShrinkThem:
    """Their creatures with this much toughness or less die: those of every opponent, or (``one``) of the one who loses most by it.
    ``counters``: it is done with -1/-1 counters that we put."""
    n: Amount
    one: bool = False
    counters: bool = False


@dataclass(frozen=True)
class DoubleCounters(PutCounters):
    """The counters of this ``kind`` ("": of each kind but -1/-1) are doubled, on ``on``; ``every``: on each of ours that matches."""
    every: bool = False


@dataclass(frozen=True)
class Animate:
    """This permanent (``what``: each of ours that matches) is a creature as ``but`` says until end of turn."""
    but: But
    what: Filter | None = None


@dataclass(frozen=True)
class HasteIt:
    """What the trigger speaks of gains haste."""


@dataclass(frozen=True)
class DrawForMana:
    """We pay {X}, at most the life just gained and as much as we can, and draw X."""


@dataclass(frozen=True)
class RevealForBasic:
    """Cards are revealed up to a basic land card; that one comes to hand, the others go to the graveyard."""


@dataclass(frozen=True)
class CopyEachToken:
    """For each creature token of ours a copy of it."""


@dataclass(frozen=True)
class CounterOnHost:
    """+1/+1 counters on the creature this is attached to."""
    n: int = 1


@dataclass(frozen=True)
class TokenSized:
    """A token of this name template (``{n}``) with the size of the mana value of the spell just cast."""
    token: str


@dataclass(frozen=True)
class IfNone:
    """``then`` if we control nothing that matches."""
    what: Filter
    then: tuple[Effect, ...]


@dataclass(frozen=True)
class CountersOnNew:
    """A +1/+1 counter on each creature of ours that matches and entered this turn."""
    what: Filter


@dataclass(frozen=True)
class IfTapped:
    """``otherwise`` if this is untapped."""
    otherwise: tuple[Effect, ...]


@dataclass(frozen=True)
class TheirBest:
    """From each opponent's graveyard the dearest creature card comes onto the battlefield under our control."""


@dataclass(frozen=True)
class WinIf:
    """We win if this holds; ``life``: if we have at least so much life."""
    condition: Condition | None = None
    life: int = 0


__all__ = ["AtMost", "BehindOnLands", "MoreForColorless", "AttachIt", "IfSpentOverPower", "LoseTheDifference", "Adapt", "CommanderToHand", "ThatPlayerMills",
           "ThatPlayerLoses", "MillThem", "ShrinkThem", "DoubleCounters", "Animate", "HasteIt", "DrawForMana", "RevealForBasic", "CopyEachToken",
           "CounterOnHost", "TokenSized", "IfNone", "CountersOnNew", "IfTapped", "TheirBest", "WinIf", "THEIR_GRAVE", "counters_on", "Conditions"]
