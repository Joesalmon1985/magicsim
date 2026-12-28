"""Where a foreseen position and the real one differ, as short facts. Empty: the model was right."""

from __future__ import annotations

from collections import Counter as Bag

from .state import State, Thing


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
    cards("hand", _names(foreseen.hand), _names(real.hand))
    cards("battlefield", _board(foreseen.me.battlefield), _board(real.me.battlefield))
    if foreseen.milled == 0 and not foreseen.guessed:
        cards("graveyard", _names(foreseen.me.graveyard), _names(real.me.graveyard))
    else:
        number("graveyard", len(foreseen.me.graveyard) + foreseen.milled, len(real.me.graveyard))
    cards("command zone", _names(foreseen.me.command), _names(real.me.command))
    number("library", foreseen.me.library_size, real.me.library_size)
    cards("stack", Bag(i.card.name for i in foreseen.stack if i.mine), Bag(i.card.name for i in real.stack if i.mine))
    return tuple(out)


def _names(zone: tuple[Thing, ...]) -> Bag:
    return Bag(t.card.name for t in zone)


def _board(zone: tuple[Thing, ...]) -> Bag:
    return Bag(t.card.name + (" (tapped)" if t.tapped else "") for t in zone)
