"""Who may still answer. A lock on the casting of others, or a promise that our spells cannot be countered, takes answers out of the
reckoning from the play on that brings it; and a win for which we hold such a card is also looked at with that card played first."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from functools import lru_cache

from ..cards import TABLE, find
from ..cards import vocabulary as v
from ..cards.card import Card
from ..model.actions import Refused, Wishes, actions
from ..model.apply import apply
from ..model.rules import matches
from ..model.state import Action, Kind, Side, State, Thing
from . import facts, loops
from .plan import Plan
from .proof import prove
from .search import Line

HEADS = 6                                             # positions at the start of a win from which the shield is tried
PAYMENTS = 4                                          # ways to pay for it that are tried
OTHERS = (v.OPPONENT, v.OPPONENTS, v.EACH)


def _shields(s: object) -> bool:
    if isinstance(s, v.Forbid):
        return s.action == v.CAST and s.per_turn is None and s.who in OTHERS and s.during != v.OPPONENTS
    if isinstance(s, v.Tax):
        return not s.abilities and s.who in OTHERS and isinstance(s.n, int) and s.n > 0 and s.during != v.OPPONENTS
    return isinstance(s, v.NoCounter)


@lru_cache(maxsize=None)
def is_one(card: Card) -> bool:
    """It keeps others from answering: in play, when cast, or by an ability."""
    said = (*facts.spell_words(card), *(e for a in card.abilities for e in facts.words(a.effects)))
    return any(_shields(s) for s in card.static) or any(isinstance(e, v.Grant) and _shields(e.gives) for e in said)


def uncounterable(state: State, who: Side, card: Card) -> bool:
    """This spell of theirs cannot be countered."""
    return "uncounterable" in card.keywords or any(
        isinstance(s, v.NoCounter) and whose == who.name and (not isinstance(s.what, v.Filter) or matches(s.what, card)) for s, whose in state.statics)


def barred(state: State, side: Side, answer: Card, mana: int) -> bool:
    """This player cannot cast this card now, in our turn: it is forbidden, or taxed beyond the ``mana`` they have open."""
    tax = 0
    for s, controller in state.statics:
        if not isinstance(s, (v.Forbid, v.Tax)) or not _reaches(state, s, controller, side) or not matches(s.what, answer):
            continue
        if isinstance(s, v.Forbid):
            if s.action == v.CAST and s.per_turn is None:
                return True
        elif not s.abilities and isinstance(s.n, int):
            tax += s.n
    return tax > mana


def _reaches(state: State, s: v.Forbid | v.Tax, controller: str, side: Side) -> bool:
    theirs, active = controller == side.name, state.active
    if s.who not in (v.EACH, v.YOU, v.OPPONENT, v.OPPONENTS) or s.who == v.YOU and not theirs or s.who in (v.OPPONENT, v.OPPONENTS) and theirs:
        return False
    return {"": True, v.YOU: active == controller, v.OPPONENTS: active != controller, v.SLOW: True, "not theirs": active != side.name}.get(s.during, False)


@lru_cache(maxsize=1)
def _an_answer() -> Card:
    """What we take a card we have not seen for: an instant that counters any spell."""
    return next(c for _, c in sorted(TABLE.items()) if c.instant_speed and not c.is_creature and any(isinstance(e, v.Counter) and e.what == v.ANY for e in facts.answers(c)))


def silent(state: State, side: Side, mana: int) -> bool:
    """Whatever this player holds unseen, it answers no spell now."""
    return barred(state, side, _an_answer(), mana)


def spells(state: State, steps: tuple[Action, ...]) -> Iterator[tuple[int, Card, int, State]]:
    """Each spell the steps cast: which step, the card, its targets, and the position in which it may be answered."""
    now = state
    walked = any(_shields(s) for s, _ in state.statics) or any(is_one(t.card) for a in steps if a.source and (t := state.thing(a.source.id)))
    for k, a in enumerate(steps):
        there = _known(now, a) if walked else _known(state, a)
        if walked and not now.over:
            now = apply(now, a)
        if a.kind is Kind.CAST and there is not None:
            yield k, there.card, len(a.targets), now


def _known(state: State, a: Action) -> Thing | None:
    return state.thing(a.source.id) or Thing(a.source.id, find(a.source.name)) if a.source else None


def behind(state: State, win: Line, avoid: Refused, again: Callable[[State], Plan | None]) -> Iterator[Line]:
    """The same win with a shield of ours played before its spells: at once, or after the mana it starts with. ``again`` looks for it anew where
    the shield took the mana that one of its plays was paid with."""
    names = frozenset(t.card.name for t in (*state.hand, *state.me.battlefield, *state.me.command) if is_one(t.card))
    if not names:
        return
    head = Line((), state)
    for k, a in enumerate((*win.steps[:HEADS], None)):
        if not head.after.stack:
            for shield in actions(head.after, Wishes(only=names, payments=PAYMENTS, avoid=avoid)):
                if shield.kind not in (Kind.CAST, Kind.ACTIVATE):
                    continue
                line = loops.settled(apply(head.after, shield), (*head.steps, shield))
                if line.after.over or line.after.stopped:
                    continue
                proof = prove(line.after, win.steps[k:])
                if proof.legal and proof.won:
                    yield Line((*line.steps, *win.steps[k:]), proof.after)
                elif (new := again(line.after)) is not None and new.after.won:
                    yield Line((*line.steps, *new.steps), new.after)
        if a is None or a.kind is Kind.CAST and a.source is not None and not facts.makes(state.thing(a.source.id).card if state.thing(a.source.id) else _an_answer()):
            return
        head = Line((*head.steps, a), apply(head.after, a))


__all__ = ["barred", "behind", "is_one", "silent", "spells", "uncounterable"]
