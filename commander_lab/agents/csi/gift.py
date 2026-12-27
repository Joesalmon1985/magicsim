"""Who gets a card with us: the opponent least able to win with it (F-086).

Wishclaw Talisman goes to an opponent of our choice after its search, and Scheming Symmetry searches for an opponent as well: either way
one of them has a card of their choice more. The clock of the interaction part says from what everyone sees how far each of them is from
winning with that card; the furthest gets it, of equal ones the last to play after us, then the one with the least mana and hand. The count
of cards used before gave the Talisman to a Hashaton with Sol Ring, Mana Vault and Chrome Mox, which won with it (tr-r17 ia-seen-06
rows 50 and 57), and a tie by name gave Symmetry's card to Kinnan (tr-r17 gf-seen-06 row 9).
"""

from __future__ import annotations

import re
from typing import Any

from ..generalist.core import choice_key
from . import skips

_GOES = re.compile(r"search your library for a card.*an opponent gains control of", re.I | re.S)
_PRICE = re.compile(r"^\s*\{(\d+)\}")
SOON = 1.0                      # turns, counted from an opponent's next turn: below it they win in that turn
SAME = 0.05                     # turns: less apart than this is equal


def _means(o: Any) -> float:
    """Mana in play and cards to use it with."""
    return sum(1 for p in o.battlefield if p.is_land or "mana_production" in p.classes) + 0.5 * o.hand_size


def furthest(ctx: Any, names: Any, cost: int = 0) -> tuple[str, str] | None:
    """(the opponent among ``names`` least able to win with one card more, why). ``cost``: the mana that card asks for first."""
    opps = {o.name: o for o in ctx.view.opponents if o.name in set(names)}
    if not opps:
        return None
    part = getattr(ctx.memory.__dict__.get("csi_spec"), "interact", None)
    turns = {n: t for t, n in (part.helped(ctx, sorted(opps), cost) if part is not None else ()) if n in opps}
    if len(turns) < len(opps):
        turns = {}                              # the clock does not say of everyone: no comparison
    far = max(turns.values(), default=0.0)
    left = [n for n in opps if turns.get(n, 0.0) > far - SAME]
    last = (ctx.memory.__dict__.get(skips.MEM) or {}).get("before_us")
    who = min(left, key=lambda n: (n != last, _means(opps[n]), n) if turns else (_means(opps[n]), n != last, n))
    if not turns:
        return who, f"{who} has the least to use a card with"
    return who, f"{who} is {turns[who]:.1f} turns from a win with one card more, {', '.join(f'{n} {turns[n]:.1f}' for n in sorted(opps) if n != who)}"


def wins_first(ctx: Any) -> str:
    """The opponent least able to win with one card more, where even that one wins with it in their next turn, before ours; else ""."""
    part = getattr(ctx.memory.__dict__.get("csi_spec"), "interact", None)
    alive = [o.name for o in ctx.view.opponents if getattr(o, "alive", True)]
    got = part.helped(ctx, alive, 0) if part is not None and alive else []
    return got[0][1] if len(got) == len(alive) and got and got[0][0] < SOON else ""


def answer(spec: Any, ctx: Any) -> list:
    """The opponent our Wishclaw Talisman goes to, below whatever a plan of ours says of that prompt."""
    top = (ctx.view.stack or [None])[-1]
    if ctx.kind != "target" or not isinstance(top, dict) or (top.get("controller") or top.get("owner")) not in (None, ctx.view.me.name) \
            or not _GOES.search(text := str(top.get("ability_text") or "")):
        return []
    others = {o.name for o in ctx.view.opponents}
    named = {str(c.get("name")): c for c in ctx.choices or []}
    if not named or not set(named) <= others:
        return []                               # the card it searches for
    m = _PRICE.match(text)
    who = furthest(ctx, named, int(m[1]) if m else 0)
    return [spec.rec({"choice": choice_key(named[who[0]])}, 60.0, who[1], csi_level=5)]


__all__ = ["answer", "furthest", "wins_first"]
