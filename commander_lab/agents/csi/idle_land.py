"""A land that enters tapped unless we pay life, when nothing of ours could use its mana before it untaps.

tr-r22 gf-fresh-03 row 25: Watery Grave took 2 life in a turn in which two lands paid for nothing in hand, one turn before Necropotence turned life
into cards. Whatever is in doubt (an ability with a cost, a cheaper way to cast a card, a land still to play) keeps the land untapped."""
from __future__ import annotations

import re
from typing import Any

ASK = re.compile(r"pay \d+ life\? \(otherwise (.+?) becomes? tapped", re.I)
# a card with another price than its mana cost, or that is worth mana itself
OTHER_PRICE = re.compile(r"\b(?:evoke|dash|cycling|channel|transmute|convoke|affinity|improvise|delve|foretell|flashback|escape|kicker|blitz|warp|plot|miracle|"
                         r"disguise|morph|ninjutsu|suspend|overload|impending|offspring|harmonize)\b|costs? .{0,40}less|\bcycling\b", re.I)
# an activated ability of a permanent that asks for mana
ABILITY = re.compile(r"^(?:equip|level up|crew|fortify)\b|^[^\"]*\{(?:\d+|[WUBRGCXS]|[WUBRG2]/[WUBRGP])\}[^:\"]*:", re.I)
MORE = re.compile(r"whenever you tap|if you tap|tap .{0,40}for mana.{0,40}(?:add|instead)", re.I)


def _price(h: Any, cat: Any) -> int:
    e = (cat.get(h.name) if cat is not None else None) or h.card or {}
    return int(e.get("mana_value") or 0)


def useless(ctx: Any) -> bool:
    """No card of ours costs as little as all the mana there would be, and no ability asks for mana."""
    v, cat = ctx.view, ctx.catalogue
    from . import resources
    if any(str(it.get("owner") or v.me.name) != v.me.name for it in v.stack or []) or (v.my_turn and v.land_drops_used == 0 and any(h.is_land for h in v.hand)):
        return False
    made: dict = {}
    for x in resources.read(ctx, hand=True):
        made[x.group or x.id or x.name] = max(made.get(x.group or x.id or x.name, 0), len(x.units))
    have = 1 + sum(resources.floating(ctx).values()) + sum(made.values())
    for p in v.me.battlefield:
        rules = [str(r) for r in p.rules or []]
        if any(MORE.search(r) for r in rules) or any(ABILITY.search(r) and "add {" not in r.lower() for r in rules):
            return False
    commanders = [n for n in v.me.commanders or [] if all(p.name != n for p in v.me.battlefield)]
    if any(int(((cat.get(n) if cat is not None else None) or {}).get("mana_value") or 0) <= have for n in commanders):
        return False
    if any(OTHER_PRICE.search(" ".join(map(str, g.get("rules") or []))) for g in v.me.graveyard if isinstance(g, dict)):
        return False
    for h in v.hand:
        if h.is_land:
            if any(ABILITY.search(str(r)) or OTHER_PRICE.search(str(r)) for r in h.rules or []):
                return False
            continue
        text = " ".join(map(str, h.rules or []))
        cost = _price(h, cat)
        if OTHER_PRICE.search(text) or 0 < cost <= have or cost == 0 and re.search(r"\badd\b", text, re.I):
            return False
    return True


def prompt(spec: Any, ctx: Any) -> list:
    m = ASK.match(str(ctx.req.message or ""))
    if ctx.req.legal.response_type != "boolean" or m is None:
        return []
    try:
        idle = useless(ctx)
    except Exception as e:  # noqa: BLE001 - a reading never costs a decision
        ctx.memory.unsupported[f"idle_land_error:{type(e).__name__}"] += 1
        return []
    if not idle:
        return []
    why = f"{m[1]} may enter tapped: nothing of ours could use its mana before it untaps"
    return [spec.rec({"choice": "yes"}, -1000.0, why, csi_level=1), spec.rec({"choice": "no"}, 450.0, why, csi_level=1)]


__all__ = ["prompt", "useless"]
