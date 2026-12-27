"""Do we get another turn? The one place that says who wins before our next one, read from the clock with the stack in it, and what is then worth nothing.

A set-up, a card kept for our own line and the life kept for later attacks are all played for a turn of ours that is still to come. Where an opponent wins
first there is none, and what was kept for it keeps nothing. The clock belongs to the interaction part and is asked through its port.
"""

from __future__ import annotations

import re
from typing import Any

from ..generalist.core import choice_key
from .goldfish import interaction_cards
from .skips import MEM as SKIPS

FOR_OUR_LINE = re.compile(r"\bheld to protect\b|^held: needed by|: held: needed by|reserved for our")


def won_by(ctx: Any) -> str:
    """The opponent who by the clock wins with what stands there, on a turn that comes before our next one, the turn under way with its stack counted in; ""
    for none."""
    spec = ctx.memory.__dict__.get("csi_spec")
    if ctx.p("csi_goldfish", 0) or spec is None:
        return ""
    now = str(ctx.req.active_player or "")
    if not ctx.view.my_turn and spec.interact.wins_this_turn(ctx):
        return now
    past = set() if ctx.view.my_turn else set((ctx.memory.__dict__.get(SKIPS) or {}).get("acted") or [now])
    if "END" not in str(ctx.view.step or "").upper():
        past.discard(now)
    return next((str(c["seat"]) for c in spec.interact.read_clock(ctx) if c["turns"] <= 0 and str(c["seat"]) not in past), "")


def misread(ctx: Any, recs: list) -> list:
    """The recommendations that keep an answer for a win of ours that would come after somebody else's: they are left out, and the answer is weighed for what
    it stops. What it is worth is the interaction part's to say, as at any other time."""
    if ctx.kind != "priority" or ctx.p("csi_goldfish", 0):
        return []
    answers = {str(choice_key(c)) for c in ctx.choices if c.get("name") in interaction_cards()}
    kept = [r for r in recs if r.score < 0 and str(r.action.get("choice")) in answers and FOR_OUR_LINE.search(str(r.reason))]
    return kept if kept and won_by(ctx) else []


__all__ = ["misread", "won_by"]
