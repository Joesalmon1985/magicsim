"""A debt that loses the game: "At the beginning of your next upkeep, pay {3}{U}{U}. If you don't, you lose the game."

One rule for every deck and every card with those words (Pact of Negation in our lists):

* ``vetoes``: such a spell is cast only when our next upkeep can pay it, or when that upkeep never comes (``never_due``): we win this
  turn once the spell has done its work. A set-up whose win comes on a later turn is no win (tr-r16 ia-seen-01 seat 3 row 82: Pact of Negation for Basalt Monolith with one blue source in
  play, "protect our win"; the upkeep was lost there).
* From the cast until it is paid its price is reserved. While the trigger waits, a spell or an ability is played only when
  the price can still be paid after it, and with a payment that leaves it (``spare``); what an ability sacrifices or taps
  counts too (tr-r16 ia-seen-04 seat 0 rows 285-298: Deadly Rollick and Lim-Dul's Vault over the trigger, six sources, no
  mana left). Before our upkeep everything untaps again, so only what would be used up for good is held (Treasures, Lotus
  Petal), and only where the price needs it.
* ``optional``: an optional payment asked over the trigger is declined unless both can be paid, whichever sources the engine
  taps for it. trigger_order lets the debt's trigger resolve before the others.

A ritual in our hand is means too (Culling the Weak with a creature, Dark Ritual): it is cast while the trigger waits
(``ritual``), and held until then where the price needs it (tr-r14 ia-fresh-04 row 93: Pact of Negation kept in hand with three
lands, Culling the Weak and a creature).

Whatever is played while the price could not be paid anyway is not judged here, nor is a win this turn.
"""

from __future__ import annotations

import re
from collections import Counter
from itertools import combinations
from typing import Any

from .cardfacts import is_blue

DUE = re.compile(r"at the beginning of your next upkeep, pay ((?:\{[^{}]+\})+)\. if you don't, you lose the game", re.I)
MEM = "csi_debts"               # ((turn, whose turn), [prices]) of the debt spells of ours seen on the stack
SEEN = "csi_debt_spells"        # the debt spells of ours on the stack at the last look
TAP_CHOICES = 3000


def price(text: Any) -> str:
    """The price in an ability's or a card's words, or ''."""
    m = DUE.search(str(text or "").replace("’", "'"))
    return m[1] if m else ""


def _card_price(ctx: Any, name: str) -> str:
    cat = getattr(ctx, "catalogue", None)
    return price(" ".join(str(r) for r in ((cat.get(name) if cat is not None else None) or {}).get("rules") or []))


def waiting(ctx: Any) -> list[str]:
    """The prices of our debts whose trigger is on the stack now."""
    from .specialist import _ours_item
    return [p for it in ctx.view.stack or [] if _ours_item(ctx, it) and (p := price(it.get("ability_text")))]


def note(ctx: Any) -> list[str]:
    """The prices still to come: of our debt spells seen on the stack since our last upkeep. One that was countered is counted too;
    nobody tells us."""
    from .specialist import _ours_item
    v, mem = ctx.view, ctx.memory.__dict__
    now = (v.turn, v.active_player)
    when, owed = mem.get(MEM) or (now, [])
    if owed and when != now and v.my_turn and str(v.step or "").upper() not in ("UNTAP", "UPKEEP"):
        owed = []
    here = [p for it in v.stack or [] if _ours_item(ctx, it) and not it.get("ability_text") and (p := _card_price(ctx, str(it.get("name"))))]
    # one that was on the stack at the last look and is in our hand now never resolved: it was returned, and owes nothing (F-071, tr-r24 ia-fresh-23 RogSi row 663:
    # Hullbreaker Horror gave Pact of Negation back, and the debt it did not make kept it from the same Basalt Monolith). From the graveyard it would have
    # been seen there first
    there = {str(it.get("name")) for it in v.stack or [] if _ours_item(ctx, it) and not it.get("ability_text")}
    for name in sorted((mem.get(SEEN) or frozenset()) & {h.name for h in v.hand} - there):
        if (p := _card_price(ctx, name)) in owed:
            owed = [*owed]
            owed.remove(p)
    mem[SEEN] = frozenset(n for n in there if _card_price(ctx, n))
    if len(here) > (len(owed) if when == now else 0):
        when, owed = now, [*(owed if when != now else []), *here]
    if owed:
        mem[MEM] = (when, owed)
    else:
        mem.pop(MEM, None)
    return owed


def _pays(prices: list[str], sources: list, pool: Any = None, life: int | None = None) -> Any:
    """The payment of the first price that leaves the others payable; None when they cannot all be paid. ``life``: ours, which the sources that cost life must leave above 0."""
    from . import resources
    return resources.pay(prices[0], sources, pool, keep=prices[1:], ability=True, life=life, floor=None if life is None else 0)


def _plain(sources: list) -> list:
    """The debt is paid by the engine's own payment (it asks yes or no, and no plan goes with that): it does not feed a source whose mana
    costs mana (pod round 4 g43: Sisay with Selvala and Marvin untapped, the Pact unpaid)."""
    return [s for s in sources if not s.cost.total]


def next_upkeep(ctx: Any) -> list:
    """What our permanents make at our next upkeep: all of them untapped, but for one that is tapped and stays so. A spell still on the stack makes nothing: it may be countered."""
    from . import resources
    stays = {str(p.id) for p in ctx.view.me.battlefield if p.tapped and any(
        "doesn't untap during your untap step" in str(r).lower() for r in p.rules or [])}
    return _plain([s for s in resources.read(ctx, tapped=True) if s.id not in stays])


ADDS = re.compile(r"^add ((?:\{[WUBRGC]\})+)\.?$", re.I)
SACRIFICE = "as an additional cost to cast this spell, sacrifice a creature"


def _made(card: dict) -> tuple:
    """The mana an instant adds that does nothing else: its units, or ()."""
    from . import resources
    lines = [x.strip() for r in card.get("rules") or [] for x in re.split(r"<br>|\n", str(r))]
    m = next((m for x in lines if (m := ADDS.match(x))), None)
    return tuple(resources.parse(m[1]).pips) if m and "Instant" in (card.get("types") or []) else ()


def rituals(ctx: Any) -> list:
    """The instants of our hand that only add mana, as sources: their mana costs mana."""
    from . import resources, unpayable
    cat, out = getattr(ctx, "catalogue", None), []
    for h in ctx.view.hand:
        e = (cat.get(h.name) if cat is not None else None) or {}
        made = _made(e)
        if not made or SACRIFICE in " ".join(str(x) for x in e["rules"]).lower() and not any(p.is_creature for p in ctx.view.me.battlefield):
            continue
        more = unpayable.tax(ctx, e)
        out.append(resources.Source(id=str(h.id), name=h.name, entry="", units=made, group=str(h.id), sac=True, rank=(9,),
                                    cost=resources.parse(str(e.get("mana_cost") or "") + ("{%d}" % more if more else ""))))
    return out


def _coming(ctx: Any) -> Any:
    """The mana in our pool, and what our rituals on the stack will add."""
    from . import resources
    from .specialist import _ours_item
    pool, cat = resources.floating(ctx), getattr(ctx, "catalogue", None)
    for it in ctx.view.stack or []:
        if _ours_item(ctx, it) and not it.get("ability_text"):
            for u in _made((cat.get(str(it.get("name"))) if cat is not None else None) or {}):
                pool["".join(u)] += 1
    return pool


def _with(ctx: Any, r: Any, prices: list[str]) -> Any:
    """The payment of the ritual ``r`` after which its mana and what is left pay the debt, or None."""
    from . import resources
    srcs, pool = _plain(resources.read(ctx)), resources.floating(ctx)
    ids = list(dict.fromkeys(s.id for s in srcs))
    for size in range(0, r.cost.total + 1):
        for some in combinations(ids, size):
            got = resources.pay(r.cost, [s for s in srcs if s.id in some], pool)
            if got is None:
                continue
            left = Counter(got.left)
            for u in r.units:
                left["".join(u)] += 1
            if _pays(prices, [s for s in srcs if s.id not in some], left) is not None:
                return got
    return None


def ritual(spec: Any, ctx: Any) -> list:
    """The debt's trigger waits and our sources alone do not pay it: the ritual that makes them enough."""
    from . import resources
    from ..generalist.core import choice_key
    now = waiting(ctx)
    if not now or wins_this_turn(ctx) or _pays(now, _plain(resources.read(ctx)), _coming(ctx)) is not None:
        return []
    for r in rituals(ctx):
        c = next((c for c in ctx.choices if c.get("action") == "cast" and str(c.get("name")) == r.name), None)
        got = _with(ctx, r, now) if c is not None else None
        if got is not None:
            plan = resources.plan_of(got)
            return [spec.rec({"choice": choice_key(c), **({"mana_plan": plan} if plan else {})}, 440.0,
                             f"{r.name} pays for the debt that loses the game: {' and '.join(now)}", csi_level=2)]
    return []


def payable(ctx: Any, name: str) -> bool:
    """Our next upkeep can pay the debt this card makes, beside those we have, and we live through the payment (City of Brass at 1 life: F-054, tr-r22
    ia-seen-09 s0 row 298); true of a card that makes none."""
    p, owed = _card_price(ctx, name), (ctx.memory.__dict__.get(MEM) or (None, []))[1]
    return not p or _pays([p, *owed], [*next_upkeep(ctx), *rituals(ctx)], life=ctx.view.me.life) is not None


def misread(ctx: Any, recs: list) -> list:
    """The staple adviser's refusals of such a spell for an upkeep it cannot pay, by its own count of our permanents, where the exact
    payer finds the payment (tr-r14 ia-fresh-04 row 93: a ritual in hand, which it does not count), or where the upkeep never comes."""
    if ctx.kind != "priority":
        return []
    names = {str(c.get("id")): str(c.get("name") or "") for c in ctx.choices if c.get("action") == "cast"}
    return [r for r in recs if r.specialist == "staple" and r.score < 0 and "next upkeep" in str(r.reason)
            and _card_price(ctx, name := names.get(str(r.action.get("choice")), "")) and (payable(ctx, name) or never_due(ctx, name))]


def wins_this_turn(ctx: Any) -> bool:
    """We win before that upkeep comes: a win committed or proved for this turn, or Thassa's Oracle's trigger on the stack with our
    library empty or a spell of ours that empties it. A committed set-up is none."""
    from . import payment
    from .cardfacts import ORACLE
    from .port import win_under_way
    from .specialist import _ours_item
    if payment.wins_now(ctx) or win_under_way(ctx):
        return True
    player = getattr(getattr(ctx.memory.__dict__.get("csi_spec"), "interact", None), "player", None)
    plan = getattr(player, "turn_plan", None)
    if plan is not None and plan.kind == "victory" and plan.turn == ctx.view.turn:
        return True
    ours = {str(it.get("name")) for it in ctx.view.stack or [] if _ours_item(ctx, it)}
    return ORACLE in ours and (ctx.view.me.library_size <= 2 or bool(ours & {"Demonic Consultation", "Tainted Pact"}))


def never_due(ctx: Any, name: str) -> bool:
    """The debt this answer makes is never asked for: we win this turn once it has done its work. It undoes one spell aimed at ours; every other
    that stands against us needs another answer of ours, and a storm's copies are others too. (The owner's game 222001, Hashaton row 127:
    Pact of Negation at the winning Dack, and our own stayed in hand for an upkeep that would not have come.)"""
    from .port import part
    from .stackread import open_threats
    if not wins_this_turn(ctx):
        return False
    against = open_threats(list(ctx.view.stack or []), ctx.view.me.name)
    return not against or part(ctx).others_answered(ctx, name, against)


class Hold:
    """What must be left: ``keep`` prices beside the cost paid now, or ``out``, the ids of the one-shot sources kept for later."""

    def __init__(self, ctx: Any, keep: list[str], out: frozenset = frozenset()) -> None:
        self.ctx, self.keep, self.out = ctx, keep, out

    def payment(self, cost: str, *, name: str = "", payer: Any = None, gone: Any = ()) -> Any:
        """The exact payment of ``cost`` that leaves the debt payable; False when there is none. '' costs nothing."""
        from . import payment, resources
        away = {str(x) for x in gone}
        have = [s for s in resources.read(self.ctx, exclude=[name] if name else (), hand=not self.keep) if s.id not in self.out and s.id not in away]
        have = _plain(have) if self.keep else have
        pool, coming = resources.floating(self.ctx), _coming(self.ctx) if self.keep else None
        if not resources.parse(cost).total:
            return not self.keep or _pays(self.keep, have, coming) is not None
        if self.keep and coming != pool:
            return False                                # a ritual of ours is on the stack: nothing is spent until its mana is there
        if payer is None:
            have = payment.legal_sources(self.ctx, payment._card(self.ctx, name), have)
            return resources.pay(cost, have, payment.spell_pool(self.ctx, payment._card(self.ctx, name)), keep=self.keep) or False
        creature = bool(getattr(payer, "is_creature", False))
        return resources.pay(cost, [s for s in have if s.id != str(payer.id)], pool, keep=self.keep, ability=True, creature_ability=creature) or False


def hold(ctx: Any) -> Hold | None:
    """What our debts hold now, or None: no debt, one that cannot be paid whatever we do, or a win this turn."""
    from . import resources
    if getattr(ctx, "memory", None) is None or not getattr(ctx.view, "me", None):
        return None
    now = waiting(ctx)
    if now:
        return Hold(ctx, now) if not wins_this_turn(ctx) and _pays(now, _plain(resources.read(ctx)), _coming(ctx)) is not None else None
    owed = (ctx.memory.__dict__.get(MEM) or (None, []))[1]
    if not owed or wins_this_turn(ctx):
        return None
    srcs = [*next_upkeep(ctx), *rituals(ctx)]
    if _pays(owed, [s for s in srcs if not s.sac]) is not None:
        return None
    if _pays(owed, srcs) is None:
        return None
    once = []
    for sid in dict.fromkeys(s.id for s in srcs if s.sac):          # the ones that can be spared are
        if _pays(owed, [s for s in srcs if s.id != sid and s.id not in once]) is None:
            continue
        once.append(sid)
    return Hold(ctx, [], frozenset(s.id for s in srcs if s.sac and s.id not in once))


def kept(ctx: Any) -> list[str]:
    """The prices another payment must leave payable now."""
    h = hold(ctx)
    return h.keep if h is not None else []


def _loses(ctx: Any, c: dict, text: str) -> list[str]:
    """The ids of our permanents an ability's cost taps, sacrifices, exiles or returns: its own."""
    cost = text.split(":", 1)[0].lower()
    return [str(c.get("id"))] if re.search(r"\{t\}|\{q\}|(sacrifice|exile|return) (\{this\}|this|" + re.escape(str(c.get("name") or "").lower()) + ")", cost) else []


def _free(ctx: Any, name: str) -> bool:
    """The spell has a price without mana that we can pay now: our commander in play, blue cards to exile, life, an Island."""
    from ..competitive.roles import role_of
    how, me = role_of(name, getattr(ctx, "catalogue", None)).get("free", "none"), ctx.view.me
    blue = sum(1 for h in ctx.view.hand if h.name != name and not h.is_land and is_blue(h.card))
    if "return an island you control to its owner's hand rather than pay" in " ".join(
            str(x) for x in ((ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}).get("rules") or []).lower():
        return any("Island" in ((p.card or {}).get("subtypes") or []) for p in me.battlefield)
    return {"commander": any(p.is_commander for p in me.battlefield), "phyrexian": me.life > 10, "pact": True, "pitch": blue >= 1,
            "pitch_off_turn": blue >= 1 and not ctx.view.my_turn, "pitch2": blue >= 2}.get(how, False)


def _why(ctx: Any, h: Hold, c: dict) -> str | None:
    """Why this choice waits for the debt, or None."""
    from . import payment
    from ..generalist.core import choice_key
    name = str(c.get("name") or "")
    sent = payment.spell_sent(ctx, {"choice": choice_key(c)})
    if sent is not None:
        cost = sent[1]
        if str(c.get("id")) in h.out:
            return "it is kept for the debt"
        if not cost or _free(ctx, name):
            return None
        if "{X}" in cost.upper() and h.keep:
            return "with {X}"
        return None if h.payment(cost, name=name) else f"for {cost}"
    if c.get("action") != "activate":
        return None
    texts = [str(t) for t in c.get("playable_abilities") or [] if ":" in str(t)]
    perm = next((p for p in ctx.view.me.battlefield if str(p.id) == str(c.get("id"))), None)
    if not texts:
        return None
    left = []
    for t in texts:
        if t.split(":", 1)[1].strip().lower().startswith("add") and h.keep:
            return None                                 # its mana is there when the debt is paid
        cost, gone = payment.symbols(t), _loses(ctx, c, t)
        if str(c.get("id")) in h.out and gone:
            left.append("it is kept for the debt")
        elif "{X}" in cost.upper():
            left.append("with {X}") if h.keep else None
        elif not h.payment(cost, payer=perm or _Hand, gone=gone):
            left.append(f"for {cost or 'its own mana'}")
    return left[0] if len(left) == len(texts) else None


class _Hand:
    """The payer of an ability used from the hand."""
    id, is_creature = "", False


def vetoes(spec: Any, ctx: Any) -> list:
    """See the module's words. Level 2: no answer, no trigger's price and no development is worth the game."""
    from ..generalist.core import choice_key
    if ctx.kind != "priority":
        return []
    note(ctx)
    out = []
    debts = [(c, p) for c in ctx.choices if c.get("action") == "cast" and (p := _card_price(ctx, str(c.get("name") or "")))]
    if debts:
        for c, p in debts:
            if not payable(ctx, str(c.get("name"))) and not never_due(ctx, str(c.get("name"))):
                out.append(spec.rec({"choice": choice_key(c)}, -1000.0, f"{c.get('name')}: our next upkeep cannot pay {p}, and we do not win this turn",
                                    csi_level=2, any_payment=True))
    out += ritual(spec, ctx)
    h = hold(ctx)
    if h is not None:
        for c in ctx.choices:
            why = _why(ctx, h, c)
            if why:
                out.append(spec.rec({"choice": choice_key(c)}, -1000.0, f"{c.get('name')} waits ({why}): the debt that loses the game is paid first",
                                    csi_level=2, any_payment=True))
    return out


def spare(ctx: Any, action: dict, plan: str | None) -> str | None:
    """``plan``, or the exact payment that leaves the debt payable."""
    from . import payment, resources
    if getattr(ctx, "kind", "") != "priority" or (h := hold(ctx)) is None:
        return plan
    sent, act = payment.spell_sent(ctx, action), payment.activated(ctx, action)
    if act is not None:
        got = h.payment(act[1], payer=act[2], gone=_loses(ctx, act[0], str(act[0]["playable_abilities"][0])))
    elif sent is not None and sent[1] and "{X}" not in sent[1].upper():
        got = h.payment(sent[1], name=sent[0])
    else:
        return plan
    return (resources.plan_of(got) or plan) if got and got is not True else plan


def optional(spec: Any, ctx: Any) -> list:
    """'Pay {1}?' over the debt's trigger: 'no' unless the debt stays payable whichever sources the engine taps for it."""
    from . import resources
    m = re.match(r"pay (?:kicker )?((?:\{[^{}]+\})+)", str(ctx.req.message or "").strip(), re.I)
    stack = list(ctx.view.stack or [])                  # top last
    if ctx.kind != "ask" or not m or not stack or price(stack[-1].get("ability_text")) or price(ctx.req.message):
        return []
    keep = waiting(ctx)                                 # also when we read no way to pay them: nothing optional comes first
    if not keep or wins_this_turn(ctx):
        return []
    srcs, pool = _plain(resources.read(ctx)), resources.floating(ctx)
    n = resources.parse(m[1]).total
    makes: dict[str, int] = {}
    for s in srcs:
        makes[s.id] = max(makes.get(s.id, 0), len(s.units))
    ok = resources.pay(m[1], srcs, pool, keep=keep) is not None
    tried = 0
    if ok and sum(pool.values()):
        ok = _pays(keep, srcs) is not None            # floating mana may be what goes
    for size in range(1, len(makes) + 1 if ok else 1):
        for ids in combinations(makes, size):
            if sum(makes[i] for i in ids) < n or any(sum(makes[j] for j in ids if j != i) >= n for i in ids):
                continue
            tried += 1
            if tried > TAP_CHOICES or _pays(keep, [s for s in srcs if s.id not in ids], pool) is None:
                ok = False
                break
        if not ok or size >= n:
            break
    return [] if ok else [spec.rec({"choice": "no"}, 500.0, f"keep the mana for the debt that loses the game: {' and '.join(keep)} is paid first", csi_level=2)]


def unmana(spec: Any, ctx: Any) -> list:
    """'You may choose an alternative cost' for a spell whose mana the debt needs: the way that costs none."""
    from . import resources
    from ..generalist.core import choice_key
    if not str(ctx.req.message or "").lower().startswith("you may choose an alternative cost") or (h := hold(ctx)) is None or not h.keep:
        return []

    def mana(c: dict) -> str:
        return "".join(re.findall(r"\{[^{}]+\}", str(c.get("description", "")).split(":", 1)[-1].split("(")[0]))
    normal = next((c for c in ctx.choices if "no alternative cost" in str(c.get("description", "")).lower()), None)
    other = next((c for c in ctx.choices if c is not normal and not resources.parse(mana(c)).total), None)
    if normal is None or other is None or h.payment(mana(normal)):
        return []
    return [spec.rec({"choice": choice_key(other)}, 1000.0, f"the mana is for the debt that loses the game ({' and '.join(h.keep)})", csi_level=2)]


__all__ = ["price", "waiting", "note", "next_upkeep", "rituals", "ritual", "payable", "misread", "wins_this_turn", "never_due", "hold", "kept", "vetoes", "spare", "optional", "unmana"]
