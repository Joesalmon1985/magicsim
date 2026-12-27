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
GRAVE = re.compile(r"\b(?:flashback|escape|harmonize|disturb|unearth|embalm|eternalize|encore|scavenge|retrace|jump-start|aftermath|dredge)\b|from your graveyard", re.I)
LESS = re.compile(r"abilities .{0,60}cost .{0,40}less", re.I)
MORE = re.compile(r"whenever you tap|if you tap|tap .{0,40}for mana.{0,40}(?:add|instead)", re.I)
MORE_NONLAND = re.compile(r"^whenever you tap a nonland permanent for mana", re.I)       # Kinnan: a land's mana stays what it is


def _price(h: Any, cat: Any) -> int:
    e = (cat.get(h.name) if cat is not None else None) or h.card or {}
    return int(e.get("mana_value") or 0)


def _asked(rule: str) -> int:
    """The mana an activated ability asks for; 0, which every land pays, where the text leaves it open."""
    cost = rule.split(":")[0] if ":" in rule else rule
    parts = re.findall(r"\{([^}]+)\}", cost)
    if any("X" in p for p in parts) or not cost.lstrip().startswith("{"):
        return 0
    return sum(int(p) if p.isdigit() else 1 for p in parts if p not in ("T", "Q") and "P" not in p)


BASIC = {"Plains": "W", "Island": "U", "Swamp": "B", "Mountain": "R", "Forest": "G"}


def _makes(name: str, cat: Any) -> Any:
    """What one tap of a land card makes, as one source, a colour of our choice among its own; None where that is more than one mana or cannot be read."""
    from . import resources
    e = (cat.get(name) if cat is not None else None) or {}
    lines, colours = [str(r) for r in resources.mana_lines(e.get("rules") or ())], {BASIC[t] for t in e.get("subtypes") or () if t in BASIC}
    for r in lines:
        out = r.split(":", 1)[1].split(".")[0]
        got = re.findall(r"\{([WUBRGC])\}", out)
        if "any color" in out.lower() and "add one mana" in out.lower():
            got = list("WUBRG")
        elif not got or len(got) > 1 and " or " not in out.lower() or not r.split(":", 1)[0].strip().upper().startswith("{T}"):
            return None
        colours |= set(got)
    return resources.Source(id="~" + name, name=name, entry="~" + name, units=(frozenset(colours),), group="~" + name) if colours else None


def useless(ctx: Any, land: str = "") -> bool:
    """Nothing of ours is cast with all the mana there would be, in amount and in colour, a land still to play counted, and no ability asks for mana."""
    v, cat = ctx.view, ctx.catalogue
    from . import payment, resources
    if any(str(it.get("owner") or v.me.name) != v.me.name for it in v.stack or []):
        return False
    # the land being played is not counted as played yet, so one more may be read here than there is
    others = [h for h in v.hand if h.is_land and h.name != land] if v.my_turn and v.land_drops_used == 0 else []
    more = [_makes(h.name, cat) for h in others]
    if None in more:
        return False
    made: dict = {}
    for x in resources.read(ctx, hand=True):
        made[x.group or x.id or x.name] = max(made.get(x.group or x.id or x.name, 0), len(x.units))
    have = 1 + bool(more) + sum(resources.floating(ctx).values()) + sum(made.values())
    mine = [*resources.read(ctx, hand=True), _makes(land, cat) or resources.Source(id="~", name=land, entry="~", units=(resources.ANY | {"C"},), group="~")]

    def paid(name: str, cost: str) -> bool:
        """Its colours are there too (F-275, tr-r23 ia-seen-09 RogSi row 26: Dark Ritual beside Steam Vents and no black mana)."""
        cost = re.sub(r"\{[^{}]*/P\}", "", cost)
        legal = payment.legal_sources(ctx, payment._card(ctx, name), [s for s in mine if s.name != name])
        return any(resources.pay(cost, [*legal, *(x for x in (s,) if x is not None)], resources.floating(ctx), legendary=True) is not None for s in more or [None])
    ours = [str(r) for p in v.me.battlefield for r in p.rules or []]
    if any(LESS.search(r) for r in ours):
        return False
    rocks = {x.id for x in resources.read(ctx, hand=True) if not x.land}
    for r in ours:
        # an ability that asks for more than all of it is none (F-275, tr-v9 ia-seen-16 s2 row 116: Kinnan's own, {5}{G}{U}, beside one land)
        if MORE.search(r) and (rocks or not MORE_NONLAND.search(r)) or ABILITY.search(r) and "add {" not in r.lower() and _asked(r) <= have:
            return False
    commanders = [n for n in v.me.commanders or [] if all(p.name != n for p in v.me.battlefield)]
    if any(int(((cat.get(n) if cat is not None else None) or {}).get("mana_value") or 0) <= have and paid(n, str((cat.get(n) or {}).get("mana_cost") or "") if cat is not None else "") for n in commanders):
        return False
    if any(GRAVE.search(" ".join(map(str, g.get("rules") or []))) for g in v.me.graveyard if isinstance(g, dict)):
        return False
    for h in (h for h in v.hand if h.name != land):
        if h.is_land:
            channel = [str(r) for r in h.rules or [] if re.search(r"\bchannel\b", str(r), re.I)]
            if any(ABILITY.search(str(r)) or OTHER_PRICE.search(str(r)) for r in h.rules or [] if str(r) not in channel) or \
                    channel and resources.parse(payment.answer_cost(ctx, h.name)).total <= have:
                return False
            continue
        text = " ".join(map(str, h.rules or []))
        cost = _price(h, cat)
        if OTHER_PRICE.search(text) or 0 < cost <= have and paid(h.name, str(((cat.get(h.name) if cat is not None else None) or h.card or {}).get("mana_cost") or "")) or cost == 0 and re.search(r"\badd\b", text, re.I):
            return False
    return True


def prompt(spec: Any, ctx: Any) -> list:
    m = ASK.match(str(ctx.req.message or ""))
    if ctx.req.legal.response_type != "boolean" or m is None:
        return []
    try:
        idle = useless(ctx, m[1])
    except Exception as e:  # noqa: BLE001 - a reading never costs a decision
        ctx.memory.unsupported[f"idle_land_error:{type(e).__name__}"] += 1
        return []
    if not idle:
        return []
    why = f"{m[1]} may enter tapped: nothing of ours could use its mana before it untaps"
    return [spec.rec({"choice": "yes"}, -1000.0, why, csi_level=1), spec.rec({"choice": "no"}, 450.0, why, csi_level=1)]


__all__ = ["prompt", "useless"]
