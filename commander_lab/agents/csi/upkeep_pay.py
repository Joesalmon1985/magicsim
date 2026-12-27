"""What is asked for in our upkeep ({4} for Mana Vault, a cumulative upkeep) is paid from the same mana as the main phase that follows. Whether it takes the win
of that main phase, or the draw it casts, is one question for every such price, asked with the land drop to come and the rituals in hand."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import replace
from itertools import combinations
from typing import Any

DRAWS = ("Ad Nauseam", "Necropotence")          # what a whole turn's mana is for
SEVEN = re.compile(r"\bdraws? (?:seven|that many) cards", re.I)


def _draws(ctx: Any, held: set[str]) -> list[str]:
    """The big draws among these cards: a new hand is one too (F-372, tr-r23 gf-fresh-01 s0 row 28: {1} for Mystic Remora, and Timetwister, which Ancient
    Tomb in hand would have paid for, a turn late)."""
    from . import payment
    return [n for n in DRAWS if n in held] + sorted(n for n in held if n not in DRAWS and any(SEVEN.search(str(r)) for r in payment._card(ctx, n).get("rules") or [])
                                                    and "X" not in str(payment._card(ctx, n).get("mana_cost") or "X").upper())


def loses_win(ctx: Any, s: Any, after: Any) -> str:
    """The win of the coming main phase that ``after`` (the model's state with the price paid) has not, with its odds, or ''."""
    if not ctx.view.my_turn or s.pool:
        return ""
    now, then = (ctx.csi_valuer.win(replace(x, sorcery=True, main=True)) for x in (s, after))
    p0, p1 = (1.0 - w.risk if w is not None and w.won else 0.0 for w in (now, then))
    return f"this mana wins in the main phase ({now.won}, {p0:.0%}; {p1:.0%} after paying)" if p0 > p1 + 0.02 else ""


def takes_draw(ctx: Any, price: str, back: int = 0) -> str:
    """The big draw of our hand that the coming main phase casts, the instants that only add mana counted, and does not once ``price`` is paid; ''.
    ``back``: the colourless mana that the price brings (Mana Vault's three)."""
    from . import pact, payment, resources
    from .turn_order import enters_tapped, with_land
    held = {h.name for h in ctx.view.hand}
    draws = _draws(ctx, held) if ctx.view.my_turn else []
    if not draws:
        return ""
    rituals, here = pact.rituals(ctx), [s for s in resources.read(ctx, relic=True) if not s.sac]
    ways = [resources.read(ctx, relic=True), *(with_land(ctx, x) for x in sorted({h.name for h in ctx.view.hand if h.is_land}) if not enters_tapped(ctx, x))]
    more = [resources.Source(id="~back", name="what the price brings", entry="", units=tuple(resources.parse("{C}" * back).pips), group="~back")] if back else []

    def casts(card: dict, gone: frozenset, extra: list) -> bool:
        cost = str(card.get("mana_cost") or "")
        return any(resources.pay(cost, [*(s for s in payment.legal_sources(ctx, card, w) if s.key not in gone), *rituals, *extra], Counter()) is not None for w in ways)
    n = resources.parse(price).total
    for card in (payment._card(ctx, x) for x in draws):
        if not casts(card, frozenset(), []):
            continue
        # only what is in play now pays the price: the land drop and the rituals come after it
        keys = list(dict.fromkeys(s.key for s in here))
        ways_out = (frozenset(c) for k in range(1, n + 1) for c in combinations(keys, k)
                    if sum(max(s.amount for s in here if s.key == key) for key in c) >= n)
        if not any(casts(card, gone, more) for gone in ways_out):
            return str(card.get("name") or "")
    return ""


__all__ = ["loses_win", "takes_draw"]
