"""\"Choose up to one\" on a trigger that each cast of ours sets off (Hullbreaker Horror).

The frozen reference answers "no further mode" once such a question has come more than three times in a step, since cancelling it makes the engine
ask again without end. In a loop every one of those questions belongs to another cast: it is a new one, and "no mode" ends the loop.
"""
from __future__ import annotations

from typing import Any

from ..generalist.core import Context, Recommendation, choice_key

MEM = "csi_mode_asks"       # (turn, spells cast when asked last, times asked since)
SAME = 3                    # the same trigger asked this often gets the reference's answer
NONE = ("done", "cancel")


def text_of(c: dict[str, Any]) -> str:
    return str(c.get("description") or c.get("text") or c.get("name") or "").strip()


def asked(ctx: Context) -> bool:
    return ctx.kind == "choose_ability" and str(ctx.req.message or "").lower().startswith("choose mode")


def first_effect(spec: Any, ctx: Context) -> list[Recommendation]:
    """"Choose replacement effect to resolve first": all of them apply, and the question cannot be declined (tr-r22 gf-fresh-06 Kinnan, 22 times:
    two Nyxbloom Ancients, answered "no")."""
    if not str(ctx.req.message or "").lower().startswith("choose replacement effect") or not ctx.choices:
        return []
    return [spec.rec({"choice": choice_key(ctx.choices[0])}, 100.0, "the effects all apply: the first one first", csi_level=5)]


def each_cast(spec: Any, ctx: Context) -> list[Recommendation]:
    """The first mode on offer, for the trigger of a new cast. What our plan or the interaction part names goes before it."""
    if not asked(ctx) or not (stack := list(ctx.view.stack or [])):
        return []
    top, me = stack[-1], ctx.view.me.name
    if (top.get("controller") or top.get("owner")) not in (None, me) or not str(top.get("ability_text") or "").lower().startswith("whenever you cast"):
        return []
    casts = sum(n for (turn, *_), n in ctx.memory.cast_attempts.items() if turn == ctx.view.turn)
    turn, before, n = ctx.memory.__dict__.get(MEM) or (None, 0, 0)
    n = n + 1 if (turn, before) == (ctx.view.turn, casts) else 1
    ctx.memory.__dict__[MEM] = (ctx.view.turn, casts, n)
    real = [c for c in ctx.choices if text_of(c).lower() not in NONE]
    if n > SAME or not real:
        return []
    return [spec.rec({"choice": choice_key(real[0])}, 10.0, f"{top.get('name')}: the trigger of a new cast", csi_level=5)]
