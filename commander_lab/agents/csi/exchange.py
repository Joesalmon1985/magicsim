"""A hand that does nothing is exchanged by a spell of our own: Wheel of Fortune, Windfall, Will of the Jeskai.

The planner reads one play at a time by what it does for a win. A wheel that no land pays for is not seen at all, and a ritual that pays for it is "mana with
nothing to spend it on": each half is refused alone (F-261, tr-r22 ia-seen-05 s0 rows 39 to 42: Mana Confluence, Mox Amber, Rograkh, no land in hand; Culling
the Weak on Rograkh pays for Will of the Jeskai, and the hand stayed as it was for three turns). Here the two are one play. Where the planner has none of its
own, both hands are played on with the deck's search for a win: ours, and hands dealt from the cards of our list that we have not seen, with the mana left and
without what the ritual took. The order of the library is not known and not read: each deal is a seeded shuffle of names, and the same draws follow both hands.
The exchange is made where clearly more of the new hands win within our next turns, less the chance that what an opponent draws wins first (port.new_hands).

Colour that goes with the creature sacrificed (Mox Amber's) is floated first. Decks without the card model have no such search and are not asked."""
from __future__ import annotations

import re
import zlib
from typing import Any

from ..generalist.core import choice_key

MEM, READ = "csi_exchange", "csi_exchange_read"             # (turn, the wheel) under way; what was compared already
WHEEL = re.compile(r"\beach player (?:may )?(discards?|shuffles?) (?:their|his or her) hand[^.]*?\bdraws? (?:(\w+) cards|cards equal to)", re.I)
OFFER = re.compile(r"^(?:you may )?discard your hand\b", re.I)
DEALS, TURNS = 32, 3                # hands compared, and our turns after this one that they are played on for
GAIN = 0.05                         # the share of deals that must win more
SETTLED = 0.1                       # with this chance of a win next turn the planner's own order stands
RISK = 0.5                          # a win likelier to fail is none here
LEVEL, BEGUN, SCORE = 5, 3, 45.0    # a step of development; the rest of it once its first card is spent


def _rules(ctx: Any, name: str) -> str:
    return " ".join(str(r) for r in ((ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}).get("rules") or [])


def draws(ctx: Any, name: str) -> int:
    """The cards each player draws for the hand given up; 0 for any other card, and for one that takes our graveyard along."""
    from .refill import NUM
    m = WHEEL.search(_rules(ctx, name))
    if not m or m[1].lower().startswith("shuffle"):
        return 0
    if m[2]:
        return NUM.get(m[2].lower(), 0)
    return max([len(ctx.view.hand) - 1, *(int(o.hand_size or 0) for o in ctx.view.opponents if getattr(o, "alive", True))])


def _tapped(s: Any, x: Any) -> Any:
    from .model import replace
    rest = list(s.sources)
    rest.remove(x)
    c = s.pool_counter()
    c[x.colours] += x.amount
    return replace(s.with_pool(c), sources=tuple(rest), tapped=(*s.tapped, x))


def route(s: Any, name: str, cat: Any) -> tuple[str, str, Any] | None:
    """(what comes first, its card, the position with the wheel paid for): "cast" the wheel, "ritual", or "float" a colour the ritual's sacrifice would take."""
    from .knowledge import knowledge
    from .model import Act, apply, card_cost, pay
    from .turbo import entry
    cost = card_cost(name, cat)
    if (x := pay(s, cost)) is not None:
        return "cast", name, x
    for r in sorted(set(s.hand) - {name}):
        k = (entry(r) if s.kit else None) or knowledge(r)
        if k is None or not k.fx.startswith("ritual"):
            continue
        for src in (None, *sorted({y for y in s.sources if len(y.colours) == 1 and not (y.one_shot or y.land)}, key=lambda y: y.name)):
            t = apply(s if src is None else _tapped(s, src), Act("cast", r), cat)
            if t is not None and not t.won and (x := pay(t, cost)) is not None:
                return ("ritual", r, x) if src is None else ("float", src.name, x)
    return None


def _developed(V: Any, s: Any, cat: Any) -> Any:
    """``s`` after the lands, rocks and cards its mana plays, by what the position holds. The turn's win was looked for before: a search after every
    play found none that this one had not, and spent the nodes of the next turns' (tr-r22 ia-fresh-13 s2 row 52: 35 s, and 9% for 28% of the hands)."""
    from .model import actions, apply
    best = V.progress(s)
    for _ in range(6):
        top = None
        for a in actions(s, cat, set()):
            x = apply(s, a, cat)
            v = V.progress(x) if x is not None else 0.0
            if x is not None and (top is None or v > top[0]):
                top = (v, x)
        if top is None or top[0] <= best + 1e-6:
            break
        best, s = top
    return s


def _wins(V: Any, s: Any, cat: Any, later: list[str]) -> bool:
    """Whether this hand wins this turn or one of the next, with these draws."""
    from .model import next_turn
    for c in (*later, None):
        V.start_decision(False)
        w = V.win(s, V.p.budget)
        if w.won and w.risk < RISK:
            return True
        if c is not None:
            s = next_turn(V._end_of_turn(_developed(V, s, cat)), c)
    return False


def shares(V: Any, s: Any, x: Any, n: int, cat: Any, theirs: float = 0.0) -> tuple[float, float]:
    """(the share of deals our hand wins with, the share the new hands win with); ``x`` is the position with the wheel paid for. Half the deals
    are enough where the new hands win no more often, and no more are dealt once those left cannot change the answer (``theirs``: _worth)."""
    from .model import replace
    from .planner import _Shuffler
    known, old, new = list(s.top), 0, 0                 # the cards we know on top come first, for either hand
    library = sorted(s.library - set(known))
    s, x = (replace(y, top=(), library=y.library | set(known)) for y in (s, x))
    if len(library) < n + TURNS:
        return 1.0, 0.0
    rng = _Shuffler(zlib.crc32(" ".join(sorted(s.hand)).encode()) + 31 * len(library))
    for i in range(DEALS):
        left = DEALS - i
        if i and (new + left) * (1 - theirs) < old + GAIN * DEALS:
            return old / i, 0.0                                 # refused, whatever the rest brings
        if i and new * (1 - theirs) >= old + left + GAIN * DEALS:
            return old / i, new / i
        if 2 * i == DEALS and new <= old:
            return old / i, new / i
        order = list(library)
        rng.shuffle(order)
        order = known + order
        dealt, later = order[:n], order[n:n + TURNS]
        old += _wins(V, s, cat, (known + later)[:TURNS])
        new += _wins(V, replace(x, hand=tuple(dealt), library=x.library - set(dealt), library_size=max(0, x.library_size - n),
                                graveyard=x.graveyard | set(x.hand)), cat, later)
    return old / DEALS, new / DEALS


def _worth(spec: Any, ctx: Any, s: Any, x: Any, name: str, n: int) -> tuple[bool, str]:
    """Whether the exchange is made, and why; asked once for the same hand, mana and turn."""
    from . import refill
    key = (ctx.view.turn, name, tuple(sorted(s.hand)), s.pool, tuple(sorted(y.name for y in s.sources)))
    kept = ctx.memory.__dict__.get(READ)
    if kept is not None and kept[0] == key:
        return kept[1]
    got, cost, _why = refill.draw_cost(ctx, n)
    theirs = spec.interact.new_hands(ctx, name)
    if got < n or cost or theirs >= 1:
        out = (False, "")
    else:
        old, new = shares(ctx.csi_valuer, s, x, n, ctx.catalogue, 0.0 if s.kit else theirs)          # (the kit: the whole share, for the record)
        out = (new * (1 - theirs) >= old + GAIN, f"{n} new cards by {name}: {new:.0%} of the hands win in our next {TURNS} turns, this one {old:.0%}")
        if not out[0] and s.kit:        # the other way that was open, for the record of the decision (a choice of strategy: today's rule keeps the hand)
            ctx.csi_candidates = [*(getattr(ctx, "csi_candidates", None) or []), (round(100 * (new - old), 1), f"{out[1]}; the opponents' new hands count {theirs:.2f} against it")]
    ctx.memory.__dict__[READ] = (key, out)
    return out


def play(spec: Any, ctx: Any, recs: list) -> list:
    """The next step of the exchange; what refused that step while it was read alone goes with it."""
    from .arbiter import level_of
    v, mem, csi = ctx.view, ctx.memory.__dict__, getattr(ctx, "csi", None)
    if ctx.kind != "priority" or not v.my_turn or not v.is_main_phase or v.stack or csi is None or getattr(ctx, "csi_valuer", None) is None:
        return recs
    names = [h for h in sorted({h.name for h in v.hand}) if draws(ctx, h)]
    if not names or csi.state.deck:
        return recs
    begun = mem.get(MEM) or (None, "")
    # the turbo kit's planner prices a wheel by next turn alone, too little to answer for the opponents' new hands: here it is dealt out as well
    own = {str(choice_key(c)) for c in ctx.choices or [] if csi.state.kit and c.get("action") == "cast" and c.get("name") in names}
    if begun[0] != v.turn and (any(r.score > 0 and str(r.action.get("choice")) not in {"no", *own} and level_of(r) <= LEVEL for r in recs) or
                               max((x[1] for x in (getattr(ctx, "csi_values", None) or {}).values()), default=0.0) >= SETTLED):
        return recs
    for name in names if begun[0] != v.turn else [n for n in names if n == begun[1]]:
        way = route(csi.state, name, ctx.catalogue)
        if way is None:
            continue
        how, card, x = way
        if how == "float":
            p = next((p for p in v.me.battlefield if p.name == card and not p.tapped), None)
            key = f"mana:{p.id}" if p is not None else None
        else:
            c = next((c for c in ctx.choices or [] if c.get("action") == "cast" and c.get("name") == card), None)
            key = choice_key(c) if c is not None else None
        if key is None:
            continue
        good, why = _worth(spec, ctx, csi.state, x, name, draws(ctx, name)) if begun[0] != v.turn else (True, f"new cards by {name}")
        if not good:
            continue
        mem[MEM] = (v.turn, name)
        level = LEVEL if begun[0] != v.turn else BEGUN
        why += "" if how == "cast" else f"; {card} pays for it" if how == "ritual" else f"; {card}'s mana is floated before the sacrifice"
        return [*(r for r in recs if str(r.action.get("choice")) != str(key) or r.score > 0), spec.rec({"choice": key}, SCORE, why, csi_level=level)]
    return recs


def prompt(spec: Any, ctx: Any) -> list:
    """What the exchange's own prompts ask: the mode with the new cards, and those cards themselves (a tax beside the wheel: tax_ways.under_way)."""
    turn, name = ctx.memory.__dict__.get(MEM) or (None, "")
    if turn is None or turn != ctx.view.turn or not ctx.view.my_turn:
        return []
    msg = str(ctx.req.message or "")
    if ctx.kind == "choose_ability" and name.lower() in msg.lower():
        c = next((c for c in ctx.choices or [] if WHEEL.search(str(c.get("description") or c.get("text") or ""))), None)
        return [spec.rec({"choice": choice_key(c)}, 450.0, f"{name} was cast for new cards", csi_level=2)] if c is not None else []
    if ctx.kind == "ask" and OFFER.match(msg):
        return [spec.rec({"choice": "yes"}, 450.0, f"{name} was cast for new cards", csi_level=2)]
    return []


__all__ = ["draws", "play", "prompt", "route", "shares"]
