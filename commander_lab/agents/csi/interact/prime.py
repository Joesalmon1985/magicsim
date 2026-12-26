"""An answer in the hand that only a ritual of ours makes payable, and a permanent with flash that takes what an opponent searches for.

An instant that adds mana is a source for an answer as much as a land is, at the price of a card: it is cast for one that would stop a win of this
turn, or one nearer than ours. What the answer is worth is asked of the rules that weigh it once it is on offer: no second reading here.
"""

from __future__ import annotations

import copy
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from .. import pact, resources, unpayable
from ..arbiter import level_of
from ..card_use import _name
from ..cardfacts import hushes, stops_spells
from ..specialist import _ours_item
from . import clock
from .aim import card_effect
from .answers import PRICE
from .counters import DISRUPT, STOP
from .keep import FLASH
from .lines import read
from .resolve import read_spell

LATER = "primed:"                 # the id of a cast that the ritual would put on offer


class Priming:
    def _takes_searches(self, ctx: Any, name: str) -> bool:
        card = ctx.catalogue.get(name) or {}
        rules = tuple(str(r) for r in card.get("rules") or ())
        return any(FLASH.match(r.strip().lower()) for r in rules) and "search lock" in read(rules).jobs

    def takes_search(self, ctx: Context) -> list[Recommendation]:
        """A permanent with flash that controls the opponents' searches (Opposition Agent) answers the search on the stack that is worth the most: what
        that brings its player is not there, as if it were countered."""
        v = ctx.view
        if self.player.goldfish or ctx.kind != "priority" or not v.stack or any(str(k).startswith(clock.SEARCH) for k in clock._locked(v)):
            return []
        cards = [c for c in ctx.choices if c.get("action") == "cast" and self._takes_searches(ctx, _name(c))]
        if not cards:
            return []
        for case in self.cases(ctx, True):
            it = case.item
            text = (str(it.get("ability_text")),) if it.get("ability_text") else tuple(str(r) for r in (ctx.catalogue.get(str(it.get("name"))) or {}).get("rules") or ())
            if case.ours or case.gain < PRICE or not read_spell(text, False).found:
                continue
            wins = case.now and case.turns < 0
            first = case.turns < clock.read_seat(self._our_seat(ctx), ctx.catalogue, clock._locked(v)).turns
            return [self.rec({"choice": choice_key(c)}, 30.0 + 5.0 * min(case.gain, 3.0), f"{_name(c)} takes what {it.get('name')} searches for: {case.why}, worth "
                             f"{case.gain:.2f}", purpose=STOP if wins else DISRUPT, csi_level=2 if wins else 3 if first else 6, target=str(it.get("name")), at=self.place(ctx, it)) for c in cards[:1]]
        return []

    def prime(self, ctx: Context) -> list[Recommendation]:
        """The ritual for the answer it makes payable (F-271, tr-r22 ia-seen-15 Blue Farm row 128: Arcane Signet, Dark Ritual and Opposition Agent, with
        Demonic Tutor on the stack for the card that won)."""
        v, cat = ctx.view, ctx.catalogue
        if self.player.goldfish or ctx.kind != "priority" or v.my_turn or not v.stack or _ours_item(ctx, v.stack[-1]):
            return []
        offered = {_name(c): c for c in ctx.choices if c.get("action") == "cast"}
        adds = [r for r in pact.rituals(ctx) if r.name in offered]
        if not adds:
            return []
        ways: dict[str, tuple[Any, Any]] = {}
        for n in sorted({h.name for h in v.hand} - set(offered)):
            card = cat.get(n) or {}
            quick = "Instant" in (card.get("types") or []) or any(FLASH.match(str(r).strip().lower()) for r in card.get("rules") or ())
            if not quick or not (stops_spells(n) or card_effect(n, cat, hand=True) is not None or hushes(card.get("rules") or ()) or self._takes_searches(ctx, n)):
                continue
            more = unpayable.tax(ctx, card)
            cost = str(card.get("mana_cost") or "") + f"{{{more}}}" * bool(more)
            if "{X}" not in cost and (got := next(((r, w) for r in adds if (w := pact._with(ctx, r, [cost])) is not None), None)) is not None:
                ways[n] = got
        if not ways:
            return []
        then, mem = copy.copy(ctx), ctx.memory.__dict__
        then.req = copy.copy(ctx.req)
        then.req.legal = legal = copy.copy(ctx.req.legal)
        legal.choices = [*ctx.choices, *({"id": LATER + n, "name": n, "action": "cast", "index": 900 + i, "mana_cost": (cat.get(n) or {}).get("mana_cost")}
                                        for i, n in enumerate(ways))]
        before = dict(mem)
        try:
            recs = [*self.counter_by_clock(then), *self.strike(then), *self.hush(then), *self.takes_search(then)]
        finally:
            mem.clear()
            mem.update(before)
        best = max((r for r in recs if r.score > 0 and level_of(r) <= 3), key=lambda r: (-level_of(r), r.score), default=None)
        name = str(best.action.get("choice")).removeprefix(LATER) if best is not None else ""
        if name not in ways:                             # nothing stops it, or what is on offer without the ritual does as well
            return []
        r, paid = ways[name]
        plan = resources.plan_of(paid)
        return [self.rec({"choice": choice_key(offered[r.name]), **({"mana_plan": plan} if plan else {})}, best.score, f"{r.name} pays for {name}: {best.reason}",
                         purpose=STOP, csi_level=level_of(best), target=name)]
