"""An Action in the engine's words: what is sent when it starts."""

from __future__ import annotations

import re
from collections import Counter as Bag

from ..cards import find
from ..cards.generic import catalogue
from ..cards.text import effects_said
from ..cards.vocabulary import AddCounters, RemoveCounters, TapSelf
from ..model.pay import fresh
from ..model.state import Action, Kind, Payment, Spend, Tap
from ..wire import answers as w
from ..wire.prompts import Option


def entries(payment: Payment) -> tuple[str, ...]:
    """The payment as the bridge carries it out, one entry for each time it is asked.

    Mana made while paying is spent by the engine itself, so only mana that floated before is named, and it goes first. A
    filter is followed by what pays for it. Creatures for convoke come last.
    """
    made: Bag = Bag()
    floating, taps, convoked = [], [], []
    for s in payment.steps:                                                 # in the order of ``carried_out``
        if isinstance(s, Spend):
            if made[s.colour]:
                made[s.colour] -= 1
            else:
                floating.append(w.POOL[s.colour])
        elif isinstance(s, Tap):
            taps += _tap(s)
            made.update(fresh(s))
        else:
            convoked.append(w.convoke(s.source.id, s.pays) if s.pays != "1" else f"convoke:{s.source.id}")
    return (*sorted(floating, key=lambda c: c == "COLORLESS"), *taps, *convoked)


def _tap(s: Tap) -> list[str]:
    out = [w.tap(s.source.id, s.ability if s.many else None)]
    over = Bag(c for f in s.feeds if isinstance(f, Tap) for c in fresh(f))
    for f in s.feeds:
        if isinstance(f, Tap):
            out += _tap(f)
        elif over[f.colour]:
            over[f.colour] -= 1
        else:
            out.append(w.POOL[f.colour])
    return out


def words_of(action: Action, offered: Option | None) -> str:
    """The engine's words for the ability we mean."""
    ability = find(action.source.name).ability(action.ability) if action.source and action.kind is Kind.ACTIVATE else None
    if ability is None or offered is None:
        return ""
    loyalty = next((f"{sign}{c.count}" for c in ability.extra for kind, sign in ((AddCounters, "+"), (RemoveCounters, "-"))
                    if isinstance(c, kind) and c.kind == "loyalty"), "")
    return offered.ability(loyalty or ability.cost)


def mana_words(action: Action) -> str:
    """The engine's words for a mana ability, up to the first name in them. Several of one permanent differ in nothing else."""
    assert action.source is not None
    key, _, lender = action.ability.partition(" of ")
    card = find(lender or action.source.name)
    ability = card.ability(key)
    if ability is None:                                                       # given by another permanent, whose words stand around it
        return "{t}: add "
    said = [t for r in catalogue().get(card.name, {}).get("rules") or () if effects_said(card, t := re.sub(r"<[^>]+>", "", r)) == ability.effects]
    tapped = [t for t in said if ("{T}" in t.partition(":")[0]) == any(isinstance(c, TapSelf) for c in ability.extra)]
    return (tapped or said or [""])[0].partition("{this}")[0].strip().lower()


def start(action: Action, exact: bool, offered: Option | None = None) -> w.Answer:
    """The answer at priority that begins this action. ``exact``: nothing but the named sources may pay. A bridge from before
    the repairs drops a later "pay {1}?" while a used-up exact plan is held, so there it may fill in."""
    if action.kind is Kind.PASS or action.source is None:
        return w.NO
    if action.kind is Kind.MANA:
        said, plan = mana_words(action), ",".join(entries(action.payment))
        return {**w.float_mana(action.source.id), **({"text": said} if said else {}), **({"mana_plan": plan} if plan else {})}
    return w.play(action.source.id, entries(action.payment), exact=exact, ability=words_of(action, offered))


__all__ = ["entries", "start"]
