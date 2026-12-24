"""Cyclonic Rift for its overload cost: every nonland permanent of our opponents instead of one.

The engine lists the card once, at its small price. It has both casts ready and asks which one, but the bridge answers that question with
the first when the cast comes with a payment, unless the action names the other (``text``, as RogThras's bestow does). So the large cast is
an action of its own here, with its own payment. Our mana comes back after another player's turn; on our own turn it has other uses,
and the large cast must slow them by clearly more than the small one would.
"""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from ..arbiter import level_of
from ..model import Cost, parse, pay
from ..skips import _last_turn_before_ours
from ..specialist import _name, _ours_item
from ..stackread import handled
from . import clock
from .aim import HOLDS_US, card_effect
from .answers import STOP
from .fetch import WORKS

COST = re.compile(r"(?:^|\| )overload ((?:\{[^}]+\})+)")


def emptied(seat: clock.Seat, to: str) -> clock.Seat:
    """The seat after every nonland permanent of it leaves. What comes back to the hand is known by name: none of it is one more chance
    for a card they still have to find."""
    debt, hand = 0, seat.hand
    for p in [p for p in seat.pieces if not p.land]:
        seat = clock.without(seat, str(p.id), to)
        debt += seat.debt
    return replace(seat, debt=debt, hand=hand)


class Overloading:
    def _large(self, ctx: Any) -> tuple[dict, Any, str, Cost] | None:
        """(choice, what it does, payment for the bridge, cost) of an overload we can pay."""
        for c in ctx.choices:
            m = COST.search(self._rules(ctx, _name(c))) if c.get("action") == "cast" else None
            e = card_effect(_name(c), ctx.catalogue, hand=True) if m else None
            state = self.player._plan_state(ctx) if e is not None else None
            trace: list = []
            cost = parse(m.group(1).upper()) if m else None
            if state is None or pay(state, cost, trace=trace) is None:
                continue
            plan = self.player._trace_plan(ctx, ctx.cedh, trace)
            if plan:
                return c, e, plan, cost
        return None

    def overload(self, ctx: Context, recs: list[Recommendation], out: list[Recommendation]) -> list[Recommendation]:
        """``recs``: what any part asks for; ``out``: what this part has said so far."""
        v, cat = ctx.view, ctx.catalogue
        if self.player.goldfish or ctx.kind != "priority" or not any(COST.search(self._rules(ctx, _name(c))) for c in ctx.choices):
            return []
        got = self._large(ctx)
        if got is None:
            return []
        c, e, plan, cost = got
        key, name = choice_key(c), _name(c)

        def cast(score: float, level: int, why: str) -> list[Recommendation]:
            ctx.memory.__dict__["csi_ordered_plan"] = plan          # paid as computed here: the card's printed cost is the other one
            return [self.rec({"choice": key, "text": "overload", "mana_plan": plan}, score, f"{name}, overloaded: {why}", purpose=STOP, csi_level=level)]
        said = [r for r in [*recs, *out] if str(r.action.get("choice")) == str(key)]
        stack = list(v.stack or [])
        # 1. the active opponent wins this turn, and no single permanent of theirs stops it
        opp = next((o for o in v.opponents if o.name == v.active_player), None)
        if opp is not None and not (stack and (_ours_item(ctx, stack[-1]) or handled(len(stack) - 1, stack))) \
                and not any(r.score > 0 and level_of(r) <= 2 for r in said):
            seat, read = self.tonight(ctx, opp)
            wins = read(seat)
            if wins.turns < 0 and not wins.missing and (then := read(emptied(seat, e.to))).turns >= 0:
                return cast(35.0, 2, f"{opp.name} wins this turn ({wins.line}), with nothing in play in {then.turns:.1f} turns")
        race = self._race(ctx)
        state = self.player._plan_state(ctx)
        left = pay(state, cost)
        if any(n != name and not self._payable(ctx, left, n) for _b, n in self._held(ctx, state)[0]):
            return []                                               # an answer we hold needs this mana
        locked, now = clock._locked(v), race[0][2].turns if race else 9.0
        bare = [clock.read_seat(emptied(s, e.to), cat, locked) for _o, s, _c in race]
        then = min((c.turns for c in bare), default=9.0)
        more = sum(c.pressure for _o, _s, c in race) - sum(c.pressure for c in bare) - max([0.0, *self._values(ctx, e.to).values()])
        if v.my_turn and (more < HOLDS_US or self._ours_next(ctx)):
            return []
        # 2. it is cast anyway, for one permanent: the same card takes them all
        for_ = [r for r in said if r.score > 0]
        if for_ and not any(r.score <= -100 for r in said):
            level = min(level_of(r) for r in for_)
            return cast(sum(r.score for r in for_) + 1.0, level, "the mana is there, and " + max(for_, key=lambda r: r.score).reason[:120])
        # 3. the last turn before ours ends, and an opponent is about to win
        if v.my_turn or stack or "END" not in str(v.step).upper() or not race or now >= clock.NEAR or self._ours_next(ctx) \
                or not _last_turn_before_ours(ctx.memory, ctx.req):
            return []
        return cast(30.0, 2, f"{race[0][0].name} wins in {now:.1f} turns, without what they have in play the first win is {then:.1f} away") \
            if then - now >= WORKS else []
