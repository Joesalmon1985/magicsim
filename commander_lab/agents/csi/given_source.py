"""A mana source that is given up is tapped first: its mana lasts for the phase (F-151). One rule for every way it goes: its own trigger (City of Traitors, when
another land is played), asked before a running turn plan too, which passed "waiting for City of Traitors to resolve" (tr-r24 gf-seen-21 s3 row 49), and the cost
of a spell of ours that names what it gives up (Ancient Tomb for Crop Rotation, untapped: tr-r24 ia-seen-03 s1 rows 87 and 88)."""
from __future__ import annotations

import re
from collections import Counter
from typing import Any


def _tap(spec: Any, perm: Any, why: str) -> Any:
    from .win_loops import MANA_TAP
    return spec.rec({"choice": MANA_TAP + str(perm.id), "auto_tap": True}, 1000.0, f"tap {perm.name}: {why}, and its mana stays for this phase", csi_level=1)


def leaving(spec: Any, ctx: Any) -> Any | None:
    """The tap of a land that its own trigger, on top of the stack, sacrifices; None where it may cost a life that counts."""
    from . import payment, resources, turbo
    land = turbo.leaving(ctx) if ctx.kind == "priority" else None
    if land is None or int(ctx.view.me.life or 0) < payment.HEALTHY and any(s.life for s in resources.read(ctx) if s.id == str(land.id)):
        return None
    return _tap(spec, land, "it is sacrificed next")


def _given(ctx: Any) -> tuple[str, str]:
    """(the spell of ours chosen now, the id or name of what it gives up), as the line's search took it."""
    mem = ctx.memory.__dict__.get("rog_lines") or {}
    for t, by in ((mem.get("tutor") or {}, "by"), (mem.get("step") or {}, "card")):
        if t.get("give") and t.get("turn", ctx.view.turn) == ctx.view.turn:
            return str(t.get(by) or ""), str(t["give"])
    return "", ""


def cost(spec: Any, ctx: Any, recs: list) -> list:
    """Before the spell that gives up an untapped source is cast: the tap, where something of ours can use that mana afterwards."""
    from ..generalist.core import choice_key
    from . import payment, resources
    v = ctx.view
    if not v.my_turn or not v.is_main_phase or v.stack:
        return []
    best = max((r for r in recs if r.score > 0), key=lambda r: r.score, default=None)
    c = next((c for c in ctx.choices or [] if best is not None and str(choice_key(c)) == str(best.action.get("choice"))), None)
    name, give = _given(ctx)
    if c is None or c.get("action") != "cast" or c.get("name") != name:
        return []
    perm = next((p for p in v.me.battlefield if give in (str(p.id), p.name) and not p.tapped), None)
    have = resources.read(ctx, hand=True, relic=True)
    mine = [s for s in have if perm is not None and s.id == str(perm.id) and not s.sac and not s.cost.total and s.crew is None]
    if perm is not None and any(e.split(":")[0] == str(perm.id) for e in str(best.action.get("mana_plan") or "").split(",")):
        return []                                       # the line pays for the spell with it already (tests/test_rog_setup.py, fresh-07)
    if not mine or min(s.life for s in mine) and int(v.me.life or 0) < payment.HEALTHY:
        return []
    rest, pool = [s for s in have if s.id != str(perm.id)], Counter(payment.spell_pool(ctx))
    own = str(payment._card(ctx, name).get("mana_cost") or "")
    paid = resources.pay(own, rest, pool)
    if paid is None:
        return []                                       # it pays for the spell itself
    left, best_tap = [s for s in rest if s.key not in paid.used], max(mine, key=lambda s: (s.amount, -s.life))
    for card, price in payment.wanted(ctx, name):
        if resources.pay(price, [best_tap, *payment.legal_sources(ctx, card, left)], Counter(paid.left)) is not None and resources.parse(price).total:
            return [_tap(spec, perm, f"{name} gives it up next")]
    return []


SPENDS = re.compile(r"^((?:\{[0-9WUBRGC]\})+)[^:]*:")


def only_gone(spec: Any, ctx: Any) -> list:
    """No ability is activated "with spare mana" that only Lotus Petal, a Treasure or a spirit guide would pay for: that mana is not spare (F-360; tr-r24 gf-fresh-24 s0 row 33:
    Simian Spirit Guide for Vexing Bauble's card, and Wheel of Fortune on top of the library a mana short). It stands at
    the general level, so that a line of the deck which counts that mana is heard before it."""
    from ..generalist.core import choice_key
    from . import resources
    offers = [c for c in ctx.choices or [] if c.get("action") == "activate"]
    if not offers:
        return []
    have, pool = resources.read(ctx, hand=True, relic=True), resources.floating(ctx)
    mine = {str(p.id) for p in ctx.view.me.battlefield}
    last = [s for s in have if not s.sac and s.id in mine or not s.entry]
    out = []
    for c in offers if len(last) < len(have) else ():
        costs = [m[1] for t in c.get("playable_abilities") or [] if (m := SPENDS.match(str(t).strip()))]
        rows, all_ = ([s for s in x if s.id != str(c.get("id"))] for x in (last, have))
        if costs and len(costs) == len(c.get("playable_abilities") or []) and all(
                resources.pay(k, rows, pool, ability=True, creature_ability=True) is None and resources.pay(k, all_, pool, ability=True, creature_ability=True) is not None
                for k in costs):
            out.append(spec.rec({"choice": choice_key(c)}, -300.0, f"{c.get('name')}: only mana that is gone for good would pay for it", csi_level=6))
    return out


__all__ = ["cost", "leaving", "only_gone"]
