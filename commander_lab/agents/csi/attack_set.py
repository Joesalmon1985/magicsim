"""An attack that wins stands ready, and an opponent acts before it: nothing of ours taps what the attack needs until it is declared.

``CsiSpecialist._lethal_hold`` and ``rogthras.finale_held`` hold every play while the stack is empty. With an opposing spell on the stack
nothing did (tr-v9 ia-fresh-05 s3 rows 634-692: after Finale of Devastation 43 attackers stood ready, an answer took one of them, and in
response the army's mana paid for Valley Floodcaller, Faerie Mastermind and Chord of Calling for 117; one creature attacked). It holds for
every deck and whatever made the attackers large:

* ``hold``: only an answer to what the opponent does is cast, and only where something that the attack does not need can pay for it.
  What takes attackers of ours without which the attack still kills every opponent is let through.
* ``needed``: the attackers that no payment may tap (ledger.py holds them, convoke.py leaves them out).
"""

from __future__ import annotations

import re
from typing import Any

from .combat import our_lethal_attack, table_lethal

NEVER = "the attack that wins is set"
# what a spell with a target does besides taking it, and what an attacker that is taken gave to the others
WIDER = re.compile(r"\b(?:each|all|every)\b|end the turn|prevent|\bskip|can't attack|overload|storm|cascade", re.I)
# what ends an attack without taking a single attacker
ENDS = re.compile(r"(?:return|destroy|exile|tap|sacrifices?|bury) (?:all|each|every)\b|\b(?:all|each) (?:nonland |nontoken )?(?:creatures?|permanents?)\b[^.]*(?:gets? -|\bowner|can't attack|deals)|"
                  r"damage to (?:each|all) creature|prevent all|end the turn|overload", re.I)
SHARED = re.compile(r"\bcreatures? you control\b[^.]*(?:\bhaste\b|\bget \+|can't be blocked)|\b(?:equipped|enchanted) creature", re.I)


def _theirs(ctx: Any) -> list[dict]:
    """The opposing objects on the stack that nothing of ours answers yet, the next to resolve last."""
    from .specialist import _ours_item
    from .stackread import answered
    stack = list(ctx.view.stack or [])
    mine = {i for i, it in enumerate(stack) if _ours_item(ctx, it)}
    return [it for i, it in enumerate(stack) if i not in mine and not answered(i, stack, mine)]


def finisher_cast(ctx: Any) -> bool:
    """A finisher that wins by attack has left our hand this turn (Finale of Devastation, or the last step of a committed win)."""
    from .tax_ways import attack_next
    return attack_next(ctx)


def needed(ctx: Any) -> frozenset:
    """The ids of our untapped creatures the attack to come needs, while an opponent acts before it or its finisher is cast; none: no such
    attack. The least useful of the others are left out as long as the rest kill every opponent, the largest of the rest taken away too."""
    book = ctx.__dict__
    if "csi_attack_needs" in book:
        return book["csi_attack_needs"]
    v, out = ctx.view, frozenset()
    if v.my_turn and v.precombat and (v.is_main_phase or v.step == "BEGIN_COMBAT") and v.opponents and (_acts(ctx) or finisher_cast(ctx)):
        ready = sorted((p for p in v.me.battlefield if p.is_creature and not p.tapped and (not p.summoning_sick or p.has("haste"))),
                       key=lambda p: (int(p.power or 0), str(p.id)))
        if our_lethal_attack(v) is not None:
            def enough(n: int) -> bool:
                """The attack without the ``n`` smallest, and without the largest besides."""
                return table_lethal(v, {str(p.id) for p in ready[n:-1]}) is not None
            lo, hi = 0, len(ready) - 1
            while lo < hi:
                mid = (lo + hi + 1) // 2
                lo, hi = (mid, hi) if enough(mid) else (lo, mid - 1)
            out = frozenset(str(p.id) for p in ready[lo if enough(lo) else 0:])
        elif finisher_cast(ctx):                    # it has not resolved: who attacks is not known yet
            out = frozenset(str(p.id) for p in v.me.battlefield if p.is_creature and not p.tapped)
    book["csi_attack_needs"] = out
    return out


def _text(ctx: Any, item: dict) -> str:
    card = (ctx.catalogue.get(str(item.get("name"))) if ctx.catalogue is not None else None) or {}
    return str(item.get("ability_text") or "") or " ".join(str(r) for r in card.get("rules") or [])


def _takes(ctx: Any, item: dict) -> set[str] | None:
    """The permanents of ours an opposing object takes, or None: it does something else, or something more."""
    mine = {str(p.id): p for p in ctx.view.me.battlefield}
    aims = [str(t.get("id")) for t in item.get("targets") or []]
    text = _text(ctx, item)
    if not aims or not text or WIDER.search(text) or any(i not in mine or any(SHARED.search(str(r)) for r in mine[i].rules or []) for i in aims):
        return None
    return set(aims)


def survives(ctx: Any, items: list[dict] | None = None) -> bool:
    """The attack kills every opponent whatever of ours these opposing objects (all on the stack) take."""
    gone: set[str] = set()
    for it in _theirs(ctx) if items is None else items:
        some = _takes(ctx, it)
        if some is None:
            return False
        gone |= some
    return table_lethal(ctx.view, {str(p.id) for p in ctx.view.me.battlefield} - gone) is not None


def _ends_it(ctx: Any, item: dict) -> bool:
    """This opposing object by itself leaves us without the winning attack."""
    if not item.get("targets"):
        return bool(ENDS.search(_text(ctx, item)))
    return _takes(ctx, item) is not None and not survives(ctx, [item])


def _payable(ctx: Any, c: dict) -> bool:
    """This cast is paid without what the attack needs, or has another price than its mana."""
    from . import payment, resources, unpayable
    from ..generalist.core import choice_key
    sent = payment.spell_sent(ctx, {"choice": choice_key(c)})
    if sent is None or not sent[1]:
        return True
    name, cost = sent
    card = payment._card(ctx, name)
    rules = [unpayable.TAGS.sub("", str(r)).strip() for r in card.get("rules") or []]
    if "/P}" in cost.upper() or any(unpayable.OTHERWISE.search(r) for r in rules) and not unpayable.lacks_pitch(ctx, name):
        return True
    keep = needed(ctx)
    legal = [s for s in payment.legal_sources(ctx, card, resources.read(ctx, exclude=[name], hand=True)) if s.id not in keep]
    return resources.pay(cost + "{%d}" % unpayable.tax(ctx, card), legal, payment.spell_pool(ctx)) is not None


def hold(spec: Any, ctx: Any) -> list:
    """Vetoes while an opponent acts before our winning attack; the pass where the attack survives what it does, the answer where that ends it."""
    from ..generalist.core import choice_key
    from .bound import SPELL, Aim
    if ctx.kind != "priority" or not (ctx.view.stack and needed(ctx)) or not _acts(ctx) or _loop_kills(ctx):
        return []
    items = _theirs(ctx)
    stands = our_lethal_attack(ctx.view) is not None
    through = stands and survives(ctx, items)
    offered = {str(c.get("name")): c for c in ctx.choices if c.get("action") == "cast"}
    out, answers = [], []
    if through:
        out.append(spec.rec({"choice": "no"}, 1000.0, f"{NEVER} and survives what is on the stack: no attacker is tapped", csi_level=2))
    for it in [] if through else reversed(items):
        ends = stands and _ends_it(ctx, it)
        can = [n for n in spec.interact.castable_answers(ctx, it, True) if n in offered]
        can = [n for n in can if _payable(ctx, offered[n])] or can[:1] * ends       # one attacker fewer is better than none
        if can and not answers and ends:
            name = str(it.get("name"))
            out.append(spec.rec({"choice": choice_key(offered[can[0]])}, 900.0, f"the attack that wins is kept: counter {name} with {can[0]}", csi_level=2, aim=Aim((name,), SPELL, "attack")))
        answers += can
    for c in ctx.choices:
        if c.get("action") in ("cast", "activate", "commander", "escape", "flashback") and not (c.get("action") == "cast" and str(c.get("name")) in answers):
            out.append(spec.rec({"choice": choice_key(c)}, -1000.0, f"{NEVER}: {c.get('name')} waits until it is over, or an attacker would pay for it", csi_level=2,
                                any_payment=True))
    return out


def _acts(ctx: Any) -> bool:
    from .specialist import _ours_item
    return any(not _ours_item(ctx, it) for it in ctx.view.stack or [])


def _loop_kills(ctx: Any) -> bool:
    """A loop of ours that kills every opponent by itself is running: it is not held for an attack (specialist._lethal_hold)."""
    from . import sisay_convert
    mem = ctx.memory.__dict__.get(sisay_convert.MEM) or {}
    return bool(mem.get("active")) and str(mem.get("plan") or "").startswith("kills every opponent") and mem.get("key") == [ctx.view.turn, str(ctx.req.active_player or "")]


__all__ = ["finisher_cast", "hold", "needed", "survives"]
