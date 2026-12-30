"""Mana that an object of ours asks for as it resolves: paid if the turn we have then is worth more than the turn we have with that mana."""

from __future__ import annotations

from collections import Counter as Bag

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
    without = _after(state, item, no) if no is not None else None
    best = (_turn(without, deck) if without is not None else float("-inf")), no
    for p in payments(state, cost_of(price(state, item)), limit=WAYS) if yes is not None else ():
        then = _after(_floating(state, p), item, yes)
        if (without is None or not _bought_nothing(then, without)) and (worth := _turn(then, deck)) > best[0]:
            best = worth, replace(yes, payment=p)
    return best[1]


def asking(state: State, cost: str) -> State:
    """The object on top is about to ask for ``cost``. If the model expects another price, what it does before it asks is done already:
    the counter that makes it dearer lies there, and must not be counted again."""
    top = state.stack[0]
    may = of(top)
    if may is None or not cost or cost_of(cost).value == cost_of(price(state, top)).value:
        return state
    return replace(state, stack=(replace(top, effects=top.effects[top.effects.index(may):]), *state.stack[1:]))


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


def _after(state: State, item: Item, a: Action) -> State:
    """The position after this answer, when we may play again."""
    below = state.stack[state.stack.index(item) + 1:]
    then = resolve_top(replace(state, stopped="", stack=(replace(item, action=a, targets=a.targets), *below)))
    if then.over or not then.mine:
        return then
    if then.step in BEFORE_MAIN:
        then = replace(then, stack=(), step="PRECOMBAT_MAIN", pool="")
    while then.stack and then.stack[0].mine and not then.over:
        then = apply(then, PASS)
    return then


def _bought_nothing(paid_: State, without: State) -> bool:
    """All is as if we had not paid, but for the mana."""
    def bare(s: State) -> tuple[object, ...]:
        return s.me.life, s.hand, s.me.graveyard, s.me.exile, s.me.library_size, s.others, s.stack, s.milled, s.fresh, tuple(replace(t, tapped=False) for t in s.me.battlefield)
    awake = [{t.id for t in s.me.battlefield if not t.tapped} for s in (paid_, without)]
    return bare(paid_) == bare(without) and awake[0] <= awake[1] and not Bag(paid_.pool) - Bag(without.pool)


def _turn(then: State, deck: Deck) -> float:
    """What it is worth with the best plan of this turn."""
    return value(then, deck) + (0.0 if then.over or not then.mine else max(total(p.features.terms(), WEIGHTS.plan) for p in plans(then, deck, glance=True)))


__all__ = ["answered", "asking", "of", "price", "said"]
