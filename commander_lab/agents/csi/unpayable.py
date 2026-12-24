"""What we cannot pay for is not cast, for every deck.

The engine offers a spell as soon as the mana looks enough, a Lion's Eye Diamond among it, and by its printed cost; when the payment
then fails the cast is undone. In training round 16's interactive games: Smothering Tithe and Grand Abolisher with nothing but the
Diamond untapped, a borrowed Chord of Calling under Collector Ouphe, Demonic Consultation for {B} under Damping Sphere. ``reason`` asks
the exact payer (resources.py), the taxes on the table added, from everything that can make mana now.

The payer has the last word only where it knows the whole price and every source. Where it does not, the cast stays allowed: another
way to pay (a pitch, evoke, a cost made less), a use from the hand that is offered as the same choice, a split cost, a permanent whose
mana it cannot read. Colours count for nothing where mana may be spent as any type (a card that is not ours) or a filter can be used again and again. The creatures that
may help to pay count as soon as the bridge can tell the engine to tap them (convoke.py); until then they are no way to pay (four casts of
that round needed them, all four were undone).

An ability of a permanent of ours is judged the same way: what it taps or sacrifices for its cost makes no mana for it (Urza's Saga's
{2}, {T} with a Mox Amber beside it, tr-r17 ia-fresh-03 row 37). ``other_way`` answers the engine's question for a cost other than mana.
"""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

OTHERWISE = re.compile(r"rather than pay|without paying|delve|improvise|affinity|emerge|assist|surge|spectacle|alternative cost|\bless to cast|costs? [^.]*\bless\b", re.I)
KEYWORD = re.compile(r"^(?!kicker|multikicker|buyback|entwine|equip|ward|echo)[a-z' ]{3,25}(?:&mdash;|\u2014|-)? ?(?:\{[0-9WUBRGCXP/]+\})+", re.I)
CHEAPER = re.compile(r"spells?\b[^.]*\bless to cast|cast [^.]*(?:without paying|rather than pay)", re.I)      # said by a permanent of other spells
# a use from the hand that the engine offers under the same choice (Colossal Skyturtle's channel, Cloud of Faeries' cycling, Subtlety's evoke)
FROM_HAND = re.compile(r"\b(?:channel|evoke|\w*cycling|transmute|reinforce|ninjutsu|foretell|suspend|plot)\b|(?:discard|exile) (?:this card|\{this\})", re.I)
SPEND_AS = re.compile(r"spend mana as though it were mana of any", re.I)
LESS = re.compile(r"abilit(?:y|ies)[^.]*\bless to activate|costs? [^.]*less to activate", re.I)
MORE_MANA = re.compile(r"\badditional\b|three times|twice that", re.I)
TAGS = re.compile(r"<[^>]+>")


def _rules(p: Any) -> list[str]:
    from .resources import _rules as rules
    return [TAGS.sub("", str(r)).strip() for r in rules(p)]


def note_undone(mem: dict, req: Any) -> None:
    """A cast of ours that the bridge says it undid is no spell of this turn. Read at every prompt: when nothing can be played next,
    no decision sees that prompt (tr-r16 ia-seen-05 row 319: Kinnan's undone cast, then {1} more under Damping Sphere at row 326)."""
    undone, tried = (req.observation or {}).get("cancelled") if isinstance(req.observation, dict) else None, mem.get("csi_cast_try")
    if not isinstance(undone, dict) or not tried or str(undone.get("id")) != tried[3]:
        return
    where, n, last = mem.get("csi_undone") or (None, 0, None)
    if last is not tried:
        mem["csi_undone"] = (mem.get("csi_casts_in"), (n if where == mem.get("csi_casts_in") else 0) + 1, tried)


def tax(ctx: Any, card: dict) -> int:
    """What the permanents in play add to the cost of a spell of ours now: Damping Sphere, Defense Grid and the like (spelltax.py)."""
    from . import spelltax
    v, mem = ctx.view, ctx.memory.__dict__
    turn, casts = mem.get("csi_casts") or (None, 0)
    # an undone cast is none
    where, told, _ = mem.get("csi_undone") or (None, 0, None)
    seen = sum(f["n"] for f in (mem.get("csi_rolled_back") or {}).values() if f["turn"] == v.turn)
    casts = max(0, casts - max(seen, told if where == mem.get("csi_casts_in") else 0)) if turn == v.turn else 0
    table = [v.me, *(o for o in v.opponents if getattr(o, "alive", True))]
    return spelltax.read((_rules(p), pl is v.me) for pl in table for p in pl.battlefield).on(casts, "Creature" in (card.get("types") or []), v.my_turn)


def _sources(ctx: Any, name: str, card: dict, price: str) -> tuple[list, bool] | None:
    """(what can pay for the spell now, whether colours count for nothing); None: a permanent of ours makes mana we cannot count."""
    from . import convoke, payment, resources
    have = resources.read(ctx, exclude=[name], hand=True, relic=True)
    legal, known, free = payment.legal_sources(ctx, card, have), {s.id for s in have}, False
    # Kinnan's extra mana from a source that casts only some spells is free of that limit
    legal += [replace(s, units=s.units[:1], spend="", extra=False) for s in have if s.spend and s.extra]
    ouphe = resources.ouphe_out(ctx.view)
    for p in ctx.view.me.battlefield:
        rules = _rules(p)
        if SPEND_AS.search(" ".join(rules)):
            free = True
        if legal and any(MORE_MANA.search(r) and "add" in r.lower() for r in rules):
            return None
        if p.name == "Lion's Eye Diamond" or resources.restricted(p) or ouphe and "Artifact" in resources._types(ctx, p):
            continue
        for r in rules:
            cost, _, effect = r.partition(":")
            if not effect.strip().lower().startswith("add") or '"' in cost:
                continue
            if "{t}" not in cost.lower():
                if not re.fullmatch(r"(?:\{[0-9WUBRGCX]\})+", cost.strip()):
                    return None                                             # a sacrifice, a counter, life
                free = True                                                 # Stonework Packbeast: {2} for any colour, as often as we like
            elif not p.tapped and str(p.id) not in known and resources.can_tap_now(ctx.view, p) and p.name != "Chrome Mox":
                return None
    legal += convoke.sources(ctx, card, price)
    # a legend's colour need not stand in its cost (Rograkh)
    return [replace(s, units=(resources.ANY,)) if s.name == "Mox Amber" else s for s in legal], free


def _ability(ctx: Any, c: dict) -> str:
    """Why no ability of a permanent of ours that is offered here can be paid, or ''."""
    from . import resources
    p = next((p for p in ctx.view.me.battlefield if str(p.id) == str(c.get("id"))), None)
    texts = [TAGS.sub("", str(t)) for t in c.get("playable_abilities") or []]
    if p is None or c.get("action") != "activate" or not texts or \
            any(LESS.search(r) for pl in [ctx.view.me, *ctx.view.opponents] for q in pl.battlefield for r in _rules(q)
                if q is p or "this ability costs" not in r.lower()):         # Boseiju's channel speaks of itself only
        return ""
    prices = []
    for t in texts:
        cost, colon, _ = t.partition(":")
        price = "".join(x for x in re.findall(r"\{[^{}]+\}", cost) if x.upper() not in ("{T}", "{Q}", "{X}") and not x.upper().endswith("/P}"))
        if not colon or not resources.parse(price).total:
            return ""
        prices.append((price, bool(re.search(r"\{T\}|sacrifice \{this\}|sacrifice " + re.escape(p.name), cost, re.I))))
    got = _sources(ctx, "", p.card or {}, prices[0][0])                      # its own mana is taken out below, only where its cost uses it
    if got is None:
        return ""
    # mana for some spells only may be good for abilities as well: it is not known not to be
    have = got[0] + [replace(s, spend="") for s in resources.read(ctx, hand=True, relic=True) if s.spend]
    pool = resources.floating(ctx)
    for price, itself in prices:
        ask = "{%d}" % resources.parse(price).total if got[1] else price
        if resources.pay(ask, [s for s in have if not (itself and s.id == str(p.id))], pool) is not None:
            return ""
    return f"nothing of ours can pay {' or '.join(x for x, _ in prices)} for its ability"


def other_way(spec: Any, ctx: Any) -> list:
    """'You may choose an alternative cost' where nothing of ours pays the mana cost: the way that asks for cards or life we have. The
    general rule counts sources by their kind, also rocks under Collector Ouphe (tr-r17 ia-seen-01 rows 165, 183 and 208: Snapback at
    that Ouphe for {1}{U}, Misdirection in hand)."""
    from . import payment, resources
    from ..generalist.core import choice_key
    if not str(ctx.req.message or "").lower().startswith("you may choose an alternative cost"):
        return []
    texts = [(c, str(c.get("description") or "")) for c in ctx.choices]
    normal = next((t for _, t in texts if "no alternative cost" in t.lower()), None)
    name = next((m[1] for _, t in texts if (m := re.search(r"\(source: (.+)\)\s*$", t))), "")
    if normal is None or not name:
        return []
    card = payment._card(ctx, name)
    price = "".join(re.findall(r"\{[^{}]+\}", normal.split(":", 1)[-1]))
    more = tax(ctx, card)
    got = _sources(ctx, name, card, price) if "X" not in price.upper() else None
    if got is None or resources.pay("{%d}" % (resources.parse(price).total + more) if got[1] else price + ("{%d}" % more if more else ""),
                                    got[0], payment.spell_pool(ctx)) is not None:
        return []
    for c, t in texts:
        way = t.split("(source")[0].split(":", 1)[-1].lower()
        life, cards = re.search(r"pay (\d+) life", way), re.search(r"exile (a|two) (white|blue|black|red|green) cards? from your hand", way)
        if t is normal or more or re.search(r"\{(?!0\})", way) or not (life or cards) or re.search(r"sacrifice|return|discard", way):
            continue
        letter = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}[cards[2]] if cards else ""
        held = [h.name for h in ctx.view.hand if letter and ((ctx.catalogue.get(h.name) or {}).get("pips") or {}).get(letter)]
        if (not cards or len(held) >= {"a": 1, "two": 2}[cards[1]]) and (not life or ctx.view.me.life > int(life[1])):
            return [spec.rec({"choice": choice_key(c)}, 470.0, f"alternative cost: nothing of ours can pay {price} for {name}", csi_level=3)]
    return []


def reason(ctx: Any, c: dict) -> str:
    """Why this cast or ability cannot be paid, or '' (it can, or we do not know)."""
    from . import payment, resources
    from ..generalist.core import choice_key
    sent = payment.spell_sent(ctx, {"choice": choice_key(c)})
    if sent is None:
        return _ability(ctx, c)
    if not sent[1]:
        return ""
    name, cost = sent
    card, v = payment._card(ctx, name), ctx.view
    rules = [TAGS.sub("", str(r)).strip() for r in card.get("rules") or []]
    if not card or "*" in cost or "//" in name or any(OTHERWISE.search(r) or KEYWORD.match(r) or FROM_HAND.search(r) for r in rules):
        return ""
    cost = re.sub(r"\{[WUBRG]/P\}", "", cost)                               # life pays those
    more = tax(ctx, card)
    total = resources.parse(cost).total + more
    if not total:
        return ""
    ours = name in {h.name for h in v.hand} or name in (v.me.commanders or [])
    pool = payment.spell_pool(ctx)
    price = cost + "{%d}" % more if ours else "{%d}" % total
    # most casts can be paid, and that is the end of it
    if resources.pay(price, payment.legal_sources(ctx, card, resources.read(ctx, exclude=[name], hand=True, relic=True)), pool) is not None:
        return ""
    if any(CHEAPER.search(r) and (pl is v.me or not re.search(r"\byou\b", r, re.I)) for pl in [v.me, *v.opponents] for p in pl.battlefield
           for r in _rules(p) if "this spell" not in r.lower()):
        return ""
    got = _sources(ctx, name, card, price)
    if got is None or resources.pay("{%d}" % total if got[1] else price, got[0], pool) is not None:
        return ""
    return f"nothing of ours can pay {cost or '{0}'}" + (f" and the {{{more}}} it costs more now" if more else "")


__all__ = ["note_undone", "other_way", "reason", "tax"]
