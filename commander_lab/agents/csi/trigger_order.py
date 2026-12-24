"""Which of our own triggers must resolve first, for every deck.

The engine asks "Pick triggered ability (goes to the stack first)": what is picked goes under the others and resolves last. A
trigger that asks how many cards our library holds (Thassa's Oracle) goes under one that empties it (Leveler). A debt that loses the
game when it is not paid (pact.py) goes over all others: they may cost mana, or bring something to spend it on. Triggers are
known by their text (``ability_text``, engine patch of 23 Dec 2026); where no reason is known the callers' own answer stands.
"""

from __future__ import annotations

import re
from typing import Any

PROMPT = "pick triggered ability"
EMPTIES = re.compile(r"exile all cards from your library|exile your library|put your library into your graveyard|mill your library", re.I)
COUNTS = re.compile(r"(?:number of cards in your library|your library has (?:no|\w+) cards?|no cards in your library)[^.]*you win the game", re.I)

LATE, FREE, EARLY = 0, 1, 2         # when it should resolve; the latest is picked first


def when(text: str | None) -> int:
    t = str(text or "")
    return LATE if COUNTS.search(t) else EARLY if EMPTIES.search(t) else FREE


def asks(ctx: Any) -> bool:
    return str(getattr(getattr(ctx, "req", None), "message", "") or "").lower().startswith(PROMPT)


def _text(c: dict) -> str:
    return str(c.get("ability_text") or " ".join(str(r) for r in c.get("rules") or []))


def told(ctx: Any) -> bool:
    """The engine says which trigger each choice is."""
    return any(_text(c) for c in ctx.choices or [])


def answer(ctx: Any) -> tuple[dict, str] | None:
    """(action, why) where the order matters and is known, else None. A caller that depends on the order and gets None from an
    engine that names no trigger says so (``unknown``)."""
    if not asks(ctx) or not ctx.choices:
        return None
    from ..generalist.core import choice_key
    got = [(when(_text(c)), i, c) for i, c in enumerate(ctx.choices)]
    if {LATE, EARLY} <= {g[0] for g in got}:
        c = min(got, key=lambda g: g[:2])[2]
        return {"choice": choice_key(c)}, f"trigger order: {c.get('source_card') or 'the win check'} resolves last, after the library is empty"
    from .pact import price
    rest = [c for c in ctx.choices if not price(_text(c))]
    if rest and len(rest) < len(ctx.choices):
        return {"choice": choice_key(rest[0])}, "trigger order: the debt that loses the game is paid before the others"
    return None


def unknown(ctx: Any) -> str:
    return "" if not asks(ctx) or told(ctx) else "trigger order unknown: the engine names no source"


__all__ = ["answer", "asks", "told", "unknown", "when", "LATE", "FREE", "EARLY"]
