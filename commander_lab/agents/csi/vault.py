"""Lim-Dul's Vault, for every deck that holds it: the next five cards of the library for 1 life, or these stay.

The engine asks "Pay 1 life and look at the next 5 cards?" and, from patch 0022 on, names the five the player is looking at
(``looked_at`` in the observation, for the asked seat alone). The deck says what a card is worth to it; the rule is shared.
Without the names no life is paid for a pile nobody sees. The question comes at 1 life too, where paying loses the game.
"""

from __future__ import annotations

from typing import Any, Callable, Iterable

QUESTION = "pay 1 life and look at the next"
PILE = 5
FLOOR = 10                      # life is not paid below this
LIKELY = 0.5                    # the least chance that the life we can spare finds the piece


def asks(ctx: Any) -> bool:
    return str(getattr(getattr(ctx, "req", None), "message", "") or "").lower().startswith(QUESTION)


def looked_at(ctx: Any) -> list[str]:
    got = (getattr(ctx.req, "observation", None) or {}).get("looked_at") or []
    return [str(c.get("name")) for c in got if isinstance(c, dict) and c.get("name")]


def chance(library: Iterable[str], seen: Iterable[str], good: Callable[[str], bool], piles: int = 1) -> float:
    """That one of the next ``piles`` holds a ``good`` card, from our own list less what we have seen: the order is not known."""
    left = [n for n in library if n not in set(seen)]
    hits = sum(1 for n in left if good(n))
    miss = 1.0
    for i in range(min(PILE * piles, len(left))):
        miss *= max(0, len(left) - hits - i) / (len(left) - i)
    return 1.0 - miss


def answer(ctx: Any, library: Iterable[str], good: Callable[[str], bool], floor: int = FLOOR) -> tuple[dict, str]:
    """(action, why): the pile that holds a ``good`` card stays; another is paid for while life and the odds allow it."""
    names, life = looked_at(ctx), int(ctx.view.me.life)
    stay = {"choice": "no"}
    if not names:
        return stay, "these cards stay: the question does not show them"
    before = ctx.memory.__dict__.setdefault("csi_vault", {"turn": None, "seen": set()})
    if before["turn"] != ctx.view.turn:
        before.update(turn=ctx.view.turn, seen=set())
    before["seen"] |= set(names)            # the piles we passed lie at the bottom
    piece = next((n for n in names if good(n)), None)
    if piece:
        return stay, f"{piece} is in this pile"
    if life - 1 < max(1, floor):
        return stay, f"life {life}: no further"
    p = chance(library, before["seen"], good, life - max(1, floor))
    if p < LIKELY:
        return stay, f"a piece is found with {p:.0%} at best: not worth the life"
    return {"choice": "yes"}, f"none of {', '.join(names)} is the piece; the life we can spare finds one with {p:.0%}"


__all__ = ["answer", "asks", "chance", "looked_at"]
