"""An X that is paid with life ("As an additional cost to cast this spell, pay X life": Toxic Deluge). The general rule for X (generalist/specialists.py,
frozen) reads every X as mana, so the board wipe was cast for X = 0 and killed nothing, in three games of round 24 (tr-r24 ia-fresh-05 s1 row 67,
ia-fresh-11 s2 row 161, ia-fresh-22 s3 row 61).

``best`` chooses X by what "all creatures get -X/-X" kills and spares: the worth of what dies as the board wipe's own rule counts it, theirs less ours, less
a little for each life, and never below the life our payments leave us (life.py; the attackers that die are no danger any more). ``play`` asks it before
the card is cast, whoever proposes that: where no X is worth a card, it is not cast. ``answer`` asks it again when the engine wants the number."""
from __future__ import annotations

import re
from types import SimpleNamespace
from typing import Any

from . import life

PAYS = re.compile(r"as an additional cost to cast (?:this spell|\{this\}), pay x life", re.I)
SHRINKS = re.compile(r"^all creatures get -x/-x\b", re.I)
LEGENDS = re.compile(r"\+1/\+1 for each colou?r among other legendary permanents you control", re.I)
A_LIFE = 0.4            # what a life is worth beside the worth of a permanent, while we stay above the floor


def _text(card: dict | None) -> list[str]:
    return [re.sub(r"<[^>]+>", "", str(r)).strip() for r in (card or {}).get("rules") or []]


def by_life(ctx: Any, name: str) -> bool:
    """``name`` shrinks every creature by an X that is paid in life."""
    cat = getattr(ctx, "catalogue", None)
    card = (cat.get(name) if cat is not None else None) or {}
    rules = _text(card)
    return "{X}" not in str(card.get("mana_cost") or "").upper() and any(PAYS.search(r) for r in rules) and any(SHRINKS.match(r) for r in rules)


def _colours(perms: list) -> set[str]:
    return {c for p in perms for c in re.findall(r"[WUBRG]", str((p.card or {}).get("mana_cost") or ""))}


def dead(x: int, battlefield: list) -> list:
    """What dies of one player's creatures: also the legend that is as big as the other legends' colours (Sisay), once those are gone."""
    gone: list = []
    while True:
        rest = [p for p in battlefield if p not in gone]
        legends = [p for p in battlefield if "Legendary" in ((p.card or {}).get("supertypes") or [])]
        more = []
        for p in rest:
            if not p.is_creature:
                continue
            big = int(p.toughness or 0)
            if any(LEGENDS.search(str(r)) for r in p.rules or []):
                big -= len(_colours([q for q in legends if q is not p])) - len(_colours([q for q in legends if q is not p and q not in gone]))
            if big <= x:
                more.append(p)
        if not more:
            return gone
        gone += more


def best(ctx: Any) -> tuple[int, float, list, list] | None:
    """(X, theirs less ours, their dead, our dead) of the X worth most, or None where our life allows none."""
    v, found = ctx.view, None
    foes = [o for o in v.opponents if getattr(o, "alive", True)]
    for x in range(1, max([int(p.toughness or 0) for o in foes for p in o.battlefield if p.is_creature], default=0) + 1):
        theirs, ours = [p for o in foes for p in dead(x, o.battlefield)], dead(x, v.me.battlefield)
        left = SimpleNamespace(me=SimpleNamespace(battlefield=[p for p in v.me.battlefield if p not in ours]),
                               opponents=[SimpleNamespace(alive=True, battlefield=[p for p in o.battlefield if p not in theirs]) for o in foes])
        floor = max(int(ctx.p("life_payment_floor", 10)), min(life.FULL, life.coming(left) + 1))
        if int(v.me.life or 0) - x < floor:
            continue
        net = sum(ctx.valuer.permanent(p, v) for p in theirs) - sum(ctx.valuer.permanent(p, v) for p in ours)
        if found is None or net - A_LIFE * x > found[1] - A_LIFE * found[0]:
            found = (x, net, theirs, ours)
    return found


def play(spec: Any, ctx: Any) -> list:
    """Refuses the cast that no X makes worth a card."""
    from ..generalist.core import choice_key
    out = []
    for c in ctx.choices or []:
        if c.get("action") not in ("cast", "activate") or not by_life(ctx, str(c.get("name") or "")):
            continue
        got = best(ctx)
        if got is None or got[1] < ctx.p("wipe_advantage_threshold", 8.0):
            why = "our life allows no X" if got is None else f"X={got[0]} kills {got[1]:.1f} more of theirs than of ours"
            out.append(spec.rec({"choice": choice_key(c)}, -1000.0, f"{c.get('name')} is not worth its card: {why}", csi_level=2, any_payment=True))
    return out


def answer(spec: Any, ctx: Any) -> list:
    """The X, when the engine asks for it."""
    m = re.search(r"\(source: (.+?)\)\s*$", ctx.req.message or "")
    if ctx.kind != "amount" or "{X}" not in (ctx.req.message or "") or m is None or not by_life(ctx, m[1]):
        return []
    got = best(ctx)
    x, why = (got[0], f"it kills {', '.join(p.name for p in got[2]) or 'nothing'}" + (f" and our {', '.join(p.name for p in got[3])}" if got[3] else "")) \
        if got is not None else (0, "our life allows no more")
    lo, hi = ctx.req.legal.min or 0, ctx.req.legal.max
    x = max(lo, x if hi is None else min(x, hi))
    return [spec.rec({"amount": int(x)}, 450.0, f"{m[1]}: X={x} paid in life: {why}", csi_level=3)]


__all__ = ["answer", "best", "by_life", "dead", "play"]
