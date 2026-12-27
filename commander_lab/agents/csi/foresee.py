"""What we would do next, asked of the pilot itself: a ritual goes out for a card, and the card is then judged by vetoes that the ritual's own choice never saw.

"It could be paid" was the question asked of a ritual's use (validate.idle_mana), and Dark Ritual "enables Wheel of Fortune" was cast twice in round 23 for a
card that the next prompt refused (F-091: ia-fresh-03 s2 rows 118 and 120, the Wheel gives the opponents more than us; gf-fresh-24 s0 rows 10 and 12,
Hashaton's own rule against Cursed Totem). ``unused`` puts the board after the ritual to a copy of this pilot, with all its vetoes, and says so when it passes.
The board holds what we see now and nothing else: the ritual resolved, what paid for it tapped, its mana floating."""
from __future__ import annotations

import copy
import re
from collections import Counter
from types import SimpleNamespace
from typing import Any

from ..generalist.core import choice_key

GHOST = "csi_ghost"
ADDS = re.compile(r"^add ((?:\{[WUBRGC]\})+)(?:\.|, then add (\{[WUBRGC]\}) for each card named ([^.]+?) in each graveyard)", re.I)
THRESHOLD = re.compile(r"^threshold\W.*?add ((?:\{[WUBRGC]\})+) instead if seven or more cards are in your graveyard", re.I)
GIVES_UP = re.compile(r"as an additional cost to cast this spell, sacrifice a creature", re.I)


def brings(ctx: Any, name: str) -> tuple[list[str], bool]:
    """(the mana this instant or sorcery adds now, by its text; whether a creature of ours goes for it); ([], False) for any other card."""
    from . import payment
    card = payment._card(ctx, name)
    if not {"Instant", "Sorcery"} & set(card.get("types") or ()):
        return [], False
    lines = [re.sub(r"<[^>]+>", "", x).replace("&mdash;", "-").strip() for r in card.get("rules") or [] for x in re.split(r"<br>|\n", str(r))]
    got: list[str] = []
    for x in lines:
        if (m := ADDS.match(x)) and not got:
            named = lambda g: str(g.get("name") if isinstance(g, dict) else getattr(g, "name", g))
            more = sum(named(g) == m[3] for pl in (ctx.view.me, *ctx.view.opponents) for g in pl.graveyard or []) if m[2] else 0
            got = re.findall(r"[WUBRGC]", m[1].upper()) + re.findall(r"[WUBRGC]", (m[2] or "").upper()) * more
        elif (m := THRESHOLD.match(x)) and len(ctx.view.me.graveyard or []) >= 7:
            got = re.findall(r"[WUBRGC]", m[1].upper())
    return got, any(GIVES_UP.search(x) for x in lines)


def _light(ctx: Any, req: Any) -> Any:
    from ..generalist.view import build_view
    return SimpleNamespace(req=req, view=build_view(req, ctx.catalogue), catalogue=ctx.catalogue, memory=ctx.memory, p=ctx.p, cedh=getattr(ctx, "cedh", None), choices=[])


def after(ctx: Any, c: dict[str, Any]) -> Any:
    """The next question of the engine once this ritual of our hand has resolved, or None where we cannot say how it is paid."""
    from . import ledger, payment, resources
    name, cid = str(c.get("name")), str(c.get("id"))
    made, creature = brings(ctx, name)
    cost = str(c.get("mana_cost") or payment._card(ctx, name).get("mana_cost") or "")
    if not made or c.get("action") != "cast" or "{X}" in cost.upper():
        return None
    given = ledger.pay(ctx, ledger.Request(name, cost, serves=ledger.serves(ctx, name)))
    legal, pool = payment.legal_sources(ctx, payment._card(ctx, name), resources.read(ctx, exclude=[name], hand=True)), payment.spell_pool(ctx)
    named = {e.partition(":")[0] for e in (given.plan or "").split(",") if e}
    p = (resources.pay(cost, [s for s in legal if s.id in named], pool) if named else None) or resources.pay(cost, legal, pool)
    if p is None:
        return None
    req = copy.deepcopy(ctx.req)
    me = next((q for q in (req.observation or {}).get("board") or [] if q.get("is_you")), None)
    if me is None or not any(str(h.get("id")) == cid for h in me.get("hand") or []):
        return None
    spent = {s.id: s for s, _colour in p.taps}
    ritual = next(h for h in me["hand"] if str(h.get("id")) == cid)
    me["hand"] = [h for h in me["hand"] if str(h.get("id")) != cid and str(h.get("id")) not in spent]
    me["hand_size"] = len(me["hand"])
    me["graveyard"] = [*(me.get("graveyard") or []), ritual]
    me["battlefield"] = [dict(q, tapped=True) if str(q.get("id")) in spent else q for q in me["battlefield"] if not (str(q.get("id")) in spent and spent[str(q.get("id"))].sac)]
    if me.get("life") is not None:
        me["life"] -= sum(s.life for s in spent.values())
    if creature:                                    # the one missed least by its price; a commander is in the command zone again
        bodies = [q for q in me["battlefield"] if "Creature" in (q.get("types") or payment._card(ctx, str(q.get("name"))).get("types") or [])]
        if not bodies:
            return None
        gone = min(bodies, key=lambda q: (float(payment._card(ctx, str(q.get("name"))).get("mana_value") or 0), str(q.get("name"))))
        me["battlefield"] = [q for q in me["battlefield"] if q is not gone]
        if gone.get("name") not in (me.get("commanders") or []):
            me["graveyard"].append(gone)
    floats = +Counter(p.left) + Counter(made)
    me["mana_pool"] = dict(floats)
    # what the engine will list: the cards it lists now that are still payable, and those of our hand that the new mana pays for
    light = _light(ctx, req)
    have, floating = resources.read(light, hand=True), resources.floating(light)
    listed, offers = {str(x.get("id")) for x in ctx.choices}, []

    def pays(n: str, k: str) -> bool:
        return resources.pay(k, [s for s in payment.legal_sources(light, payment._card(ctx, n), have) if s.name != n], floating) is not None
    for x in ctx.choices:
        if str(x.get("id")) == cid or x.get("action") == "cast" and str(x.get("mana_cost") or "") and "{X}" not in str(x["mana_cost"]).upper() and not pays(str(x.get("name")), str(x["mana_cost"])) \
                and not ledger._other_price(ctx, str(x.get("name"))):
            continue
        offers.append({k: v for k, v in x.items() if k != "index"})
    for h in me["hand"]:
        card = payment._card(ctx, str(h.get("name")))
        k = str(h.get("mana_cost") or card.get("mana_cost") or "")
        if str(h.get("id")) not in listed and k and "Land" not in (card.get("types") or []) and pays(str(h.get("name")), k.upper().replace("{X}", "")):
            offers.append({"mana_cost": k, "name": str(h.get("name")), "action": "cast", "id": str(h.get("id"))})
    req.legal.choices = [dict(x, index=i) for i, x in enumerate(offers)]
    req.seq += 1
    return req


def ghost(player: Any) -> Any:
    """This pilot as it stands, to be asked once: what it remembers is its own, the card catalogue and the settings are shared."""
    shared = [player.catalogue, player.config, player.points if getattr(player, "points", None) is not None else player.config]
    memo = {id(x): x for x in shared if x is not None}
    twin = copy.deepcopy(player, memo)
    twin.points = None
    twin.memory.__dict__[GHOST] = True
    return twin


def unused(player: Any, ctx: Any, c: dict[str, Any]) -> str:
    """Why the mana of this ritual would find no use: with it floating and what is castable then listed, this same pilot passes. "" where it plays on,
    or where the board after it cannot be told."""
    if ctx.memory.__dict__.get(GHOST) or ctx.kind != "priority" or ctx.view.stack:
        return ""
    req = after(ctx, c)
    if req is None:
        return ""
    from . import work
    was = dict(work.NOW.__dict__)
    try:
        said = ghost(player).decide(req)
    finally:
        work.NOW.__dict__.update(was)
    pick = str(said.params.get("choice"))
    return "" if pick != "no" else f"{c.get('name')}: with its mana floating nothing is cast"


__all__ = ["after", "ghost", "unused"]
