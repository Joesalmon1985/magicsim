"""Optional taxes: what an opponent's permanent asks of us "or they draw a card, make a Treasure" (Rhystic Study, Mystic Remora, Esper Sentinel,
Smothering Tithe). One rule for every deck (the owner, 26 Dec 2026: "pay it if it can be done with the existing resources without jeopardizing the win,
otherwise don't pay and just cast"):

(a) such a tax holds no play and no win back, and is no mana that a win must have;
(b) asked, it is paid when what we have pays it and the win or plan under way still works however the engine pays; else it is declined;
(c) while an endless loop runs it is paid from the loop.

The engine pays by itself and we are not asked with what: of 66 recorded payments with enough mana floating, 32 tapped a land or a creature or cracked
a Treasure all the same (tr-r22 ia-seen-09 row 252: City of Brass paid Rhystic Study's {1} over a floating {C}, and Thassa's Oracle lacked its blue).
A question cannot carry a payment plan. So a payment is harmless only when the plan survives every way to make it: ``survives`` for a position of the
card model, ``optional_pay.check`` for the sources in play.

Whether to win through a tax or to wait until it can be paid is left to a later training: ``begins`` asks the setting ``taxes`` of posture.py once,
where a win or a set-up starts. At 0 it says nothing. Not meant here: taxes that must be paid (spelltax.py), a counterspell's "unless"
(cushion.counter_tax), our own upkeeps.
"""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, replace
from itertools import combinations
from typing import Any

from .model import HAND_GUIDES, SACRIFICE, AState, Cost, pay

WAYS = 24                # different payments looked at; beyond that the first ones, the fewest sources first, stand for the rest
IN_PLAY = re.compile(r"whenever an opponent (?:casts (a|their first)( noncreature)? spell|draws a card)\b.*?\bpays? \{(\d+|x)\}", re.I)
TREASURE = re.compile(r"\bcreates? a treasure", re.I)
QUESTION = re.compile(r"pay (\{(\d+)\})(?:\?| to prevent this effect)", re.I)
# "you may draw a card unless that player pays {1}", "that player may pay {2}. If the player doesn't, you create a Treasure token"
OPTIONAL = re.compile(r"\bmay pay\b|\bunless\b[^.]*\bpays?\b", re.I)
GIVES = re.compile(r"\b(?:draws?|creates?)\b", re.I)
COUNTERS = re.compile(r"\bcounter\b[^.]*\bunless\b", re.I)


@dataclass(frozen=True)
class Tax:
    """What one permanent of an opponent asks."""
    owner: str
    name: str
    price: int
    draw: bool = False          # for each card we draw; else for a spell we cast
    first: bool = False         # for the first of the turn alone
    noncreature: bool = False
    treasure: bool = False      # they make a Treasure; else they draw a card
    hand: int = 0               # the cards in its owner's hand


def in_play(view: Any, catalogue: Any = None) -> list[Tax]:
    out = []
    for o in getattr(view, "opponents", None) or []:
        for p in (getattr(o, "battlefield", None) or []) if getattr(o, "alive", True) else ():
            for r in getattr(p, "rules", None) or ((catalogue.get(p.name) if catalogue is not None else None) or {}).get("rules") or ():
                text = re.sub(r"<[^>]+>", " ", str(r))
                if (m := IN_PLAY.search(text)) and OPTIONAL.search(text):
                    price = max(0, int(getattr(p, "power", 0) or 0)) if m[3] in "xX" else int(m[3])
                    out.append(Tax(str(getattr(o, "name", "")), p.name, price, m[1] is None, (m[1] or "").lower() == "their first", bool(m[2]),
                                   bool(TREASURE.search(text)), int(getattr(o, "hand_size", 0) or 0)))
    return out


def per_draw(view: Any) -> int:
    """The mana that keeps one draw of ours from giving anything."""
    return sum(t.price for t in in_play(view) if t.draw)


def per_cast(ctx: Any) -> int:
    """The mana that keeps each spell of ours from giving anything; none in goldfish."""
    return 0 if getattr(ctx, "csi_goldfish", False) else sum(t.price for t in in_play(ctx.view, getattr(ctx, "catalogue", None)) if not t.draw and not t.first)


def cost_asked(message: str | None, top: dict, me: str | None) -> str:
    """"{N}" when this question is an opposing trigger that only gives its owner something unless we pay, else ""."""
    m = QUESTION.match((message or "").strip())
    text = str(top.get("ability_text") or "")
    if m is None or (top.get("controller") or top.get("owner")) in (None, "", me) or COUNTERS.search(text) or not GIVES.search(text):
        return ""
    return m[1]


def price_of(it: dict, me: str | None) -> int:
    """The {N} of an optional tax that waits on the stack; 0 for anything else."""
    m = re.search(r"\bpays? (\{\d+\})", str(it.get("ability_text") or ""), re.I)
    return int(m[1][1:-1]) if m and cost_asked(f"pay {m[1]}?", it, me) else 0


def asked(ctx: Any) -> int | None:
    """The {N} of the optional tax this prompt asks about, or None. The pilot's view of the stack: the top is last."""
    top = (getattr(ctx.view, "stack", None) or [None])[-1]
    got = cost_asked(ctx.req.message, top, ctx.view.me.name) if getattr(ctx, "kind", "") == "ask" and isinstance(top, dict) else ""
    return int(got[1:-1]) if got else None


# ---- every way the engine may pay ------------------------------------------------------------------------------------------------
def ways(s: AState, cost: Cost) -> list[AState]:
    """The states `cost` (generic mana only) can leave, one for each way to pay it; [] when it cannot be paid."""
    paid = pay(s, cost)
    if paid is None:
        return []
    out, seen = [paid], {(paid.sources, paid.pool)}
    srcs = [x for x in s.sources if x.name not in HAND_GUIDES and not x.name.endswith(SACRIFICE)]
    for size in range(1, cost.generic + 1):
        for pick in combinations(range(len(srcs)), size):
            use = [srcs[i] for i in pick]
            have = sum(u.amount for u in use)
            if have < cost.generic or any(have - u.amount >= cost.generic for u in use):
                continue
            rest = list(s.sources)
            for u in use:
                rest.remove(u)
            part = pay(replace(s, sources=tuple(use), pool=()), cost)
            if part is None:
                continue
            pool = Counter(dict(s.pool))
            pool.update(dict(part.pool))
            left = replace(part, sources=tuple(rest) + tuple(part.sources)).with_pool(pool)
            if (left.sources, left.pool) not in seen:
                seen.add((left.sources, left.pool))
                out.append(left)
            if len(out) >= WAYS:
                return out
    return out


def survives(s: AState, cost: Cost, wins: Any) -> bool:
    """Whether `wins` holds whichever way `cost` is paid."""
    left = ways(s, cost)
    return bool(left) and all(wins(x) for x in left)


# ---- the answer ------------------------------------------------------------------------------------------------------------------
def answer(ctx: Any, n: int, pos: Any = None) -> tuple[bool, str]:
    """(whether {n} is paid, why), for every deck, wherever the question comes up. ``pos``: the committed win's own position, whose engine may run.
    A win that the card model holds is asked before (player._win_tax)."""
    from . import coordinator, cushion, optional_pay, win_exec
    from .modules import restart_need
    mem, turn = ctx.memory.__dict__, ctx.view.turn
    if attack_next(ctx):
        return False, "not after the finisher: the attack is next, and paying could tap an attacker"
    run = mem.get(cushion.LOOP_MEM) or {}
    if run.get("turn") == turn:
        # what the loop goes on with is kept (round 9 fresh-09 row 206: the tax took the pool with Basalt Monolith tapped, and the untap was never paid)
        keep, why = restart_need(ctx, str(run.get("deck") or ""))
        colours = {c: int(k) for c, k in (run.get("reserve") or {}).items()}
        return from_loop(ctx, n, keep + sum(colours.values()), [frozenset(c) for c, k in colours.items() if c in "WUBRG" for _ in range(k)], why)
    if ctx.p("csi_goldfish", 0):
        return False, "nobody at this table does anything with what it gives"
    rest = under_way(ctx)
    if pos is not None and win_exec.runs(pos):
        return from_loop(ctx, n, win_exec._turns_over(pos), [p for _name, pips, _g in rest for p in pips if len(p)], "the next untap")
    if stance(ctx) == "keep":
        return False, "the mana is kept, as was decided where this win began (posture)"
    acts = engine_acts(ctx)
    if acts:
        return beside_engine(ctx, n, acts)
    if not rest:
        return optional_pay.idle(ctx, n)
    plan = coordinator.win_plan(ctx.memory)
    if (plan is None or plan.turn != turn or plan.rank == coordinator.plans.SETUP) and (name := optional_pay.stays_tapped(ctx)):
        return False, f"the engine could tap {name}, which does not untap, and our next turn needs it"
    return optional_pay.check(ctx, n, plays_all=rest, whole=True)


def attack_next(ctx: Any) -> bool:
    """The finisher of this turn's win is cast, and the attack is what is left. The engine taps creatures for a tax with enough mana floating too (tr-r22
    ia-seen-05 s1 row 71: Birds of Paradise over a floating {G}; tr-r07acc gf-seen-single g01 row 989: Prophet of Distortion, after Finale of Devastation)."""
    from . import coordinator, rogthras
    mem, turn = ctx.memory.__dict__, ctx.view.turn
    kin, plan = mem.get("csi_kinnan") or {}, coordinator.win_plan(ctx.memory)
    step = getattr(plan.act, "step", None) if plan is not None and plan.turn == turn else None
    return bool(kin.get("finale_cast") and kin.get("turn") == turn or (mem.get(rogthras.MEM) or {}).get("finale_turn") == turn
                or plan is not None and plan.turn == turn and plan.attacking or step is not None and step.kind == "finish")


def from_loop(ctx: Any, n: int, keep: int, pips: list, why: str = "") -> tuple[bool, str]:
    """Whether the floating mana of an endless loop covers {n} beside the ``keep`` it goes on with, while the coloured ``pips`` still to come, which
    the loop may not make, stay payable: the engine may take the {n} from our lands all the same."""
    from . import held_mana, optional_pay, resources
    floats = len(resources.pool_units(held_mana.free(ctx)))
    what = f"{floats} floating, {keep} kept{f' with {why}' if why and keep else ''}"
    if floats < n + keep:
        return False, f"the loop has no {{{n}}} beyond what it goes on with ({what})"
    ok, broken = optional_pay.check(ctx, n, plays_all=[("the win's colours", pips, 0)]) if pips else (True, "")
    return (True, f"from the floating pool of our loop ({what}): the opponent gets nothing") if ok else (False, broken)


def engine_acts(ctx: Any) -> list:
    """What is still to come of a blink engine's plan (win_loops), its taps and payments named one by one."""
    from . import coordinator
    plan = coordinator.win_plan(ctx.memory)
    if plan is None or plan.turn != ctx.view.turn or not plan.route.steps or any(s.act is None for s in plan.route.steps):
        return []
    return [s.act for s in plan.route.steps[1:]]


def beside_engine(ctx: Any, n: int, acts: list) -> tuple[bool, str]:
    """Whether {n} is paid while such a plan is under way: only from what it never uses. It names every tap, so a source of its own that the engine could
    take for the tax holds it, and so does floating mana that a later step is paid with (tr-v9 ia-fresh-13 s1 row 249: "nothing of ours can use that
    mana", Selvala was tapped for it, and Sisay's search, the next step of the win, was never paid)."""
    from . import held_mana, optional_pay, resources
    used = {str(i) for a in acts for i in (a.pid, a.target if a.kind == "crew" else "") if i}
    have = [s for s in resources.read(ctx, relic=True) if s.spend not in ("other", "creature_ability")]
    if mine := next((s for s in have if s.id in used or s.key in used), None):
        return False, f"the engine could tap {mine.name}, which the win under way taps itself"
    pool, free = resources.floating(ctx), resources.pool_units(held_mana.free(ctx))
    rest = sum(len(u) for _n, u in resources.group_units(have))
    if len(free) + rest < n:
        return False, f"{len(free) + rest} free for it, {n} asked"
    for part in optional_pay._floats(free, n):
        if n - len(part) <= rest and not _runs_on(pool - Counter(c for u in part for c in u), acts):
            return False, "the win under way is paid with that mana"
    return True, "the win under way uses neither that mana nor what could be tapped for it"


def _runs_on(pool: Counter, acts: list) -> bool:
    """Whether every payment of the plan is there when its step comes."""
    pool = Counter(pool)
    for a in acts:
        for c in a.words:
            if pool[c] <= 0:
                return False
            pool[c] -= 1
        if a.kind in ("tap", "crew", "food", "grave"):
            pool.update(a.split or ({a.colour: 1} if a.colour else {}))
    return True


def under_way(ctx: Any) -> list[tuple[str, list, int]]:
    """What the committed win or set-up, or the exchange of our hand under way, still pays for: up to its engine in full, after it the colours."""
    from . import coordinator, exchange, payment
    from .sisay_dev import parse_cost
    turn, out, runs = ctx.view.turn, [], False
    plan = coordinator.win_plan(ctx.memory)
    if plan is not None and plan.turn == turn:
        for i, s in enumerate(plan.route.steps):
            runs = runs or s.kind in ("engine", "bounce")
            if i and s.cost and s.kind not in ("engine", "bounce"):
                pips, generic = parse_cost(s.cost.replace("{X}", "{%d}" % (s.x or 0)))
                if pips or not runs:
                    out.append((s.name or s.label(), pips, 0 if runs else generic))
    began, wheel = ctx.memory.__dict__.get(exchange.MEM) or (None, "")
    if began == turn and ctx.view.my_turn and wheel in {h.name for h in ctx.view.hand}:
        out.append((wheel, *parse_cost(str(payment._card(ctx, wheel).get("mana_cost") or ""))))
    return out


def prompt(spec: Any, ctx: Any, n: int) -> list:
    """The rule's answer to the question, where no executor has answered it."""
    top = ctx.view.stack[-1]
    try:
        yes, why = answer(ctx, n)
    except Exception as e:  # noqa: BLE001 - declined: that costs nothing we have
        ctx.memory.unsupported[f"tax_error:{type(e).__name__}"] += 1
        yes, why = False, "it could not be weighed"
    log = ctx.memory.__dict__.setdefault("csi_tax_log", {"turn": None, "paid": 0, "declined": 0})
    if log.get("turn") != ctx.view.turn:
        log.update(turn=ctx.view.turn, paid=0, declined=0)
    log["paid" if yes else "declined"] += 1
    who = f"{top.get('source_card') or top.get('name') or 'the trigger'}'s {{{n}}}"
    return [spec.rec({"choice": "yes" if yes else "no"}, 1000.0, f"tax: pay {who}: {why}" if yes else f"tax: {who} not paid: {why}", csi_level=3)]


def unheld(ctx: Any, recs: Iterable) -> list:
    """The older advisers' words against a spell because of an optional tax ("cannot pay the {4} tax; casting it gives them value")."""
    names = {t.name for t in in_play(ctx.view, getattr(ctx, "catalogue", None))} if getattr(ctx, "kind", "") == "priority" else ()

    def says(r: Any) -> bool:
        f = r.features or {}
        f = f.get("state") if isinstance(f.get("state"), dict) else f
        return r.score < 0 and f.get("restriction") == "cast" and "tax" in f and f.get("restricted_by") in names
    return [r for r in recs if says(r)] if names else []


# ---- the one decision that a training may move -----------------------------------------------------------------------------------
WAITS = "the win waits a turn: what its taxes give away weighs more (posture)"
MEM = "csi_taxes"               # what was decided where the win or set-up of this turn began
ANSWER = 0.15                   # the chance that a card nobody has seen stops a win (interact/threats.py counts with the same)
PER_MANA = 0.15                 # what one mana of ours is worth beside that chance
TURN = 0.1                      # what a turn costs us when no opponent is near a win; with one a turn away it is all we have


def given(taxes: Iterable[Tax], casts: Iterable[bool], draws: int, before: int = 0) -> list[Tax]:
    """One entry for each question the plan will raise. ``casts``: its spells, whether each is a creature; ``before``: what we have cast this turn."""
    casts, out = list(casts), []
    for t in taxes:
        n = draws if t.draw else sum(not (c and t.noncreature) for c in casts)
        out += [t] * (min(n, 0 if before else 1) if t.first else n)
    return out


def unpaid(asks: Iterable[Tax], mana: int) -> list[Tax]:
    """What still goes to an opponent when ``mana`` pays the cheapest questions first."""
    out = []
    for t in sorted(asks, key=lambda t: t.price):
        if t.price <= mana:
            mana -= t.price
        else:
            out.append(t)
    return out


def harm(gifts: Iterable[Tax]) -> float:
    """The chance that these gifts bring an answer their owners do not hold already. A Treasure counts as a card: it pays for one."""
    out = 1.0
    for hand, k in Counter((t.owner, t.hand) for t in gifts).items():
        out *= 1.0 - (1.0 - ANSWER) ** hand[1] * (1.0 - (1.0 - ANSWER) ** k)
    return 1.0 - out


def starts(player: Any, ctx: Any, route: Any, card: Any) -> bool:
    """``begins`` for a route: what it casts, draws and pays before its engine runs."""
    from . import resources
    casts, draws, other = [], 0, 0
    for s in route.steps:
        kind, act = s.kind, getattr(s, "act", None)
        if kind in ("engine", "bounce") or act is not None and act.kind != "cast":
            break
        price = len(act.words) if act is not None else resources.parse(s.cost or "", s.x or 0).total
        if kind == "cast" or act is not None:
            casts.append((s.name or act.name, "Creature" in ((card(s.name or act.name) or {}).get("types") or ()), price))
        else:
            draws, other = draws + (kind == "draw"), other + price
    return begins(player, ctx, casts, draws, other)


def begins(player: Any, ctx: Any, casts: list[tuple[str, bool, int]], draws: int, other: int = 0) -> bool:
    """Whether a win or set-up that was found starts now; False: it waits a turn for the mana its taxes ask. Asked once, where it would start, and
    never while it runs. ``casts``: (card, whether a creature, its mana); ``other``: the mana of its other steps. Public information only."""
    from . import posture, unpayable
    mem, view = ctx.memory.__dict__, ctx.view
    got = mem.get(MEM) or {}
    if got.get("turn") == view.turn:
        return got["choice"] != "wait"
    held = posture.held(ctx.memory)
    x = held.posture.taxes * 2 * held.strengths["taxes"] if held is not None and not player.goldfish else 0.0
    x = max(-1.0, min(1.0, x))
    if not x and getattr(player, "points", None) is None or player.goldfish or not view.my_turn or view.stack:
        return True
    asks = given(in_play(view, ctx.catalogue), [body for _n, body, _c in casts], draws, unpayable.casts_now(ctx))
    if not asks:
        return True
    cost = other + sum(c for _n, _b, c in casts)
    now, later = mana(ctx)
    gifts, then = unpaid(asks, max(0, now - cost)), unpaid(asks, max(0, later - cost))
    threat = player.csi.interact.nearest_win(ctx)
    # x / (1 - x) is the price put on what the gifts can do: nothing at 0, its own worth at .5, more than any other reason at 1
    saved, turn = harm(gifts) - harm(then), TURN + min(1.0, threat) * (1 - TURN)
    choice = "start"
    if x > 0 and got.get("choice") != "wait" and threat < 1 and saved > 0 and x * saved > (1 - x) * turn:
        choice = "wait"                         # once: the next turn it starts whatever is asked
    elif x < 0 and (1 + x) * harm(asks) < -x * PER_MANA * sum(t.price for t in asks):
        choice = "keep"
    mem[MEM] = {"turn": view.turn, "choice": choice, "cards": [n for n, _b, _c in casts], "asks": len(asks), "price": sum(t.price for t in asks), "spare": max(0, now - cost),
                "spare_next": max(0, later - cost), "gives": len(gifts), "gives_next": len(then), "threat": round(threat, 3)}
    return choice != "wait"


def mana(ctx: Any) -> tuple[int, int]:
    """(our mana now, our mana on our next turn: every source untapped, and a land in hand played by then)."""
    from . import optional_pay, resources
    after = sum(len(u) for _n, u in resources.group_units(resources.read(ctx, relic=True, fetch=True, tapped=True)))
    lands = sum(1 for h in ctx.view.hand if h.is_land)
    return optional_pay.untapped_total(ctx), after + min(lands, 1 + (not ctx.view.land_drops_used))


def stance(ctx: Any) -> str:
    got = ctx.memory.__dict__.get(MEM) or {}
    return got["choice"] if got.get("turn") == ctx.view.turn else ""


def waits(ctx: Any) -> bool:
    return stance(ctx) == "wait"


def held_back(player: Any, ctx: Any) -> list:
    """While a win waits a turn, nothing of it is cast alone and no other way to it is begun: our spells wait, but for a permanent that goes on making
    mana. Lands are played, and what is on the stack is answered."""
    if ctx.kind != "priority" or ctx.view.stack or not waits(ctx):
        return []
    from ..generalist.core import choice_key
    from . import payment
    from .validate import _casts

    def lasting(c: dict) -> bool:
        card = payment._card(ctx, str(c.get("name")))
        text = " ".join(str(r) for r in card.get("rules") or []).lower()
        return not {"Instant", "Sorcery"} & set(card.get("types") or []) and ("add {" in text or "add one mana" in text) and "sacrifice" not in text
    return [player.csi.rec({"choice": choice_key(c)}, -1000.0, "the win waits a turn for the mana its taxes ask (posture)", csi_level=2, any_payment=True)
            for c in ctx.choices or [] if (c.get("action") == "commander" or _casts(c)) and not lasting(c)]


def record(ctx: Any) -> dict | None:
    """What was decided this turn, with what it was decided on."""
    got = ctx.memory.__dict__.get(MEM) or {}
    return {k: v for k, v in got.items() if k != "turn"} if got.get("turn") == ctx.view.turn else None


def table(ctx: Any) -> dict[str, Any]:
    """For the record a training reads: the optional taxes in play, and what the win or set-up found this turn would give away."""
    return {"in_play": [{"seat": t.owner, "price": t.price, "for": "draw" if t.draw else "cast", "first": t.first, "noncreature": t.noncreature,
                         "gives": "treasure" if t.treasure else "card", "hand": t.hand} for t in in_play(ctx.view, getattr(ctx, "catalogue", None))],
            "plan": record(ctx)}
