"""A search with few lands in play and none in hand takes a land (F-303, F-386).

Two questions that were asked of the plan alone, which counts cards of a line and not the turns without a land. ``play``: a search that puts any card into our hand
is cast for the land that pays for a card we hold, this turn, where nothing as dear is payable without it (tr-r24 gf-fresh-12 s0 row 23: Gamble for Ancient
Tomb, then Rhystic Study; ia-seen-12 s2 row 51: the same for Wheel of Fortune; both turns passed). ``instead``: a search under way whose best card leaves us with a
single mana a turn and no land in hand takes the land (tr-r24 ia-fresh-09 s3 row 38: Thassa's Oracle beside one Underground Sea, and the seat never acted again)."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import replace
from typing import Any

ANY_CARD = re.compile(r"\bsearch your library for a card, put (?:it|that card) into your hand", re.I)
OTHERS = 3                      # cards beside the search: one of them may be discarded at random
LEVEL = 5


def _lands(ctx: Any, names: Any) -> list[str]:
    from .turn_order import _types, enters_tapped
    return [n for n in dict.fromkeys(names) if "Land" in _types(ctx, n) and not enters_tapped(ctx, n)]


def play(spec: Any, ctx: Any) -> list:
    from ..generalist.core import choice_key
    from . import bound, burst, card_worth, land_before, ledger
    from .bf_mana import goes
    from .model import source_for_permanent
    from .turn_order import _card, _price, _rules, with_land
    from .win_search import read_hate
    v = ctx.view
    if ctx.kind != "priority" or not v.my_turn or not v.is_main_phase or v.stack or v.land_drops_used or getattr(ctx, "catalogue", None) is None \
            or any(h.is_land for h in v.hand) or len(v.hand) <= OTHERS or any(c.get("action") == "land" for c in ctx.choices or []):
        return []
    offers = {str(c.get("name")): c for c in ctx.choices or [] if c.get("action") == "cast" and "as an additional cost" not in " ".join(map(str, _rules(ctx, str(c.get("name"))))).lower()
              and any(ANY_CARD.search(re.sub(r"<[^>]+>", "", str(r))) for r in _rules(ctx, str(c.get("name"))))}
    hate = read_hate(v)
    if not offers or hate.per_spell or min(hate.spells_left, hate.noncreature_left) < 2:
        return []
    state, uses = ledger.mana_of(ctx), burst._uses(ctx)
    now = max((_card(ctx, n).get("mana_value") or 0 for n, k in uses if ledger.can_pay(state, k, n)), default=0)
    uses = [(n, k) for n, k in uses if (_card(ctx, n).get("mana_value") or 0) > now]        # dearer than all that is payable without it
    lands = _lands(ctx, card_worth.planner_of(ctx).library)
    best = None
    for name, c in offers.items():
        cost = _price(ctx, name)
        for gone, floats in land_before._ways(ctx, cost, _card(ctx, name), list(state.sources), Counter(dict(state.pool))):
            for land in lands:
                left = replace(state, sources=tuple(s for s in with_land(ctx, land) if s.key not in gone), pool=tuple(sorted((+floats).items())))
                for n, k in uses:
                    if n != name and ledger.can_pay(left, k, n):
                        src = source_for_permanent(land, None, "", ctx.catalogue)
                        key = (_card(ctx, n).get("mana_value") or 0, src.amount if src is not None else 0, not goes(land, ctx.catalogue), len(src.colours) if src is not None else 0, land)
                        if best is None or key > best[0]:
                            best = key, c, land, n
    if best is None:
        return []
    _key, c, land, n = best
    return [spec.rec({"choice": choice_key(c)}, 30.0, f"{c.get('name')} for {land}: no land in hand, and it pays for {n} this turn", csi_level=LEVEL,
                     aim=bound.Aim((land,), bound.CARD, "land_search"))]


def instead(after: dict[str, Any], best: str, catalogue: Any) -> str | None:
    """The land to take in place of ``best``; ``after``: the position each card found leaves."""
    from .bf_mana import SHORT, kinds, lasting, makes
    from .model import card_types, source_for_permanent
    s = after.get(best)
    if s is None or "Land" in card_types(best, catalogue) or any("Land" in card_types(h, catalogue) for h in s.hand if h != best) or makes(s, catalogue) >= SHORT:
        return None
    lands = [n for n in kinds(after, catalogue) if "Land" in card_types(n, catalogue)]
    # the one that makes most, unless nothing of ours makes a colour yet
    coloured = any(set(x.colours) - {"C"} for x in lasting(s))

    def worth(n: str) -> tuple:
        src = source_for_permanent(n, None, "", catalogue)
        tint = len(set(src.colours) - {"C"}) if src is not None else 1
        return (src.amount if src is not None else 1, tint, n) if coloured else (tint, 0, n)
    most = max(lands, key=worth, default=None)
    return most if most is not None and makes(after[most], catalogue) > makes(s, catalogue) else None


__all__ = ["instead", "play"]
