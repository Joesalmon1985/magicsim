"""What the search for a good turn is made of: which plays it tries, which lines it goes on with, and the answer it leaves payable."""

from __future__ import annotations

from collections import Counter as Bag
from collections.abc import Iterator
from itertools import islice

from ..decks.recipe import Deck
from ..model.actions import Wishes, actions
from ..model.apply import apply
from ..model.pay import all_payable
from ..model.state import Action, Kind, State, replace
from ..weights import WEIGHTS
from . import facts
from .search import Line
from .value import on_board, value

SAME = 2                                              # lines of these that end with the same card
WIDTH = 5                                             # lines the search goes on with
WAYS = 40                                             # to play one card that are looked at in one position


def while_here(state: State, deck: Deck) -> float:
    """What is there for this turn only is worth going on with while it can be used, though the end of the turn takes it."""
    return sum(max(0.0, on_board(replace(t, until="", again=None), deck)) for t in state.me.battlefield if (t.until or t.again) and not t.tapped)


def of_several(lines: list[Line]) -> list[Line]:
    """The first WIDTH, but no more than SAME that play the same card last while there are others: one with many targets is not all we go on with."""
    met: Bag[str] = Bag()
    first, rest = [], []
    for line in lines:
        name = next((a.source.name for a in reversed(line.steps) if a.source is not None), "")
        met[name] += 1
        (first if met[name] <= SAME else rest).append(line)
    return (first + rest)[:WIDTH]


def answer_left(state: State, line: Line, deck: Deck, w: Wishes) -> Line:
    """The same turn with its last payment made otherwise, if that leaves the cheapest answer in hand payable and costs less than that is worth."""
    costs = [c for t in line.after.hand if facts.answers(t.card) and (c := t.card.cost) is not None and c.value and not c.xs]
    last = max((k for k, a in enumerate(line.steps) if a.payment.steps), default=None)
    if not costs or last is None or line.after.over:
        return line
    keep = (min(costs, key=lambda c: (c.value, str(c))),)

    def kept(s: State) -> bool:
        return all_payable(replace(s, pool=""), keep)                 # what floats is gone when an answer is needed
    if kept(line.after):
        return line
    before = state
    for a in line.steps[:last]:
        before = apply(before, a)
    was = line.steps[last]
    for b in actions(before, replace(w, only=frozenset({was.source.name}) if was.source else None, reserve=keep, payments=2)):
        if b != was and replace(b, payment=was.payment) == was:
            after = apply(before, b)
            for a in line.steps[last + 1:]:
                after = apply(after, a)
            if kept(after) and value(after, deck) > value(line.after, deck) - WEIGHTS.plan["answers"]:
                return Line((*line.steps[:last], b, *line.steps[last + 1:]), after)
    return line


def some_of_each(state: State, w: Wishes) -> Iterator[Action]:
    """Plays of every card we could use, of each only the first few ways: one with many targets must not take the place of the rest."""
    names = dict.fromkeys(t.card.name for t in (*state.hand, *state.me.command, *state.me.battlefield, *state.me.graveyard, *state.lent_cards))
    for n in names:
        if w.only is None or n in w.only:
            ours = (a for a in actions(state, replace(w, only=frozenset({n}))) if a.kind is not Kind.PASS and a.kind is not Kind.MANA)
            yield from islice(ours, WAYS)
