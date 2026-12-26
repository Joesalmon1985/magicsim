"""Harm we are sure to take before we act again: where it would take our last life, what prevents it is paid before any plan for the mana.

tr-v9 ia-fresh-18 s0 row 295: at 1 life with Mana Vault tapped, the {4} that untaps it was weighed against the turn's development and declined, with five
painless sources untapped, and in the draw step the Vault dealt its damage. ``answer`` is asked before every other opinion on such a question.

The bridge pays an ability's question by itself, with the permanents in the order they came into play: Ancient Tomb first, which kills us as surely. A plan
for a payment goes only with an action at priority, and it is kept while we pass. So with the question still on the stack one painless source is tapped,
and the rest of the painless payment goes with it as the plan (``float_first``).
"""

from __future__ import annotations

import re
from typing import Any

ASKED = re.compile(r"\bpay ((?:\{[^{}]+\})+)[^?]*?\bto untap ([^?(]+?) ?\?", re.I)
OFFER = re.compile(r"\bupkeep, you may pay ((?:\{[^{}]+\})+)\. if you do, untap", re.I)
SOON = re.compile(r"at the beginning of your draw step, (if \{this\} is tapped, )?(?:it|\{this\}) deals (\d+) damage to you|"
                  r"at the beginning of your draw step, (if \{this\} is tapped, )?you lose (\d+) life", re.I)
NOW = re.compile(r"\byou lose (\d+) life\b(?! (?:for|unless|or))|\bdeals (\d+) damage to you\b(?! (?:for|unless|or))", re.I)
MEM = "csi_harm_float"


def _of(p: Any) -> tuple[int, bool]:
    """(what this permanent of ours takes in our draw step, whether only while it is tapped)."""
    for r in p.rules or ():
        if m := SOON.search(str(r)):
            return int(m[2] or m[4]), bool(m[1] or m[3])
    return 0, False


def fatal(ctx: Any, name: str) -> Any:
    """Our tapped permanent of this name whose harm in the draw step to come, with all else that is sure to come by then, takes our life, while
    without it we live. None: there is none."""
    v = ctx.view
    life = int(getattr(v.me, "life", 0) or 0)
    if not v.my_turn or v.step != "UPKEEP" or life <= 0:
        return None
    due = {str(p.id): n for p in v.me.battlefield for n, tapped in (_of(p),) if n and (p.tapped or not tapped)}
    total = sum(due.values())
    for it in v.stack or []:
        if str(it.get("controller") or it.get("owner") or "") == v.me.name and not SOON.search(t := str(it.get("ability_text") or "")):
            total += sum(int(m[1] or m[2]) for m in [NOW.search(t)] if m and "you may" not in t.lower())
    one = next((p for p in v.me.battlefield if p.name == name and p.tapped and _of(p)[1]), None)
    return one if one is not None and total >= life > total - due[str(one.id)] else None


def _painless(ctx: Any, price: str, without: tuple = ()) -> Any:
    from . import resources
    return resources.pay(price, [s for s in resources.read(ctx) if not s.spend and s.id not in without], resources.floating(ctx), life=int(ctx.view.me.life), floor=0)


def answer(spec: Any, ctx: Any) -> list:
    """'Pay {4} to untap Mana Vault?' where its damage would kill us: yes, if some payment leaves us a life."""
    m = ASKED.search(re.sub(r"<[^>]+>", "", str(ctx.req.message or ""))) if ctx.kind == "ask" else None
    if m is None or (p := fatal(ctx, m[2].strip())) is None or _painless(ctx, m[1]) is None:
        return []
    return [spec.rec({"choice": "yes"}, 1000.0, f"{p.name} stays tapped otherwise, and its {_of(p)[0]} damage in the draw step takes our last life", csi_level=1)]


def float_first(spec: Any, ctx: Any) -> list:
    """The payment for that question, sent while it is still on the stack; only where the bridge's own could take our life."""
    from . import payment, resources
    v = ctx.view
    if ctx.kind != "priority" or not v.stack or v.step != "UPKEEP":
        return []
    top = v.stack[-1]
    m = OFFER.search(str(top.get("ability_text") or ""))
    if m is None or (p := fatal(ctx, str(top.get("name")))) is None:
        return []
    mark = (v.turn, str(top.get("id") or top.get("name")))
    held = [spec.rec({"choice": "no"}, 1000.0, f"the payment that untaps {p.name} is under way", csi_level=1)]
    if ctx.memory.__dict__.get(MEM) == mark:
        return held
    least: dict[str, int] = {}
    for s in resources.read(ctx):
        least[s.id] = min(least.get(s.id, s.life), s.life)
    if sum(least.values()) < int(v.me.life):
        return []                                               # whatever is tapped, we live: the engine takes a painless ability where there is one
    paid = _painless(ctx, m[1])
    plan = payment._written(ctx, paid) if paid is not None and paid.explicit and not paid.order else None
    taps = [e for e in (plan or "").split(",") if e and e not in resources.WORD_COLOUR]
    # one that makes a single kind of mana needs no question of its own
    lone = [s for s in resources.read(ctx) if s.entry in taps and ":" not in s.entry and s.amount == 1 and len(s.colours) == 1 and not s.prompt and
            sum(o.id == s.id for o in resources.read(ctx)) == 1]
    if not lone or len(taps) < 2:
        return []
    ctx.memory.__dict__[MEM] = mark
    word = {c: w for w, c in resources.WORD_COLOUR.items()}[next(iter(lone[0].colours))]
    rest = [e for e in plan.split(",") if e != lone[0].entry] + [word]
    ctx.memory.__dict__["csi_ordered_plan"] = ",".join(rest)
    return [spec.rec({"choice": f"mana:{lone[0].id}", "mana_plan": ",".join(rest)}, 1000.0,
                     f"{p.name} is untapped with the sources that cost no life, before its damage takes our last", csi_level=1)]


__all__ = ["answer", "fatal", "float_first"]
