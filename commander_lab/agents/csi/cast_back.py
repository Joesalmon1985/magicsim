"""A card of our graveyard that we "may cast this turn" (Silas Renn: an artifact, when he connects).

Nothing but a cast this turn is gained by it, so a card that nothing of ours pays for is no choice where another can be cast (F-143 for
artifacts: tr-v9 ia-seen-05 s0 row 155: Defense Grid for {2} with every source tapped, beside Mox Amber and Lotus Petal). Interactive games
only: a goldfish game keeps its answers.
"""

from __future__ import annotations

import re
from typing import Any

from ..generalist.core import Context, Recommendation, choice_key
from . import payment, resources

THIS_TURN = re.compile(r"target .*card (?:in|from) your graveyard.*\byou may cast (?:that card|it) this turn", re.I | re.S)


def makes_mana(ctx: Any, name: str) -> int:
    """2: it stays and makes mana now, 1: once, or for another card of the hand, 0: it makes none that helps."""
    text = " | ".join(str(r) for r in (ctx.catalogue.get(name) or {}).get("rules") or []).lower()
    ways = [r for r in text.split(" | ") if ":" in r and "add " in r.split(":", 1)[1]]
    mine = [(p.card or ctx.catalogue.get(p.name) or {}) for p in ctx.view.me.battlefield]
    if not ways or all("discard your hand" in w for w in ways):
        return 0
    if "among legendary creatures and planeswalkers you control" in text and not any(
            "Legendary" in (c.get("supertypes") or ()) and {"Creature", "Planeswalker"} & set(c.get("types") or ()) for c in mine):
        return 0
    if "metalcraft" in text and sum(1 for c in mine if "Artifact" in (c.get("types") or ())) < 2:
        return 0
    return 1 if all("sacrifice" in w.split(":", 1)[0] for w in ways) or "from your hand" in text or "discard a land" in text else 2


def answer(spec: Any, ctx: Context) -> list[Recommendation]:
    top = (ctx.view.stack or [None])[-1]
    if spec.p("csi_goldfish", 0) or ctx.kind != "target" or top is None or not ctx.choices or not THIS_TURN.search(str(top.get("ability_text") or "")):
        return []
    v = ctx.view
    pool = payment.spell_pool(ctx) if v.is_main_phase else None         # what floats in combat is gone before a sorcery's time
    sources = resources.read(ctx)
    cards = {str(choice_key(c)): (str(c.get("name")), ctx.catalogue.get(str(c.get("name"))) or {}) for c in ctx.choices}
    price = {k: float(e.get("mana_value") or 0) for k, (_n, e) in cards.items()}
    able = [k for k, (_n, e) in cards.items() if e and resources.pay(str(e.get("mana_cost") or "{0}"), sources, pool) is not None]
    dear = max(price, key=lambda k: price[k])           # what the general advisers take
    if not able or dear in able:
        return []
    k = max(able, key=lambda k: (price[k], makes_mana(ctx, cards[k][0])))
    return [spec.rec({"choice": k}, 60.0, f"{cards[k][0]} can be cast this turn, {cards[dear][0]} cannot be paid", csi_level=5)]


__all__ = ["answer", "makes_mana"]
