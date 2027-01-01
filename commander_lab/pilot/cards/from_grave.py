"""What a card can do from the graveyard for a price printed on it: unearth, encore, embalm, eternalize. And a card that gives one of them to another."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .card import Cost
from .vocabulary import Ability, BATTLEFIELD, But, CREATURE, Effect, ExileCost, Filter, GRAVEYARD, Grant, MakeToken, Return, SELF, TapSelf, Value, of

SACRIFICED = "sacrificed"                             # But.until: at the end of the turn it dies, and what that sets off counts
OPPONENTS_IN = "opponents in the game"                # Value.what: how many there are now
_HERE_FOR_A_TURN = But(keywords=("haste",), until="end step")
_COSTS = re.compile(r"(unearth|encore|embalm|eternalize) ((?:\{[^}]+\})+)", re.I)
_LENDS = "{t}, exile cards from your graveyard equal to the number of opponents you have: target creature card in your graveyard gains encore until end of turn. " \
         "the encore cost is equal to its mana cost"


@dataclass(frozen=True)
class GivesEncore:
    """A creature card in our graveyard has encore for the turn, at its own mana cost."""
    what: Filter = of(CREATURE)


def _ability(word: str, cost: str) -> Ability:
    gone = (ExileCost(SELF, zone=GRAVEYARD),)
    does: tuple[Effect, ...]
    if word == "unearth":
        gone, does = (), (Return(Filter(name=SELF), zone=GRAVEYARD, to=BATTLEFIELD, but=_HERE_FOR_A_TURN),)
    elif word == "encore":
        does = (MakeToken(count=Value(OPPONENTS_IN), copy_of=SELF, but=But(keywords=("haste",), until=SACRIFICED)),)
    else:
        does = (MakeToken(copy_of=SELF, but=But(types=("Zombie",), pt="4/4" if word == "eternalize" else "")),)
    return Ability(word, cost, gone, does, zone=GRAVEYARD, sorcery_speed=True)


def encore_of(name: str, cost: Cost | None) -> Grant:
    """The leave to use it, for the card of this name."""
    pips = "".join("{" + "/".join(sorted(p)) + "}" for p in cost.pips) if cost is not None else ""
    return Grant(_ability("encore", (f"{{{cost.generic}}}" if cost is not None and cost.generic else "") + pips), what=Filter(name=name))


def line(text: str) -> Ability | None:
    """The ability that this line of a card is, if it is one of these."""
    text = text.strip(" .").lower()
    if m := _COSTS.fullmatch(text):
        return _ability(m[1].lower(), m[2].upper())
    if text == _LENDS:
        return Ability("ability 1", "", (TapSelf(), ExileCost(zone=GRAVEYARD, count=Value(OPPONENTS_IN))), (GivesEncore(),))
    return None


__all__ = ["GivesEncore", "OPPONENTS_IN", "SACRIFICED", "encore_of", "line"]
