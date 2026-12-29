"""Mana that an object of ours asks for as it resolves: paid if the turn we have then is worth more than the turn we have with that mana."""

from __future__ import annotations

from ..cards.card import cost_of
from ..cards.vocabulary import Counters, May, PutCounters
from ..decks.recipe import Deck
from ..model.apply import apply, resolve_top
from ..model.move import paid
from ..model.pay import payments
from ..model.rules import amount
from ..model.state import Action, Item, PASS, Payment, State, Tap, replace
from ..weights import WEIGHTS, total
from .asked import decide
from .planner import plans
from .value import value

BEFORE_MAIN = ("UPKEEP", "DRAW")                       # mana made here is gone when we may play
WAYS = 6                                              # different payments that are weighed


def answered(state: State, item: Item, deck: Deck) -> Action | None:
    """What we say when it asks, and with which sources we pay. Each way is carried out by the model, and the best plan after it counts."""
    no = decide(state, item, deck, lambda a: said(a) == "no")
    yes = decide(state, item, deck, lambda a: said(a) == "yes")
    best = (_turn(state, item, no, deck) if no is not None else float("-inf")), no
    for p in payments(state, cost_of(price(state, item)), limit=WAYS) if yes is not None else ():
        worth = _turn(_floating(state, p), item, yes, deck)
        if worth > best[0]:
            best = worth, replace(yes, payment=p)
    return best[1]


def price(state: State, item: Item) -> str:
    """The mana this object of ours asks for as it resolves; "" for none."""
    if (may := of(item)) is None:
        return ""
    before = item.effects[:item.effects.index(may)]
    times = amount(state, may.times, me=item.thing) + sum(                       # what it puts on itself first counts already
        e.n for e in before if isinstance(e, PutCounters) and isinstance(e.n, int) and isinstance(may.times, Counters) and may.times.kind == e.kind)
    return may.cost * times


def _floating(state: State, p: Payment) -> State:
    """The mana of this payment made, as it is before the object resolves."""
    return paid(state, replace(p, steps=tuple(s for s in p.steps if isinstance(s, Tap))))


def said(a: Action) -> str:
    """What it answers to "you may"; "" for nothing."""
    return next((k.word for k in a.picks if k.what == "may"), "")


def of(item: Item) -> May | None:
    """The part of it that asks for mana."""
    return next((e for e in item.effects if isinstance(e, May) and e.cost), None)


def _turn(state: State, item: Item, a: Action, deck: Deck) -> float:
    """The position after this answer, and what the best plan makes of it this turn."""
    below = state.stack[state.stack.index(item) + 1:]
    then = resolve_top(replace(state, stopped="", stack=(replace(item, action=a, targets=a.targets), *below)))
    if then.over or not then.mine:
        return value(then, deck)
    if then.step in BEFORE_MAIN:
        then = replace(then, stack=(), step="PRECOMBAT_MAIN", pool="")
    while then.stack and then.stack[0].mine and not then.over:
        then = apply(then, PASS)
    return value(then, deck) + (0.0 if then.over else max(total(p.features.terms(), WEIGHTS.plan) for p in plans(then, deck)))


__all__ = ["answered", "of", "price", "said"]
