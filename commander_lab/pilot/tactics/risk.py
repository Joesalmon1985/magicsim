"""What the others may do about a plan, from public knowledge: open mana, cards in hand, cards we know they hold."""

from __future__ import annotations

from functools import lru_cache

from ..cards import find
from ..cards.card import Card
from ..model.rules import matches, spell_cost
from ..model.state import Action, Kind, Side, State, Thing, replace
from ..weights import WEIGHTS
from . import facts



def open_mana(side: Side) -> int:
    return sum(1 for t in side.battlefield if not t.tapped and (t.card.is_land or t.card.mana_abilities)
               and not (t.sick and t.card.is_creature))


@lru_cache(maxsize=None)
def stops(answer: Card, spell: Card) -> bool:
    return any(matches(e.what, spell) for e in facts.answers(answer))


def known_answers(state: State, spell: Card) -> tuple[Card, ...]:
    """Cards we saw go to an opponent's hand that stop this spell and can be paid for."""
    return tuple(c for o in state.others for c in o.known_hand if stops(c, spell) and _payable(state, o, c))


def _payable(state: State, side: Side, answer: Card) -> bool:
    theirs = as_them(state, side)
    thing = Thing("known", answer)
    costs = [c for w in (None, *answer.ways) if (c := spell_cost(theirs, thing, w, 0)) is not None]
    return any(c.value <= open_mana(side) and (w is None or side.hand_size >= 2 or c.value) for c, w in zip(costs, (None, *answer.ways)))


def as_them(state: State, side: Side) -> State:
    return replace(state, me=side, others=tuple(o for o in state.others if o.name != side.name) + (state.me,), hand=(), pool="")


def takes_part(state: State, o: Side) -> float:
    """From 1 down: a player who has shown fewer cards than there were rounds plays less, and answers less. Whoever has done
    nothing at all fades out of the reckoning, so a table without opposition needs no word for it."""
    shown = len(o.battlefield) + len(o.graveyard) + len(o.exile)
    return min(1.0, (1 + shown) / max(1, state.round))


def of_plan(state: State, steps: tuple[Action, ...]) -> tuple[float, tuple[str, ...], bool]:
    """The chance that somebody stops it, the kinds of answer that do, and whether we know of one."""
    spells = [t.card for a in steps if a.kind is Kind.CAST and a.source and (t := _card(state, a))]
    if not spells:
        return 0.0, (), False
    known = any(known_answers(state, s) for s in spells)
    safe, rates = 1.0, WEIGHTS.rates
    for o in state.others:
        unknown = max(0, o.hand_size - len(o.known_hand))
        chance = rates["free_answer"] + (rates["paid_answer"] if open_mana(o) else 0.0)
        safe *= (1.0 - chance * takes_part(state, o)) ** unknown
    return (1.0 if known else 1.0 - safe), ("counterspell",), known


def _card(state: State, a: Action) -> Thing | None:
    return state.thing(a.source.id) or Thing(a.source.id, find(a.source.name)) if a.source else None


__all__ = ["as_them", "known_answers", "of_plan", "open_mana", "stops"]
