"""A counterspell asks a tax for a spell of ours ("unless its controller pays {N}"), and an instant of our hand that only adds mana makes up what is short: it is
cast while the counterspell waits, and its mana floats for the question that follows (tr-r24 ia-fresh-15 s0 rows 103 to 105: Demonic Consultation under
Thassa's Oracle's trigger, three copies of Flusterstorm, City of Brass untapped and Dark Ritual in hand; the tax was judged from what lies in play)."""
from __future__ import annotations

import re
from collections import Counter
from typing import Any

TAX = re.compile(r"counter target [^.|]*unless its controller pays \{(\d+)\}", re.I)


def due(ctx: Any) -> tuple[str, int]:
    """(the spell of ours at the top of the opposing taxes, all they ask for it); ("", 0) where none is, or where something counters it all the same."""
    from . import payment
    from .cardfacts import stops_spells
    from .stackread import handled, names_target
    stack = list(ctx.view.stack or [])

    def ours(it: dict) -> bool:
        return str(it.get("controller") or it.get("owner")) == ctx.view.me.name

    def asks(it: dict) -> int:
        m = TAX.search(" ".join(str(r) for r in payment._card(ctx, str(it.get("name"))).get("rules") or []))
        return int(m[1]) if m else 0
    top = stack[-1] if stack else None
    if not isinstance(top, dict) or ours(top) or top.get("ability_text") or not asks(top):
        return "", 0
    spell = next((str(it.get("name")) for it in reversed(stack) if ours(it) and not it.get("ability_text") and names_target(top, str(it.get("name")))), "")
    need = 0
    for i, it in enumerate(stack):
        if not spell or ours(it) or it.get("ability_text") or not names_target(it, spell) or not stops_spells(str(it.get("name"))) or handled(i, stack):
            continue
        if not asks(it):
            return "", 0
        need += asks(it)
    return spell, need


def play(spec: Any, ctx: Any) -> list:
    """The ritual, where what we have does not pay and with it does."""
    from ..generalist.core import choice_key
    from . import pact, payment, resources, unpayable
    if spec.p("csi_goldfish", 0) or not ctx.view.stack or getattr(ctx, "catalogue", None) is None:
        return []
    spell, need = due(ctx)
    if not need:
        return []
    have, pool = resources.read(ctx), Counter(resources.floating(ctx))
    if resources.pay("{%d}" % need, have, pool) is not None:
        return []
    offers = {str(c.get("name")): c for c in ctx.choices or [] if c.get("action") == "cast"}
    for r in sorted(pact.rituals(ctx), key=lambda s: (len(s.units), s.name)):
        card = payment._card(ctx, r.name)
        cost = str(card.get("mana_cost") or "") + "{%d}" % unpayable.tax(ctx, card)
        if r.name in offers and resources.pay(cost, have, pool) is not None and resources.pay("{%d}" % need, [*have, r], pool) is not None:
            return [spec.rec({"choice": choice_key(offers[r.name])}, 1000.0, f"{r.name} pays the {{{need}}} that is asked for {spell}", csi_level=2, part="interact")]
    return []


__all__ = ["due", "play"]
