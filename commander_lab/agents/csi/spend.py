"""A turn's mana spent well: rules round 22's games asked for, each called from the page whose decision it is.

* what the hand would lose is played first: a land or a ritual before the wheel that discards it (``before_the_wheel``, turn_order.better);
* a creature is cast for its mana cost, not for its dearer Dash, unless its haste brings something now (``dearer_way``, payment.alternative_cost);
* a card that is not ours takes a permanent of ours only for a plan of ours, and one that searches for a card of mana value X or less waits
  while the mana reaches no such card (``borrowed``, specialist.evaluate).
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
    return max(lands or free, key=rated, default=None) or _ritual_first(ctx, c, [
        x for x in ctx.choices or [] if str(choice_key(x)) in held and not any(r.score <= VETO for r in recs if str(r.action.get("choice")) == str(choice_key(x)))])


def _ritual_first(ctx: Any, wheel: dict, held: list) -> dict | None:
    """The ritual that would be thrown away with the hand: cast before it, where the new hand is still paid and more mana is left for its cards than without the
    ritual. A creature it takes must be worth less than that (tr-r23 gf-fresh-16 s2 row 53: Culling the Weak with Rograkh in play went to the graveyard
    under Windfall). For the decks of the card model that know their creatures (turbo.py)."""
    from .knowledge import knowledge
    from .model import Act, apply, card_cost, pay
    from .turbo import entry
    s, cat = getattr(getattr(ctx, "csi", None), "state", None), ctx.catalogue
    if s is None or not s.kit or not ctx.view.my_turn or ctx.view.stack:
        return None

    def left(x: Any) -> int:
        paid = pay(x, card_cost(str(wheel.get("name")), cat)) if x is not None else None
        return -1 if paid is None else sum(y.amount for y in paid.sources) + sum(n for _k, n in paid.pool)
    now, best = left(s), None
    for x in held:
        name = str(x.get("name"))
        k = entry(name) or knowledge(name)
        if x.get("action") != "cast" or k is None or not k.fx.startswith("ritual") or (t := apply(s, Act("cast", name), cat)) is None or t.won:
            continue
        gone = max((int(_card(ctx, b).get("mana_value") or 0) for b in set(s.bodies) - set(t.bodies)), default=0)
        more = left(t) - now - gone
        if left(t) >= 0 and now >= 0 and more > 0 and (best is None or more > best[0]):
            best = (more, x)
    return best[1] if best else None


VETO = -100.0                               # a card adviser's "no follow-up this turn" is less: the new hand is the follow-up
DASH = re.compile(r"^\W*(?:cast with )?dash\b", re.I)
OWN_RULE = "Thrasios, Triton Hero"          # RogThras counts its creatures and asks its lines (rogthras.budget_prompt)
HIT = re.compile(r"\bdeals combat damage to a player\b[^.]*\bcreate a Treasure\b", re.I)
PLANNED = 5                                 # the level a deck planner's own steps go out at, or a better one (arbiter.py)


def dearer_way(ctx: Any, name: str, text: str, base: Any, dear: Any, srcs: list, pool: Any) -> str:
    """Why a creature is cast for its mana cost ``base`` though its Dash (``text``, for ``dear``) can be paid as well; '' where the haste brings something. A dashed
    creature is back in the hand at the end of the turn and asks for its price again (F-269, tr-r22 ia-fresh-15 s2 rows 74 and 123: Sisay's plan for the next two
    turns began with Ragavan in play, he was dashed as a "free alternative", and two turns later the plan began with him still).

    A step of a planner's was cast for the price it counted, to stay. Any other cast is dashed only where the creature gets through to an opponent in this turn's
    combat, with mana that nothing else of ours needs; the Treasure its hit makes is mana for the rest of the turn."""
    from . import combat, intent, payment, resources
    from ..generalist.view import build_perm
    v, card = ctx.view, _card(ctx, name)
    if not DASH.match(text) or not card or OWN_RULE in ((getattr(ctx, "csi_deck", None) or (0, ()))[1] or ()):
        return ""
    why = f"{name} stays in play for its mana cost"
    i = intent.of(ctx)
    if i is not None and i.card == name and i.by == "csi" and i.level <= PLANNED:
        return f"{why}: the plan it was cast for goes on with it"
    if ctx.p("csi_goldfish", 0):
        return ""
    if not v.my_turn or str(v.step or "").upper() != "PRECOMBAT_MAIN":
        return f"{why}: no combat of ours follows"
    him = build_perm({"id": "~cast", "name": name, "tapped": False, "types": card.get("types") or [], "rules": card.get("rules") or [],
                      "power": card.get("power"), "toughness": card.get("toughness")}, v.me.name, ctx.catalogue, [])
    safe = combat.shielded(ctx)
    if not any(combat.through([him], combat.blockers_of(o)) for o in v.opponents if getattr(o, "alive", True) and o.name not in safe):
        return f"{why}: every opponent can block it"
    hit = [resources.Source(id="~hit", name="Treasure Token", entry="~hit", units=(frozenset("WUBRG"),), group="~hit", sac=True)] if any(HIT.search(r) for r in _rules(ctx, name)) else []
    for other, cost in payment.wanted(ctx, name):
        if resources.pay(cost, srcs, pool, keep=[base]) is not None and \
                resources.pay(cost, srcs + hit, pool, keep=[dear]) is None:
            return f"{why}: {other.get('name')} needs the mana that Dash takes"
    return ""


GIVES_UP = re.compile(r"(?:^|cost to cast this spell, |[.,] )sacrifice (?:an?|two|three) (?!\{this\})", re.I)


def _finds_none(ctx: Any, name: str) -> str:
    """This spell searches for a card of mana value X or less, and at the greatest X our mana pays we have no such card (tr-r23 ia-fresh-02 s3 rows 78 to
    82: a borrowed Finale of Devastation for X=0 out of the last two mana, and no creature of ours costs nothing)."""
    from . import capability, payment
    from .refill import unseen
    card = capability.facts(name, ctx.catalogue)
    found = [c for c in card.capabilities if c.kind == "search"]
    if not found or not all(f.x for c in found for f in c.targets):
        return ""
    # mana of any type may pay for it: its colours count as plain mana, which can only make X greater
    top = payment.most_x(ctx, name, re.sub(r"\{[WUBRG]\}", "{1}", str(_card(ctx, name).get("mana_cost") or "")))
    if top is None:
        return ""
    names = [*unseen(ctx), *(str(g.get("name")) for g in ctx.view.me.graveyard or () if isinstance(g, dict))]
    own = [capability.facts(n, ctx.catalogue) for n in dict.fromkeys(names)]
    return "" if not own or any(f.allows(c, x=top[0]) for s in found for f in s.targets for c in own) else f"{name} finds nothing of ours at X={top[0]}, all that our mana pays"


def borrowed(spec: Any, ctx: Any, recs: list) -> list:
    """Another player's spell that we may cast this turn, and that takes a permanent of ours, waits where no part of ours says what for: the general adviser casts
    whatever is offered "from an alternative zone" (tr-r22 ia-fresh-16 s0 row 286, Transmute Artifact through Mnemonic Betrayal: Lion's Eye Diamond and the
    Treasure for an artifact that costs nothing)."""
    v = ctx.view
    own = {*(h.name for h in v.hand), *(p.name for p in v.me.battlefield), *(v.me.commanders or []),
           *(str(g.get("name")) for z in (v.me.graveyard, getattr(v, "my_exile", None)) for g in z or () if isinstance(g, dict))}
    planned = {str(r.action.get("choice")) for r in recs if r.score > 0}
    out = []
    for c in ctx.choices or []:
        name = str(c.get("name"))
        if name in own or str(choice_key(c)) in planned or not any(str(t).lower().startswith("cast") for t in c.get("playable_abilities") or [c.get("action")]):
            continue
        if any(GIVES_UP.search(r) for r in _rules(ctx, name) if ":" not in r):
            out.append(spec.rec({"choice": choice_key(c)}, -150.0, f"{name} is not ours, and takes a permanent of ours for nothing we have planned", csi_level=4))
        elif why := _finds_none(ctx, name):
            out.append(spec.rec({"choice": choice_key(c)}, -150.0, why, csi_level=4))
    return out


__all__ = ["before_the_wheel", "borrowed", "dearer_way"]
