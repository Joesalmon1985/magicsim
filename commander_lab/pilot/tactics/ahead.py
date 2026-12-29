"""Our next turn, as far as it is known now: what we hold and what lies on top, everything untapped, nobody having done anything.

A plan is worth more if it leaves us a win we can make next turn, and waiting is worth something while we hold one. The same search that
finds a win now finds it there: no second idea of what wins."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from ..cards import find
from ..cards import vocabulary as v
from ..decks.recipe import Deck, ENGINE, Recipe
from ..model.state import State, Thing, replace
from ..weights import WEIGHTS
from . import combat, features
from .plan import Features, Plan
from .value import in_hand

Finds = Callable[[State, Deck, Recipe], Plan | None]


def next_turn(state: State, deck: Deck) -> State | None:
    """Our next main phase. None if we do not see that far: something is on the stack, or the game is over by then."""
    if "next turn" not in state.memo:
        state.memo["next turn"] = _next_turn(state, deck)
    return state.memo["next turn"]


def _next_turn(state: State, deck: Deck) -> State | None:
    me = state.me
    life = features.life_to_come(state)
    draws = not any(isinstance(s, v.SkipDraw) for t in me.battlefield for s in t.card.static)
    if state.stack or state.won or state.lost or life <= 0 or draws and me.library_size == 0:
        return None
    hand = sorted(state.hand, key=lambda t: (-in_hand(t, deck), t.card.name, t.id))[:features.HAND_LIMIT]
    given_up = tuple(t for t in state.hand if t not in hand)
    drawn = state.top[:1] if draws else ()
    hand += [Thing(f"next:{n}", find(n)) for n in drawn]
    field = tuple(replace(t, sick=False, tapped=t.tapped and features.stays_tapped(t)) for t in me.battlefield)
    return replace(state, me=replace(me, life=life, battlefield=field, library_size=me.library_size - draws, graveyard=(*me.graveyard, *given_up)),
                   hand=tuple(hand), pool="", lands_played=0, casts=0, creature_casts=0, table_casts=0, other_casts=(), used=(), grants=(), lent=frozenset(),
                   round=state.round + 1, step="PRECOMBAT_MAIN", top=state.top[1:] if draws else state.top, stopped="", fresh=0.0,
                   unseen=state.unseen - set(drawn))


def chance(state: State, deck: Deck, finds: Finds) -> float:
    """That we win next turn with what is known now: never certain. What the draw brings is not counted; an answer is feared as for a win
    now, and each opponent has a turn before, to win or to take apart what we hold."""
    if "ahead" not in state.memo:
        there = next_turn(state, deck)
        plans = (finds(there, deck, r) for r in deck.recipes if r.aim != ENGINE) if there is not None else ()
        strikes = there is not None and bool(combat.strike(there))              # what is there now attacks then
        left = WEIGHTS.rates["a_turn_of_theirs"] ** sum(o.life > 0 and not o.lost for o in state.others)
        state.memo["ahead"] = state.chance * left * (1.0 if strikes else max((p.features.wins * _unstopped(p.features) for p in plans if p is not None), default=0.0))
    return state.memo["ahead"]


def _unstopped(f: Features) -> float:
    """The part of a win that is left after the fear of an answer, by the prices strategy has for a win now."""
    price = WEIGHTS.plan
    return max(0.0, 1.0 + (f.risk * (1.0 - f.known) * price["risk_wins"] + f.known * price["known_wins"]) / price["wins"])


__all__ = ["chance", "next_turn"]
