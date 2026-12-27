"""The committed win executor's hands: a verified step (``win_search.Step``) as the engine's next action, and the prompts that
step raises answered from it.

``next_action`` turns the committed route into one priority decision. With an engine live it computes what the step costs in
the engine's colourless mana (the generic part, {C}, and a colour maker's cost a coloured pip) and turns the engine over until
the pool holds exactly that: the fuel is what the step needs, never a fixed number. Every payment is an explicit mana plan:
the bridge's own auto-tap uses only {T} abilities, so Stonework Packbeast's {2} filter must be named, and a cancelled cast
hides that card until the turn ends (runs/combo-audit/null-casts.md G2). An action without a payment carries ``auto_tap``,
which clears a plan the bridge still holds (G1).

``answer`` reads the prompt against the step that was issued: X, the card a search, copy or dig takes, what is sacrificed,
colours, the ability picked, taxes. A prompt it does not know is left to the ordinary handlers.

The commitment itself (when it starts, holds, replans and ends) is the coordinator's (``coordinator.win_step``).
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field, replace
from typing import Any

from ..generalist.core import choice_key
from . import modules as M
from . import resources as R
from . import tax_ways
from . import win_deckout
from . import win_loops
from . import win_search as W
from .win_deckout import NOTHING, gives_flash

TAPS_A_LOOP = 3                 # bridge decisions one engine cycle takes: tap, untap, let the untap resolve
WAIT, ACT = "wait", "act"


@dataclass
class Act:
    """One decision: the action, why, and the step it belongs to (None: an engine cycle or a wait)."""
    action: dict
    why: str
    step: Any = None
    colours: list = field(default_factory=list)     # what each colour prompt of this payment is answered with
    ability: str = ""                               # text of the ability to pick when the permanent offers several
    need: int = 0                                   # colourless mana the step waits for (the engine runs until then)
    spared: frozenset = frozenset()                 # permanents the payment taps for their own mana: Springleaf Drum taps another
    bonus: list = field(default_factory=list)       # the colours named for Kinnan's extra mana in this payment


def _norm(s: Any) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower()).strip()


def _choice(ctx: Any, *, pid: str = "", name: str = "", actions: tuple = ()) -> dict | None:
    for c in ctx.choices:
        if pid and str(c.get("id")) != str(pid):
            continue
        if name and _norm(c.get("name")) != _norm(name):
            continue
        if actions and c.get("action") not in actions:
            continue
        return c
    return None


def _send(c: dict, plan: str | None) -> dict:
    return {"choice": choice_key(c), "mana_plan": plan} if plan else {"choice": choice_key(c), "auto_tap": True}


# ---- payments from a live engine ------------------------------------------------------------------------------------

@dataclass
class LivePay:
    plan: str
    need: int                       # colourless the pool must hold
    colours: list
    short: str = ""                 # a colour the pool still lacks (a rock loop makes it)
    mixed: bool = False             # paid from the pool alone, any colour for the generic part


def live_pay(pos: W.Pos, cost: str, x: int = 0, step: W.Step | None = None, reserve: int = 0) -> LivePay | None:
    """``cost`` at ``x`` paid from the pool's colourless, a colour maker's filter a coloured pip, or (without one) the
    coloured sources the search chose. ``reserve``: colourless that must stay (the next untap of a tapped engine)."""
    k = R.parse(re.sub(r"\{[XY]\}", "", cost))
    n_x = len(re.findall(r"\{X\}", cost, re.I))
    generic = k.generic + n_x * x
    pips = [p for p in k.pips if p != R.COLOURLESS]
    colourless = len(k.pips) - len(pips)
    words = Counter({c: n for c, n in pos.pool.items() if n > 0})
    conv = pos.converter()
    # rocks that make no colourless pay from the pool as it is, a colour maker in play or not (tr-trykin-1 seen-07: with
    # Stonework Packbeast out, 735 green stood in the pool and the draw waited for colourless until the game was a draw)
    loop = W.colour_pair(pos) if conv is None or pos.rock == "bounce" and W.bounce_pair(pos) is None else None
    if loop is not None and (pips or pos.rock == "bounce"):
        return _pool_pay(pos, generic + colourless, pips, loop, reserve)
    plan: list[str] = []
    colours: list[str] = []
    tail: list[str] = []
    need = generic + colourless
    if conv is not None:
        c = M.converter(pos.rules(conv))
        for p in pips:
            have = next((s for s in sorted(p) if words.get(s, 0) > 0), None)
            if have:
                words[have] -= 1
                tail.append(R.POOL_WORDS[have])
                continue
            plan += [str(conv.id)] + ["COLORLESS"] * c.cost
            colours.append(sorted(p, key=lambda s: "GUWBR".index(s))[0])
            need += c.cost
    elif pips:
        phyrexian = [m for m in re.findall(r"\{[WUBRG]/P\}", cost)]
        pay = step.pay if step is not None and step.pay is not None else None
        if pay is None or any(str(s.id).startswith("~") for s, _c in pay.taps) or (pos.any and not pay.taps):
            bodies = {str(b.id) for b in pos.bf if b.is_creature}
            pay = R.pay(R.Cost(tuple(pips), 0), pos.sources(), Counter({c: n for c, n in words.items() if c != "C"}),
                        life=pos.life, floor=1, prefer=[s.key for s in pos.sources() if s.key not in bodies])
        if pay is None and phyrexian and len(phyrexian) == len(pips):
            pass                                    # the engine asks for the 2 life
        elif pay is None or not pay.explicit:
            return None
        else:
            tail = [w for w in pay.words if w != "COLORLESS"] + [e for e in pay.entries if e]
            colours = list(pay.colours)
    plan = ["COLORLESS"] * (generic + colourless) + plan + tail
    return LivePay(",".join(plan), need + reserve, colours)


def _pool_pay(pos: W.Pos, generic: int, pips: list, loop: tuple, reserve: int) -> LivePay:
    """A cost paid from the pool alone while two rocks return each other: each pip by its colour, the rest by what is left.
    ``reserve`` stays: colourless for the next untap of a tapped engine; for the loop's own next cast whatever colour is left (tr-r14 ia-fresh-03: a draw took all four
    green of Fellwar Stone and Mox Opal, and nothing cast the Stone again)."""
    left = Counter({c: n for c, n in pos.pool.items() if n > 0})
    words, short = [], ""
    if reserve and len(loop) > 3:           # the next cast may ask for a colour (a creature that only returns the other card)
        for p in sorted(R.parse(W.cost_of(pos, loop[0] if loop[0] in pos.hand else loop[1])).pips, key=len):
            have = max((s for s in sorted(p) if left[s] > sum(q == p for q in pips)), key=lambda s: left[s], default=None)
            if have is None:
                short = short or next((s for s in sorted(p) if s in loop[2]), "")
                continue
            left[have] -= 1
            reserve -= 1
    for p in sorted(pips, key=len):
        have = max((s for s in sorted(p) if left[s] > 0), key=lambda s: left[s], default=None)
        if have is None:
            short = short or next((s for s in sorted(p) if s in loop[2]), "")
            continue
        left[have] -= 1
        words.append(R.POOL_WORDS[have])
    spare = Counter(left)
    for c in ("C", *(sorted("WUBRG", key=lambda c: -spare[c]) if pos.rock == "bounce" else ())):
        k = min(reserve, spare[c])
        spare[c] -= k
        reserve -= k
    for c in ("C", *sorted("WUBRG", key=lambda c: -spare[c])):
        k = min(generic, spare[c])
        words += [R.POOL_WORDS[c]] * k
        generic -= k
    if pos.rock != "bounce":
        reserve = 0
    need = max(1, pos.pool.get("C", 0) + generic) if generic or short or reserve else 0
    return LivePay(",".join(words), need, [], short, True)


def _paid_tap(pos: W.Pos, up: Any, colour: str) -> W.Step | None:
    """The tap of a loop rock that costs mana itself (Simic Signet), paid from the pool: colourless first, then what there is most of,
    the colour we want last. None when the pool does not hold it: the rock is only returned then."""
    s = next((s for s in sorted((s for s in pos.sources() if s.key == str(up.id) and W.paid_tap(s) and s.amount > s.cost.total),
                                key=lambda s: (colour not in s.colours, -s.amount, s.index))), None)
    have = pos.pool - pos.held()
    order = sorted((c for c in have if have[c] > 0), key=lambda c: (c != "C", c == colour, -have[c], c))
    words = [c for c in order for _ in range(have[c])][:s.cost.total if s is not None else 0]
    if s is None or len(words) < s.cost.total:
        return None
    c = colour if colour in s.colours else min(s.colours & set(R.POOL_WORDS), default="C")
    lines = R.mana_lines(pos.rules(up))
    split = Counter(c if c in u else min(u) for u in s.units) + Counter([c] if s.extra else [])
    return W.Step("loop", up.name, act=win_loops.LoopAct("tap", str(up.id), up.name, words=words, colour=c, split=dict(split),
                                                         text=win_loops._wanted(lines[s.index]) if s.index < len(lines) else ""))


def _pair_tick(ctx: Any, pos: W.Pos, colour: str) -> Act | None:
    """One action of the coloured rock loop: float the mana of the rock in play, else cast the one in hand (its trigger
    returns the other)."""
    loop = W.colour_pair(pos)
    if loop is None:
        return None
    if pos.rock and pos.rock != "bounce":   # one of the two is endless alone (Basalt Monolith with Kinnan) and no source then: in this loop it is one
        pos = pos.copy()
        pos.rock, pos._src = "bounce", None
    a, b = loop[:2] if loop[0] in pos.hand else (loop[1], loop[0])
    up = next((p for p in pos.bf if p.name == b), None)
    k = R.parse(W.cost_of(pos, a))
    if len(loop) > 3:                       # what the last cast untapped makes its mana before the next one untaps it again
        want = next((c for p in sorted(k.pips, key=len) if not any(pos.pool.get(c, 0) > 0 for c in p) for c in sorted(p)), "") or colour
        ids = pos.untapped_by_spells()
        got = sorted((s for s in pos.sources() if s.key in ids and W.free_tap(s) and s.colours),
                     key=lambda s: (want not in s.colours, -s.amount, s.key, s.index))
        if got:
            tap = win_deckout._tap(pos, got[0], want if want in got[0].colours else min(got[0].colours))
            action = win_loops.action(ctx, tap.act)
            return Act(action, f"engine: {tap.label()}", tap) if action is not None else None
    if up is not None and not up.tapped:
        got = [s for s in pos.sources() if s.key == str(up.id) and not s.cost.total and not s.sac and not s.life and not s.spend and s.crew is None]
        got.sort(key=lambda s: (colour not in s.colours, -s.amount, s.index))
    else:
        got = []
    if got:                                 # Mox Opal below three artifacts makes nothing and is only cast and returned
        src = got[0]
        c = colour if colour in src.colours else min(src.colours & set(R.POOL_WORDS), default="C")
        lines = R.mana_lines(pos.rules(up))
        act = win_loops.LoopAct("tap", str(up.id), b, colour=c, split={c: src.amount},
                                text=win_loops._wanted(lines[src.index]) if src.index < len(lines) else "")
        return Act(win_loops.action(ctx, act), f"engine: float {b} for {c}", W.Step("loop", b, act=act))
    paid = _paid_tap(pos, up, colour) if up is not None and not up.tapped else None
    if paid is not None:
        return Act(win_loops.action(ctx, paid.act), f"engine: {paid.label()}", paid)
    ch = _choice(ctx, name=a, actions=("cast",))
    if ch is None:
        return None
    pay = _pool_pay(pos, k.generic, [p for p in k.pips if p != R.COLOURLESS], loop, 0) if len(loop) > 3 else \
        _pool_pay(pos, k.generic + len(k.pips), [], loop, 0)
    if pay.need:
        got = R.pay(k, pos.sources(), pos.pool, life=pos.life, floor=1)
        if got is None or not R.plan_of(got):
            return None
        return Act(_send(ch, R.plan_of(got)), f"engine: cast {a}, return {b}", step=W.Step("bounce", a, picks=(b,)), colours=list(got.colours))
    return Act(_send(ch, pay.plan or None), f"engine: cast {a}, return {b}", step=W.Step("bounce", a, picks=(b,)))


# ---- the engine -----------------------------------------------------------------------------------------------------

def tick(ctx: Any, pos: W.Pos, need: int, first: W.Step | None = None) -> Act | None:
    """One action of the live engine towards ``need`` colourless."""
    c_pool = pos.pool.get("C", 0)
    if pos.rock == "bounce":
        return _bounce_tick(ctx, pos, need) if W.bounce_pair(pos) is not None else _pair_tick(ctx, pos, "G")
    perm = next((p for p in pos.bf if str(p.id) == pos.rock), None)
    rock = M.untap_rock(pos.rules(perm)) if perm is not None else None
    if rock is None:
        return None
    c = _choice(ctx, pid=pos.rock)
    if c is None and not perm.tapped:
        return None
    if not perm.tapped:
        # the engine lists both abilities of an untapped rock; a one-word plan makes the bridge take the first, the mana
        a = _send(c, "COLORLESS")
        return Act(a, f"engine: tap {perm.name} (pool {c_pool} of {need})", ability="add", need=need)
    if c is not None and c_pool >= rock.untap:
        return Act(_send(c, ",".join(["COLORLESS"] * rock.untap)), f"engine: untap {perm.name} (pool {c_pool} of {need})",
                   ability="untap", need=need)
    # the first untap is paid as the search paid it: that payment left what the later steps need
    pay = first.pay if first is not None and first.kind == "engine" and first.pay is not None else \
        next(iter(W.pays(pos, "{%d}" % rock.untap, exclude=[str(perm.id)], ability=True)), None)
    if c is None:
        # not listed: the engine counts one mana a tap, whatever Nyxbloom Ancient and Kinnan add to it. In the pool it sees it
        tap = float_next(pos, W.Step("engine", perm.name, pid=str(perm.id), cost="{%d}" % rock.untap, pay=pay))
        a = win_loops.action(ctx, tap.act) if tap is not None else None
        return Act(a, f"engine: {tap.label()} for the first untap of {perm.name}", tap, need=need) if a is not None else None
    plan = R.plan_of(pay) if pay is not None else None
    if not plan:
        return None
    return Act(_send(c, plan), f"engine: first untap of {perm.name}", ability="untap", colours=list(pay.colours), need=need)


def _bounce_tick(ctx: Any, pos: W.Pos, need: int) -> Act | None:
    """Cast the rock in hand, paid by the one in play, and return that one to hand with the bounce trigger."""
    pair = W.bounce_pair(pos)
    if pair is None:
        return None
    a, b = pair
    c = _choice(ctx, name=a, actions=("cast",))
    other = next((p for p in pos.bf if p.name == b), None)
    if c is None or other is None:
        return None
    price = R.parse(W.cost_of(pos, a)).total
    src = [s for s in pos.sources() if s.id == str(other.id)]
    if src and not other.tapped and W.tap_yield(pos, b):
        plan = [src[0].entry] + ["COLORLESS"] * max(0, price - src[0].amount)
    elif pos.pool.get("C", 0) >= price:
        plan = ["COLORLESS"] * price
    else:
        pay = R.pay("{%d}" % price, pos.sources(), pos.pool, life=pos.life, floor=1)
        plan = [R.plan_of(pay)] if pay is not None and R.plan_of(pay) else []
        if not plan and price:
            return None
    return Act(_send(c, ",".join(plan)), f"engine: cast {a}, return {b} (pool {pos.pool.get('C', 0)} of {need})",
               step=W.Step("bounce", a, picks=(b,)), need=need)


def live(pos: W.Pos, step: W.Step) -> W.Pos:
    q = pos.copy()
    q.inf, q.rock = True, ("bounce" if step.kind == "bounce" else step.pid)
    q._src = None
    q.net = next((n for n, p, _r in W.engines(pos) if str(p.id) == step.pid), 1)
    return q


# ---- speeding the engine up -----------------------------------------------------------------------------------------

def faster(pos: W.Pos, ahead: int) -> W.Step | None:
    """A mana multiplier (Nyxbloom Ancient) or a copy of one worth casting now: what it costs the engine is less than
    what it saves over ``ahead`` colourless still to make. They are the finish's tramplers too, so nothing is wasted."""
    if pos.rock == "bounce":
        return None
    rock = next((M.untap_rock(pos.rules(p)) for p in pos.bf if str(p.id) == pos.rock), None)
    if rock is None:
        return None
    m, b = pos.multiplier, pos.bonus
    conv = pos.converter()
    fee = M.converter(pos.rules(conv)).cost if conv is not None else 0
    if conv is None:
        return None
    best = None
    creature_only = pos.hate.noncreature_left < 90 or pos.hate.spells_left < 90
    if pos.hate.spells_left < 90:
        return None
    for n in sorted(set(pos.hand)):
        c = pos.card(n)
        if not W.castable_now(pos, n) or (creature_only and "Creature" not in (c.get("types") or [])):
            continue
        k, picks = M.tap_multiplier(c.get("rules")), ()
        if k <= 1:
            cl = M.clone(c.get("rules"))
            if cl is None or cl.cost or cl.theirs or win_loops.by_spent(c):    # its copy would need an X: no step for that here
                continue
            t = next((p for p in pos.bf if M.tap_multiplier(pos.rules(p)) > 1 and W.may_copy(pos, cl, p)), None)
            if t is None:
                continue
            k, picks = M.tap_multiplier(pos.rules(t)), (t.name,)
        cost = R.parse(W.cost_of(pos, n))
        price = cost.generic + fee * len(cost.pips)
        now, then = M.engine_net(rock, b, m), M.engine_net(rock, b, m * k)
        saved = ahead / now - ahead / then - price / now
        if saved > 1 and (best is None or saved > best[0]):
            best = (saved, W.Step("cast", n, cost=W.cost_of(pos, n), picks=picks))
    return best[1] if best else None


# ---- the next action ------------------------------------------------------------------------------------------------

def next_action(ctx: Any, pos: W.Pos, route: W.Route) -> tuple[Act | None, str]:
    """The route's first step as an action now, or (None, why it is impossible)."""
    act, why = _next_action(ctx, pos, route)
    if act is not None and _going_nowhere(ctx, pos, route, act):
        return None, f"{route.steps[1].label()}: {TURNS} actions of the engine have not brought its cost any nearer"
    tap = _stray_index(ctx, pos, act) if act is not None else None
    return (tap, "") if tap is not None else (act, why)


def reach_action(ctx: Any, pos: W.Pos, route: W.Route) -> tuple[Act | None, str]:
    """``win_search.reach``'s step as an action now: the engine is only as far turned as this one step costs."""
    first, step = route.steps
    return _live_step(ctx, live(pos, first), step, first)


TURNS = 24                      # engine actions in a row that leave the next step's cost as far away as it was


def _missing(pos: W.Pos, act: Act, step: W.Step) -> int:
    """How far the pool is from what the engine runs for: the colourless mana it counts to, else the symbols of the step's cost."""
    if act.need:
        return max(0, act.need - pos.pool.get("C", 0))
    left = Counter({c: n for c, n in pos.pool.items() if n > 0})
    c = R.parse(step.cost or "", step.x or 0)
    short = 0
    for p in sorted(c.pips, key=len):
        have = max((s for s in sorted(p) if left[s] > 0), key=lambda s: left[s], default=None)
        if have is None:
            short += 1
        else:
            left[have] -= 1
    return short + max(0, c.generic - sum(left.values()))


def _going_nowhere(ctx: Any, pos: W.Pos, route: W.Route, act: Act) -> bool:
    """The engine turns and the step it turns for comes no nearer: something in the game does not do what the plan counts on. The
    pool grows at every turn, so no position repeats, and only this sees it (tr-r15 ia-fresh-01: Mox Amber gave green, the draw
    asked for blue, 163 turns until the server gave up). Counted once a turn, so the same plan is not begun again either."""
    memory = getattr(ctx, "memory", None)
    if memory is None:                      # asked outside a game: nothing to count
        return False
    mem = memory.__dict__.setdefault("csi_engine_turns", {})
    if act.step is not None and act.step.kind not in ("engine", "bounce", "loop"):
        mem.clear()                         # the step is made: a dig that misses leaves the library as large as it was
        return False
    if len(route.steps) < 2 or not (act.step is None or act.why.startswith("engine: ")):
        return False
    step = route.steps[1]
    turn = getattr(ctx.view, "turn", None)
    if mem.get("turn") != turn:
        mem.clear()
        mem["turn"] = turn
    key = (step.key, step.x, pos.lib_size, len(pos.gy))
    gap = _missing(pos, act, step)
    best, n = mem.get(key, (gap + 1, 0))
    mem[key] = (gap, 0) if gap < best else (best, n + 1)
    return mem[key][1] > TURNS


def _stray_index(ctx: Any, pos: W.Pos, act: Act) -> Act | None:
    """The last tap of a spell's payment, floated first, when the plan names it by an ability index and a bounce trigger of ours will
    ask for its mode. The engine asks which ability only when several fit; otherwise the bridge still holds the index and answers
    the next question with it: "Done", and nothing comes back (tr-r13 fresh-02: Hullbreaker Horror left Mox Opal in play)."""
    last = str(act.action.get("mana_plan") or "").rpartition(",")[2]
    c = next((c for c in ctx.choices if choice_key(c) == act.action.get("choice")), None)
    if not re.search(r":[1-9]\d*$", last) or c is None or c.get("action") not in ("cast", "commander") or \
            not any(M.spell_bounce(pos.rules(p)) for p in pos.bf):
        return None
    s = next((s for s in pos.sources() if s.entry == last), None)
    if s is None or s.cost.total or s.spend or s.crew is not None or len({frozenset(u) for u in s.units}) != 1:
        return None
    colour = act.colours[-1] if s.prompt and act.colours and act.colours[-1] in s.colours else sorted(s.colours)[0]
    tap = win_deckout._tap(pos, s, colour)
    a = win_loops.action(ctx, tap.act)
    return Act(a, f"{tap.label()} (for {act.why})", tap, spared=act.spared) if a is not None else None


def _next_action(ctx: Any, pos: W.Pos, route: W.Route) -> tuple[Act | None, str]:
    if pos.hate.per_spell:
        route = replace(route, steps=[W.as_of_now(pos, s) for s in route.steps[:2]] + list(route.steps[2:]))
    first = route.steps[0]
    if first.act is not None:
        a = win_loops.action(ctx, first.act)
        return (Act(a, first.label(), first), "") if a is not None else (None, f"{first.label()}: the engine does not offer it")
    if first.kind not in ("engine", "bounce"):
        return _finite(ctx, pos, first, route.steps[1:])
    q = live(pos, first)
    if len(route.steps) < 2:
        return None, "no step after the engine"
    step = route.steps[1]
    left = pos.lib_size if step.kind in ("draw", "dig") else 0
    ahead = left * (R.parse(step.cost).total + (0 if pos.goldfish else 2 * pos.hate.draw_tax)) if step.kind == "draw" else \
        18 * (R.parse(step.cost).total + 2) if step.kind == "dig" else 0
    if step.kind in ("finish", "drawx"):
        ahead = step.x
    up = faster(q, ahead) if ahead else None
    if up is not None and not (step.kind == "cast" and step.name == up.name):
        step = up
    got, why = _live_step(ctx, q, step, first)
    if got is not None:
        return got, ""
    return None, why


def _live_step(ctx: Any, q: W.Pos, step: W.Step, first: W.Step | None = None) -> tuple[Act | None, str]:
    """``step`` once the pool pays it, else one engine action towards it."""
    perm = next((p for p in q.bf if str(p.id) == q.rock), None)
    kind = step.kind
    if kind == "land":
        c = _choice(ctx, name=step.name, actions=("land",))
        return (Act(_send(c, None), f"play {step.name}", step), "") if c else (None, f"{step.name} is not offered")
    if kind == "crack":
        c = _choice(ctx, pid=step.pid)
        return (Act(_send(c, None), f"crack {step.name}", step), "") if c else (None, f"{step.name} is not offered")
    # an untapped engine needs nothing kept; a tapped one keeps its next untap, so a payoff never strands the loop
    keep = 0
    # the finisher may be countered: the engine is endless, so what starts it again is made too (tr-v9 ia-fresh-05 s1 row 258: Mindbreak Trap at a
    # Finale of Devastation that took the whole pool, and three mana short of the untap the turn was over)
    last = kind == "finish" and q.goldfish
    if perm is not None and perm.tapped and not last:
        keep = M.untap_rock(q.rules(perm)).untap
    elif q.rock == "bounce" and not last:
        keep = _next_cast(q)
    x = step.x
    if step.clear == NOTHING and q.instant:
        tap = win_deckout.pip_first(q, step.cost)
        a = win_loops.action(ctx, tap.act) if tap is not None else None
        if a is not None:
            return Act(a, f"{tap.label()} (for {step.label()})", tap), ""
    own = _own_tap(q, step, live=True) if kind not in ("cast", "transmute") else None
    if own is not None:
        return Act(win_loops.action(ctx, own.act), f"{own.label()} (for {step.label()})", own), ""
    pay = live_pay(q, step.cost, x, step, keep)
    if pay is None:
        return None, f"{step.label()}: its coloured cost cannot be paid"
    bare = pay.need - (keep if kind == "finish" and not pay.mixed else 0)       # what the step itself costs: a tax is paid from the loop, and holds nothing back (tax_ways.py)
    if step.kind == "draw" and not q.goldfish:
        pay.need += 2 * q.hate.draw_tax
    elif kind in ("cast", "copy", "drawx", "finish") and pay.need and not pay.mixed and not q.goldfish:
        pay.need += W.cast_asks(q, step.name)   # on top of what the engine keeps for its next untap
    if kind == "drawx" and q.hate.draw_tax and not q.goldfish:
        pay.need += _taxed_draws(ctx, q, step)
    if pay.mixed and pay.need and (pay.short or q.rock == "bounce"):
        a = _pair_tick(ctx, q, pay.short or "G")
        if a is not None:
            return a, ""
        pay = live_pay(q, step.cost, x, step) if keep else pay      # it has stopped: the pool may still pay for this step
        if pay is None or pay.need:
            return None, "the rock loop cannot be turned over"
    if q.pool.get("C", 0) < pay.need:
        a = tick(ctx, q, pay.need, first)
        if a is not None or q.pool.get("C", 0) < bare:
            return (a, "") if a is not None else (None, "the engine cannot be turned over")
    if kind in ("cast", "cycle", "drawx", "finish", "copy", "transmute", "bounce"):
        c = _choice(ctx, name=step.name, actions=("cast", "commander")) or _choice(ctx, name=step.name)
        text = (step.text.lower() or "transmute") if kind == "transmute" else "cast"        # an ability of a card in hand, by its words
    else:
        c = _choice(ctx, pid=step.pid)
        text = step.text
    if c is None:                           # not listed for Kinnan's extra mana alone (tr-r11b fresh-07: Reshape's {U}{U} from Mox Opal)
        tap = float_next(q, step)
        a = win_loops.action(ctx, tap.act) if tap is not None else None
        return (Act(a, f"{tap.label()} (for {step.label()})", tap, spared=_used(step)), "") if a is not None else (
            None, f"{step.label()}: the engine does not offer it")
    action = _send(c, None if _own_mana(q, step) else ",".join(filter(None, [pay.plan, *step.crew])) or None)       # mana first, then the creatures (convoke.py)
    if kind == "transmute":
        action["text"] = text
    if step.clear == NOTHING:
        action["text"] = "done"                 # the mode the bridge picks for the spell-bounce trigger: none
    return Act(action, step.label(), step, pay.colours, text), ""


def _used(step: W.Step) -> frozenset:
    return frozenset(step.pay.used) if step.pay is not None else frozenset()


def _taxed_draws(ctx: Any, q: W.Pos, step: W.Step) -> int:
    """The taxes on all the cards that one spell draws: they are asked at once, so the pool holds them before it is cast, as long as the turn's
    interactions reach (tr-r22 ia-fresh-18 s0 rows 1124 to 1254: Wan Shi Tong took the whole pool, drew 58 cards, and Smothering Tithe made 58 Treasures)."""
    from . import coordinator
    d = M.draw_outlet(q.card(step.name).get("rules"))
    tax = 2 * q.hate.draw_tax * (step.x // d.x_per_card) if d is not None and d.x_per_card else 0
    passes = tax // max(1, q.net or 1) * 3                 # tap, untap and its resolution
    return tax if coordinator.budget_left(ctx) - passes >= coordinator.REACH_BUDGET else 0


def _turns_over(pos: W.Pos) -> int:
    """What a running engine needs in the pool to go on: the untap of a rock already tapped, the next cast of a loop."""
    got = W.engines(pos)
    if got:
        return 0 if any(not p.tapped for _n, p, _r in got) else min(r.untap for _n, _p, r in got)
    return _next_cast(pos)


def runs(pos: W.Pos) -> bool:
    """An endless engine of ours is in play."""
    return bool(pos.inf or W.engines(pos) or W.colour_pair(pos) or W.bounce_pair(pos))


def _next_cast(pos: W.Pos) -> int:
    """What the rock in hand costs while the one in play is tapped: a payoff that takes this too stops the loop (tr-r11d
    fresh-02: the dig took all seven mana, it missed, and nothing paid Mana Vault's {1})."""
    pair = W.colour_pair(pos) or W.bounce_pair(pos)
    if pair is None:
        return 0
    a, b = pair[:2] if pair[0] in pos.hand else (pair[1], pair[0])
    # a rock that taps a creature for its mana (Springleaf Drum) is no payment: the attackers would go one by one (bench kw22)
    makes = {s.key for s in pos.sources() if not (s.cost.total or s.sac or s.life or s.spend or s.crew is not None)}
    return 0 if any(p.name == b and not p.tapped and str(p.id) in makes for p in pos.bf) else R.parse(W.cost_of(pos, a)).total


def _own_mana(pos: W.Pos, step: W.Step) -> bool:
    """The activated permanent also makes mana: with a plan held the bridge would answer its ability prompt with that first
    ability (Treasure Vault made {C} and stayed), so the prompt comes to us and the pool pays."""
    p = next((p for p in pos.bf if step.pid and str(p.id) == step.pid), None)
    if p is None:
        return False
    want = _norm(step.text)[:30]
    for a in M.abilities(pos.rules(p)):
        if want and want in _norm(a.text):
            return False                    # ours is listed first: Enduring Vitality's granted ability comes after Kinnan's dig
        if a.effect.lower().startswith("add "):
            return True
    return False


def float_next(pos: W.Pos, step: W.Step) -> W.Step | None:
    """The next tap that puts the step's payment into the pool, or None when the pool holds it (or no plain source is left).
    The engine offers a spell or an ability only when it finds the mana, and it does not see what Kinnan adds to a tap; a card
    listed for its spell does not show that its transmute is missing (tr-r10b fresh-03: Drift of Phantasms was cast). A source
    that is sacrificed goes last: the payment spends it either way."""
    if step.pay is None:
        return None
    pool = pos.pool
    if not (step.kind == "activate" and any(str(p.id) == step.pid and p.is_creature for p in pos.bf)):
        pool = pool - pos.held()            # held mana (Shang-Chi) pays for creatures' abilities alone
    have = Counter({c: n for c, n in pool.items() if n > 0})
    cost = R.parse(step.cost)
    need = None
    for pip in sorted(cost.pips, key=len):
        c = next((c for c in sorted(pip) if have[c] > 0), None)
        if c is None:
            need = pip
            break
        have[c] -= 1
    if need is None and sum(have.values()) >= cost.generic + step.x:
        return None
    up = {str(p.id) for p in pos.bf}
    got = [s for s in pos.sources() if s.key in step.pay.used & up and s.entry and not (s.cost.total or s.life or s.spend)
           and len({frozenset(u) for u in s.units}) == 1 and (need is None or need & s.colours)]
    if not got:
        return None
    s = min(got, key=lambda s: (bool(s.sac), len(s.colours) if need else -len(s.colours), -s.amount, s.key, s.index))
    return win_deckout._tap(pos, s, sorted(need & s.colours if need else s.colours)[0])


def _named_colour(pos: W.Pos, step: W.Step) -> W.Step | None:
    """The tap of a source of any colour that pays a part without colour and leaves a coloured mana over for the next steps (Kinnan's extra one):
    it is floated first, with its colour named. Paying a generic part the engine asks for no colour and takes one of its own (tr-r23
    gf-fresh-14 s2 row 23: Birds of Paradise for Reshape left {W} where Nature's Rhythm needed {G}, and the proved win was gone)."""
    if step.pay is None or not (R.parse(step.cost).generic or step.x):
        return None
    for s, c in step.pay.taps:              # no colour noted: it pays the generic part
        over = sorted(x for x, n in step.pay.left.items() if n > 0 and x in s.colours - {"C"})
        if not c and over and s.prompt and s.extra and not (s.cost.total or s.life or s.sac or s.spend or s.crew is not None):
            return win_deckout._tap(pos, s, over[0])
    return None


def _own_tap(pos: W.Pos, step: W.Step, live: bool = False) -> W.Step | None:
    """The activated permanent pays for its own ability: the engine takes no mana from it while the ability is being paid
    (tr-r10c seen-01: Kinnan's dig with Enduring Vitality, undone twice), so its mana is floated first. ``live``: an engine pays the generic part."""
    if step.pay is None or not step.pid or step.pid not in step.pay.used:
        return None
    others = [s for s in pos.sources() if s.key != step.pid]
    cost = R.parse(step.cost, step.x)
    if live:
        cost = R.Cost(tuple(p for p in cost.pips if p != R.COLOURLESS), 0)
    for s in pos.sources():
        if s.key != step.pid or s.cost.total or s.life or s.sac or s.spend:
            continue
        for c in sorted(frozenset().union(*s.units), key=lambda c: "GUWBRC".find(c)):
            pool = pos.pool + Counter([c if c in u else min(u) for u in s.units] + ([c] if s.extra else []))
            if R.pay(cost, others, pool, ability=True, life=pos.life, floor=1) is not None:
                return win_deckout._tap(pos, s, c)
    return None


def _finite(ctx: Any, pos: W.Pos, step: W.Step, rest: list) -> tuple[Act | None, str]:
    if step.kind == "land":
        c = _choice(ctx, name=step.name, actions=("land",))
        return (Act(_send(c, None), f"play {step.name}", step), "") if c else (None, f"{step.name} is not offered")
    if step.kind in ("crack", "loyalty", "activate"):
        c = _choice(ctx, pid=step.pid)
    else:
        c = _choice(ctx, name=step.name, actions=("cast", "commander")) or _choice(ctx, name=step.name)
    own = _own_tap(pos, step) if step.kind not in ("cast", "transmute") else None
    if own is not None:
        return Act(win_loops.action(ctx, own.act), f"{own.label()} (for {step.label()})", own), ""
    if step.kind == "transmute" or c is None:
        tap = float_next(pos, step)
        if tap is not None:
            return Act(win_loops.action(ctx, tap.act), f"{tap.label()} (for {step.label()})", tap, spared=_used(step)), ""
    if c is None:
        return None, f"{step.label()}: the engine does not offer it"
    tap = _named_colour(pos, step) if rest else None
    if tap is not None:
        return Act(win_loops.action(ctx, tap.act), f"{tap.label()} (for {step.label()} and what follows)", tap, spared=_used(step)), ""
    text = {"transmute": step.text.lower() or "transmute", "cast": "cast"}.get(step.kind, step.text)
    plan = R.plan_of(step.pay) if step.pay is not None and not _own_mana(pos, step) else None
    action = _send(c, plan)
    if step.kind == "transmute":
        # both named: the bridge looks for the ability's words before its rule for held plans, and without a plan it taps what
        # the next steps need before it touches the pool (tr-r11 seen-03: Elvish Mystic and Treasure Vault, 4 floating)
        action["text"] = text
    return Act(action, step.label(), step, list(step.pay.colours) if step.pay is not None else [], text), ""


# ---- prompts --------------------------------------------------------------------------------------------------------

COLOUR = {"W": "white", "U": "blue", "B": "black", "R": "red", "G": "green", "C": "colorless"}


def _text(c: dict) -> str:
    return str(c.get("description") or c.get("name") or c.get("text") or "").lower()


def _by_name(ctx: Any, names: Any) -> dict | None:
    for n in names:
        if not n:
            continue
        for c in ctx.choices:
            if _norm(c.get("name") or c.get("description")) == _norm(n):
                return c
    return None


def _ours_by_name(ctx: Any, names: Any) -> dict | None:
    """A permanent of ours of one of ``names``, a tapped one first: an opponent has a Sol Ring too, and the loop's own stayed (bench
    kw21), and a clone of the rock comes back as the clone. The engine names the controller of a permanent that is not ours."""
    copies = W.copies_of(W.our_board(ctx))
    for n in names:
        same = [c for c in ctx.choices if _norm(c.get("name")) == _norm(n) and not c.get("controller")]
        if same:
            return min(same, key=lambda c: (str(c.get("id")) in copies, not c.get("tapped")))
    return None


def _best_find(ctx: Any, pos: W.Pos) -> dict | None:
    """What a dig without an engine takes: the creature whose board is worth most, this turn and the next. None: the step's own
    order (an engine runs, or nothing here is a set-up)."""
    if pos.inf or W.engines(pos) or not {"maker", "digger"} <= W._commander_roles(pos):
        return None
    if any(c.get("target_type") == "permanent" for c in ctx.choices):
        # a clone the dig found asks what to be: ranked by the board it makes, each name once, and no search for each of them
        t = W.best_copy(pos, M.Clone(), (), {str(c.get("name")) for c in ctx.choices})
        return _by_name(ctx, [t.name]) if t is not None else None
    from . import kinnan_dev
    names = sorted({str(c.get("name")) for c in ctx.choices if "Creature" in (pos.card(str(c.get("name"))).get("types") or [])
                    and (W._enters_as_copy(pos.card(str(c.get("name")))) or not W._no_body(pos.card(str(c.get("name")))))})
    got = kinnan_dev.best_creature(pos, names)
    return _by_name(ctx, [got]) if got else None


def _split(ctx: Any, step: W.Step | None, pos: W.Pos) -> tuple[dict, str] | None:
    """Mana in any combination of colours: each unit is the colour the step's cost, and a next one like it, is shortest of (tr-r11e
    fresh-03: a copy of Selvala made three blue, and the next dig had no green)."""
    items = getattr(ctx.req.legal, "items", None) or []
    letters = [str((i if isinstance(i, dict) else vars(i)).get("description") or "").strip().upper()[:1] for i in items]
    total = getattr(ctx.req.legal, "total_max", None)
    want = Counter(c for p in (R.parse(step.cost).pips if step is not None and step.cost else ()) for c in sorted(p)[:1] if c in letters)
    if not want or not total:
        return None
    have, out = Counter(pos.pool), Counter()
    for _ in range(int(total)):
        c = min(sorted(want), key=lambda c: ((have[c] + out[c]) / want[c], c))
        out[c] += 1
    return {"amounts": [out[c] for c in letters]}, "split " + "".join(c * n for c, n in sorted(out.items()))


def _asks_return(ctx: Any, step: W.Step, pos: W.Pos) -> bool:
    """Is "select a nonland permanent" about one to return to hand? The object that asks is on top of the stack (last in the view):
    our spell-bounce trigger, over the spell that set it off, or a bounce spell of the step. A clone asks with the same words what
    to copy, itself still on the stack or found by the ability that is (tr-r12 fresh-02: Clever Impersonator, cast to be Thrasios,
    was answered as Hullbreaker Horror's trigger and became Enduring Vitality)."""
    top = (getattr(ctx.view, "stack", None) or [None])[-1]
    if not isinstance(top, dict):
        return False
    if top.get("ability_text"):
        return M.spell_bounce([top["ability_text"]])
    return _norm(top.get("name")) == _norm(step.name) and not W._enters_as_copy(pos.card(step.name)) \
        and any(M.spell_bounce(pos.rules(p)) for p in pos.bf)


def answer(ctx: Any, act: Act | None, pos: W.Pos, colours: list) -> tuple[dict, str] | None:
    """The answer to a prompt the last issued action raised, or None (not ours, or not understood). ``colours`` is
    consumed as colour prompts are answered."""
    step = act.step if act is not None else None
    if act is not None and step is not None and step.kind == "cast" and step.clear and not step.picks and not step.x and ctx.kind == "target" and \
            re.match(r"select (?:up to one |a |an )?[^(]*card", (ctx.req.message or "").lower()) and not getattr(ctx.req.legal, "required", False) and \
            {"Instant", "Sorcery"} & set(pos.card(step.name).get("types") or []) and "X" in str(pos.card(step.name).get("mana_cost")):
        # cast for its cast alone with X=0; the engine offers every card and refuses each (tr-r15 ia-fresh-01: Nature's Rhythm)
        return {"choice": "no"}, "finds nothing: the spell only starts the loop"
    if act is not None and "untapped creature you control" in (ctx.req.message or "").lower():
        spared = act.spared or frozenset(step.pay.used if step is not None and step.pay is not None else ())
        offered = {str(c.get("id")): c for c in ctx.choices or []}
        if spared:
            p = next((p for p in pos.crew(spared) if str(p.id) in offered), None)
            if p is not None:
                return {"choice": choice_key(offered[str(p.id)])}, f"taps {p.name}, whose mana the payment does not need"
    if step is not None and step.act is not None:
        return win_loops.answer(ctx, step.act, pos)
    msg = (ctx.req.message or "")
    low = msg.lower()
    kind = ctx.kind
    if "distribute mana" in low:
        return _split(ctx, step, pos)
    if kind == "amount":
        if step is not None and step.x is not None and ("{x}" in low or "announce" in low or "value" in low):
            hi = getattr(ctx.req.legal, "max", None)
            x = step.x if hi is None else min(int(hi), step.x)
            return {"amount": int(x)}, f"X={x}"
        return None
    if kind == "ask":
        if re.match(r"pay \{(\d+)\}", low):
            n = tax_ways.asked(ctx)
            if n is None:                       # a counterspell's, or a cost of our own: not this rule's
                return None
            # an inert table's Treasures answer nothing, and paying doubles the length of the draw
            yes, why = (False, "nobody at this table does anything with it") if pos.goldfish else tax_ways.answer(ctx, n, pos)
            return {"choice": "yes" if yes else "no"}, f"tax {{{n}}} {'paid' if yes else 'declined'}: {why}"
        if "pay {x}" in low and step is not None and step.give:
            n = re.search(r"\{(\d+)\}$", step.cost)          # the last part of its cost is the difference (_tutor_moves)
            return {"choice": "yes"}, f"X={n.group(1) if n else 0} for {step.picks[0] if step.picks else 'it'}"
        if step is not None and step.kind == "dig" and "onto the battlefield" in low:      # asked at every dig, however many
            return {"choice": "yes"}, "the dig may have found it"
        if "2 life" in low:
            ok = pos.life > 4 and not (step is not None and step.kind == "draw")    # the engine needs no land untapped
            return {"choice": "yes" if ok else "no"}, "2 life"
        if step is not None and step.name and win_loops.by_spent(pos.card(step.name)) \
                and (low.startswith(f"use effect of {step.name.lower()}") or "copy" in low):      # the engine names the card, not the copy
            return ({"choice": "yes"}, f"enters as {step.picks[0]}") if step.picks else ({"choice": "no"}, "enters as itself")
        if re.search(r"copy|imprint|exile a nonartifact|discard a? ?land|search your library", low):
            return {"choice": "yes"}, "the step's own choice"
        return None
    if not ctx.choices:
        return None
    if low.startswith("pick triggered ability"):
        return {"choice": choice_key(ctx.choices[0])}, "trigger order"      # ours alone, and no step depends on it
    if step is not None and step.clear == NOTHING and low.startswith("choose mode"):
        c = next((c for c in ctx.choices if _norm(_text(c)) == "done"), None)
        return ({"choice": choice_key(c)}, "returns nothing") if c is not None else None
    if kind == "choose_ability" or low.startswith("choose spell or ability to play"):
        want = _norm(act.ability if act is not None else "")
        if want:
            c = next((c for c in ctx.choices if want[:40] in _norm(_text(c))), None)
            if c is None and want == "cast":
                c = next((c for c in ctx.choices if "cast" in _text(c)), None)
            if c is not None:
                return {"choice": choice_key(c)}, f"ability: {want[:40]}"
        if step is not None and any(M.spell_bounce(pos.rules(p)) for p in pos.bf):
            c = next((c for c in ctx.choices if "permanent" in _text(c)), None)
            if c is not None:
                return {"choice": choice_key(c)}, "return a permanent"
        return None
    if "type of mana" in low:
        return mana_colour(ctx, act, colours)
    if re.search(r"mana color|color of mana|which mana to produce|choose a? ?color", low):
        want = colours.pop(0) if colours else "G"
        for c in ctx.choices:
            t = _text(c)
            if COLOUR[want] in t or "{" + want.lower() + "}" in t:
                return {"choice": choice_key(c)}, f"colour {COLOUR[want]}"
        return None
    if kind not in ("target", "choose_choice"):
        return None
    if step is not None and step.text == W.EVOKE:
        if "alternative cost" in low:
            c = next((c for c in ctx.choices if W.EVOKE in _text(c)), None)
            return ({"choice": choice_key(c)}, f"evoke: {step.picks[0]} is exiled") if c is not None else None
        if "card from your hand" in low:
            c = _by_name(ctx, step.picks)
            return ({"choice": choice_key(c)}, f"exiles {step.picks[0]}") if c is not None else None
    if "bottom" in low and "library" in low and step is not None and step.kind == "draw" and step.picks:     # win_search.reach
        c = next((c for c in ctx.choices if str(c.get("name")) not in step.picks and "finisher" not in W.roles(pos.card(str(c.get("name"))))), None)
        return ({"choice": choice_key(c)}, f"{c.get('name')} is no answer") if c is not None else ({"choice": "no"}, "keep the top card: it answers")
    if "bottom" in low and "library" in low:
        if len(ctx.choices) == 1 and W.waits_for_a_spell(pos) and not W.starts_loop(pos, str(ctx.choices[0].get("name"))):
            return {"choice": choice_key(ctx.choices[0])}, f"{ctx.choices[0].get('name')} does not start the loop"
        return {"choice": "no"}, "keep the top card: every card is drawn"
    if "surveil" in low:
        return {"choice": "no"}, "keep the top card: the line may need it"      # a drawn Hedge Maze buried the finisher
    if step is None:
        return None
    if step.kind == "cycle" and ("library" in low or low.startswith("select") and "card" in low and "graveyard" not in low
                                and "hand" not in low):
        return {"choice": "no"}, "finds nothing: the spell only goes round"
    if "target player" in low and step.picks:
        c = next((c for c in ctx.choices if _norm(c.get("name") or c.get("description")) == _norm(pos.name)), None)
        return ({"choice": choice_key(c)}, "our own graveyard") if c is not None and step.picks[0] == pos.name else None
    if step.give and "sacrifice" in low:
        c = _by_name(ctx, [step.give])
        return ({"choice": choice_key(c)}, f"sacrifice {step.give}") if c else None
    if step.name and "imprint" in low or ("exile" in low and "from your hand" in low):
        c = _by_name(ctx, [W.imprint(pos)])
        return ({"choice": choice_key(c)}, "imprint") if c else None
    if "discard" in low and "land" in low:
        return {"choice": choice_key(ctx.choices[0])}, "a land for Mox Diamond"
    if step.kind != "bounce" and "nonland permanent" in low and _asks_return(ctx, step, pos):
        # Hullbreaker Horror's trigger on a step's spell: the blocker the kill needs gone, else an opponent's creature
        theirs = [c for c in ctx.choices if c.get("controller")]
        c = next((c for c in ctx.choices if step.clear and str(c.get("id")) == step.clear), None) or \
            next((c for c in theirs if c.get("name") in step.picks and not W._enters_as_copy(pos.card(step.name))), None) or \
            next((c for c in theirs if c.get("toughness") is not None), None) or (theirs[0] if theirs else None)
        if c is None:                   # the engine takes no refusal: the permanent of ours the line misses least
            ours = sorted(ctx.choices, key=lambda c: (gives_flash(pos.card(str(c.get("name"))).get("rules")), len(W.roles(pos.card(str(c.get("name"))))), c.get("toughness") is not None,
                                                      str(c.get("name"))))
            c = ours[0] if ours else None
        return ({"choice": choice_key(c)}, f"returns {c.get('name')}") if c is not None else None
    if "land you control" in low and any("earthbend" in str(r).lower() for r in pos.card(step.name).get("rules") or []):
        land = W.earthbent(pos)
        c = next((c for c in ctx.choices if land is not None and str(c.get("id")) == str(land.id)), None)
        return ({"choice": choice_key(c)}, f"{land.name} becomes a creature") if c is not None else None
    if step.kind == "dig" and (not ctx.choices or any(c.get("name") for c in ctx.choices)):        # which of two effects counts first names no card, and has no "no"
        c = _best_find(ctx, pos) or _by_name(ctx, step.picks)
        if c is not None:
            return {"choice": choice_key(c)}, f"dig takes {c.get('name')}"
        if any(c.get("target_type") == "permanent" for c in ctx.choices):
            # a clone the dig put into play: never a second legend of ours, which would cost us the first
            def worth(c: dict) -> tuple:
                e = pos.card(str(c.get("name")))
                return (not W.roles(e) & {"outlet", "converter"}, not W._has(pos, str(c.get("name")), "trample"),
                        "Creature" not in (e.get("types") or []), -W._num(c.get("power")), str(c.get("name")))
            offered = {str(c.get("name")) for c in ctx.choices}
            t = W.looks_copy(pos, offered) or W.best_copy(pos, M.Clone(), (), offered)
            c = _by_name(ctx, [t.name]) if t is not None else None
            if c is not None:
                return {"choice": choice_key(c)}, f"copies {t.name}"
            mine = {p.name for p in pos.bf}
            ok = [c for c in ctx.choices if not ("Legendary" in (pos.card(str(c.get("name"))).get("supertypes") or []) and c.get("name") in mine)]
            c = min(ok, key=worth) if ok else None
            return ({"choice": choice_key(c)}, f"copies {c.get('name')}") if c is not None else ({"choice": "no"}, "copies nothing")
        if pos.instant:
            return {"choice": "no"}, "dig takes nothing"        # no attack comes: a body is worth nothing
        # nothing the line waits for: a body that attacks, a trampler first
        bodies = [c for c in ctx.choices if "Creature" in (pos.card(str(c.get("name"))).get("types") or [])
                  and not W._no_body(pos.card(str(c.get("name")))) and not W._enters_as_copy(pos.card(str(c.get("name"))))]
        bodies.sort(key=lambda c: (not W._has(pos, str(c.get("name")), "trample"), str(c.get("name"))))
        return ({"choice": choice_key(bodies[0])}, f"dig takes {bodies[0].get('name')}") if bodies else ({"choice": "no"}, "dig takes nothing")
    own = step.clear and not W._enters_as_copy(pos.card(step.name))         # a clone's choice is what to copy
    c = next((c for c in ctx.choices if own and str(c.get("id")) == step.clear), None) or \
        (_ours_by_name(ctx, step.picks) if step.kind == "bounce" else None) or _by_name(ctx, step.picks)
    if c is not None:
        return {"choice": choice_key(c)}, f"{step.kind} takes {c.get('name')}"
    if step.kind == "finish":
        return {"choice": "no"}, "nothing to fetch"
    return None


MANA_COLOUR = re.compile(r"mana color|color of mana|type of mana|which mana to produce", re.I)


def _short_colour(ctx: Any, act: Act) -> str:
    """The colour for Kinnan's extra mana where a source made two (Simic Signet): one the step's cost asks for and nothing else in its
    payment makes, else "" (the choice is free, and the general rule looks at our hand). It is none of the payment's own colours: those
    answer the sources that ask."""
    pay = getattr(act.step, "pay", None)
    if pay is None:
        return ""
    made = Counter(R.WORD_COLOUR.get(w, w) for w in pay.words) + Counter(act.bonus)
    for s, col in pay.taps:
        for u in s.units:
            made[col if col in u else next(iter(u)) if len(u) == 1 else ""] += 1
        made.subtract(Counter(sorted(p)[0] for p in s.cost.pips if len(p) == 1))
    for p in sorted(R.parse(act.step.cost or "", act.step.x or 0).pips, key=len):
        c = next((c for c in sorted(p) if made[c] > 0), None)
        if c is not None:
            made[c] -= 1
        elif got := next((c for c in sorted(p) if any(COLOUR.get(c, "?") in _text(x) for x in ctx.choices)), None):
            act.bonus.append(got)
            return got
    return ""


def mana_colour(ctx: Any, act: Act | None, colours: list) -> tuple[dict, str] | None:
    """The colour of a source we tapped for the plan, or None. Only our own mana ability asks this, whatever lies on the stack: the
    plan's steps over an opponent's ability are asked too (win_deckout, on another player's turn)."""
    if act is None or not ctx.choices or not MANA_COLOUR.search(ctx.req.message or ""):
        return None
    tap = getattr(act.step, "act", None) if act.step is not None else None
    if tap is not None and tap.colour:
        want = tap.colour
    elif "type of mana" in (ctx.req.message or "").lower():
        want = _short_colour(ctx, act)
    else:
        want = colours.pop(0) if colours else ""
    c = next((c for c in ctx.choices if want in COLOUR and (COLOUR[want] in _text(c) or "{" + want.lower() + "}" in _text(c))), None)
    return ({"choice": choice_key(c)}, f"colour {COLOUR[want]}") if c is not None else None


__all__ = ["mana_colour", "Act", "LivePay", "next_action", "answer", "live_pay", "tick", "faster", "live"]
