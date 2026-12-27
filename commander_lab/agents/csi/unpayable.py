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
{2}, {T} with a Mox Amber beside it, tr-r17 ia-fresh-03 row 37).
"""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

# "without paying" only of this spell: what it lets us cast later pays nothing for it (Beseech the Mirror, tr-r22 ia-fresh-16 rows 273 and 286)
OTHERWISE = re.compile(r"rather than pay|cast (?:this spell|\{this\}) without paying|delve|improvise|affinity|emerge|assist|surge|spectacle|alternative cost|\bless to cast|costs? [^.]*(?<!or )\bless\b", re.I)
# ("Add {B}{B}{B}{B}." is what a ritual makes, no other way to pay for it: Culling the Weak on Volcanic Island alone, tr-r22 ia-fresh-16 rows 56 to 80)
KEYWORD = re.compile(r"^(?!add |kicker|multikicker|buyback|entwine|equip|ward|echo)[a-z' ]{3,25}(?:&mdash;|\u2014|-)? ?(?:\{[0-9WUBRGCXP/]+\})+", re.I)
CHEAPER = re.compile(r"spells?\b[^.]*\bless to cast|cast [^.]*(?:without paying|rather than pay)", re.I)      # said by a permanent of other spells
# a use from the hand that the engine offers under the same choice (Colossal Skyturtle's channel, Cloud of Faeries' cycling, Subtlety's evoke)
# ("Exile {this}." at the end of what a spell does is no such use: Mnemonic Betrayal, tr-r22 ia-fresh-16 rows 247 and 257)
FROM_HAND = re.compile(r"\b(?:channel|evoke|\w*cycling|transmute|reinforce|ninjutsu|foretell|suspend|plot)\b|(?:discard|exile) (?:this card|\{this\})(?: from your hand|[^.]*:)", re.I)
SPEND_AS = re.compile(r"spend mana as though it were mana of any", re.I)
# the other way to pay that takes cards from our hand (Snapback, Misdirection, Force of Will, Force of Negation, Commandeer)
PITCH = re.compile(r"(?P<when>if it's not your turn, )?you may (?:pay \d+ life and )?exile (?P<n>an?|two) (?P<colour>white|blue|black|red|green) cards? "
                   r"from your hand rather than pay this spell's mana cost\.?$", re.I)
# and evoke with a card for its price (Endurance, Subtlety)
EVOKED = re.compile(r"evoke(?:&mdash;|\u2014|-| )*exile an? (?P<colour>white|blue|black|red|green) card from your hand\b", re.I)
COLOURS = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}
LESS = re.compile(r"abilit(?:y|ies)[^.]*\bless to activate|costs? [^.]*less to activate", re.I)
MORE_MANA = re.compile(r"\badditional\b|three times|twice that", re.I)
ONLY_IF = re.compile(r"activate (?:this ability )?only if", re.I)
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


def casts_now(ctx: Any) -> int:
    """Our spells cast this turn; one the engine undid is none, nor is the one this decision has just chosen (player.py counts it before it is
    paid: Necropotence paid Damping Sphere's {1} for itself, more than we had, and went out without any, tr-r24 ia-seen-15 s3 row 268)."""
    v, mem = ctx.view, ctx.memory.__dict__
    turn, casts = mem.get("csi_casts") or (None, 0)
    where, told, _ = mem.get("csi_undone") or (None, 0, None)
    seen = sum(f["n"] for f in (mem.get("csi_rolled_back") or {}).values() if f["turn"] == v.turn)
    casts -= getattr(ctx, "csi_cast_counted", 0)
    return max(0, casts - max(seen, told if where == mem.get("csi_casts_in") else 0)) if turn == v.turn else 0


def tax(ctx: Any, card: dict) -> int:
    """What the permanents in play add to the cost of a spell of ours now: Damping Sphere, Defense Grid and the like (spelltax.py)."""
    from . import spelltax
    v, casts = ctx.view, casts_now(ctx)
    table = [v.me, *(o for o in getattr(v, "opponents", None) or [] if getattr(o, "alive", True))]
    return spelltax.read((_rules(p), pl is v.me) for pl in table for p in pl.battlefield).on(casts, "Creature" in (card.get("types") or []), getattr(v, "my_turn", True))


def _sources(ctx: Any, name: str, card: dict, price: str, but: str = "") -> tuple[list, bool] | None:
    """(what can pay for the spell now, whether colours count for nothing); None: a permanent of ours makes mana we cannot count.
    ``but``: the permanent that its own ability taps or sacrifices."""
    from . import convoke, payment, resources
    have = resources.read(ctx, exclude=[x for x in (name, but) if x], hand=True, relic=True)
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
        if p.name == "Lion's Eye Diamond" or str(p.id) == but or resources.restricted(p) or ouphe and "Artifact" in resources._types(ctx, p):
            continue
        for r in rules:
            cost, _, effect = r.partition(":")
            if not effect.strip().lower().startswith("add") or '"' in cost:
                continue
            if "{t}" not in cost.lower():
                if not re.fullmatch(r"(?:\{[0-9WUBRGCX]\})+", cost.strip()):
                    return None                                             # a sacrifice, a counter, life
                free = True                                                 # Stonework Packbeast: {2} for any colour, as often as we like
            elif not p.tapped and str(p.id) not in known and resources.can_tap_now(ctx.view, p) and p.name != "Chrome Mox" \
                    and not (ONLY_IF.search(effect) and any(x.startswith("ICON_BAD") for x in rules)):
                return None                                                 # (Mox Opal without three artifacts, as the engine tells: no mana)
    legal += convoke.sources(ctx, card, price)
    # a legend's colour need not stand in its cost (Rograkh)
    return [replace(s, units=(resources.ANY,)) if s.name == "Mox Amber" else s for s in legal], free


def _less(ctx: Any, p: Any) -> bool:
    """Something may make an ability of our permanent ``p`` cheaper. "This ability costs {1} less" speaks of itself, and a channel is used from the
    hand (Otawara, Boseiju); an opponent's "you control" is not us."""
    for pl in [ctx.view.me, *ctx.view.opponents]:
        for q in pl.battlefield:
            for r in _rules(q):
                if LESS.search(r) and ((q is p and not FROM_HAND.search(r)) if "this ability costs" in r.lower() else
                                       pl is ctx.view.me or "you control" not in r.lower()):
                    return True
    return False


def _from_hand(ctx: Any, c: dict, texts: list[str]) -> str:
    """Why the channel of a card in our hand cannot be paid, or '' (F-011 again, tr-v9 ia-fresh-16 s0 row 235: Otawara, {U} after three legends, was
    to stop a win with a Lion's Eye Diamond alone untapped, which would discard it). What counts legends is in the price already."""
    from . import payment, resources
    name = str(c.get("name"))
    if len(texts) != 1 or "channel" not in texts[0].lower() or not any(h.name == name for h in ctx.view.hand) or any(
            LESS.search(r) and (pl is ctx.view.me or "you control" not in r.lower()) and "this ability costs" not in r.lower()
            for pl in [ctx.view.me, *ctx.view.opponents] for p in pl.battlefield for r in _rules(p)):
        return ""
    price = payment.answer_cost(ctx, name)
    got = _sources(ctx, "", {}, price) if price and resources.parse(price).total else None
    if got is None:
        return ""
    have = got[0] + [replace(s, spend="") for s in resources.read(ctx, hand=True, relic=True) if s.spend]
    if resources.pay("{%d}" % resources.parse(price).total if got[1] else price, have, resources.floating(ctx)) is not None:
        return ""
    return f"nothing of ours can pay {price} for its channel"


def _ability(ctx: Any, c: dict) -> str:
    """Why no ability of a permanent of ours that is offered here can be paid, or ''."""
    from . import resources
    p = next((p for p in ctx.view.me.battlefield if str(p.id) == str(c.get("id"))), None)
    texts = [TAGS.sub("", str(t)) for t in c.get("playable_abilities") or []]
    if p is None and c.get("action") == "activate" and texts:
        return _from_hand(ctx, c, texts)
    if p is None or c.get("action") != "activate" or not texts or _less(ctx, p):
        return ""
    prices = []
    for t in texts:
        cost, colon, _ = t.partition(":")
        price = "".join(x for x in re.findall(r"\{[^{}]+\}", cost) if x.upper() not in ("{T}", "{Q}", "{X}", "{THIS}") and not x.upper().endswith("/P}"))
        if not colon or not resources.parse(price).total:
            return ""
        prices.append((price, bool(re.search(r"\{T\}|sacrifice \{this\}|sacrifice " + re.escape(p.name), cost, re.I))))
    # its own mana is taken out below, only where its cost uses it; where every cost does, it is no source at all (Waterlogged Grove's {1}, {T} beside a
    # creature that makes no mana: what Badgermole Cub adds to a creature's tap was called mana we cannot count, tr-r22 ia-fresh-09 row 185)
    got = _sources(ctx, "", p.card or {}, prices[0][0], str(p.id) if all(own for _x, own in prices) else "")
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


def reason(ctx: Any, c: dict) -> str:
    """Why this cast or ability cannot be paid, or '' (it can, or we do not know)."""
    from . import payment
    from ..generalist.core import choice_key
    sent = payment.spell_sent(ctx, {"choice": choice_key(c)})
    if sent is None:
        return _ability(ctx, c)
    if not sent[1]:
        return ""
    name, cost = sent
    card = payment._card(ctx, name)
    rules = [TAGS.sub("", str(r)).strip() for r in card.get("rules") or []]
    if card and (why := _pitch_tax(ctx, name, cost, card, rules)):
        return why
    if card and "*" not in cost and "//" not in name and _way_shut(ctx, name, rules):
        return _no_mana(ctx, name, cost, card)
    if not card or "*" in cost or "//" in name or any(OTHERWISE.search(r) or KEYWORD.match(r) or FROM_HAND.search(r) for r in rules):
        return ""
    return _no_mana(ctx, name, cost, card)


def _way_shut(ctx: Any, name: str, rules: list[str]) -> bool:
    """The only other way to pay for this spell exiles cards of a colour from our hand, and they are not there: a pitch or an evoke is then no way
    to pay (F-011, tr-r23 ia-seen-16 s3 row 136: Endurance with every land tapped and no other green card in the hand)."""
    other = [r for r in rules if OTHERWISE.search(r) or KEYWORD.match(r) or FROM_HAND.search(r)]
    way = (PITCH.match(other[0]) or EVOKED.match(other[0])) if len(other) == 1 else None
    return way is not None and not _pitch_there(ctx, way, name)


def _pitch_tax(ctx: Any, name: str, cost: str, card: dict, rules: list[str]) -> str:
    """Why a spell with a card given up for its mana cost still cannot be paid: what the table adds is mana all the same (F-011: Force of
    Will and Force of Negation under Defense Grid, a card exiled and the cast undone: tr-r20 ia-fresh-01 s0 row 105, s3 row 68; Endurance evoked on
    another player's turn under that player's Grid: tr-r22 ia-seen-12 s0 row 114)."""
    from . import payment, resources
    more = tax(ctx, card)
    other = [r for r in rules if OTHERWISE.search(r) or KEYWORD.match(r) or FROM_HAND.search(r)]
    if not more or len(other) != 1 or not (PITCH.match(other[0]) or EVOKED.match(other[0])) or _no_mana(ctx, name, cost, card) == "":
        return ""
    got = _sources(ctx, name, card, "{%d}" % more)
    if got is None or resources.pay("{%d}" % more, got[0], payment.spell_pool(ctx)) is not None:
        return ""
    return f"nothing of ours can pay the {{{more}}} it costs more now, a card given up or not"


def lacks_pitch(ctx: Any, name: str, gone: str = "") -> bool:
    """The other way to pay for this spell takes cards of our hand that are not there, ``gone`` being cast before it, or is not for our turn: only its
    mana casts it. False for a spell without such a way."""
    from . import payment
    way = next((m for r in payment._card(ctx, name).get("rules") or [] if (m := PITCH.match(TAGS.sub("", str(r)).strip()))), None)
    return way is not None and not _pitch_there(ctx, way, name, gone)


def _pitch_there(ctx: Any, way: re.Match, *gone: str) -> bool:
    from . import payment
    ways = way.groupdict()
    if ways.get("when") and ctx.view.my_turn:
        return False
    hand = [h.name for h in ctx.view.hand]
    for n in gone:
        if n in hand:
            hand.remove(n)
    colour = COLOURS[way["colour"].lower()]
    return sum(bool(re.search(r"\{[^}]*" + colour, str(payment._card(ctx, n).get("mana_cost") or ""))) for n in hand) >= (2 if str(ways.get("n")).lower() == "two" else 1)


def costs_a_card(ctx: Any, c: dict) -> str:
    """Why this cast would cost us a second card: its mana cannot be paid now, and its only other way to pay exiles cards from our hand
    that we have. '' when mana, life or nothing pays for it, when nothing does (``reason``), or when we do not know."""
    from . import payment
    from ..generalist.core import choice_key
    name, cost = payment.spell_sent(ctx, {"choice": choice_key(c)}) or ("", "")
    card = payment._card(ctx, name) if cost else {}
    rules = [TAGS.sub("", str(r)).strip() for r in card.get("rules") or []]
    other = [r for r in rules if OTHERWISE.search(r) or KEYWORD.match(r) or FROM_HAND.search(r)]
    way = PITCH.match(other[0]) if len(other) == 1 and "*" not in cost and "//" not in name else None
    if not way or not _pitch_there(ctx, way, name):
        return ""
    no = _no_mana(ctx, name, cost, card)
    return no and f"{no}; it would exile {way['n'].lower()} {way['colour'].lower()} card{'s' if way['n'].lower() == 'two' else ''} from our hand"


def _no_mana(ctx: Any, name: str, cost: str, card: dict) -> str:
    """Why the mana cost of this spell cannot be paid now, or '' (it can, or we do not know)."""
    from . import payment, resources
    v = ctx.view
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


__all__ = ["costs_a_card", "lacks_pitch", "note_undone", "reason", "tax"]
