"""Our next turn, as far as it is known now: what we hold and what lies on top, everything untapped, nobody having done anything.

A plan is worth more if it leaves us a win we can make next turn, and waiting is worth something while we hold one. The same search that
finds a win now finds it there: no second idea of what wins."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol

from ..cards import find
from ..cards import vocabulary as v
from ..decks.recipe import Deck, ENGINE, Recipe
from ..model.actions import Refused
from ..model.enter import safe
from ..model.state import State, Thing, UNNAMED, replace
from ..weights import WEIGHTS
from . import combat, features
from .plan import Features, Plan
from .value import in_hand, upkeep


class Finds(Protocol):
    """How a win is looked for in a position; no recipe: one without. ``avoid``: what it leaves out, as the engine has refused it."""
    avoid: Refused

    def __call__(self, state: State, deck: Deck, r: Recipe | None, /) -> Plan | None: ...


def next_turn(state: State, deck: Deck, whole: bool = False) -> State | None:
    """Our next main phase. None if we do not see that far: something is on the stack, or the game is over by then:
    also if we cannot pay what we owe in that upkeep. ``whole``: with more cards than we may keep, to see which of them we want."""
    if whole:
        return _next_turn(state, deck, len(state.hand))
    if "next turn" not in state.memo:
        state.memo["next turn"] = _next_turn(state, deck)
    return state.memo["next turn"]


def _next_turn(state: State, deck: Deck, most: int = features.HAND_LIMIT) -> State | None:
    me = upkeep(state)
    if me is None or state.last_turn and not safe(state):
        return None
    life = features.life_to_come(state) - (state.me.life - me.life)
    draws = not any(isinstance(s, v.SkipDraw) for t in me.battlefield for s in t.card.static)
    if state.stack or state.won or state.lost or life <= 0 or draws and me.library_size == 0:
        return None
    hand = sorted(state.hand, key=lambda t: (-in_hand(t, deck), t.card.name, t.id))[:most]
    given_up = tuple(t for t in state.hand if t not in hand)
    drawn = state.top[:1] if draws else ()
    hand += [Thing(f"next:{n}", find(n)) for n in drawn]
    return replace(state, me=replace(me, life=life, library_size=me.library_size - draws, graveyard=(*(replace(g, fell=False) if g.fell else g for g in me.graveyard), *given_up)),
                   hand=tuple(hand), pool="", lands_played=0, casts=0, creature_casts=0, table_casts=0, other_casts=(), our_casts=(), used=(), grants=(), swollen=(), lent=frozenset(), combat=(), hit=frozenset(),
                   round=state.round + (not state.turns), nth=state.nth + 1 if state.turns else 0, turns=state.turns[1:], last_turn=state.turns[:1] == (True,), owed=(), promised=0,
                   step="PRECOMBAT_MAIN", active=me.name, ours_next=False, top=state.top[1:] if draws else state.top, stopped="", fresh=0.0,
                   unseen=state.unseen - set(drawn))


def hidden(after: State) -> bool:
    """We do not see what a plan leaves us. Cards drawn without a name hide nothing of the rest: the win we hold besides is still there."""
    return bool(after.stopped) and not (after.stopped is UNNAMED and not after.stack)


def chance(state: State, deck: Deck, finds: Finds) -> float:
    """That we win next turn with what is known now: never certain. What the draw brings is not counted; an answer is feared as for a win
    now, and each opponent has a turn before, to win or to take apart what we hold."""
    if ("ahead", finds.avoid) not in state.memo:
        there = next_turn(state, deck)
        strikes = there is not None and bool(combat.strike(there))              # what is there now attacks then
        left = WEIGHTS.rates["a_turn_of_theirs"] ** (0 if state.turns or state.ours_next else sum(o.life > 0 and not o.lost for o in state.others))      # an extra turn comes first
        state.memo["ahead", finds.avoid] = state.chance * left * (1.0 if strikes else _best(there, deck, finds) if there is not None else 0.0)
    return state.memo["ahead", finds.avoid]


def at_once(state: State, deck: Deck, finds: Finds) -> float:
    """That we win this turn, engines aside."""
    return state.chance * _best(state, deck, finds, engines=False)


def _best(there: State, deck: Deck, finds: Finds, engines: bool = True) -> float:
    """The best win then. Engines cost most to look at: those that stand are asked first, then one by one, and only if nothing else wins."""
    def part(r: Recipe | None) -> float:
        p = finds(there, deck, r)
        return p.features.wins * _unstopped(p.features) if p is not None else 0.0
    return max((part(r) for r in deck.recipes if r.aim != ENGINE), default=0.0) or next(
        (w for r in (None, *(r for r in deck.recipes if r.aim == ENGINE and engines)) if (w := part(r))), 0.0)


def _unstopped(f: Features) -> float:
    """The part of a win that is left after the fear of an answer, by the prices strategy has for a win now."""
    price = WEIGHTS.plan
    return max(0.0, 1.0 + (f.risk * (1.0 - f.known) * price["risk_wins"] + f.known * price["known_wins"]) / price["wins"])


__all__ = ["at_once", "chance", "hidden", "next_turn"]
