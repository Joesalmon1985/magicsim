"""When a spell on the stack is worth an answer of ours: what it brings its caster (resolve.py) against what the answer costs us.

An opponent's spell counts by the pressure it adds to their lines. One aimed at ours counts by what we would lose: the pressure our
own spell brings, or the permanent it removes. A spell that wins or completes a line is ``Answers.stop_win``'s, and what is aimed at
a win of ours under way ``Protection.protect_win``'s: both go before this. Everything is read from the public board and our hand.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from ..cardfacts import COUNTER_BODIES, REDIRECTS, stops_spells
from ..specialist import _name, _ours_item
from ..stackread import handled, names_target
from . import clock
from .aim import card_effect
from .answers import DISRUPT, PRICE, answer_options, price, tax_share
from .resolve import worth

KEEP = "keep an answer"
LATER = 0.25                     # of the nearest other opponent's pressure: what our last answer is kept for


@dataclass(frozen=True)
class Case:
    """One opposing spell on the stack and what stopping it is worth."""
    item: dict
    gain: float
    why: str
    ours: bool = False           # it is aimed at something of ours
    turns: float = 99.0          # its caster's clock once it resolves


class Countering:
    def replaces(self) -> frozenset:
        """The stack adviser counters by a fixed danger for each card; counter_by_clock and protect_win answer the same question."""
        return frozenset() if self.player.goldfish else frozenset({"stack"})

    def _our_seat(self, ctx: Any) -> clock.Seat:
        me = ctx.view.me
        return replace(clock.seat_of(me, ctx.catalogue, tuple(me.commanders or ())), known=frozenset(h.name for h in ctx.view.hand))

    def cases(self, ctx: Any) -> list[Case]:
        """Every opposing spell on the stack that no answer stands against, the one most worth stopping first."""
        v, cat = ctx.view, ctx.catalogue
        stack = list(v.stack or [])
        mine = {i for i, it in enumerate(stack) if _ours_item(ctx, it)}
        spells = [str(stack[i].get("name")) for i in mine if not stack[i].get("ability_text")]
        perms = {str(p.id): p for p in v.me.battlefield}
        locked, out = clock._locked(v), []
        for i, it in enumerate(stack):
            if i in mine or it.get("ability_text") or handled(i, stack):
                continue
            name = str(it.get("name"))
            hit = next((n for n in spells if names_target(it, n)), None)
            taken = next((perms[str(t.get("id"))] for t in it.get("targets") or [] if str(t.get("id")) in perms), None)
            if hit is not None:
                w = worth(v.me, hit, cat, tuple(v.me.commanders or ()), frozenset(h.name for h in v.hand), locked)
                out.append(Case(it, w.gain, f"our {hit} brings us from {w.before:.1f} to {w.turns:.1f} turns", True))
            elif taken is not None:
                e = card_effect(name, cat)
                if e is not None and not e.damage:
                    seat = self._our_seat(ctx)
                    now, then = clock.read_seat(seat, cat, locked), clock.read_seat(clock.without(seat, str(taken.id), e.to), cat, locked)
                    out.append(Case(it, round(now.pressure - then.pressure, 3), f"our {taken.name} goes: from {now.turns:.1f} to {then.turns:.1f} turns", True))
            elif not stops_spells(name) or name in COUNTER_BODIES:
                opp = next((o for o in v.opponents if o.name == (it.get("controller") or it.get("owner"))), None)
                if opp is not None:
                    w = worth(opp, name, cat, self.commanders().get(opp.name, ()), locked=locked, shown=self.shown(ctx).get(opp.name))
                    out.append(Case(it, w.gain, f"{opp.name} from {w.before:.1f} to {w.turns:.1f} turns ({w.line})", turns=w.turns))
        return sorted(out, key=lambda c: (-c.gain, str(c.item.get("name"))))

    def counter_by_clock(self, ctx: Context) -> list[Recommendation]:
        """The cheapest answer that is worth less than what it stops, and a veto on every other. Our last answer is kept for the
        nearest other opponent unless this spell is worth a good part of what they have. A win, or the defence of
        one, goes first (level 2 and above)."""
        if ctx.kind != "priority" or self.player.goldfish or not ctx.view.stack:
            return []
        offered = [c for c in ctx.choices if c.get("action") == "cast" and stops_spells(_name(c)) and _name(c) not in COUNTER_BODIES]
        if not offered or not any(not _ours_item(ctx, it) and not it.get("ability_text") for it in ctx.view.stack):
            return []
        out, best, cases = [], "", self.cases(ctx)
        if cases:
            top = cases[0]
            best = f"the most on the stack is {top.item.get('name')} ({top.gain:.2f}: {top.why})"
        for case in cases:
            opts = [(price(cn, how, self._rules(ctx, cn)) / tax_share(ctx, cn, case.item), i, c, cn, how)
                    for i, (c, cn, how) in enumerate(answer_options(ctx, case.item, False)) if case.ours or cn not in REDIRECTS]
            if not opts:
                continue
            cost, _i, c, cn, how = min(opts, key=lambda o: o[:2])
            caster = case.item.get("controller") or case.item.get("owner")
            wide = [h.name for h in ctx.view.hand if h.name != cn and stops_spells(h.name) and price(h.name, "") >= PRICE and h.name not in REDIRECTS]
            if not case.ours and not wide and cost >= PRICE:
                others = max((r["pressure"] for r in self.read_clock(ctx) if r["seat"] != caster), default=0.0)
                cost = max(cost, LATER * others)
            if case.gain < cost:
                continue
            name = str(case.item.get("name"))
            # an answer reserved for our own line stays so only while that line wins no later than theirs
            first = case.ours or case.turns < clock.read_seat(self._our_seat(ctx), ctx.catalogue, clock._locked(ctx.view)).turns
            out = [self.rec({"choice": choice_key(c)}, 30.0 + 5.0 * min(case.gain, 3.0), f"counter {name} with {cn} ({how}): {case.why}, worth "
                             f"{case.gain:.2f} against {cost:.2f}", purpose=DISRUPT, csi_level=3 if first else 6, target=name)]
            ctx.memory.__dict__["csi_counter_target"] = (ctx.view.turn, name)
            offered.remove(c)
            break
        return out + [self.rec({"choice": choice_key(c)}, -1000.0, f"{_name(c)} waits: {best or 'nothing here needs an answer'}", purpose=KEEP, csi_level=6)
                      for c in offered]
