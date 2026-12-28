"""Loops: a few plays that bring back what they used. Proved by carrying them out twice in the model, then repeated only as
often as is needed. Every repetition is made of real actions, so the plan that comes out holds nothing unproved."""

from __future__ import annotations

from collections.abc import Callable, Iterator

from ..decks.recipe import Do, Recipe
from ..model.actions import Refused, Wishes, actions
from ..model.apply import apply
from ..model.pay import payments
from ..model.rules import ability_cost, all_abilities
from ..model.state import Action, Kind, PASS, State, replace
from .search import Line

MOST = 40                                             # repetitions; a loop that needs more is not one we can play out
KINDS = {"cast": Kind.CAST, "tap": Kind.MANA, "use": Kind.ACTIVATE}


def can_start(state: State, recipe: Recipe) -> bool:
    needs = recipe.loop_needs or recipe.pieces[0]
    return bool(recipe.loop) and set(needs) <= {t.card.name for t in state.me.battlefield}


def run(state: State, recipe: Recipe, enough: Callable[[State], bool], avoid: Refused = frozenset(),
        most: int = MOST) -> Line | None:
    """The loop until there is enough. None: it does not run, or it does not get there."""
    steps: tuple[Action, ...] = ()
    seen: list[State] = []
    for _ in range(most):
        if enough(state):
            return Line(steps, state)
        turn = once(state, recipe.loop, recipe, avoid)
        if turn is None or turn.after.lost:
            return None
        steps, state = steps + turn.steps, turn.after
        if state.won:
            return Line(steps, state)
        seen.append(state)
        if len(seen) == 2 and not gains(seen[0], seen[1]):
            return None                                             # the second time left us with less: no loop
    return None


def gains(first: State, second: State) -> bool:
    """After one more turn of the loop: the same board, no less mana, and something more than before."""
    board = [sorted((t.card.name, t.tapped) for t in s.me.battlefield) for s in (first, second)]
    more = (len(second.pool) - len(first.pool), first.me.library_size - second.me.library_size,
            len(second.me.graveyard) + second.milled - len(first.me.graveyard) - first.milled)
    return board[0] == board[1] and more[0] >= 0 and any(n > 0 for n in more)


def once(state: State, doings: tuple[Do, ...], recipe: Recipe, avoid: Refused = frozenset()) -> Line | None:
    """These plays one after the other, each resolved before the next."""
    keep = frozenset({d.card for d in (*recipe.loop, *recipe.finish)} | {n for group in recipe.pieces for n in group} | set(recipe.also))
    steps: tuple[Action, ...] = ()
    for d in doings:
        if d.how == "cast" and any(t.card.name == d.card and not t.tapped for t in state.me.battlefield):
            continue                                                # there already, before the first turn of the loop
        best: Line | None = None
        for a in fitting(state, d, Wishes(keep=keep, only=frozenset({d.card}), avoid=avoid)):
            line = settled(apply(state, a), (a,))
            if not line.after.stopped and (best is None or _order(line.after) > _order(best.after)):
                best = line
        if best is None:
            return None
        steps, state = steps + best.steps, best.after
    return Line(steps, state)


def _order(state: State) -> tuple[bool, int, int]:
    return state.won, len(state.pool), len(state.me.graveyard) + state.milled


def fitting(state: State, d: Do, w: Wishes) -> Iterator[Action]:
    for a in actions(state, w):
        if a.source is None or a.source.name != d.card or a.kind is not KINDS[d.how] or d.key and a.ability != d.key:
            continue
        if d.colour and not any(p.what == "colour" and p.word == d.colour for p in a.picks):
            continue
        if d.at == "me" and a.targets and a.targets[0].name != state.me.name:
            continue
        yield _paid_by_itself(state, a, w) if d.itself else a


def _paid_by_itself(state: State, a: Action, w: Wishes) -> Action:
    """With the mana of its own source, while that is untapped; what floats is kept."""
    assert a.source is not None
    thing = next(t for t in state.me.battlefield if t.id == a.source.id)
    ability = next(b for b in all_abilities(state, thing) if b.key == a.ability)
    others = frozenset(t.id for t in state.me.battlefield if t.id != thing.id)
    own = next(iter(payments(replace(state, pool=""), ability_cost(state, thing, ability), exclude=others, limit=1)), None)
    paid = replace(a, payment=own) if own is not None else a
    return paid if paid not in w.avoid else a


def settled(state: State, steps: tuple[Action, ...]) -> Line:
    while state.stack and not state.over:
        state, steps = apply(state, PASS), (*steps, PASS)
    return Line(steps, state)
