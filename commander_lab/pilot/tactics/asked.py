"""What nobody planned: an object of ours on the stack asks something. Every answer it may have is carried out by the model, and the
one that leaves the best position is taken: the same measure as for a plan."""

from __future__ import annotations

from collections.abc import Callable, Iterator

from ..cards.card import unread
from ..decks.recipe import Deck
from ..model.actions import Wishes, actions
from ..model.apply import apply, resolve_top, settle
from ..model.enter import was_of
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
    ``besides``: what a position is worth apart from what is there, as the win it holds for the next turn. ``also``: cards it may look for
    too; without such a win they come after all that is wanted, however good they are to hold."""
    needed = frozenset(n for r in deck.recipes for g in (*r.pieces, r.also) for n in g)
    asks = state.with_me(battlefield=(*state.me.battlefield, item.thing or Thing(item.id, item.card)))       # its own search counts, though it may be gone
    wants = wanted(asks, deck)
    found: list[tuple[float, bool, Action]] = []
    try:
        for a in filter(fits, _ways(state, item, Wishes(wants=wants | also, keep=needed))):
            after = _resolved(state, item, a)
            more = besides(after)
            idle = more <= 0 and any(ref.name in also - wants for p in a.picks if p.what == "search" for ref in p.refs)
            found.append((worth_now(after, deck) + more, idle, a))
    except Unreadable:                                                # it speaks of something the prompt does not show
        return None
    if any(not idle and _found(a) for _, idle, a in found):
        found = [x for x in found if not x[1]]
    return max(found, key=lambda x: x[0], default=(0.0, False, None))[2]             # of equals the first: the model lists its best first


def _found(a: Action) -> bool:
    return any(p.what == "search" and p.refs for p in a.picks)


def played(state: State, name: str, deck: Deck, fits: Callable[[Action], bool]) -> Action | None:
    """The best play of this card of ours, when the engine asks how it is played."""
    best: tuple[float, Action | None] = (0.0, None)
    for a in actions(state, Wishes(wants=wanted(state, deck), payments=1, only=frozenset({name}))):
        if a.source is not None and fits(a):
            after = settle(apply(state, a))
            worth = value(after, deck) + NOW * _of_use(after)
            if best[1] is None or worth > best[0]:
                best = worth, a
    return best[1]


def welcome(state: State, item: Item, deck: Deck) -> bool | None:
    """"You may": is the position with it no worse than without? None: the model cannot read what it does."""
    if not _read(item):
        return None
    try:
        said = decide(state, item, deck)
        if said is not None and any(p.what == "may" and p.word == "no" for p in said.picks):
            return False                                                                   # the best answer is to decline
        return worth_now(_resolved(state, item, said), deck) >= worth_now(replace(state, stopped="", stack=_below(state, item)), deck)
    except Unreadable:
        return None


def worth_now(state: State, deck: Deck) -> float:
    """The position, and the mana that can be used in it at once: a land that was untapped is worth no more otherwise."""
    return value(state, deck) + NOW * mana_at_hand(state)


def _of_use(state: State) -> int:
    """Mana left that something of ours can still take: in the turn of another only an instant or an ability."""
    here = mana_at_hand(state)
    if state.mine or any(a.cost and not a.is_mana for t in state.me.battlefield for a in t.card.abilities):
        return here
    return min(here, sum(t.card.value for t in state.hand if t.card.instant_speed))


def _below(state: State, item: Item) -> tuple[Item, ...]:
    return state.stack[state.stack.index(item) + 1:]


def _resolved(state: State, item: Item, a: Action | None) -> State:
    return resolve_top(replace(state, stopped="", stack=(replace(item, action=a, targets=a.targets) if a else item, *_below(state, item))))


def _read(item: Item) -> bool:
    """Half of what it does is no ground to choose by."""
    return not unread(item.effects)


def _ways(state: State, item: Item, w: Wishes) -> Iterator[Action]:
    thing, card = item.thing or Thing(item.id, item.card), item.card
    sent = item.action
    a = Asker(thing, sent.x if sent else 0, was_of(state, item), "" if item.is_spell else card.name, wants=w.wants, keep=w.keep)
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
            if not unread(effects):
                yield from of(choices(state, effects, a), (k,))
    else:
        yield from of(choices(state, card.cast, a))


__all__ = ["decide", "played", "welcome", "worth_now"]
