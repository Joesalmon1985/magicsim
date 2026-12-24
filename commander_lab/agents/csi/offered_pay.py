"""An offered payment, answered from the mana we really have, for every deck.

"Pay {2}{U} and create ...?": the general rule counts lands and the cards classed as mana makers, so Treasures and floating mana
were nothing (tr-r16 ia-seen-03 seat 1 rows 221 and 223: 22 Treasures in play, "not enough untapped mana"). Counted by the shared
payer instead, colours too. What is used up for good is spent on it only where our planned plays and the dearest card in hand stay
payable. Asked last, after every line of ours; where the general rule's count comes to the same answer nothing is said here.
Being able to pay is only the first half: what the offer is worth is for the module that knows the card, whose "no" stands (a copy
of Leveler exiles our own library), and a +1/+1 counter (Emiel) is worth no mana that a line may still want.
"""

from __future__ import annotations

import re
from typing import Any

OFFER = re.compile(r"^pay ((?:\{[^{}]+\})+) and (?:create|draw|put|return)", re.I)


def answer(spec: Any, ctx: Any) -> list:
    m = OFFER.match(str(ctx.req.message or "").strip())
    if ctx.kind != "ask" or not m or "life" in str(ctx.req.message).lower():
        return []
    if "counter" in str(ctx.req.message).lower():
        return []
    from . import enters_exec, optional_pay, payment, resources
    from .pact import kept
    known = enters_exec.no_token(ctx)
    if known is not None:
        return [spec.rec(known[0], 300.0, known[1], csi_level=5)]
    cost = m[1]
    counted = ctx.view.available_mana() >= resources.parse(cost).total          # the general rule's answer
    srcs, pool, keep = resources.read(ctx, relic=True), resources.floating(ctx), kept(ctx)
    if resources.pay(cost, [s for s in srcs if not s.sac], pool, ability=True, keep=keep) is not None:
        return [] if counted else [spec.rec({"choice": "yes"}, 300.0, f"pay {cost}: our untapped sources and floating mana pay it", csi_level=5)]
    if resources.pay(cost, srcs, pool, ability=True, keep=keep) is None:
        return [spec.rec({"choice": "no"}, 300.0, f"pay {cost}: our mana does not pay it", csi_level=5)] if counted else []
    wants = [("{%d}" % g + "".join("{" + "/".join(sorted(p)) + "}" for p in pips)) for _n, pips, g in _plans(ctx, optional_pay)]
    hand = max((str(payment._card(ctx, h.name).get("mana_cost") or "") for h in ctx.view.hand), key=lambda c: resources.parse(c).total, default="")
    for w in dict.fromkeys([*wants, hand]):
        if resources.parse(w).total and resources.pay(w, srcs, pool, keep=keep) is not None and resources.pay(cost, srcs, pool, ability=True, keep=[*keep, w]) is None:
            return [spec.rec({"choice": "no"}, 300.0, f"pay {cost}: what is used up for it is needed for {w}", csi_level=5)]
    return [spec.rec({"choice": "yes"}, 300.0, f"pay {cost}: from what is used up for good, and nothing planned needs it", csi_level=5)]


def _plans(ctx: Any, optional_pay: Any) -> list:
    try:
        return optional_pay._plays(ctx, optional_pay.untapped_total(ctx))
    except Exception:  # noqa: BLE001 - the card in hand still counts
        return []


__all__ = ["answer"]
