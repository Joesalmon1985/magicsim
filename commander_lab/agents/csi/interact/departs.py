"""What a departure releases: a lock (Cursed Totem, Collector Ouphe) may hold an opponent's win, and it goes with its permanent or with
its player.

``frees`` prices a lock's removal: what our own lines gain, less what the opponents' gain. An attack that knocks a player out goes to
the one it would release instead, when that one would then win before us and before the player knocked out would have.
"""

from __future__ import annotations

from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from ..combat import through
from ..specialist import _name
from . import clock

FREED = 0.5                      # turns by which a win must come nearer to count as released
PURPOSE = "a lock holds them"


class Departing:
    def _table(self, ctx: Any, locks: frozenset[str]) -> dict[str, clock.Clock]:
        """Every living seat's clock under these locks, ours by what we hold."""
        v, cat, com, shown = ctx.view, ctx.catalogue, self.commanders(), self.shown(ctx)
        out = {o.name: clock.read_seat(clock.seat_of(o, cat, com.get(o.name, ()), shown.get(o.name), clock.away(v, o)), cat, locks)
               for o in v.opponents if getattr(o, "alive", True)}
        return out | {v.me.name: clock.read_seat(self._our_seat(ctx), cat, locks)}

    def frees(self, ctx: Any, pid: str) -> float | None:
        """What removing this permanent releases for us less what it releases for the others; None when it is no lock or another one stays."""
        now, then = clock._locked(ctx.view), clock._locked(ctx.view, but=pid)
        if now == then:
            return None
        a, b = self._table(ctx, now), self._table(ctx, then)
        return sum((b[n].pressure - a[n].pressure) * (1 if n == ctx.view.me.name else -1) for n in a)

    def released(self, ctx: Any, name: str) -> tuple[str, float, float] | None:
        """(opponent, its turns now, its turns then) when this player's departure lets another opponent win before us and before them."""
        v = ctx.view
        now, then = clock._locked(v), clock._locked(v, leaves=name)
        if now == then:
            return None
        a, b = self._table(ctx, now), self._table(ctx, then)
        near = [(b[n].turns, n) for n in a if n not in (name, v.me.name) and b[n].turns + FREED <= a[n].turns]
        if not near or min(near)[0] > b[v.me.name].turns or min(near)[0] >= a[name].turns:       # (at the same count their turn comes first)
            return None
        turns, who = min(near)
        return who, a[who].turns, turns

    def spare_player(self, ctx: Context) -> list[Recommendation]:
        """Whom to attack: not the player whose death would let another one win first, but that other one."""
        v = ctx.view
        if self.player.goldfish or not v.my_turn or v.stack or "to attack" not in str(getattr(ctx.req, "message", "") or "").lower():
            return []
        alive = {o.name: o for o in v.opponents if getattr(o, "alive", True)}
        by = {_name(c): c for c in ctx.choices}
        ours = [p for p in v.me.battlefield if p.is_creature and (not p.tapped or getattr(p, "attacking", False)) and not p.has("defender")
                and (not p.summoning_sick or p.has("haste"))]
        for n in sorted(set(alive) & set(by)):
            o = alive[n]
            if through(ours, [p for p in o.battlefield if p.is_creature and not p.tapped]) < int(o.life or 0):
                continue
            got = self.released(ctx, n)
            if got is not None and got[0] in by:
                who, now, then = got
                return [self.rec({"choice": choice_key(by[who])}, 300.0, f"attack {who}: with {n} out of the game its lock goes too and {who} wins in "
                                 f"{then:.1f} turns, not {now:.1f}", purpose=PURPOSE, csi_level=4)]
        return []
