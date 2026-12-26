"""What Ad Nauseam wins the turn it resolves (Blue Farm).

model.dig_probability prices the cards by count, for Thassa's Oracle and a partner alone, at a hand of fourteen and twenty life.
The pilot reveals down to ten life, holds the turn's leftover mana and the drawn rituals and moxen, wins with Underworld Breach
too, and with Lion's Eye Diamond in play cracks it while Ad Nauseam is on the stack: three mana of one colour for a hand that is
spent anyway (tr-r12 fresh-02: risk 0.97 by the formula, 0.74 by playing it out). Here a line that ends in Ad Nauseam is dealt
out: some orders of the cards that could be in the library, each revealed to the life the pilot stops at, each asked of the win
search. The orders are arithmetic on the unknown cards' names, the same for every game: nothing here knows the library's order.

The work is counted in nodes, and asked once for each position."""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Callable, Iterator

from .turbo import LIFE_LEFT
from .model import LED, Act, AState, card_cost, parse, pay

AD_NAUSEAM = "Ad Nauseam"
DEALS = 18                      # orders dealt; for the Diamond's colour, the first LOOK of them
MORE = 60                       # orders dealt when the first ones leave open which side of one half the share is on
OPEN = (0.35, 0.65)
LOOK = 6
SEARCH = 400                    # nodes for one dealt hand
NEXT_SEARCH = 1500              # nodes for the next turn of one dealt hand
FLOOR = 10                      # life at which the reveals stop (specialist._ad_nauseam)
LAST = 4                        # cards the reveals leave in the library without Thassa's Oracle in hand: our next draws


def deals(cards: frozenset[str], n: int) -> Iterator[list[str]]:
    """`n` fixed orders of these names (a linear congruential shuffle)."""
    names = sorted(cards)
    x = 20260101
    for _ in range(n):
        out = list(names)
        for i in range(len(out) - 1, 0, -1):
            x = (1103515245 * x + 12345) % 2147483648
            j = (x >> 8) % (i + 1)
            out[i], out[j] = out[j], out[i]
        yield out


def below(s: AState, n: int) -> list[list[str]]:
    """``n`` orders of what may be left when our Tainted Pact found Ad Nauseam: the cards under it, few of them as often as many."""
    return [o[o.index(AD_NAUSEAM) + 1:] for o in deals(s.library | {AD_NAUSEAM}, n)]


def on_the_stack(s: AState, acts: tuple[Act, ...], catalogue: Any, apply: Callable) -> AState | None:
    """The position with Ad Nauseam, the last of `acts`, cast and waiting; Lion's Eye Diamond, which costs nothing, in play."""
    for a in acts[:-1]:
        s = apply(s, a, catalogue)
        if s is None or s.won:
            return None
    if LED in s.hand:
        s = apply(s, Act("cast", LED), catalogue) or s
    s = pay(s, parse("{3}{B}{B}")) if acts and acts[-1].card == AD_NAUSEAM and acts[-1].kind == "cast" else None
    if s is None or AD_NAUSEAM not in s.hand:
        return None
    hand = list(s.hand)
    hand.remove(AD_NAUSEAM)
    return replace(s, hand=tuple(hand), graveyard=s.graveyard | {AD_NAUSEAM}, storm=s.storm + 1)


def cracked(s: AState, colour: str) -> AState:
    """Lion's Eye Diamond sacrificed in response: the hand goes, three mana of one colour stay for this phase."""
    pool = dict(s.pool)
    pool[colour] = pool.get(colour, 0) + 3
    return replace(s, hand=(), graveyard=s.graveyard | {LED, *s.hand}, battlefield=s.battlefield - {LED},
                   pool=tuple(sorted(pool.items())))


def drawn(s: AState, order: list[str], catalogue: Any, floor: float = FLOOR) -> AState:
    """`s` once Ad Nauseam has resolved over this order."""
    life, n = s.life, 0
    most = max(0, len(order) - LAST) if s.gone else len(order)
    while n < most and life > floor:
        life -= card_cost(order[n], catalogue).total
        n += 1
    if s.gone:                          # the order is the library itself, after our Tainted Pact
        return replace(s, hand=s.hand + tuple(order[:n]), library=frozenset(order[n:]), library_size=len(order) - n, gone=0, life=life, top=())
    return replace(s, hand=s.hand + tuple(order[:n]), library=s.library - set(order[:n]), library_size=max(0, s.library_size - n),
                   life=life, top=())


def chance(s: AState, catalogue: Any, search: Callable, spend: Callable[[int], None], floor: float = FLOOR) -> tuple[float, str]:
    """The share of dealt orders after which `s` (`on_the_stack`) wins this turn, each by its own chance, and the colour
    to crack Lion's Eye Diamond for ('' to keep it)."""
    if s.kit:
        floor = LIFE_LEFT                 # turbo.reveal stops later
    if s.life <= floor or not s.library:
        return 0.0, ""
    # after our Tainted Pact wins are rarer, and eighteen orders showed none of one in six
    orders, look = (below(s, MORE), 3 * LOOK) if s.gone else (list(deals(s.library, DEALS)), LOOK)
    ways = {"": s, **({c: cracked(s, c) for c in "BRU"} if LED in s.battlefield else {})}

    def wins(x: AState, some: list[list[str]]) -> float:
        got = 0.0
        for o in some:
            end = drawn(x, o, catalogue, floor)
            if end.life <= 0:
                continue
            r = search(end, SEARCH)
            spend(r.nodes)
            got += 1.0 - r.risk if r.won and r.won != "ad_nauseam" else 0.0
        return got
    first = {c: wins(x, orders[:look]) for c, x in ways.items()} if len(ways) > 1 else {"": 0.0}
    best = max(first, key=lambda c: (first[c], c))
    rest = orders[look:] if len(ways) > 1 else orders
    return (first[best] + wins(ways[best], rest)) / len(orders), best


def next_turn_share(s: AState, catalogue: Any, search: Callable, turn: Callable, spend: Callable[[int], None], floor: float = FLOOR) -> float:
    """The chance that the hand Ad Nauseam leaves wins on our next turn: of the dealt orders, each revealed to ``floor``, those whose cards
    hold a win of at most seven, the hand that cleanup leaves. More are dealt when it is a close call, as eighteen can be off by a fifth. ``turn`` ends the turn: the land drop and the rocks of the new cards are
    played before it."""
    if s.life <= floor or not s.library:
        return 0.0
    got = 0.0
    for n, o in enumerate(below(s, MORE) if s.gone else deals(s.library, MORE)):
        if n == DEALS and not s.gone and not OPEN[0] <= got / n <= OPEN[1]:
            return got / n
        end = drawn(s, o, catalogue, floor)
        if end.life <= 0:
            continue
        x = turn(end)
        r = search(x, NEXT_SEARCH)
        spend(r.nodes)
        if r.won and r.won != "ad_nauseam" and len({a.card for a in r.acts} & set(x.hand)) <= 7:
            got += 1.0 - r.risk
    return got / MORE


__all__ = ["AD_NAUSEAM", "next_turn_share", "chance", "cracked", "deals", "drawn", "on_the_stack"]
