"""Small choices no plan speaks of: an opening hand, what to discard, whom to attack. Pure functions of the position."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from math import comb

from ..cards import find
from ..decks.recipe import Deck
from ..limits import Limit, limit
from ..model.mana import sources
from ..model.state import Action, Kind, Spend, State, Tap, Thing, replace
from ..weights import WEIGHTS
from . import facts
from .search import mana_at_hand
from .value import in_hand, on_board, value

Later = Callable[[State], float]                     # what the win a position holds for next turn is worth

ENOUGH_MANA = 4                                       # sources in play
THE_GAME = 100.0                                      # what a question is worth that loses the game if we decline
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
    """How much we need each. Lands beyond the third count for little, and cheap mana for much until there is enough. A piece of a combination
    counts for as much as we are further from it without it, whatever it costs."""
    ours = frozenset(t.card.name for z in (state.hand, state.me.battlefield, state.me.command) for t in z) if deck.together else frozenset()
    nearer = {n: WEIGHTS.position["pieces_together"] * (deck.on(ours | {n}) - deck.on(ours - {n})) if deck.together else 0.0 for n in {t.card.name for t in things}}
    lands = [t for t in things if t.card.is_land]
    spare = {t.id for t in lands[max(0, 3 - sum(t.card.is_land for t in state.me.battlefield)):]}
    pieces = {n for r in deck.recipes for g in (*r.pieces, r.also) for n in g}
    early = sum(facts.makes(t.card) > 0 for t in state.me.battlefield) < ENOUGH_MANA
    return {t.id: (0.2 if t.id in spare else 2.5 if t.card.is_land else in_hand(t, deck)) + 1.0 * (t.card.name in pieces) + nearer[t.card.name] - 0.1 * t.card.value
            + 1.5 * (early and _makes_for_good(t)) for t in things}


def _makes_for_good(t: Thing) -> bool:
    """A cheap permanent that makes mana from now on: early it is what the other cards wait for."""
    return not t.card.is_land and not t.card.types & {"Instant", "Sorcery"} and t.card.value <= 2 and facts.makes(t.card) > 0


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


def _drawn_next(state: State, deck: Deck, names: Iterable[str], later: Later) -> dict[str, float]:
    """The position with each of them as our next draw, and the win that this brings next turn. Asked of a piece or a search only: any other
    card leaves that win where it was."""
    if state.stack and state.stack[0].mine:                                   # what asks us is about to be gone
        state = replace(state, stack=state.stack[1:])
    pieces = {n for r in deck.recipes for g in (*r.pieces, r.also) for n in g}
    here = {n: replace(state, top=(n,)) for n in names}
    anyway = later(replace(state, top=()))
    return {n: value(s, deck) + (later(s) if n in pieces or facts.searches(find(n)) else anyway) for n, s in here.items()}


def on_top(state: State, deck: Deck, names: Iterable[str], later: Later) -> list[str]:
    """The best to draw next first."""
    worth = _drawn_next(state, deck, names, later)
    return sorted(names, key=lambda n: (-worth[n], n))


def look_again(state: State, deck: Deck, seen: tuple[str, ...], price: int, later: Later) -> bool:
    """Life for as many other cards from the library: if the best of them is, on the average, better than the best we see by more than
    the life is worth. It ends by itself: life is dearer the less there is."""
    bound = next((limit(i.card.name) for i in state.stack if i.mine), Limit())
    others = sorted(state.unseen - set(seen))
    if not seen or state.me.life - price < max(1, bound.life_left) or len(others) < len(seen):
        return False
    worth = _drawn_next(state, deck, {*seen, *others}, later)
    ranked, k = sorted((worth[n] for n in others), reverse=True), len(seen)
    best = sum(x * comb(len(ranked) - i - 1, k - 1) for i, x in enumerate(ranked)) / comb(len(ranked), k)
    loses = value(state, deck) - value(state.with_me(life=state.me.life - price), deck)
    return best - loses > max(worth[n] for n in seen)


def pays(cost: int, state: State, saves: float) -> bool:
    """A tax or upkeep somebody asks for, when we can pay it. What only spares an opponent a gain is paid with mana we have no other use for
    before our next turn: Smothering Tithe was paid in every draw step for eight turns, with a Wheel of Fortune in hand and three lands."""
    there = mana_at_hand(state)
    return there >= cost and saves > 0.6 * cost and (saves >= THE_GAME or _use_of(there - cost, state) >= _use_of(there, state))


def _use_of(mana: int, state: State) -> int:
    """The most of this much mana that our cards can use this turn: in the turn of another only what may be cast then."""
    at_leisure = state.mine and state.step not in ("END_TURN", "CLEANUP")
    costs = [t.card.value for t in (*state.hand, *state.me.command) if not t.card.is_land and t.card.cost is not None and (at_leisure or "Instant" in t.card.types or "flash" in t.card.keywords)]
    sums = {0}
    for c in costs:
        sums |= {n + c for n in sums if n + c <= mana}
    return max(sums)


def spent_later(steps: Iterable[Action], state: State) -> bool:
    """These plays still need mana that is there now. Whoever pays something else first does not choose which of it: the engine taps for a tax."""
    paid = [s for a in steps for s in a.payment.steps]
    needs = {s.source.id for s in paid if isinstance(s, Tap)} | {r.id for a in steps for r in a.payment.tapped} | {a.source.id for a in steps if a.kind is Kind.MANA and a.source is not None}
    return bool(state.pool) and any(isinstance(s, Spend) for s in paid) or any(s.ref.id in needs for s in sources(state))


__all__ = ["dearest", "keep_hand", "kept_on_top", "least", "look_again", "on_top", "one_more", "pays", "spent_later", "to_lose"]
