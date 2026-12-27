"""A spell that keeps ONE player from casting (Orim's Chant), put before a win of ours: whom it names.

Silence stops every opponent; this stops the one it is aimed at, so it goes to the player most able to answer the win. (F-264, tr-r23 ia-fresh-10
Hashaton rows 94 and 96: the Chant and its mana were to spare, Lion's Eye Diamond met Pact of Negation from the one opponent who could still answer.)"""
from __future__ import annotations

import re
from typing import Any

from ..generalist.core import choice_key

ONE = re.compile(r"\btarget player can't cast spells this turn", re.I)
FREE = ("Pact of Negation", "Force of Will", "Fierce Guardianship", "Mindbreak Trap", "Force of Negation", "Commandeer", "Deflecting Swat")


def hushes_one(card: dict | None) -> bool:
    return any(ONE.search(str(r)) for r in (card or {}).get("rules") or ())


def whom(ctx: Any) -> str:
    """The opponent with cards in hand most able to answer us now: mana open, a commander in play for the answers that are free with one, the most
    cards. "" where none has a card."""
    def able(o: Any) -> tuple:
        up = sum(1 for p in o.battlefield if not p.tapped and any("add" in str(r).lower() and ":" in str(r) for r in p.rules or []))
        lead = any(p.name in (o.commanders or []) for p in o.battlefield)
        return int(o.hand_size) + 2 * min(up, 3) + int(lead), up, int(o.hand_size)
    foes = [o for o in ctx.view.opponents if getattr(o, "alive", True) and o.hand_size > 0]
    return max(foes, key=able).name if foes else ""


def prompt(spec: Any, ctx: Any) -> list:
    """Whom our own such spell names while no part of ours has said so (interact/moment.py says it for another player's turn): never ourselves."""
    if ctx.kind not in ("target", "player", "choose") or not ctx.view.my_turn or not ctx.view.stack:
        return []
    top = ctx.view.stack[-1]
    if str(top.get("owner") or top.get("controller") or "") != ctx.view.me.name or top.get("ability_text") or not hushes_one(ctx.catalogue.get(str(top.get("name")))):
        return []
    if (ctx.memory.__dict__.get("csi_hush") or (None,))[0] == ctx.view.turn:
        return []
    who = whom(ctx)
    return [spec.rec({"choice": choice_key(c)}, 700.0, f"{top.get('name')} at {who}, who can answer our win best", csi_level=2, target=who)
            for c in ctx.choices if c.get("name") == who][:1]
