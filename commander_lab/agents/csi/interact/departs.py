"""What a departure releases: a lock (Cursed Totem, Collector Ouphe) may hold an opponent's win, and it goes with its permanent or with
its player.

``frees`` prices a lock's removal: what our own lines gain, less what the opponents' gain. An attack that knocks a player out goes to
the one it would release instead, when that one would then win before us and before the player knocked out would have.
"""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from ..combat import through
from ..specialist import _name
from . import clock, tonight
from .aim import card_effect, may_hit

TAKES_ONE = re.compile(r"as an additional cost to cast (?:this spell|\{this\}), sacrifice a creature")
HOLDS = 0.5                      # the pressure of theirs that a lock of ours holds back from which it is not given up
FREED = 0.5                      # turns by which a win must come nearer to count as released
RELEASES = 1.0                   # what a lock's end must bring us beyond what it brings the others
PURPOSE = "a lock holds them"


class Departing:
    def _table(self, ctx: Any, locks: frozenset[str], hand: bool = True) -> dict[str, clock.Clock]:
        """Every living seat's clock under these locks, ours by what we hold and (``hand``) what the spells in it find: no library search, where
        another player takes what is searched for (F-266, tr-r22 ia-seen-11 RogSi rows 199 and 201: Deadly Rollick at Grand Abolisher, and Opposition Agent
        stayed over Vampiric Tutor, Mystical Tutor and Demonic Counsel)."""
        from .resolve import from_hand
        v, cat, com, shown, ours = ctx.view, ctx.catalogue, self.commanders(), self.shown(ctx), self._our_seat(ctx)
        shut = any(k.startswith(clock.SEARCH) and k != f"{clock.SEARCH}{ours.name}" for k in locks)
        finds = frozenset(n for n in ours.known if not shut or "search your library" not in self._rules(ctx, n).lower())
        ours = replace(ours, found=ours.found + from_hand(replace(ours, known=finds), cat)) if hand else ours
        out = {o.name: clock.read_seat(clock.seat_of(o, cat, com.get(o.name, ()), shown.get(o.name), clock.away(v, o)), cat, locks)
               for o in v.opponents if getattr(o, "alive", True)}
        return out | {v.me.name: clock.read_seat(ours, cat, locks)}

    def frees(self, ctx: Any, pid: str) -> float | None:
        """What removing this permanent releases for us less what it releases for the others; None when it is no lock or another one stays. What it
        releases for us is there on our own turn as well: it does not count while the player whose turn runs would be the first to use it."""
        now, then = clock._locked(ctx.view), clock._locked(ctx.view, but=pid)
        if now == then:
            return None
        a, b, wait = self._table(ctx, now), self._table(ctx, then), pid in self.opens_them(ctx)
        return sum((b[n].pressure - a[n].pressure) * ((not wait) if n == ctx.view.me.name else -1) for n in a)

    def opens_them(self, ctx: Any) -> frozenset[str]:
        """The locks in play whose end gives the opponent whose turn runs mana or a search for this very turn (F-243, tr-r22 ia-fresh-02 Hashaton
        rows 185 to 193: Chain of Vapor took Collector Ouphe over Blue Farm's Gifts Ungiven, and the Chrome Mox it had shut paid for Tainted Pact)."""
        v = ctx.view
        opp = next((o for o in v.opponents if o.name == v.active_player), None)
        locked = clock._locked(v)
        if opp is None or not locked or str(v.step) in ("END_TURN", "CLEANUP"):
            return frozenset()
        seat = clock.seat_of(opp, ctx.catalogue, self.commanders().get(opp.name, ()), taken=clock.away(v, opp))
        up = tonight.tonight_of(opp, seat, next((b for b in (getattr(getattr(ctx, "req", None), "observation", None) or {}).get("board") or [] if b.get("name") == opp.name), {}))
        shut = clock.stilled(seat, locked)
        has, out = tonight.mana_left(shut, up), set()
        for p in (p for o in (v.me, *v.opponents) for p in o.battlefield):
            if (then := clock._locked(v, but=str(p.id))) == locked:
                continue
            free = clock.stilled(seat, then)
            left = tonight.mana_left(free, up)
            if left > has or any(new and not old and left >= new.mana for old, new in ((a.card.fetch, b.card.fetch) for a, b in zip(shut.pieces, free.pieces))):
                out.add(str(p.id))
        return frozenset(out)

    def opens_us(self, ctx: Context) -> list[Recommendation]:
        """An opposing lock that shuts our own engine goes on our turn, before we build on: with it gone our win is a turn or more nearer, and nobody
        else's comes nearer by as much (F-053, tr-r22 ia-seen-08 Sisay rows 168 to 179: Abrupt Decay waited for two turns under Cursed Totem, with
        Sisay and three mana creatures of ours shut)."""
        v = ctx.view
        if self.player.goldfish or ctx.kind != "priority" or not v.my_turn or v.stack or not v.is_main_phase or not clock._locked(v):
            return []
        locks = [(p, o, free) for o in v.opponents for p in o.battlefield if (free := self.frees(ctx, str(p.id))) is not None and free >= RELEASES]
        shots = [(c, p, o, free) for p, o, free in locks for c in ctx.choices if c.get("action") == "cast" and (e := card_effect(_name(c), ctx.catalogue)) is not None
                 and not e.damage and e.to == clock.GONE and may_hit(e, p)]
        if not shots:
            return []
        c, p, o, free = max(shots, key=lambda x: (x[3], _name(x[0])))
        us = v.me.name
        now, then = self._table(ctx, clock._locked(v))[us].turns, self._table(ctx, clock._locked(v, but=str(p.id)))[us].turns
        if now - then < clock.NEAR:
            return []
        ctx.memory.__dict__["csi_moment"] = (v.turn, _name(c), str(p.id))
        return [self.rec({"choice": choice_key(c)}, 64.0, f"{_name(c)} at {p.name} ({o.name}): it shuts our engine, we win in {now:.1f} turns with it and {then:.1f} "
                         "without", purpose="open our own win", csi_level=5, target=p.name)]

    def keep_lock(self, ctx: Context) -> list[Recommendation]:
        """Our own permanent that holds an opponent's win is not what a cost takes (F-158, tr-r19 ia-seen-03 Blue Farm rows 167 to 171: Opposition
        Agent, our only creature, for Diabolic Intent, with Sisay two searches from its win): another one goes, or the spell waits."""
        v = ctx.view
        if self.player.goldfish or ctx.kind not in ("priority", "target"):
            return []
        mine = {str(p.id): p for p in v.me.battlefield if p.is_creature}
        if ctx.kind == "target":
            asks = [c for c in ctx.choices if str(choice_key(c)) in mine] if "to sacrifice" in str(getattr(ctx.req, "message", "") or "").lower() else []
        else:
            asks = [c for c in ctx.choices if c.get("action") == "cast" and TAKES_ONE.search(self._rules(ctx, _name(c)).lower())] if mine else []
        if not asks:
            return []
        held = {i: -(self.frees(ctx, i) or 0.0) for i in mine}
        if max(held.values()) < HOLDS or ctx.kind == "priority" and min(held.values()) < HOLDS:
            return []
        if ctx.kind == "target":
            if all(held[str(choice_key(c))] >= HOLDS for c in asks):
                return []
            asks = [c for c in asks if held[str(choice_key(c))] >= HOLDS]
            return [self.rec({"choice": choice_key(c)}, -1000.0, f"{_name(c)} holds an opponent's win (worth {held[str(choice_key(c))]:.2f}): another one goes",
                             purpose=PURPOSE, csi_level=3) for c in asks]
        i = min(held, key=lambda i: (held[i], i))
        return [self.rec({"choice": choice_key(c)}, -1000.0, f"{_name(c)} would take {mine[i].name}, which holds an opponent's win (worth {held[i]:.2f})",
                         purpose=PURPOSE, csi_level=4) for c in asks]

    def released(self, ctx: Any, name: str) -> tuple[str, float, float] | None:
        """(opponent, its turns now, its turns then) when this player's departure lets another opponent win before us and before them."""
        v = ctx.view
        now, then = clock._locked(v), clock._locked(v, leaves=name)
        if now == then:
            return None
        a, b = self._table(ctx, now, hand=False), self._table(ctx, then, hand=False)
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
