"""Our last life pays for nothing, in every deck: what may cost it, in the mana for a spell or an ability and in the engine's questions.

A painful land's damage is there before anything it pays for, so a play that only such mana can pay for with all the life we have is no play
(tr-r19 ia-fresh-08 seat 0 row 189: at 2 life Hashaton's {2}{W}{B} with Ancient Tomb, {W} from Cavern of Souls alone). ``mana`` is asked by
specialist._last_life_guard before the play, ``prompt`` when the engine asks for life or mana. payment.spare_life picks the payment that leaves
us a life where there is one. A line of ours that wins counts its life itself (win_search, win_exec).
"""

from __future__ import annotations

import re
from typing import Any

UNREAD = re.compile(r"rather than pay|convoke|delve|improvise|affinity|without paying|costs? \{?\w+\}? less", re.I)
LIFE = re.compile(r"\bpays? (\d+) life\b(?! or\b)", re.I)
MANA = re.compile(r"\bpay (?:kicker )?((?:\{[^{}]+\})+)", re.I)
TWO = re.compile(r"\{([WUBRG])/P\}", re.I)


def _spares(price: str, legal: list, pool: Any, life: int, **kw: Any) -> bool:
    """Whether this price can be paid with a life left. Each Phyrexian symbol is mana or 2 life."""
    from . import resources
    signs = TWO.findall(price)
    plain = TWO.sub("", price)
    for n in range(len(signs) + 1):
        left = life - 2 * n
        if left < 1:
            break
        ways = {tuple(signs[:i] + signs[i + 1:]) for i in range(len(signs))} if n == 1 else {tuple(signs[n:])}
        for way in ways:
            if not resources.parse(ask := plain + "".join("{%s}" % x for x in way)).total or \
                    resources.pay(ask, legal, pool, life=left, floor=0, **kw) is not None:
                return True
    return False


def _any(price: str, legal: list, pool: Any, **kw: Any) -> bool:
    from . import resources
    ask = TWO.sub("", price)
    return not resources.parse(ask).total or resources.pay(ask, legal, pool, **kw) is not None


NTH = re.compile(r"whenever (?:a player casts their|you cast your) (second|third) spell each turn, you lose (\d+) life", re.I)


def nth_spell(ctx: Any, c: dict, life: int) -> str:
    """Why casting this spell takes our last life through a permanent of ours: Lotho's trigger at the second spell of a turn (F-214, tr-r21
    ia-fresh-10 s1 row 483: Samut after Ignoble Hierarch at 1 life)."""
    from . import payment, unpayable
    from ..generalist.core import choice_key
    if payment.spell_sent(ctx, {"choice": choice_key(c)}) is None and c.get("action") not in ("escape", "flashback"):
        return ""
    now = unpayable.casts_now(ctx)
    lost = [(p.name, int(m[2])) for p in ctx.view.me.battlefield for r in p.rules or [] if (m := NTH.search(str(r)))
            and now + 1 == {"second": 2, "third": 3}[m[1].lower()]]
    return f"{lost[0][0]} takes {sum(n for _p, n in lost)} life for this spell of the turn" if lost and sum(n for _p, n in lost) >= life else ""


def _other_way(ctx: Any, name: str, rules: list[str], life: int) -> bool:
    """Something besides its mana may pay for this spell. A card given up from our hand does not where there is none, or where the life it takes too is
    our last (F-168, tr-v9 ia-fresh-05 s2 row 479: Force of Will at 1 life, no blue card beside it, paid with Mana Confluence)."""
    from . import unpayable
    for r in (unpayable.TAGS.sub("", str(r)).strip() for r in rules):
        if UNREAD.search(r):
            way = unpayable.PITCH.match(r)
            if way is None or unpayable._pitch_there(ctx, way, name) and int((LIFE.search(r) or [0, 0])[1]) < life:
                return True
    return False


def mana(ctx: Any, c: dict, name: str, rules: list[str], life: int) -> str:
    """Why the mana for this cast or ability would take the ``life`` we have, or '' (it does not, nothing pays it, or we do not know)."""
    from . import payment, resources, unpayable
    from ..generalist.core import choice_key
    act = {"choice": choice_key(c)}
    sent, used = payment.spell_sent(ctx, act), payment.activated(ctx, act)
    if sent is not None and sent[1]:
        price, card = sent[1], payment._card(ctx, name)
        if payment.parse_cost(price).x or _other_way(ctx, name, rules, life):
            return ""
        more = unpayable.tax(ctx, card)
        price += "{%d}" % more if more else ""
        # mana for some spells only is mana for those: Cavern of Souls' {W} for a creature of its type
        legal, pool, kw = payment.legal_sources(ctx, card, resources.read(ctx, exclude=[name], hand=True)), payment.spell_pool(ctx), {}
    elif used is not None:
        price, creature = payment.symbols(str(used[0]["playable_abilities"][0])), bool(getattr(used[2], "is_creature", False))
        if payment.parse_cost(price).x or re.search(r"abilit(?:y|ies)[^.]*less to activate", " ".join(rules), re.I):
            return ""
        legal = [s for s in resources.read(ctx, hand=True) if s.id != str(used[2].id) and (not s.spend or s.spend == "creature_ability" and creature)]
        pool, kw = resources.floating(ctx), {"ability": True, "creature_ability": creature}
    else:
        return ""
    if not resources.parse(price).total or sum(s.life for s in legal) + 2 * len(TWO.findall(price)) < life or \
            _spares(price, legal, pool, life, **kw) or not _any(price, legal, pool, **kw):
        return ""
    return f"only a payment that takes the {life} life we have left could pay {price}"


def prompt(spec: Any, ctx: Any) -> list:
    """The engine's question for life or mana, and the ways to pay it offers: none that takes our last life. An alternative cost that does is
    left for the mana cost; where that cannot be paid the cast is undone and nothing is lost."""
    from . import resources
    from ..generalist.core import choice_key
    life, msg = int(getattr(ctx.view.me, "life", 0) or 0), str(ctx.req.message or "")
    if life <= 0 or life > 10:
        return []
    if ctx.req.legal.response_type != "boolean":
        if not msg.lower().startswith("you may choose an alternative cost"):
            return []
        dead = {choice_key(c): f"{m[0]} of {life}" for c in ctx.choices if (m := LIFE.search(str(c.get("description") or ""))) and int(m[1]) >= life}
        normal = next((c for c in ctx.choices if "no alternative cost" in str(c.get("description") or "").lower()), None)
        if normal is not None and len(dead) < len(ctx.choices) - 1 and "X}" not in (price := "".join(re.findall(r"\{[^{}]+\}", str(normal["description"]))).upper()):
            legal, pool = [s for s in resources.read(ctx, hand=True) if not s.spend], resources.floating(ctx)
            if sum(s.life for s in legal) >= life and not _spares(price, legal, pool, life) and _any(price, legal, pool):
                dead[choice_key(normal)] = f"only a payment that takes the {life} we have could pay {price}"
        return [spec.rec({"choice": k}, -1000.0, f"takes our last life: {why}", csi_level=2, any_payment=True) for k, why in dead.items()]
    why = ""
    if (m := LIFE.search(msg)) and int(m[1]) >= life:
        why = f"{m[0]} of the {life} we have"
    elif (m := MANA.search(msg)) and "X" not in m[1].upper() and not LIFE.search(msg):
        legal = [s for s in resources.read(ctx, hand=False) if not s.spend]
        pool = resources.floating(ctx)
        if sum(s.life for s in legal) >= life and not _spares(m[1], legal, pool, life) and _any(m[1], legal, pool):
            why = f"only lands that take the {life} life we have left could pay {m[1]}"
    if not why:
        return []
    return [spec.rec({"choice": "yes"}, -1000.0, f"takes our last life: {why}", csi_level=2),
            spec.rec({"choice": "no"}, 400.0, f"our last life is no payment: {why}", csi_level=2)]


__all__ = ["mana", "prompt"]
