"""What nobody planned: an object of ours on the stack asks something. Every answer it may have is carried out by the model, and the
one that leaves the best position is taken: the same measure as for a plan."""

from __future__ import annotations

from collections.abc import Callable, Iterator

from ..cards.vocabulary import Unsaid
from ..decks.recipe import Deck
from ..model.actions import Wishes, actions
from ..model.apply import apply, resolve_top, settle
from ..model.rules import Unreadable
from ..model.choices import Asker, Chosen, choices, entering
from ..model.state import Action, Item, Kind, Ref, State, Thing, replace
from .search import mana_at_hand
from .value import value
from .wanted import wanted


NOW = 0.4                                             # as the search for a good turn counts floating mana


def decide(state: State, item: Item, deck: Deck, fits: Callable[[Action], bool] = lambda a: True,
           besides: Callable[[State], float] = lambda s: 0.0, also: frozenset[str] = frozenset()) -> Action | None:
    """The best answers for this object as an Action, of those that say something to the question (``fits``); None if there are none.
    ``besides``: what a position is worth apart from what is there, as the win it holds for the next turn. ``also``: cards it may look for."""
    needed = frozenset(n for r in deck.recipes for g in (*r.pieces, r.also) for n in g)
    asks = state.with_me(battlefield=(*state.me.battlefield, item.thing or Thing(item.id, item.card)))       # its own search counts, though it may be gone
    best: tuple[float, Action | None] = (0.0, None)
    try:
        for a in filter(fits, _ways(state, item, Wishes(wants=wanted(asks, deck) | also, keep=needed))):
            after = _resolved(state, item, a)
            worth = worth_now(after, deck) + besides(after)
            if best[1] is None or worth > best[0]:                    # of equals the first: the model lists its best first
                best = worth, a
    except Unreadable:                                                # it speaks of something the prompt does not show
        return None
    return best[1]


def played(state: State, name: str, deck: Deck, fits: Callable[[Action], bool]) -> Action | None:
    """The best play of this card of ours, when the engine asks how it is played."""
    best: tuple[float, Action | None] = (0.0, None)
    for a in actions(state, Wishes(wants=wanted(state, deck), payments=1, only=frozenset({name}))):
        if a.source is not None and fits(a):
            worth = worth_now(settle(apply(state, a)), deck)
            if best[1] is None or worth > best[0]:
                best = worth, a
    return best[1]


def welcome(state: State, item: Item, deck: Deck) -> bool | None:
    """"You may": is the position with it no worse than without? None: the model cannot read what it does."""
    if not _read(item):
        return None
    try:
        return worth_now(_resolved(state, item, decide(state, item, deck)), deck) >= worth_now(replace(state, stopped="", stack=_below(state, item)), deck)
    except Unreadable:
        return None


def worth_now(state: State, deck: Deck) -> float:
    """The position, and the mana that can be used in it at once: a land that was untapped is worth no more otherwise."""
    return value(state, deck) + NOW * mana_at_hand(state)


def _below(state: State, item: Item) -> tuple[Item, ...]:
    return state.stack[state.stack.index(item) + 1:]


def _resolved(state: State, item: Item, a: Action | None) -> State:
    return resolve_top(replace(state, stopped="", stack=(replace(item, action=a, targets=a.targets) if a else item, *_below(state, item))))


def _read(item: Item) -> bool:
    """Half of what it does is no ground to choose by."""
    return not any(isinstance(e, Unsaid) and not e.trifle for e in item.effects)


def _ways(state: State, item: Item, w: Wishes) -> Iterator[Action]:
    thing, card = item.thing or Thing(item.id, item.card), item.card
    sent = item.action
    a = Asker(thing, sent.x if sent else 0, of="" if item.is_spell else card.name, wants=w.wants, keep=w.keep)
    said = Action(Kind.ANSWER, Ref(thing.id, card.name), sent.ability if sent else "", x=a.x)

    def of(found: list[Chosen], mode: tuple[int, ...] = ()) -> Iterator[Action]:
        return (replace(said, mode=mode, targets=t, picks=p) for t, p in found)
    if not item.is_spell:
        if _read(item):
            yield from of(choices(state, item.effects, a))
    elif card.is_permanent:
        yield from of([((), p) for p in entering(state, thing, a)])
    elif card.modes:
        for k, effects in enumerate(card.modes):
            yield from of(choices(state, effects, a), (k,))
    else:
        yield from of(choices(state, card.cast, a))


__all__ = ["decide", "played", "welcome", "worth_now"]
