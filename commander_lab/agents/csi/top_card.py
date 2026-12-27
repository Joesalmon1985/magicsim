"""Whether a card that a tutor put on top of our library still lies there, kept right at every prompt.

The staple knowledge holds a fetch land while it does, for the shuffle would lose the card. It counts the top-of-library tutors in our
graveyard, but only when it is asked, and that is when a fetch land is offered: a tutor of the turn before then looked new, and the land
was held for a card already in our hand (Hashaton, tr-r20 ia-fresh-03 row 39 and gf-seen-01 rows 24 to 26: a turn's mana lost, and a win
with it, both times). The count is the staple's own (``scs_toptutor``); this module only keeps it up to date.
"""

from __future__ import annotations

import re
from itertools import permutations

from typing import Any

from ..generalist.core import choice_key
from ..staple.categories.common import TOP_TUTORS

MEM, SEEN = "scs_toptutor", "csi_library_seen"


def note(memory: Any, req: Any) -> None:
    mem = memory.__dict__
    me = next((p for p in (req.observation or {}).get("board") or () if p.get("is_you")), None)
    if me is None or me.get("library_size") is None:
        return
    size, last = int(me["library_size"]), mem.get(SEEN)
    names = [g.get("name") if isinstance(g, dict) else g for g in me.get("graveyard") or ()]
    n, held = sum(1 for g in names if g in TOP_TUTORS), mem.setdefault(MEM, {"count": 0, "turn": -1})
    if n > held["count"]:
        held["turn"] = req.turn
    held["count"], mem[SEEN] = n, size
    if last is not None and size < last:         # the top of the library has gone: drawn, or milled. The cast itself was asked of us, so a
        held["turn"] = -1                        # tutor that is new since the last prompt resolved before the draw, not after it


def lies(ctx: Any) -> bool:
    """The card a search of ours put on top still waits there for our next draw."""
    return ctx.memory.__dict__.get(MEM, {}).get("turn", -1) != -1


PUTS_BACK = re.compile(r"put (?:a|two|three) cards? from your hand on (?:the )?top of your library", re.I)


def cast_now(ctx: Any, most: int = 3) -> frozenset:
    """The cards in hand, worth most mana together, that this turn still pays for: a mana rock's own mana pays for those after it."""
    from collections import Counter

    from . import payment, resources, turn_order
    best: tuple = (0, frozenset())
    hand = [n for n in sorted({h.name for h in ctx.view.hand}) if not {"Land", "Instant"} & turn_order._types(ctx, n) and turn_order._card(ctx, n).get("mana_cost")]
    rocks = [n for n in hand if "Artifact" in turn_order._types(ctx, n) and turn_order.makes(ctx, n)]
    have = resources.read(ctx, hand=True, relic=True)
    for k in range(min(2, len(rocks)) + 1):
        for first in permutations(rocks, k):
            left, pool = have, payment.spell_pool(ctx)
            for n in first:
                paid = resources.pay(str(turn_order._card(ctx, n)["mana_cost"]), payment.legal_sources(ctx, turn_order._card(ctx, n), left), pool)
                if paid is None:
                    break
                used = {s.id for s, _c in paid.taps}
                left, pool = [s for s in left if s.id not in used], Counter({"C": turn_order.makes(ctx, n)})
            else:
                for n in [""] + [x for x in hand if x not in first]:
                    c = turn_order._card(ctx, n) if n else {}
                    if n and resources.pay(str(c["mana_cost"]), payment.legal_sources(ctx, c, left), pool) is None:
                        continue
                    group = frozenset((*first, n)) - {""}
                    worth = sum(float(turn_order._card(ctx, x).get("mana_value") or 0) for x in group)
                    if len(group) <= most and worth > best[0]:
                        best = (worth, group)
    return best[1]


def put_back(spec: Any, ctx: Any) -> list:
    """Cards go from our hand to the top of the library: not one that this turn's mana casts, while others are left (F-198: Brainstorm drew
    Mana Vault, which with a Treasure pays for The One Ring, and The One Ring went back: tr-r20 ia-seen-08 s2 row 211)."""
    top = (ctx.view.stack or [None])[-1]
    if top is None or top.get("ability_text") or not ctx.view.my_turn or "END" in str(ctx.view.step or "").upper() or (top.get("controller") or top.get("owner")) != ctx.view.me.name:
        return []
    if not PUTS_BACK.search(" ".join(str(r) for r in (ctx.catalogue.get(str(top.get("name"))) or {}).get("rules") or [])):
        return []
    hand = {h.name for h in ctx.view.hand}
    if not ctx.choices or any(str(c.get("name")) not in hand for c in ctx.choices):
        return []
    keep = cast_now(ctx)
    if all(str(c.get("name")) in keep for c in ctx.choices):
        return []
    return [spec.rec({"choice": choice_key(c)}, -120.0, f"{c.get('name')} stays in hand: this turn's mana casts it", csi_level=4)
            for c in ctx.choices if str(c.get("name")) in keep]
