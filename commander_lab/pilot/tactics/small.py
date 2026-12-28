"""Small choices no plan speaks of: an opening hand, what to discard, whom to attack. Pure functions of the position."""

from __future__ import annotations

from collections.abc import Iterable

from ..cards import find
from ..decks.recipe import Deck
from ..limits import Limit, limit
from ..model.state import State, Thing, replace
from . import facts
from .search import mana_at_hand
from .value import in_hand, on_board, value

SMALLEST_HAND = 5                                     # below this every hand is kept


def keep_hand(state: State, deck: Deck) -> bool:
    hand = [t.card for t in state.hand]
    if len(hand) <= SMALLEST_HAND:
        return True
    lands = sum(c.is_land for c in hand)
    mana = lands + sum(not c.is_land and c.value <= 2 and facts.makes(c) > 0 for c in hand)
    low, high = deck.keep_lands
    return low <= lands <= high and mana >= deck.keep_mana


def least(things: Iterable[Thing], deck: Deck, state: State) -> list[Thing]:
    """The least needed cards of a hand first."""
    need = _need(things := list(things), deck, state)
    return sorted(things, key=lambda t: (need[t.id], t.id))


def kept_on_top(t: Thing, deck: Deck, state: State) -> bool:
    """A card we may put away: kept if we need it no less than the average of those that come instead."""
    rest = [Thing(n, find(n)) for n in state.unseen]
    need = _need([t, *rest], deck, state)
    return not rest or need[t.id] >= sum(need[r.id] for r in rest) / len(rest)


def _need(things: list[Thing], deck: Deck, state: State) -> dict[str, float]:
    """How much we need each. Lands beyond the third count for little."""
    lands = [t for t in things if t.card.is_land]
    spare = {t.id for t in lands[max(0, 3 - sum(t.card.is_land for t in state.me.battlefield)):]}
    pieces = {n for r in deck.recipes for g in r.pieces for n in g}
    return {t.id: (0.2 if t.id in spare else 2.5 if t.card.is_land else in_hand(t, deck)) + 1.0 * (t.card.name in pieces) - 0.1 * t.card.value
            for t in things}


def dearest(things: Iterable[Thing], deck: Deck) -> list[Thing]:
    """What we would most like to have, first."""
    return sorted(things, key=lambda t: (-in_hand(t, deck), t.card.name))


def to_lose(things: Iterable[Thing], deck: Deck) -> list[Thing]:
    """What we give up from the battlefield, first the cheapest."""
    return sorted(things, key=lambda t: (on_board(t, deck), t.id))


def one_more(state: State, deck: Deck) -> bool:
    """Reveal another card and pay its mana value in life: worth it as long as the position after it is better on the average of
    the cards we have not seen. The value of a position knows what little life is worth, and what none is."""
    if not state.unseen or state.me.library_size == 0:
        return False
    bound = next((limit(i.card.name) for i in state.stack if i.mine), Limit())
    if state.me.life <= bound.life_left:
        return False
    if state.me.life > bound.goes_on_above and not any(find(n).value >= state.me.life for n in state.unseen):
        return True
    now = value(state, deck, ends=False)
    after = 0.0
    for name in state.unseen:
        card = find(name)
        life = state.me.life - card.value
        after += value(replace(state, hand=(*state.hand, Thing("next", card)), me=replace(state.me, life=life), lost=life <= 0), deck, ends=False)
    return after / len(state.unseen) > now


def pays(cost: int, state: State, saves: float) -> bool:
    """A tax or upkeep somebody asks for, when we can pay it."""
    return mana_at_hand(state) >= cost and saves > 0.6 * cost


__all__ = ["dearest", "keep_hand", "kept_on_top", "least", "one_more", "pays", "to_lose"]
