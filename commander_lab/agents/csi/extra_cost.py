"""The extra cost of a spell we are casting, for every deck.

"Pay Kicker {W} ?" (buyback, entwine and the like are asked the same way) comes while our spell is being cast, and a
"yes" that cannot be paid takes the spell with it: the engine undoes the cast. The general rule says yes to every kicker
(tr-r16 ia-fresh-06 seat 1 row 56: Orim's Chant with one white source, back in hand, with Demonic Consultation and
Thassa's Oracle on the stack). So yes only where spell and extra cost are paid together. The interaction part says whether its
reason for the cast needs the kicker (memory ``csi_kicker``: turn, card, needed): not needed, it is not paid; needed, the
spell's payment is made for both (``plan``).
"""

from __future__ import annotations

import re
from typing import Any

EXTRA = re.compile(r"^pay (?!\d)([a-z' ]+?) ?((?:\{[^{}]+\})+) ?\?$", re.I)
NEEDED = "csi_kicker"


def _spell(ctx: Any) -> str:
    """Our spell being cast: the top of the stack."""
    from .specialist import _ours_item
    top = (list(ctx.view.stack or []) or [None])[-1]
    return str(top.get("name")) if top is not None and _ours_item(ctx, top) and not top.get("ability_text") else ""


def _needed(ctx: Any, name: str) -> bool | None:
    turn, card, needed = ctx.memory.__dict__.get(NEEDED) or (None, "", None)
    return needed if (turn, card) == (ctx.view.turn, name) else None


def _sent(ctx: Any, name: str) -> tuple[str, str] | None:
    """(the spell's mana cost, the plan it was sent with: specialist.note_cast_try)."""
    from . import payment
    tried = ctx.memory.__dict__.get("csi_cast_try")
    plan = str(tried[2]) if tried and tried[0] == name else ""
    cost = str(payment._card(ctx, name).get("mana_cost") or "")
    return (cost, plan) if cost else None


def together(ctx: Any, name: str, extra: str) -> bool:
    """Whether the spell on the stack and the extra cost are both paid: jointly, and, beside a plan already sent, from what it leaves (the
    engine's own payment takes that, and no spirit guide in hand)."""
    from . import pact, payment, resources
    sent = _sent(ctx, name)
    if sent is None or "{X}" in (sent[0] + extra).upper():
        return False
    cost, plan = sent
    legal = payment.legal_sources(ctx, payment._card(ctx, name), resources.read(ctx, relic=True))
    pool, keep = payment.spell_pool(ctx, payment._card(ctx, name)), pact.kept(ctx)
    if resources.pay(cost + extra, legal, pool, keep=keep) is None:
        return False
    named = {e.partition(":")[0] for e in plan.split(",") if e}
    if not named:
        return True
    left = pool.copy()
    for e in named & set(resources.WORD_COLOUR):
        left[resources.WORD_COLOUR[e]] -= sum(x == e for x in plan.split(","))
    return resources.pay(extra, [s for s in legal if s.id not in named], +left, keep=keep) is not None


def kicker(spec: Any, ctx: Any) -> list:
    m = EXTRA.match(str(ctx.req.message or "").strip())
    if ctx.kind != "ask" or not m or "multi" in m[1].lower() or not (name := _spell(ctx)):
        return []
    needed = _needed(ctx, name)
    if needed is False:
        return [spec.rec({"choice": "no"}, 300.0, f"{name}: what it is cast for needs no {m[1]}", csi_level=3)]
    if not together(ctx, name, m[2]):
        return [spec.rec({"choice": "no"}, 300.0, f"{name}: {m[1]} {m[2]} is not paid beside the spell, which would be undone", csi_level=3)]
    return [spec.rec({"choice": "yes"}, 300.0, f"{name}: cast for its {m[1]}", csi_level=3)] if needed else []


def needed(ctx: Any, name: str, cost: str) -> str:
    """The kicker that the reason for this cast needs, or ''."""
    from . import payment
    if getattr(ctx, "kind", "") != "priority" or not ctx.memory.__dict__.get(NEEDED) or _needed(ctx, name) is not True:
        return ""
    m = re.search(r"\bkicker ((?:\{[^{}]+\})+)", " ".join(str(r) for r in payment._card(ctx, name).get("rules") or []), re.I)
    return m[1] if m and "{X}" not in (cost + m[1]).upper() else ""


def plan(ctx: Any, action: dict, given: str | None) -> str | None:
    """``given``, or the payment of the spell with the kicker its reason needs: the plan is made before the engine asks for it."""
    from . import pact, payment, resources
    if getattr(ctx, "kind", "") != "priority" or not ctx.memory.__dict__.get(NEEDED):
        return given
    sent = payment.spell_sent(ctx, action)
    if sent is None or not sent[1] or not (more := needed(ctx, *sent)):
        return given
    p = resources.pay(sent[1] + more, payment.legal_sources(ctx, payment._card(ctx, sent[0]), resources.read(ctx, exclude=[sent[0]])),
                      payment.spell_pool(ctx, payment._card(ctx, sent[0])), keep=pact.kept(ctx))
    return (resources.plan_of(p) or given) if p is not None else given


__all__ = ["kicker", "needed", "plan", "together"]
