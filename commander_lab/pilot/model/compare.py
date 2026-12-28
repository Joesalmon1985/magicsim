"""Where a foreseen position and the real one differ, as short facts. Empty: the model was right."""

from __future__ import annotations

from collections import Counter as Bag

from ..cards.vocabulary import DRAW_STEP, SkipDraw
from .move import from_library, put
from .rules import holds
from .state import Item, State, Thing, replace


def differences(foreseen: State, real: State) -> tuple[str, ...]:
    out: list[str] = []

    def number(what: str, a: object, b: object) -> None:
        if a != b:
            out.append(f"{what}: {a} foreseen, {b} real")

    def cards(what: str, a: Bag, b: Bag) -> None:
        missing, extra = a - b, b - a
        if missing or extra:
            out.append(f"{what}: missing {sorted(map(str, missing.elements()))}, unforeseen {sorted(map(str, extra.elements()))}")

    number("pool", foreseen.pool, real.pool)
    number("life", foreseen.me.life, real.me.life)
    hand, board = _names(foreseen.hand), _board(foreseen.me.battlefield)
    if foreseen.drawn:                                                         # so many cards came that we could not name: to hand, or a land put down
        came = _names(real.hand) - hand
        down = _board(tuple(t for t in real.me.battlefield if t.card.is_land)) - board
        number("cards drawn", foreseen.drawn, came.total() + down.total())
        hand, board = hand + came, board + down
    cards("hand", hand, _names(real.hand))
    cards("battlefield", board, _board(real.me.battlefield))
    if foreseen.milled == 0 and not foreseen.guessed:
        cards("graveyard", _names(foreseen.me.graveyard), _names(real.me.graveyard))
    else:
        number("graveyard", len(foreseen.me.graveyard) + foreseen.milled, len(real.me.graveyard))
    cards("command zone", _names(foreseen.me.command), _names(real.me.command))
    number("library", foreseen.me.library_size, real.me.library_size)
    cards("stack", Bag(i.card.name for i in foreseen.stack if i.mine), Bag(i.card.name for i in real.stack if i.mine))
    return tuple(out)


def draw_step(foreseen: State, before: State, real: State) -> State:
    """The last trigger of our upkeep resolved and we are asked again only after the card of the turn: that card, and what our permanents
    do in the draw step, belong to what we foresaw."""
    moved = before.step == "UPKEEP" and real.step in ("DRAW", "PRECOMBAT_MAIN") and before.mine and before.round == real.round and not foreseen.stack
    if not moved or foreseen.me.library_size == 0 or any(isinstance(s, SkipDraw) for t in foreseen.me.battlefield for s in t.card.static):
        return foreseen
    if foreseen.top:
        state, card = from_library(foreseen, foreseen.top[0])
        state = put(state, (card,), "hand")
    else:
        state = replace(foreseen.with_me(library_size=foreseen.me.library_size - 1), drawn=foreseen.drawn + 1)
    if real.step != "DRAW":
        return state
    return replace(state, stack=tuple(Item(f"draw step:{t.id}", t.card, True, state.me.name, x.effects, False, thing=t) for t in state.me.battlefield
                                      for x in t.card.triggers if x.when == DRAW_STEP and holds(state, x.condition, me=t, was=frozenset({"tapped"} if t.tapped else ()))))


def _names(zone: tuple[Thing, ...]) -> Bag:
    return Bag(t.card.name for t in zone)


def _board(zone: tuple[Thing, ...]) -> Bag:
    return Bag(t.card.name + (" (tapped)" if t.tapped else "") for t in zone)
