"""Small choices no plan speaks of: an opening hand, what to discard, whom to attack. Pure functions of the position."""

from __future__ import annotations

from collections.abc import Iterable

from ..cards import find
from ..decks.recipe import Deck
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
    """The least needed cards of a hand first. Lands beyond the third count for little."""
    things = list(things)
    lands = [t for t in things if t.card.is_land]
    spare = {t.id for t in lands[max(0, 3 - sum(t.card.is_land for t in state.me.battlefield)):]}
    pieces = {n for r in deck.recipes for g in r.pieces for n in g}
    return sorted(things, key=lambda t: ((0.2 if t.id in spare else 2.5 if t.card.is_land else in_hand(t, deck))
                                         + 1.0 * (t.card.name in pieces) - 0.1 * t.card.value, t.id))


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
    now = value(state, deck, ends=False)
    after = 0.0
    for name in state.unseen:
        card = find(name)
        life = state.me.life - card.value
        after += value(replace(state, hand=(*state.hand, Thing("next", card)), me=replace(state.me, life=life), lost=life <= 0), deck, ends=False)
    return after / len(state.unseen) > now


def attackers(state: State) -> tuple[tuple[str, ...], str]:
    """Who attacks, and which player: only where nobody untapped could block and kill, and not with what makes mana."""
    able = [t for t in state.me.battlefield if t.card.is_creature and not t.tapped and not t.sick and _power(t) > 0
            and not t.card.mana_abilities]
    best: tuple[int, tuple[str, ...], str] = (0, (), "")
    for o in sorted(state.others, key=lambda o: (o.life, o.name)):
        if o.life <= 0:
            continue
        walls = [t for t in o.battlefield if t.card.is_creature and not t.tapped]
        safe = [t for t in able if all(_power(w) < (t.toughness or t.card.toughness or 0) for w in walls)]
        damage = sum(map(_power, safe[len(walls):] if walls else safe))
        if damage > best[0]:
            best = damage, tuple(t.id for t in safe), o.name
    return best[1], best[2]


def _power(t: Thing) -> int:
    return (t.power if t.power is not None else t.card.power) or 0


def pays(cost: int, state: State, saves: float) -> bool:
    """A tax or upkeep somebody asks for, when we can pay it."""
    return mana_at_hand(state) >= cost and saves > 0.6 * cost


__all__ = ["attackers", "dearest", "keep_hand", "least", "one_more", "pays", "to_lose"]
