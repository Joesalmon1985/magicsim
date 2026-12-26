"""A turn's mana spent well: rules round 22's games asked for, each called from the page whose decision it is.

* what the hand would lose is played first: a land before the wheel that discards it (``before_the_wheel``, turn_order.better);
* a creature is cast for its mana cost, not for its dearer Dash, unless its haste brings something now (``dearer_way``, payment.alternative_cost);
* a main phase is not passed with mana left for a card that helps only from the battlefield (``before_passing``, validate.settle).
"""
from __future__ import annotations

import re
from typing import Any

from ..generalist.core import choice_key

LOSES_HAND = re.compile(r"\b(?:each player|you)\b[^.]*\b(?:discards?|shuffles?|exiles?) (?:their|your) hands?\b", re.I)
PERMANENTS = frozenset({"Artifact", "Creature", "Enchantment", "Planeswalker"})


def _card(ctx: Any, name: str) -> dict:
    return (ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}


def _rules(ctx: Any, name: str) -> list[str]:
    return [re.sub(r"<[^>]+>", " ", str(r)).strip() for r in _card(ctx, name).get("rules") or []]


def _types(ctx: Any, name: str) -> set[str]:
    return set(_card(ctx, name).get("types") or [])


def before_the_wheel(ctx: Any, c: dict, recs: list) -> dict | None:
    """What costs no mana and would go with the hand that this spell takes: the land drop, then a permanent for {0} that somebody wants (F-250, tr-r22
    ia-seen-12 s3 row 63: Windfall with Steam Vents and Phyrexian Tower in hand and no land played)."""
    if not any(LOSES_HAND.search(r) for r in _rules(ctx, str(c.get("name")))):
        return None
    held = {str(h.id) for h in ctx.view.hand}

    def rated(x: dict) -> float:
        mine = [float(r.score) for r in recs if str(r.action.get("choice")) == str(choice_key(x))]
        return -1.0 if min(mine, default=0.0) < 0 else max(mine, default=0.0)
    lands = [x for x in ctx.choices or [] if x.get("action") == "land" and str(choice_key(x)) in held and rated(x) >= 0]
    free = [x for x in ctx.choices or [] if x.get("action") == "cast" and x is not c and str(choice_key(x)) in held and rated(x) > 0
            and str(_card(ctx, str(x.get("name"))).get("mana_cost") or "") in ("", "{0}") and PERMANENTS & _types(ctx, str(x.get("name")))]
    return max(lands or free, key=rated, default=None)


DASH = re.compile(r"^\W*dash\b", re.I)
OWN_RULE = "Thrasios, Triton Hero"          # RogThras counts its creatures and asks its lines (rogthras.budget_prompt)


def dearer_way(ctx: Any, name: str, text: str, base: Any, dear: Any, srcs: list, pool: Any) -> str:
    """Why a creature is cast for its mana cost ``base`` though its Dash (``text``, for ``dear``) can be paid as well; '' where the haste brings something. It goes
    back to the hand and asks for its price again every turn, so it has to get through to an opponent now, with mana that nothing else of ours needs (F-269,
    tr-r22 ia-fresh-09 s1 row 48: Ragavan was dashed as a "free alternative")."""
    from . import combat, payment, resources
    from ..generalist.view import build_perm
    v, card = ctx.view, _card(ctx, name)
    if ctx.p("csi_goldfish", 0) or not DASH.match(text) or not card or OWN_RULE in ((getattr(ctx, "csi_deck", None) or (0, ()))[1] or ()):
        return ""
    why = f"{name} stays in play for its mana cost"
    if not v.my_turn or str(v.step or "").upper() != "PRECOMBAT_MAIN":
        return f"{why}: no combat of ours follows"
    him = build_perm({"id": "~cast", "name": name, "tapped": False, "types": card.get("types") or [], "rules": card.get("rules") or [],
                      "power": card.get("power"), "toughness": card.get("toughness")}, v.me.name, ctx.catalogue, [])
    safe = combat.shielded(ctx)
    if not any(combat.through([him], combat.blockers_of(o)) for o in v.opponents if getattr(o, "alive", True) and o.name not in safe):
        return f"{why}: every opponent can block it"
    for other, cost in payment.wanted(ctx, name):
        if resources.pay(cost, srcs, pool, keep=[base]) is not None and resources.pay(cost, srcs, pool, keep=[dear]) is None:
            return f"{why}: {other.get('name')} needs the mana that Dash takes"
    return ""


HELD = re.compile(r"interaction held for a dangerous stack object", re.I)
FLASH = re.compile(r"^flash\b(?! ?back)|\bhas flash\b", re.I)
FETCHES = re.compile(r"\bfetch .+?: mana creature", re.I)
SMALL_X = re.compile(r"\bX would be \d+, the target needs\b", re.I)
FEW_LANDS = 3


def _beside_answers(ctx: Any, cost: str) -> bool:
    """Our mana pays for this, and every answer in hand that it pays for now is still paid for."""
    from . import reserve, resources
    have, pool = resources.read(ctx, hand=True, relic=True), resources.floating(ctx)
    return resources.pay(cost, have, pool) is not None and all(
        resources.pay(cost, have, pool, keep=[k]) is not None for _n, k in reserve.held_answers(ctx) if resources.pay(k, have, None) is not None)


def before_passing(player: Any, ctx: Any, recs: list) -> tuple[dict, str] | None:
    """What a main phase of ours that would be passed still has mana for, with the reason, the answers in hand paid for as before:

    * a permanent without flash that is "held" as an answer: it helps from the battlefield only (F-245, tr-r22 ia-fresh-05 s1 row 122: Spellskite in hand and
      four lands untapped, once the set-up was countered);
    * a search that finds a creature for mana, small as its X is, while our lands are few and none is in hand (F-208, tr-r22 ia-seen-02 s3: five rounds on two
      lands with Nature's Rhythm in hand, kept for a dearer creature, and Dryad Arbor in the library)."""
    v = ctx.view
    if player.goldfish or not v.my_turn or not v.is_main_phase or v.stack:
        return None
    held = {str(h.id) for h in v.hand}
    few = sum(p.is_land for p in v.me.battlefield) <= FEW_LANDS and not any(h.is_land for h in v.hand)
    for c in ctx.choices or []:
        name, key = str(c.get("name")), str(choice_key(c))
        cost = str(_card(ctx, name).get("mana_cost") or "")
        if c.get("action") != "cast" or key not in held or not cost:
            continue
        voices = [r for r in recs if str(r.action.get("choice")) == key]
        against = [str(r.reason) for r in voices if r.score < 0]
        if "{X}" not in cost and PERMANENTS & _types(ctx, name) and against and all(HELD.search(x) for x in against) and \
                not any(FLASH.search(r) for r in _rules(ctx, name)):
            why = f"{name} answers nothing from the hand: it is cast with the mana this turn leaves"
        elif few and any(r.score > 0 and FETCHES.search(str(r.reason)) for r in voices) and all(SMALL_X.search(x) for x in against):
            why = f"{name} finds mana now: few lands, none in hand"
        else:
            continue
        if _beside_answers(ctx, cost):
            return c, why
    return None


__all__ = ["before_passing", "before_the_wheel", "dearer_way"]
