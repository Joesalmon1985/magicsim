"""The last useful moment for removal: the turn an opponent wins on, in answer to the first thing it does once every
piece of its line is there; and for a Silence: that turn, while a spell it needs is still to be cast. The engine gives no priority with an empty stack in an upkeep, so that is the latest sure moment."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from ..cardfacts import hushes
from ..specialist import _name, _ours_item
from ..stackread import handled
from . import clock, tonight
from .aim import card_effect, may_hit
from .answers import PRICE, STOP
from .counters import WINS_NOW
from .resolve import arrive


HUSH = "no more spells"


class Moment:
    def hush(self, ctx: Context) -> list[Recommendation]:
        """Silence and the like, in the active opponent's main phase: with the spells it can still cast it wins this turn, with what is in
        play and on the stack it does not. Nothing on the stack is stopped by it, so what wins as it resolves is too late for this."""
        v, cat = ctx.view, ctx.catalogue
        if self.player.goldfish or ctx.kind != "priority" or v.my_turn or "MAIN" not in str(v.step):
            return []
        opp = next((o for o in v.opponents if o.name == v.active_player), None)
        cards = [c for c in ctx.choices if c.get("action") in ("cast", "activate") and hushes(self._rules(ctx, _name(c)).split(" | "))
                 and (c["action"] == "activate" or hushes(r for r in self._rules(ctx, _name(c)).split(" | ") if not r.lower().startswith("sacrifice")))]
        if opp is None or not cards:
            return []
        stack = list(v.stack or [])
        if any(_ours_item(ctx, it) and hushes([self._rules(ctx, str(it.get("name")))]) for it in stack):
            return []
        locked = clock._locked(v)
        raw = next((b for b in (getattr(ctx.req, "observation", None) or {}).get("board") or [] if b.get("name") == opp.name), {})
        seat = clock.seat_of(opp, cat, self.commanders().get(opp.name, ()), self.shown(ctx).get(opp.name), clock.away(v, opp))
        now = tonight.tonight_of(opp, seat, raw)
        for i, it in enumerate(stack):
            if not it.get("ability_text") and (it.get("controller") or it.get("owner")) == opp.name and not handled(i, stack):
                seat = arrive(seat, str(it.get("name")), cat)

        def read(s: clock.Seat) -> clock.Clock:
            return tonight.read_tonight(s, cat, now, locked, not tonight.endless(s, cat, locked) or tonight.outlet(s, cat, now))
        wins = read(seat)
        if wins.turns >= 0:
            return []
        # an endless engine whose outlet only draws: what kills is still to be cast, unless it is on the stack
        digs = not wins.missing and tonight.turning(seat, cat, now) and not tonight.quiet_outlet(seat, cat, now) and not any(
            case is not None and case.finish for i, it in enumerate(stack) if not it.get("ability_text") and not handled(i, stack)
            for case in [self._opposing(ctx, it, locked)])
        if not wins.missing and not digs:
            return []
        # what it still finds without casting: a search that puts the card into play, an ability of a permanent
        still = read(replace(seat, hand=0, command=[], found=tuple(f for f in seat.found if f[1])))
        if not digs and still.turns < 0 and not (still.missing and "to find" in still.why):
            return []
        c = min(cards, key=lambda c: (c["action"] != "cast", _name(c)))
        ctx.memory.__dict__["csi_hush"] = (v.turn, _name(c), opp.name)
        return [self.rec({"choice": choice_key(c)}, 32.0, f"{_name(c)}: {opp.name} wins this turn with {', '.join(wins.missing) or 'what it draws'} still to be cast "
                         f"({wins.line}; {wins.why})", purpose=HUSH, csi_level=2, target=opp.name)]

    def hush_target(self, ctx: Context) -> list[Recommendation]:
        """Orim's Chant names its player."""
        turn, card, who = ctx.memory.__dict__.get("csi_hush") or (None, "", "")
        top = next((it for it in reversed(ctx.view.stack or []) if _ours_item(ctx, it)), None)
        if self.player.goldfish or turn != ctx.view.turn or top is None or top.get("name") != card or top.get("targets"):
            return []
        return [self.rec({"choice": choice_key(c)}, 800.0, f"{card} at {who}: it is their turn", purpose=HUSH, csi_level=2) for c in ctx.choices if _name(c) == who][:1]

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
