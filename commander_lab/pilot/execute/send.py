"""An Action in the engine's words: what is sent when it starts."""

from __future__ import annotations

from collections import Counter as Bag

from ..model.state import Action, Kind, Payment, Spend, Tap
from ..wire import answers as w

# The bridge gives up a later "pay {1}?" when a used-up exact plan is still held (fault C of evidence/3-interface.md).
# Until that is repaired it may fill in what a plan lacks; a plan of ours lacks nothing.
EXACT = False


def entries(payment: Payment) -> tuple[str, ...]:
    """The payment as the bridge carries it out, one entry for each time it is asked.

    Mana made while paying is spent by the engine itself, so only mana that floated before is named, and it goes first. A
    filter is followed by what pays for it. Creatures for convoke come last.
    """
    made = Bag(c for s in payment.steps if isinstance(s, Tap) for c in s.makes)
    floating, taps, convoked = [], [], []
    for s in payment.steps:
        if isinstance(s, Spend):
            if made[s.colour]:
                made[s.colour] -= 1
            else:
                floating.append(w.POOL[s.colour])
        elif isinstance(s, Tap):
            taps += _tap(s)
        else:
            convoked.append(w.convoke(s.source.id, s.pays) if s.pays != "1" else f"convoke:{s.source.id}")
    return (*sorted(floating, key=lambda c: c == "COLORLESS"), *taps, *convoked)


def _tap(s: Tap) -> list[str]:
    out = [w.tap(s.source.id, s.ability if s.many else None)]
    fresh = Bag(c for f in s.feeds if isinstance(f, Tap) for c in f.makes)
    for f in s.feeds:
        if isinstance(f, Tap):
            out += _tap(f)
        elif fresh[f.colour]:
            fresh[f.colour] -= 1
        else:
            out.append(w.POOL[f.colour])
    return out


def start(action: Action) -> w.Answer:
    """The answer at priority that begins this action."""
    if action.kind is Kind.PASS or action.source is None:
        return w.NO
    if action.kind is Kind.MANA:
        return w.float_mana(action.source.id)
    return w.play(action.source.id, entries(action.payment), exact=EXACT)


__all__ = ["EXACT", "entries", "start"]
