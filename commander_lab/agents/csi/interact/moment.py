"""The last useful moment for removal: the turn an opponent wins on, in answer to the first thing it does once every
piece of its line is there. The engine gives no priority with an empty stack in an upkeep, so that is the latest sure moment."""

from __future__ import annotations

from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from ..specialist import _name, _ours_item
from ..stackread import handled
from . import clock, tonight
from .aim import card_effect, may_hit
from .answers import PRICE, STOP
from .counters import WINS_NOW


class Moment:
    def strike(self, ctx: Context) -> list[Recommendation]:
        """Our removal at the piece without which the active opponent does not win this turn."""
        v, cat = ctx.view, ctx.catalogue
        if self.player.goldfish or ctx.kind != "priority":
            return []
        opp = next((o for o in v.opponents if o.name == v.active_player), None)
        shots = [(c, e) for c in ctx.choices if (c.get("action") == "cast" or any("hannel" in str(a) for a in c.get("playable_abilities") or []))
                 and (e := card_effect(_name(c), cat, hand=True)) is not None and not e.damage] if opp is not None else []
        stack = list(v.stack or [])
        if not shots or stack and (_ours_item(ctx, stack[-1]) or handled(len(stack) - 1, stack)):
            return []
        locked = clock._locked(v)
        raw = next((b for b in (getattr(ctx.req, "observation", None) or {}).get("board") or [] if b.get("name") == opp.name), {})
        seat = clock.seat_of(opp, cat, self.commanders().get(opp.name, ()), self.shown(ctx).get(opp.name), clock.away(v, opp))
        now = tonight.tonight_of(opp, seat, raw)

        def read(s: clock.Seat) -> clock.Clock:
            return tonight.read_tonight(s, cat, now, locked, not tonight.endless(s, cat, locked) or tonight.outlet(s, cat, now))
        wins = read(seat)
        if wins.turns >= 0 or wins.missing:
            return []                                       # not this turn, or a piece is still to come: its spell or its first use is a later moment
        best = None
        for c, e in shots:
            for p in opp.battlefield:
                if not may_hit(e, p):
                    continue
                then = read(clock.without(seat, str(p.id), e.to))
                gain = wins.pressure - then.pressure
                if then.turns >= 0 and gain >= PRICE * WINS_NOW and (best is None or gain > best[0]):
                    best = (gain, c, p, then)
        if best is None:
            return []
        gain, c, p, then = best
        ctx.memory.__dict__["csi_moment"] = (v.turn, _name(c), str(p.id))
        return [self.rec({"choice": choice_key(c)}, 30.0 + 5.0 * min(gain, 3.0), f"{_name(c)} at {p.name}: {opp.name} wins this turn ({wins.line}) "
                         f"and without it in {then.turns:.1f} turns", purpose=STOP, csi_level=2, target=p.name)]
