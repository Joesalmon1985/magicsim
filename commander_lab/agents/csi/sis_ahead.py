"""Sisay's turns to the win, planned with the win search's own cards and mana (win_chain.Chain.ahead).

``sisay_dev.search`` counts units of mana and knows five plan cards. Rounds tr-r10b and tr-r11 lost turns to what it leaves
out: Kinnan's extra mana, Selvala, Chrome Mox and Mox Amber, mana creatures, planeswalkers that untap, a tutor as a plan step
(Green Sun's Zenith never cast, Demonic Tutor for the wrong piece), Gaea's Cradle played with no creature. Here the plays of
this turn and the next ones are searched on the exact board, with no draw counted, and the kill of the last turn is proved
by the win search. The line is taken when it wins no later than sisay_dev's own plan. Every play is sent as the win search
sends it (taps named one by one, then paid from the pool), so the colours are the ones the line was proved with.

What the line leaves over may be spent on anything that keeps it: a cast after which the line no longer holds is vetoed, so
a value enchantment never costs a turn. An opponent with protection from everything (The One Ring) makes a kill no win and
the win search says so; the engine is still turned here on the opponents it reaches.
"""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

from ..generalist.core import Context, choice_key
from . import pace, port, win_chain, win_loops, work
from .goldfish import PLAN_STEP

MEM = "sis_ahead"
TURNS = 3                       # how many turns after this one are looked at
MAX_STATES = 1000               # positions a search may look at (a count, so replays repeat exactly)
DEALS = 8                       # sampled draws a blind tutor's targets are compared on
BRIEF = 120                     # positions for each of them (tr-trysis: 250 took two minutes with a full table running)
EACH = 250                      # each card Chrome Mox may exile
EARLY = ("UPKEEP", "DRAW", "PRECOMBAT_MAIN")        # our steps before this turn's win would be played
SCORE = 62.0                    # just above sisay_dev's own steps


def position(ctx: Context) -> Any:
    """The win search's reading of the board, the pool in the order it was made."""
    from . import win_search
    from .specialist import _commander_cost
    deck = getattr(ctx, "csi_deck", None)
    if not deck or ctx.catalogue is None:
        return None
    p = win_search.position(ctx, deck[0], deck[1], commander_cost=_commander_cost, goldfish=bool(ctx.p("csi_goldfish", 0)))
    where, items = ctx.memory.__dict__.get("csi_pool_items") or (None, None)
    p.items = win_loops.track(items if where == (ctx.view.turn, ctx.view.step, ctx.view.me.name) else None, p.pool)
    p.partial = True
    cast = ctx.memory.__dict__.get("csi_casts") or (None, 0)
    p.casts_now = cast[1] if cast[0] == ctx.view.turn else 0        # our second spell makes a Treasure (Lotho)
    p.precombat = bool(ctx.view.my_turn and ctx.view.is_main_phase and ctx.view.precombat)
    return _spent(p, ctx)


def _spent(pos: Any, ctx: Context) -> Any:
    """The position with each source the engine took no tap of this turn read as tapped: the search does not count on it again."""
    mem = ctx.memory.__dict__.get(MEM) or {}
    dead = mem.get("dead") if mem.get("turn") == ctx.view.turn else None
    if dead:
        pos.bf = [replace(p, tapped=True) if str(p.id) in dead else p for p in pos.bf]
    return pos


REMOVES = re.compile(r"\b(return|destroy|exile) (up to one )?(other |another )?target (?!card|player|opponent)", re.I)
MARK = re.compile(r"ICON_RESTRICT.*\((.+)\)")     # what the engine writes on a permanent of ours an opponent's card restricts


def _bill(ctx: Context, top: dict, text: str) -> int:
    """The mana still to be paid for the spell or ability whose target is asked: targets are chosen before the cost is paid."""
    cost = text.split(":")[0] if re.search(r"\{[^}]+\}[^:]*:", text) else "" if text else \
        str(((ctx.catalogue.get(str(top.get("name"))) if ctx.catalogue else None) or {}).get("mana_cost") or "")
    n = sum(int(s) if s.isdigit() else s not in "TQX" for s in re.findall(r"\{([^}]+)\}", cost))
    if "less to activate for each legendary creature you control" in text:
        n -= sum(1 for p in ctx.view.me.battlefield if p.is_creature and "Legendary" in ((p.card or {}).get("supertypes") or []))
    return max(n, len(re.findall(r"\{[WUBRG]\}", cost)))


def unlock(spec: Any, ctx: Context) -> list[Recommendation]:
    """The target of our bounce or removal: an opponent's permanent that alone keeps our win of this turn from us. (tr-r16 ia-seen-03 row
    323: Otawara took Earthcraft in our upkeep, and Hashaton's Cursed Totem went on switching off Sisay's search and every mana creature.)
    An answer sent to stop an opponent who wins this turn keeps the target it was sent for."""
    from types import SimpleNamespace

    from . import win_search
    from .specialist import _ours_item
    if not ctx.view.my_turn or ctx.view.step not in EARLY or (ctx.memory.__dict__.get("csi_moment") or (None,))[0] == ctx.view.turn:
        return []
    top = next((it for it in reversed(ctx.view.stack or []) if _ours_item(ctx, it)), None)
    text = str((top or {}).get("ability_text") or "")
    if top is None or not REMOVES.search(text or " ".join(str(r) for r in ((ctx.catalogue.get(str(top.get("name"))) if ctx.catalogue else None)
                                                                          or {}).get("rules") or [])):
        return []
    pos = position(ctx)
    if pos is None:
        return []
    offered = {choice_key(c): c for c in ctx.choices}
    marks = {m.group(1) for p in pos.bf for r in p.rules or () if (m := MARK.match(str(r)))}

    def hate(mine: list, opps: Any) -> Any:
        return win_search.read_hate(SimpleNamespace(me=SimpleNamespace(battlefield=mine), opponents=opps))
    ours = vars(hate(pos.bf, []))
    lock = [(i, p) for i, o in enumerate(pos.opps) for p in o.battlefield if str(p.id) in offered
            and (p.name in marks or vars(hate(pos.bf, [SimpleNamespace(battlefield=[p])])) != ours)]
    lands = [p for p in pos.bf if p.is_land and not p.tapped][:_bill(ctx, top, text)]
    if not lock or len(lands) < _bill(ctx, top, text):
        return []
    paid = {str(p.id) for p in lands} | {str(top.get("source_id"))}
    pos.main, pos.bf = True, [replace(p, tapped=True) if str(p.id) in paid else p for p in pos.bf]
    if text and "discard this card" in text.lower():
        pos.hand = tuple(n for n in pos.hand if n != str(top.get("name")))
    if win_loops.solve(pos.copy()) is not None:
        return []                                       # nothing keeps it from us
    for i, p in lock[:4]:
        q = pos.copy()
        q.opps = tuple(replace(o, battlefield=[x for x in o.battlefield if x is not p]) if j == i else o for j, o in enumerate(pos.opps))
        if not any(x.name == p.name for o in q.opps for x in o.battlefield):
            q.bf = [replace(x, rules=[r for r in x.rules if not ((m := MARK.match(str(r))) and m.group(1) == p.name)]) if x.rules else x
                    for x in pos.bf]
        q.hate = hate(q.bf, q.opps)
        got = win_loops.solve(q)
        if got is not None:
            return [spec.rec({"choice": choice_key(offered[str(p.id)])}, 600.0, f"sisay dev: {top.get('name')} at {p.name}: without it we win this turn "
                             f"({got.why})", csi_level=2)]
    return []


def memory(ctx: Context) -> dict:
    return ctx.memory.__dict__.setdefault(MEM, {"turn": None, "line": None, "act": None, "sig": None, "banned": set(), "none": None})


def _sig(p: Any) -> tuple:
    return (tuple(sorted((str(x.id), bool(x.tapped)) for x in p.bf)), tuple(sorted(p.hand)), tuple(sorted(p.pool.items())), p.lib_size,
            bool(p.land_drop), tuple(sorted(p.command)))


def turns_of(line: list) -> int:
    return sum(m.kind == "turn" for m in line)


def _follow(mem: dict, ch: win_chain.Chain) -> list | None:
    """What is left of the line begun, if it still holds: the plays already made fall off its front."""
    line = mem["line"] or []
    end = next((i for i, m in enumerate(line) if m.kind in win_chain.LATER), None)
    if end is not None and line[end].kind == "attack" and not getattr(ch.pos, "precombat", False):
        line = line[end + 1:]                   # the attack is over
        end = next((i for i, m in enumerate(line) if m.kind in win_chain.LATER), None)
    for k in range((end if end is not None else len(line)) + 1):
        rest = [win_chain._there(ch, m) for m in line[k:]]
        if rest and not any(m.key() in ch.banned for m in rest) and ch.holds(rest):
            return rest
    return None


def _begin(ctx: Context, pos: Any) -> tuple[dict, tuple]:
    """(the memory brought to this turn, the board's signature); the play sent last is banned when it changed nothing."""
    mem = memory(ctx)
    if mem["turn"] != ctx.view.turn:
        line = mem["line"] or []
        cut = next((i for i, m in enumerate(line) if m.kind == "turn"), None)
        mem.update(turn=ctx.view.turn, act=None, sig=None, banned=set(), dead=set(), none=None, new=True,
                   line=line[cut + 1:] if cut is not None else None)
    sig = _sig(pos)
    if mem["act"] is not None and mem["sig"] == sig:
        mem["banned"].add(mem["act"].key)       # sent, and nothing changed: the engine undid it; not again this turn
        if mem["act"].kind == "tap":
            mem["dead"].add(str(mem["act"].pid))
            _spent(pos, ctx)
            sig = _sig(pos)
        mem["none"] = None
    mem["act"] = None
    return mem, sig


def _board(p: Any) -> tuple:
    """What a play changes, and a tap for mana does not."""
    return tuple(sorted(str(x.id) for x in p.bf)), tuple(sorted(p.hand)), p.lib_size, tuple(sorted(p.command))


def _search(mem: dict, pos: Any, board: tuple, turns: int) -> list | None:
    """The line of at most ``turns`` turns; the board is kept as ``open`` when the bound, not the end of the search, stopped it."""
    ch = win_chain.Chain(pos, mem["banned"])
    line = ch.ahead(turns, MAX_STATES)
    raid = ch.raid() if (line is None or turns_of(line)) and ch.raids() else None
    mem["raid"] = raid is not None              # its payments are this search's own: the plays are written down with them (``_chain``)
    line = raid or line
    mem["open"] = board if ch.nodes >= MAX_STATES and (line is None or turns_of(line)) else None
    return line


def _chain(mem: dict, pos: Any) -> win_chain.Chain:
    """The chain that plays the line begun: one through this turn's attack pays as the search that found it did."""
    if not getattr(pos, "precombat", False):
        mem["raid"] = False
    ch = win_chain.Chain(win_chain.raiding(pos) if mem.get("raid") else pos, mem["banned"])
    ch.hope = bool(mem.get("hope"))
    return ch


def plan(ctx: Context, pos: Any, turns: int | None = None) -> tuple[win_chain.Chain, list | None]:
    """The line from here (moves, a ``turn`` between two turns), or None. ``turns``: what sisay_dev's own plan needs."""
    mem, sig = _begin(ctx, pos)
    if mem.get("new"):
        mem["raid"], mem["back"] = False, None
    ch = _chain(mem, pos)
    line = _follow(mem, ch)
    new, board = mem.pop("new", False), _board(pos)
    if line is not None and not new and turns_of(line) and mem.get("open") not in (None, board):
        # the search that gave the line stopped at its bound: with a play made, the same bound reaches further into the turns
        # (tr-r19 gf-fresh-02: 1589 positions for a win a turn sooner, 592 two plays later)
        best = _search(mem, pos, board, turns_of(line) - 1)
        if best is not None:
            line, ch.hope = best, False
    elif line is None or new and turns_of(line):
        if mem["none"] != sig:                  # a card drawn may be sooner than the line begun
            best = _search(mem, pos, board, TURNS if line is None else turns_of(line) - 1)
            if best is not None:
                line, ch.hope = best, False
            lucky = _lucky(pos, mem["banned"], line, turns)
            if lucky is not None:
                line, ch.hope = lucky, True
            elif line is None:
                mem["none"] = sig
    if bool(mem.get("raid")) != getattr(ch.pos, "raid", False):
        hope, ch = ch.hope, _chain(mem, pos)
        ch.hope = hope
    if line is not None:
        line = _early_land(ctx, ch, _sooner(ch, _land_first(ch, _commander_first(ch, line))))
    mem["line"], mem["sig"], mem["hope"] = line, sig, ch.hope and line is not None
    return ch, line


def _lucky(pos: Any, banned: set, line: list | None, turns: int | None = None) -> list | None:
    """A line that wins sooner when the opponents' next plays bring the Treasure they usually do (Lotho: a second spell in a
    round), and that is no slower than ``line`` when they do not (tr-r11d fresh-06); None when there is none."""
    n = turns_of(line) if line is not None else min(TURNS + 1, turns if turns is not None else 99)
    ch = win_chain.Chain(pos, banned)
    if n < 1 or not ch.start.info.hoped and not any(ch.hoped(x) for x in pos.hand):
        return None
    ch.hope = True
    got = ch.ahead(n - 1, MAX_STATES)
    k = next((i for i, m in enumerate(got) if m.kind == "turn"), None) if got is not None else None
    if k is None:
        return None
    sure = win_chain.Chain(pos, banned)
    if sure.holds(got):
        return got                              # it needs no luck
    after = sure.at(got[:k + 1])
    return got if after is not None and after.ahead(n - 1, MAX_STATES) is not None else None


def recommend(spec: Any, ctx: Context, turns: int | None) -> tuple[list, bool]:
    """(recommendations, whether they are the plan for this decision). ``turns``: how many turns sisay_dev's own plan needs
    (None: it has none)."""
    from .sisay_dev import SISAY
    pos = position(ctx)
    if pos is None or not pos.main or pos.hate.unknown or pace.held(ctx) is not None:       # (a win is held: nothing begins it here)
        return [], False
    if pos.shield:
        got = win_loops.solve(pos, _begin(ctx, pos)[0]["banned"])     # its prompts are this turn's to answer (tr-r10c seen-05)
        if got is not None:
            return _send(spec, ctx, pos, got.acts, got.why), True
    got = win_loops.stock(pos, _begin(ctx, pos)[0]["banned"])
    if got is not None:
        return _send(spec, ctx, pos, got.acts, got.why), True
    ch, line = plan(ctx, pos, turns)
    if line is None or turns_of(line) or ch.hope or pos.shield:
        port.win_line(ctx)
    if line is None or turns is not None and turns < turns_of(line):
        memory(ctx)["line"] = None
        return [], False
    why = describe(line, pos.shield)
    if line[0].kind not in win_chain.LATER:
        acts = _beside(ctx, ch, line) or ch.acts(line) or ch.acts(line[:1])       # an early land is read as tapped by the search: it alone is sent
        out = _send(spec, ctx, pos, acts, why) if acts else []
        if out:
            if not turns_of(line) and not ch.hope and not pos.shield:
                port.win_line(ctx, out[0].action.get("choice"), {n for m in line for n in (m.name, m.pick, SISAY if m.kind == "search" else "") if n})
            return out, True
        memory(ctx)["banned"].add(line[0].key())
        memory(ctx)["line"] = None
        return [], False
    return _spare(spec, ctx, ch, line, why), False


def _beside(ctx: Context, ch: win_chain.Chain, line: list) -> list | None:
    """The plays of the line found with what pays the answers we hold left untapped this turn, where the whole line holds that way too;
    else None. The search for the line knows nothing of it, so no win is found or lost by it (tr-r19 ia-fresh-02 row 135: four lands paid
    for Deadpool beside an untapped Mana Vault, and Silence could not be cast)."""
    from . import reserve, resources, win_search
    from .sisay_dev import SISAY
    first = next((m for m in line if m.kind != "land"), None)
    if first is None or first.kind not in ("cast", "search") or not ctx.view.my_turn or not reserve.held_answers(ctx):
        return None
    own = tuple(str(p.id) for p in ctx.view.me.battlefield if p.name == SISAY) if first.kind == "search" else ()
    cost = "{W}{U}{B}{R}{G}" if own else win_search.cost_of(ch.pos, first.name)
    keep = reserve.spared(ctx, cost, resources.read(ctx, exclude=own, relic=True), resources.floating(ctx), ability=bool(own),
                          legendary="Legendary" in (ch.pos.card(first.name).get("supertypes") or []))
    if not keep:
        return None
    pos = ch.pos.copy()
    pos.bf = [replace(p, tapped=True) if str(p.id) in keep else p for p in pos.bf]
    other = win_chain.Chain(pos, ch.banned)
    other.hope = ch.hope
    return other.acts(line) if other.holds(line) else None


def _send(spec: Any, ctx: Context, pos: Any, acts: list, why: str) -> list:
    """The first play: with an exact payment naming the line's own sources when they are all it needs, else its first tap."""
    from .payment import askers
    from .sisay_dev import MEM as DEV, SISAY, intent
    n = next((i for i, a in enumerate(acts) if a.kind != "tap"), None)
    act, action, colours = None, None, []
    ctx.memory.__dict__["csi_pool_items"] = ((ctx.view.turn, ctx.view.step, ctx.view.me.name), pos.items)
    if n:
        got = _direct(ctx, pos, acts[n], [a.pid for a in acts[:n]])
        if got is not None:
            act, (action, colours) = acts[n], got
    if action is None:
        act = acts[0]
        action = win_loops.action(ctx, act)
    if action is None:
        return []
    if act.kind == "land":
        action.pop("auto_tap", None)
    act.done.clear()
    memory(ctx).update(act=act, sig=_sig(pos))
    kw = {}
    dev = ctx.memory.__dict__.setdefault(DEV, {})
    dev["colours"], dev["askers"] = colours, askers(ctx, action.get("mana_plan")) if colours else []
    if colours or act.kind == "search":
        dev["pay_step"] = dev.get("pay_step", 0) + 1
        kw["combo_intent"] = dict(intent(act.name, "search your library" if act.kind == "search" else "", targets=list(act.picks)), by=DEV,
                                  step=dev["pay_step"])
    rec = dict(record(memory(ctx).get("line") or []), ahead=why, act=act.label(), mana_plan=action.get("mana_plan"))
    memory(ctx)["record"] = ctx.sisay_dev = rec  # type: ignore[attr-defined]   (the decision's plan JSON, player.py)
    label = "land drop first: " + act.name if act.kind == "land" else act.label()
    return [spec.rec(action, SCORE, f"sisay dev: {label} ({why})", csi_level=5, **{PLAN_STEP: True}, **kw)]


def _direct(ctx: Context, pos: Any, act: Any, taps: list) -> tuple[dict, list] | None:
    """(the action with a mana_plan of exactly these permanents, the colours their prompts are answered with), or None: a tap
    is made for its untap, X is announced, or the shared payer does not need every one of them."""
    from . import resources, win_search
    if act.kind not in ("cast", "search") or act.x or act.untap or len(set(taps)) < len(taps) or getattr(pos.items, "held", None):
        return None
    wild = act.kind == "search" and any(p.name == "Agatha's Soul Cauldron" for p in pos.bf)
    cost = "{W}{U}{B}{R}{G}" if act.kind == "search" else win_search.cost_of(pos, act.name)
    others = [str(p.id) for p in pos.bf if str(p.id) not in taps]
    p = resources.pay(cost, resources.read(ctx, exclude=others), resources.floating(ctx), ability=act.kind == "search",
                      legendary="Legendary" in (pos.card(act.name).get("supertypes") or []), any_colour=wild)
    if p is None or {str(t.id) for t, _c in p.taps} != set(taps) or any(t.spend for t, _c in p.taps):
        return None
    # mana split among colours is asked for apart, and a tap with a cost of its own takes from the pool: a tap of its own for a
    # spell (Sisay's search needs one of each colour, and its split is answered so)
    # (tr-r11d seen-07: Selvala, tapped to pay {1}{R}, made white three times, and the cast was undone)
    if act.kind == "cast" and any(t.cost.total or len(t.units) > 1 and any(len(u) > 1 for u in t.units) for t, _c in p.taps):
        return None
    # what makes one colour is tapped first and what asks for a colour last: the engine names that colour by what is still owed
    # (tr-r11b fresh-01: Starting Town, then Otawara, for {1}{R}: the Town's mana paid the {1} and the {U} not the {R})
    order = sorted(range(len(p.taps)), key=lambda i: (p.taps[i][0].sac, p.taps[i][0].prompt, len(p.taps[i][0].colours)))
    colours = [p.taps[i][1] for i in order if p.taps[i][0].prompt and p.taps[i][1]]
    p.taps = [p.taps[i] for i in order]
    plan = resources.plan_of(p)
    if not plan:
        return None
    from .sisay_dev import MEM as DEV, _failed
    action = win_loops.action(ctx, act)
    if action is None or _failed(ctx.memory.__dict__.get(DEV) or {}, plan):
        return None
    return {"choice": action["choice"], "mana_plan": plan}, colours


def _land_first(ch: win_chain.Chain, line: list) -> list:
    """The line with this turn's land played first when it holds that way too: nothing later in the turn is lost by it."""
    end = next((i for i, m in enumerate(line) if m.kind in win_chain.LATER), len(line))
    k = next((i for i, m in enumerate(line[:end]) if m.kind == "land"), 0)
    if k:
        first = [line[k]] + line[:k] + line[k + 1:]
        if ch.holds(first):
            return first
    return line


def _early_land(ctx: Context, ch: win_chain.Chain, line: list) -> list:
    """The line with a land that enters untapped only in our first turns (Starting Town) played now and the line's own land
    in its place later, when the line holds so."""
    from .sisay_dev import early_untapped
    if line[0].kind != "land":
        return line
    turn = next((i for i, m in enumerate(line) if m.kind == "turn"), None)
    for h in ctx.view.hand:
        if not h.is_land or h.name == line[0].name or not early_untapped(ctx, h):
            continue
        q = win_loops.enter(ch.pos, h.name)
        if q is None:
            continue
        q.bf = q.bf[:-1] + [replace(q.bf[-1], tapped=False)]
        q._src = None
        q.hand, q.land_drop = win_chain._less(tuple(ch.pos.hand), h.name), False
        k = next((i for i, m in enumerate(line) if m.kind == "land" and m.name == h.name), None)
        rest = line[1:k] + [line[0]] + line[k + 1:] if k is not None else \
            line[1:turn + 1] + [line[0]] + line[turn + 1:] if turn is not None else line[1:]
        now = win_chain.Chain(q, ch.banned)
        if rest and now.holds([win_chain._there(now, m) for m in rest]):
            return [win_chain.Move("land", h.name)] + rest
    return line


def _commander_first(ch: win_chain.Chain, line: list) -> list:
    """The commander now and the spell that chooses our draw next turn, instead of that spell now and the commander later, when the line
    holds that way: as many turns, and she is in play for whatever else we draw (tr-r16 gf-fresh-01 row 20: Worldly Tutor left two of
    three mana, and Sisay came a turn later). The engine does not ask us in an upkeep with nothing on the stack, so the spell is planned
    for the main phase."""
    end = next((i for i, m in enumerate(line) if m.kind == "turn"), None)
    if end is None:
        return line
    now, later = line[:end], line[end + 1:]
    k = next((i for i, m in enumerate(now) if m.kind == "cast" and m.pick and win_chain.top_tutor(ch.card(m.name)) is not None), None)
    c = next((i for i, m in enumerate(later) if m.kind == "cast" and m.name in ch.start.command), None)
    if k is None or c is None:
        return line
    lands = [m for m in now if m.kind == "land"]
    new = lands + [m for i, m in enumerate(now) if i != k and m.kind != "land"] + [replace(later[c], untap=()), line[end],
                                                                                    now[k]] + later[:c] + later[c + 1:]
    return new if ch.holds(new) else line


def _sooner(ch: win_chain.Chain, line: list) -> list:
    """Mana left at the end of a turn buys a later play of the line now, when the line holds that way: before any value play."""
    if line[0].kind != "turn":
        return line
    seen = set()
    for k, m in enumerate(line):                # a fetch land in play finds the line's own land now, before anyone cracks it for another
        now = win_chain._there(ch, m)
        if m.kind == "crack" and ch.play(ch.start, now) is not None and ch.holds([now] + line[:k] + line[k + 1:]):
            return [now] + line[:k] + line[k + 1:]
    for k, m in enumerate(line):
        if m.kind not in ("cast", "search", "land") or (m.kind, m.name) in seen or m.kind == "land" and not ch.start.drop:
            continue
        seen.add((m.kind, m.name))
        now = replace(m, untap=()) if m.untap else m
        q = ch.play(ch.start, now)
        if q is not None and ch.holds([now] + line[:k] + line[k + 1:]):
            return [now] + line[:k] + line[k + 1:]
    b = ch.start.info.b
    if b.search is not None and not ch.pos.hate.no_search and ch.start.have() >= b.search[1].total:
        for n in ch.wants(ch.start):            # a search left over: another part, when the line does not need it later
            now = win_chain.Move("search", n)
            if ch.fact(n)[4] and now.key() not in ch.banned and ch.play(ch.start, now) is not None and ch.holds([now] + line):
                return [now] + line
    return line


def _spare(spec: Any, ctx: Context, ch: win_chain.Chain, line: list, why: str) -> list:
    """The line has nothing more for this turn: a cast it does not survive is not made."""
    from .sisay_dev import SISAY
    out = []
    for c in ctx.choices:
        name = str(c.get("name") or "")
        if c.get("action") == "activate" and (line[0].kind == "attack" or name == SISAY):
            out.append(spec.rec({"choice": choice_key(c)}, -100.0, f"sisay dev: {name} waits ({why})", csi_level=4))
        if c.get("action") not in ("cast", "land"):
            continue
        kind = c["action"]
        used = any(m.name == name or m.pick == name and m.kind == "cast" for m in line)
        if kind == "cast" and not used and ch.castable(ch.start, name) and "Land" not in ch.fact(name)[2]:
            used = not ch.holds([win_chain.Move("cast", name)] + line)
        # the turn's land drop as well, where the line plays its own land after the attack (tr-r24 gf-fresh-11 s1 row 58: Otawara went down, and Gaea's Cradle,
        # which Demonic Tutor was to find, had no drop left)
        if kind == "land" and not used and any(m.kind == "land" for m in line[:next((i for i, m in enumerate(line) if m.kind == "turn"), None)]):
            used = not ch.holds([win_chain.Move("land", name)] + line)
        if used:
            out.append(spec.rec({"choice": choice_key(c)}, -100.0, f"sisay dev: {name} would cost the line ({why})", csi_level=4))
    return out


def record(line: list) -> dict:
    """The line in the shape of sisay_dev.Plan.record."""
    t, steps = 0, []
    for m in line:
        if m.kind == "turn":
            t += 1
        elif m.kind not in ("land", "crack"):
            steps.append((t, "fetch" if m.kind == "search" else m.kind, m.name))
    first = steps[0] if steps else None
    return {"goal": bool(line), "next": (f"{first[1]} {first[2]}".strip() + ("" if first[0] == 0 else f" (turn +{first[0]})")) if first else None,
            "steps": [f"+{t} {k} {n}".strip() for t, k, n in steps], "turns_to_loop": turns_of(line),
            **({"crack": line[0].name} if line and line[0].kind == "crack" else {})}


def describe(line: list, shield: Any = ()) -> str:
    """The line in words. ``shield``: the opponents out of reach this turn (The One Ring): the others die, which is no win yet."""
    n = turns_of(line)
    words = []
    for m in line[:9]:
        words.append("next turn" if m.kind == "turn" else "attack" if m.kind == "attack" else f"{m.kind} {m.name}" + (f" for {m.pick}" if m.pick else ""))
    return (f"wins in {n} turn(s): " if n else f"kills all but {' and '.join(sorted(shield))} this turn: " if shield else "wins this turn: ") + "; ".join(words) + (" ..." if len(line) > 9 else "")


def upkeep_pay(spec: Any, ctx: Context) -> list:
    """An upkeep payment for an untap (Mana Vault's {4}) is not made with mana this turn's plan spends (tr-r11d fresh-09: the
    lands paid for the Vault on the turn the line was to win, and nothing was cast)."""
    low = (ctx.req.message or "").lower()
    if ctx.kind != "ask" or ctx.view.step != "UPKEEP" or not ctx.view.my_turn or not re.search(r"pay \{\d+\}.* untap", low):
        return []
    pos = position(ctx)
    if pos is None or pos.hate.unknown:
        return []
    pos.main = pos.land_drop = pos.precombat = True
    line = memory(ctx)["line"] or []
    k = next((i for i, m in enumerate(line) if m.kind == "turn"), None)
    ch = win_chain.Chain(pos)
    line = [win_chain._there(ch, m) for m in line[k + 1:]] if k is not None and memory(ctx)["turn"] != ctx.view.turn else []
    if not line or not ch.holds(line):
        line = win_chain.Chain(pos).ahead(TURNS, MAX_STATES) or []
    end = next((i for i, m in enumerate(line) if m.kind in win_chain.LATER), len(line))
    if not any(m.kind in ("cast", "search") for m in line[:end]):
        return []
    return [spec.rec({"choice": "no"}, 460.0, f"sisay dev: the mana is this turn's ({describe(line, pos.shield)})", csi_level=3)]


def raid(spec: Any, ctx: Context) -> list:
    """The attack a line of this turn goes through (win_chain.Chain.raid), as that line has it: who attacks, whom, and what Derevi's triggers
    untap (``back``). The engine guard kept Sisay home, though nobody can block her there and the turn wins."""
    mem = ctx.memory.__dict__.get(MEM) or {}
    line = mem.get("line") or []
    k = next((i for i, m in enumerate(line) if m.kind == "attack"), None)
    if ctx.kind != "attackers" or k is None or not mem.get("raid") or mem.get("back") is not None or mem.get("turn") != ctx.view.turn \
            or ctx.req.legal.response_type == "boolean" or (pos := position(ctx)) is None:
        return []
    ch = win_chain.Chain(win_chain.raiding(pos))
    rest = [win_chain._there(ch, m) for m in line[k:]]
    whom, who = ch.struck(ch.start)
    if not who or not set(who) <= {choice_key(c) for c in ctx.choices} or not ch.holds(rest):
        return []
    mem["back"] = list(rest[0].untap)
    ctx.memory.attack_turns.add(ctx.view.turn)
    ctx.memory.attack_plan = {"turn": ctx.view.turn, "order": who, "declared": [], "defender_by_attacker": dict.fromkeys(who, whom), "primary": whom}
    return [spec.rec({"attackers": ",".join(who)}, 460.0, f"sisay dev: attack {whom}, each hit untaps a source ({describe(rest, pos.shield)})", csi_level=3)]


def back(ctx: Context) -> list:
    """What the triggers of this turn's planned attack untap."""
    mem = ctx.memory.__dict__.get(MEM) or {}
    return (mem.get("back") or []) if mem.get("turn") == ctx.view.turn else []


def answer(spec: Any, ctx: Context) -> list:
    """A prompt our last play raised."""
    mem = ctx.memory.__dict__.get(MEM) or {}
    act = mem.get("act")
    if act is None or mem.get("turn") != ctx.view.turn or act.kind == "tap" and ctx.view.stack:
        return []                               # a tap of ours is made with an empty stack: this one pays for something else
    asks = re.search(r"\(source: ([^)\[]+?) *[)\[]", ctx.req.message or "") if ctx.kind == "amount" else None
    if asks and asks[1] != act.name:
        return []                               # another rule's play came before ours: its X is not our play's (Mockingbird for X=0, Worldly Tutor meant)
    got = win_loops.answer(ctx, act, position(ctx))
    theirs = {str(p.id) for o in getattr(ctx.view, "opponents", None) or [] for p in o.battlefield}
    if got is not None and act.picks and got[1].startswith("find ") and str(got[0].get("choice")) in theirs:
        return []                               # the card we search for lies in our library: a trigger of ours asks about the table (F-385, tr-r24 ia-fresh-11 s1 row 134)
    if got is not None and mem.get("record"):
        ctx.sisay_dev = mem["record"]  # type: ignore[attr-defined]
    return [spec.rec(got[0], 460.0, f"sisay dev: {got[1]} ({act.label()})", csi_level=3)] if got is not None else []


# ---- a card to find, or to give up ------------------------------------------------------------------------------------------

def _values(ctx: Context, pos: Any, names: list, made: Any) -> dict:
    """name -> the turns to the win from the board ``made(name)`` gives (99: none in sight), a bounded look each."""
    out = {}
    for n in names:
        q = made(n)
        line = win_chain.Chain(q).ahead(TURNS, EACH) if q is not None else None
        out[n] = 99 if line is None else turns_of(line)
    return out


def _reach(pos: Any, extra: str) -> int:
    """How many spells in hand (the commander too) find all their colours with ``extra`` and our lands in play."""
    best = 0
    q = pos.copy()
    for n in [n for n in q.hand if "Land" in (pos.card(n).get("types") or [])]:
        q = win_loops.enter(q, n) or q
    ch = win_chain.Chain(q)
    pay = _imprints(ch, extra) or [""]
    for x in pay:
        got = ch.start.info.enter(extra, x)
        if got is None:
            continue
        cols = win_chain._or(u for s in got[0].src.values() if not s.sac for u in s.units)      # once is not a colour
        rest = [n for n in list(q.hand) + list(q.command) if n not in (x, extra) and "Land" not in ch.fact(n)[2]]
        best = max(best, sum(all(m & cols for m in ch.cost(n)[0]) for n in rest))
    return best


def _imprints(ch: win_chain.Chain, card: str) -> list:
    if "exile a nonartifact, nonland card from your hand" not in ch.text(card):
        return []
    return [x for x in sorted(set(ch.start.hand)) if x != card and ch.fact(x)[6] and not ch.fact(x)[2] & {"Land", "Artifact"}]


def _deals(lib: list, size: int, seed: int) -> list:
    """Draws from the library by a counted sequence, so a position is always judged by the same ones."""
    out = []
    for _ in range(DEALS):
        rest, deal = list(lib), []
        for _ in range(size):
            seed = (seed * 1103515245 + 12345) % 2 ** 31
            deal.append(rest.pop((seed >> 8) % len(rest)))
        out.append(deal)
    return out


def sampled(pos: Any, names: list, top: bool) -> dict:
    """name -> how many turns to the win when a tutor finds it, over sampled draws (from the cards our library may hold; its
    order is not known, and every name meets the same draws). ``top``: it is our next draw, else it comes to hand now.
    The best of a first look are looked at again."""
    lib = sorted(pos.lib)
    deals = _deals(lib, min(TURNS + 2, len(lib)), pos.lib_size * 1009 + len(lib))

    board: list = []                        # what a set of our permanents can do is read once for all of them

    def turns(n: str, deal: list) -> int:
        draws = [x for x in deal if x != n][:TURNS]
        q = pos.copy()
        q.lib = frozenset(pos.lib) - {n} - set(draws)
        if not top:
            q.hand = tuple(pos.hand) + (n,)
        ch = win_chain.Chain(q, info=board[0] if board else None)
        if not board:
            board.append(ch.start.info)
        for x in (board[0], *board[0].met.values()):
            x.b.memo.clear()                # what depends on the library is asked anew
        ch.draws = ((n,) if top else ()) + tuple(draws)
        line = ch.ahead(TURNS + 1, BRIEF)
        return turns_of(line) if line is not None else TURNS + 3
    was = work.NOW.spent
    got = {n: [turns(n, d) for d in deals[:1]] for n in names}
    each = (work.NOW.spent - was) / max(1, len(names))
    again = sorted(names, key=lambda n: (sum(got[n]), n))[:max(4, len(names) // 4)]
    for i, d in enumerate(deals[1:]):       # deal by deal: whenever it ends, those still compared have seen the same draws
        if work.out():
            break
        fit = int((work.NOW.limit - work.NOW.spent) / max(1e-9, each * (DEALS - 1 - i)))
        if i > 1 and fit < len(again):      # the decision's work does not last for all of them: the best over three deals go on
            again = sorted(again, key=lambda n: (sum(got[n]), n))[:max(2, fit)]
        was = work.NOW.spent
        more = {}
        for n in again:
            if work.out():
                break
            more[n] = turns(n, d)
        if len(more) < len(again):          # a deal that only some of them have met says nothing
            break
        for n in again:
            got[n].append(more[n])
        each = max(each, (work.NOW.spent - was) / max(1, len(again)))
    return {n: sum(got[n]) / len(got[n]) for n in again}


def _worth_finding(ch: win_chain.Chain, offered: Any) -> list:
    """What a tutor may be for: a part of a win, a source of mana, and of the lands one that makes any colour (else the first of
    each kind) and those that make several."""
    want, out, lands = ch.wants(ch.start), [], {}
    for n in sorted(offered):
        f = ch.fact(n)
        if "Land" in f[2]:
            if f[5]:
                lands.setdefault(tuple(sorted(set(re.findall(r"add ([^.]*)", ch.text(n))))), n)
        elif n in want or f[5]:
            out.append(n)
    free = [n for k, n in lands.items() if any("any color" in x for x in k) and "pay" not in ch.text(n) and "damage" not in ch.text(n)]
    return out + (sorted(free)[:1] + sorted(n for k, n in lands.items() if any("for each" in x for x in k)) if free else sorted(lands.values()))


def tutor_pick(spec: Any, ctx: Context) -> list:
    """What a tutor of ours finds when no line named it: the card that wins soonest; with no win in sight, a source of a colour
    our hand waits for before any other mana (tr-r11 seen-04: Mana Vault for a hand of green cards and no green land). In goldfish
    the card that wins soonest over sampled draws comes before that (tr-r11e fresh-01: Derevi, not castable from two lands)."""
    from ..generalist.specialists import pending_source
    from .sisay_dev import SISAY
    name = pending_source(ctx) or ""
    pos = position(ctx) if name and name != SISAY else None
    if pos is None:
        return []
    top = win_chain.top_tutor(pos.card(name))
    found = [t for t in win_chain.M.tutors(pos.card(name)) if t.mode == "spell"]
    if top is None and not found:
        return []
    offered = {str(c.get("name")): c for c in ctx.choices if str(c.get("name")) in pos.lib}
    ch = win_chain.Chain(pos)
    if len(offered) < 2 or not found and not top and top != ():
        return []
    onto = bool(found) and found[0].dest == "battlefield"
    mana = [n for n in sorted(offered) if ch.fact(n)[5] and "Land" not in ch.fact(n)[2] and ch.price_of(n) <= 3]
    # the tutor as if still in hand and free: the search says what it is for
    q = pos.copy()
    q.hand, q.main = tuple(pos.hand) + (name,), pos.main or not {"Instant"} & ch.fact(name)[2]
    free = win_chain.Chain(q)
    for x in range(12):
        free.paid.add((name, x))
    line = free.ahead(TURNS, MAX_STATES) or []
    best = next((m.pick for m in line if m.name == name and m.pick in offered), None)
    why = describe([m for m in line if m.name != name], q.shield) if best is not None else ""
    far = bool(why) and turns_of(line) >= TURNS              # a win this far off knows nothing of what we draw on the way: another card may be sooner
    if (not why or far) and not onto and pos.goldfish:
        names = _worth_finding(ch, offered)
        worth = sampled(pos, names + ([best] if far and best not in names else []), top is not None)
        if far:
            worth[best] = min(worth.get(best, TURNS), turns_of(line))
        n = min(worth, key=lambda n: (worth[n], ch.price_of(n), n), default=None)
        if n is not None and worth[n] <= TURNS + 2.5:        # a win was in sight in some of them
            best, why = n, f"wins in {worth[n]:.1f} turns over sampled draws"
    if not why:
        base = _reach(pos, "Sol Ring") if pos.card("Sol Ring") else 0
        reach = {n: _reach(pos, n) for n in mana}
        best = max(mana, key=lambda n: (reach[n] > base, -ch.price_of(n), reach[n], n), default=None)
        if best is None or onto or reach[best] <= base:
            from .sisay_dev import rock_with_a_place
            place = None if onto else rock_with_a_place(ctx, sorted(offered), top is not None)
            if place is None:
                return []
            best, why = place
        else:
            why = "the colour our hand waits for"
    return [spec.rec({"choice": choice_key(offered[best])}, 455.0, f"sisay dev: {name} finds {best}: {why}", csi_level=3)]


def _keep_rank(ch: win_chain.Chain, n: str) -> tuple:
    """How much we want to keep a card of our hand, least first: nothing for our win, a legend, a part, a tutor, the loop's."""
    from . import sisay_dev as sd
    roles, ups, types, mv, legend, mana, _c, tut = ch.fact(n)
    tutor = bool(tut) or win_chain.top_tutor(ch.card(n)) is not None
    return (4 if n in sd.LOOP + (sd.SELVALA, sd.BLOOM) else 3 if tutor else 2 if ups or roles else 1 if legend or mana else 0, -mv, n)


def imprint(spec: Any, ctx: Context) -> list:
    """Chrome Mox's prompt also lists cards that are not in our hand (tr-r10b seen-07 and seen-08 exiled one of those and the
    Mox stayed dead): only a card of our hand, the one that wins soonest, else the one we miss least."""
    from ..generalist.specialists import pending_source
    low = (ctx.req.message or "").lower()
    if "nonartifact, nonland card" not in low or pending_source(ctx) != "Chrome Mox":
        return []
    hand = {str(h.id): h.name for h in ctx.view.hand}
    ours = {str(c.get("name")): c for c in ctx.choices if str(c.get("id")) in hand}
    pos = position(ctx)
    if pos is None or not ours:
        return []
    if not pos.goldfish:                        # an answer in hand has its worth here: the usual ranking, of our hand only
        return [spec.rec({"choice": choice_key(c)}, -1000.0, "sisay dev: not a card of our hand", csi_level=3)
                for c in ctx.choices if str(c.get("id")) not in hand]
    ch = win_chain.Chain(pos)
    mox = next((p for p in pos.bf if p.name == "Chrome Mox" and "[imprinted card" not in " ".join(pos.rules(p)).lower()), None)

    def made(n: str) -> Any:
        q = pos.copy()
        if mox is not None:
            q.bf = [p for p in q.bf if p is not mox]
        q.hand = (n,)
        q = win_loops.enter(q, "Chrome Mox")
        if q is not None:
            q.hand = win_chain._less(tuple(pos.hand), n)
        return q
    worth = _values(ctx, pos, sorted(ours), made) if len(ours) > 1 else {}
    best = min(ours, key=lambda n: (worth.get(n, 99), _keep_rank(ch, n)))
    return [spec.rec({"choice": choice_key(c)}, 455.0 if n == best else -1000.0, f"sisay dev: Chrome Mox imprints {best}, a card of our hand", csi_level=3)
            for n, c in ours.items()]


def hold_mox(spec: Any, ctx: Context) -> list:
    """Chrome Mox is kept while the only cards it could imprint are the loop's own."""
    c = next((c for c in ctx.choices if c.get("name") == "Chrome Mox" and c.get("action") == "cast"), None)
    pos = position(ctx) if c is not None else None
    if pos is None:
        return []
    ch = win_chain.Chain(pos)
    can = _imprints(ch, "Chrome Mox")
    if can and any(_keep_rank(ch, n)[0] < 4 for n in can):
        return []
    return [spec.rec({"choice": choice_key(c)}, -100.0, "sisay dev: Chrome Mox waits: nothing in hand should be exiled for it", csi_level=4)]


def own_stack(spec: Any, ctx: Context) -> list:
    """Our main phase with only our own spells and abilities on the stack: they resolve first. tr-r11 fresh-02 cast a tutor with
    the mana Sisay waited for while the fetch land's search was still on the stack; tr-r10b seen-02 activated Sisay there.

    Under an opponent's spell or trigger the line begun this turn waits as well, and only an answer may be cast (F-371, tr-r23 gf-fresh-01 s3 row 63:
    their Grinding Station's trigger on the stack, and Chord of Calling went for one with the mana of Enduring Vitality; Chord was next turn's play)."""
    from .goldfish import interaction_cards, shield_cards
    from .specialist import _ours_item
    if not ctx.view.stack or not ctx.view.is_main_phase:
        return []
    if not all(_ours_item(ctx, it) for it in ctx.view.stack):
        mem = memory(ctx)
        if mem["turn"] != ctx.view.turn or not mem["line"]:
            return []
        free = interaction_cards() | shield_cards()
        return [spec.rec({"choice": choice_key(c)}, -100.0, f"sisay dev: {c.get('name')} waits: the plan of this turn goes on when the stack is empty "
                         f"({describe(mem['line'])})", csi_level=4) for c in ctx.choices if c.get("action") in ("cast", "activate", "commander") and c.get("name") not in free]
    return [spec.rec({"choice": choice_key(c)}, -100.0, f"sisay dev: {c.get('name')} waits: our own {ctx.view.stack[-1].get('name') or 'ability'} "
                     "resolves first", csi_level=4) for c in ctx.choices if c.get("action") in ("cast", "activate", "commander")]


__all__ = ["tutor_pick", "imprint", "hold_mox", "own_stack", "recommend", "answer", "plan", "position", "describe", "turns_of"]
