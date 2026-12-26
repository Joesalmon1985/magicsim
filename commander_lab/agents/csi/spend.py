"""A turn's mana spent well: rules round 22's games asked for, each called from the page whose decision it is.

* what the hand would lose is played first: a land before the wheel that discards it (``before_the_wheel``, turn_order.better).
"""
from __future__ import annotations

import re
from typing import Any

from ..generalist.core import choice_key

LOSES_HAND = re.compile(r"\b(?:each player|you)\b[^.]*\b(?:discards?|shuffles?|exiles?) (?:their|your) hands?\b", re.I)
PERMANENTS = frozenset({"Artifact", "Creature", "Enchantment", "Planeswalker"})


def _card(ctx: Any, name: str) -> dict:
    return (ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}


def _rules(ctx: Any, name: str) -> list[str]:
    return [re.sub(r"<[^>]+>", " ", str(r)).strip() for r in _card(ctx, name).get("rules") or []]


def _types(ctx: Any, name: str) -> set[str]:
    return set(_card(ctx, name).get("types") or [])


def before_the_wheel(ctx: Any, c: dict, recs: list) -> dict | None:
    """What costs no mana and would go with the hand that this spell takes: the land drop, then a permanent for {0} that somebody wants (F-250, tr-r22
    ia-seen-12 s3 row 63: Windfall with Steam Vents and Phyrexian Tower in hand and no land played)."""
    if not any(LOSES_HAND.search(r) for r in _rules(ctx, str(c.get("name")))):
        return None
    held = {str(h.id) for h in ctx.view.hand}

    def rated(x: dict) -> float:
        mine = [float(r.score) for r in recs if str(r.action.get("choice")) == str(choice_key(x))]
        return -1.0 if min(mine, default=0.0) < 0 else max(mine, default=0.0)
    lands = [x for x in ctx.choices or [] if x.get("action") == "land" and str(choice_key(x)) in held and rated(x) >= 0]
    free = [x for x in ctx.choices or [] if x.get("action") == "cast" and x is not c and str(choice_key(x)) in held and rated(x) > 0
            and str(_card(ctx, str(x.get("name"))).get("mana_cost") or "") in ("", "{0}") and PERMANENTS & _types(ctx, str(x.get("name")))]
    return max(lands or free, key=rated, default=None)


__all__ = ["before_the_wheel"]
