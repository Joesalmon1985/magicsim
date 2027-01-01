"""A win in the discard at the end of the turn: with more than seven cards in hand we discard down to seven, and if each card discarded hurts
the opponents, and that draws cards, there is another such step with more to discard. So the hand is kept full instead of played out, and what
draws goes on the creature that does the hurting. And before that, in what dies at the end of the turn: tokens made for this turn alone (encore)."""

from __future__ import annotations

from functools import lru_cache
from math import floor

from ..cards import find
from ..cards import vocabulary as v
from ..cards.card import Card
from ..cards.from_grave import SACRIFICED, GivesEncore
from ..cards.generic import catalogue
from ..model.actions import Refused, Wishes
from ..model.apply import apply
from ..model.enter import happened
from ..model.events import buried
from ..model.state import PASS, State, Thing, UNNAMED, replace
from . import facts
from .features import HAND_LIMIT
from .search import Goal, Line, search


AIMS = 6                                              # cards of a graveyard that one may be meant for
TRIED = 400                                           # positions looked at for a way there
ONE = Thing("one discarded", find("Plains"))


@lru_cache(maxsize=None)
def hurts(card: Card) -> bool:
    """Each card we discard takes life from the opponents."""
    return any(t.when == v.DISCARDED and isinstance(e, (v.Damage, v.LoseLife)) for t in card.triggers for e in facts.words(t.effects))


@lru_cache(maxsize=None)
def _links(card: Card) -> bool:
    return any(t.when == v.DAMAGES and facts.words(t.effects) and any(isinstance(e, v.Draw) for e in facts.words(t.effects)) for t in card.triggers)


@lru_cache(maxsize=None)
def _no_limit(name: str) -> bool:
    return any("no maximum hand size" in line for line in (catalogue().get(name) or {}).get("rules") or ())


@lru_cache(maxsize=None)
def _turns_over(card: Card) -> bool:
    """It draws, or is discarded for something."""
    return facts.draws(card) > 0 or any(isinstance(p, v.DiscardCost) for a in card.abilities for p in a.extra)


@lru_cache(maxsize=None)
def _for_the_turn(card: Card) -> bool:
    """It makes tokens that die at the end of the turn, or lets another card do so."""
    return any(isinstance(e, GivesEncore) or isinstance(e, v.MakeToken) and e.but.until == SACRIFICED for a in card.abilities for e in facts.words(a.effects))


@lru_cache(maxsize=None)
def _dies_well(card: Card) -> bool:
    return any(t.when in (v.DIES, v.LEAVES) and any(isinstance(e, (v.Damage, v.LoseLife)) for e in facts.words(t.effects)) for t in card.triggers)


def _settled(state: State) -> State:
    """All that is on the stack has resolved. Only how many cards are drawn matters here, not which."""
    while state.stack and state.stack[0].mine and not state.over and state.stopped in ("", UNNAMED):
        state = apply(replace(state, stopped=""), PASS)
    return replace(state, stopped="") if state.stopped == UNNAMED else state


def _once(state: State) -> State:
    """After one card has been discarded, and what that sets off."""
    return _settled(happened(replace(state, stack=()), v.DISCARDED, (ONE,), None))


def wins(state: State) -> bool:
    """If the turn ended here, what dies then or the discard would kill every opponent. Each card drawn is a choice of ours: none is drawn from an
    empty library."""
    state = _settled(state)
    if state.mine and not state.stack and not state.stopped and (die := tuple(t.ref for t in state.me.battlefield if t.until == SACRIFICED)):
        state = _settled(buried(state, die, None))
        if state.won:
            return True
    over = floor(state.held) - HAND_LIMIT
    field = [t.card for t in state.me.battlefield]
    if over <= 0 or not state.mine or state.stack or state.stopped or not any(map(hurts, field)) or any(_no_limit(c.name) for c in field):
        return False
    lives = [o.life for o in state.others if o.life > 0 and not o.lost]
    library = state.me.library_size
    after = _once(replace(state, me=replace(state.me, library_size=max(library, len(field) * len(lives)))))
    each = min((a.life - b.life for a, b in zip(state.others, after.others) if a.life > 0 and not a.lost), default=0)
    if after.lost or after.stopped or each <= 0 or after.me.life < state.me.life:
        return False
    drawn = after.drawn - state.drawn
    while over > 0 and lives:
        over -= 1
        new = min(library, drawn * len(lives) // len([o for o in state.others if o.life > 0 and not o.lost]))
        lives = [n - each for n in lives if n > each]
        library, over = library - new, over + new
    return not lives


def line(state: State, avoid: Refused = frozenset()) -> Line | None:
    """The plays after which the turn can end that way; none if it can at once."""
    if not state.mine or state.stack or not state.main_phase:
        return None
    if wins(state):
        return Line((PASS,), replace(state, won=True))
    ours = [t.card for t in (*state.hand, *state.me.battlefield, *state.me.command)]
    dead = [t.card for t in state.me.graveyard]
    passing = any(map(_for_the_turn, (*ours, *dead))) and any(map(_dies_well, (*ours, *dead)))
    filled = any(map(hurts, ours)) and any(map(_links, ours))
    if not passing and not filled:
        return None
    useful = frozenset(c.name for c in ours if filled and (hurts(c) or _links(c) or _turns_over(c))) | frozenset(c.name for c in (*ours, *dead) if passing and (_for_the_turn(c) or _dies_well(c)))

    def left(s: State) -> float:
        field = s.me.battlefield
        if passing:
            return 2.0 * (not any(t.until == SACRIFICED for t in field)) - 1.0 * any(isinstance(g.gives, v.Ability) for g in s.grants) + sum(o.life for o in s.others) / 100.0
        joined = any(_links(t.card) and any(w.id == t.attached and hurts(w.card) for w in field) for t in field)
        return 3.0 * (not any(hurts(t.card) for t in field)) + 2.0 * (not joined) + max(0.0, HAND_LIMIT + 1 - s.held)
    goal = Goal(done=wins, left=left, wishes=Wishes(only=useful, keep=useful, payments=1, victims=AIMS, avoid=avoid))
    found = next(iter(search(state, goal, nodes=TRIED, lines=1)), None)
    return Line((*found.steps, PASS), replace(found.after, won=True)) if found is not None else None


__all__ = ["hurts", "line", "wins"]
