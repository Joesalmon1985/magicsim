"""Which creature goes when a spell of ours takes one for its cost and no rule of the deck has chosen it (Louisoix's Sacrifice, Flare of Denial).

The general rule takes the creature of the lowest board value, and a commander has a high one: tr-r23 ia-fresh-15 s0 row 226 gave up Samut, cast that turn, with
Rograkh beside it, which comes back from the command zone for its tax. Here each creature is priced by what it takes to have it again: a commander of ours its
next cast, any other card its mana and itself, a token nothing but its own mana value."""
from __future__ import annotations

import re
from typing import Any

from ..generalist.core import Context, Recommendation, choice_key

ASKS = re.compile(r"^select an? (?:[a-z]+ )*creature \(to sacrifice\)", re.I)
CARD = 3                        # mana that a card is worth beside its own cost


def price(ctx: Any, p: Any) -> int:
    from . import resources
    from .specialist import _commander_cost
    if p.name in ((getattr(ctx, "csi_deck", None) or ((), ()))[1] or ()) and not getattr(p, "is_token", False):
        return resources.parse(_commander_cost(ctx, p.name)).total
    mv = int((ctx.catalogue.get(p.name) or {}).get("mana_value") or 0)
    return mv if getattr(p, "is_token", False) else mv + CARD


GIVEN = "csi_price_paid"        # {spell: (turn, id)}: the permanent whose loss was weighed when the spell was chosen


def note(ctx: Any, spell: str, p: Any) -> None:
    ctx.memory.__dict__.setdefault(GIVEN, {})[spell] = (ctx.view.turn, str(p.id))


def noted(ctx: Any) -> str:
    """The id of the permanent that the spell which asks was decided for, this turn, or ''."""
    from .specialist import _ours_item
    top = next((it for it in reversed(ctx.view.stack or []) if _ours_item(ctx, it) and not it.get("ability_text")), None)
    turn, i = (ctx.memory.__dict__.get(GIVEN) or {}).get(str((top or {}).get("name")), (None, ""))
    return i if turn == ctx.view.turn else ""


def answer(spec: Any, ctx: Context) -> list[Recommendation]:
    if ctx.kind != "target" or not ASKS.match(ctx.req.message or ""):
        return []
    mine = {str(p.id): p for p in ctx.view.me.battlefield}
    asks = [(c, mine.get(str(choice_key(c)))) for c in ctx.choices or []]
    if len(asks) < 2 or any(p is None for _c, p in asks):
        return []
    for c, p in asks:
        if str(p.id) == noted(ctx):
            return [spec.rec({"choice": choice_key(c)}, 60.0, f"sacrifice {p.name}: the spell was cast for the loss of this one", csi_level=4)]
    c, p = min(asks, key=lambda x: (price(ctx, x[1]), str(x[1].name), str(x[1].id)))
    return [spec.rec({"choice": choice_key(c)}, 60.0, f"sacrifice {p.name}: {price(ctx, p)} mana has it back, no other creature costs less", csi_level=4)]


__all__ = ["answer", "note", "noted", "price"]
