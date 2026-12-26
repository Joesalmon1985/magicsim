"""The last moment our answers can be paid for: an opposing permanent on the stack with which every spell costs more on another player's turn
(Defense Grid). Once it has resolved we hold nothing while its caster's own turn runs, and that turn is what it is cast for: both that the
pilots of round 22 cast came before a win of the same turn, unanswered (F-249, tr-r22 ia-seen-12 rows 111 and 116, ia-seen-09).
"""

from __future__ import annotations

from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from .. import spelltax
from ..card_use import PITCH_CREATURES, _name
from ..cardfacts import hushes, stops_spells
from ..model import Cost, pay
from . import clock, tonight
from .aim import card_effect
from .keep import both, mana_of, permanent
from .lines import lines

LAST = "the last moment for it"
BEHIND = 2                       # cards its caster still holds, and mana it can still make: with less it is no prelude to a win this turn
OURS = 4 / 3                     # what stopping it is worth where another answer of ours can still be paid for beside it: a win of this turn, at two of three
THEIRS = 2 / 3                   # and where only the others' answers profit
SILENCED = 99                    # mana nobody has
YARD = 6                         # cards in a graveyard from which a line that casts from there takes two steps


class Shutting:
    def shut_out(self, ctx: Any, it: dict) -> tuple[Any, int, float] | None:
        """(its caster, the mana more, what stopping it is worth): every answer that we could cast now is too
        dear once this has resolved, and its caster, whose turn it is, has cards and mana for more. Or it is a Silence of theirs, and no spell can be
        cast (99 more: tr-v9 ia-fresh-02 Hashaton row 134, An Offer You Can't Refuse kept for a turn on which it could not be cast any more)."""
        v, cat = ctx.view, ctx.catalogue
        opp = next((o for o in v.opponents if o.name == (it.get("controller") or it.get("owner"))), None)
        name = str(it.get("name"))
        if self.player.goldfish or opp is None or it.get("ability_text") or v.active_player != opp.name or not (permanent(name, cat) or hushes((cat.get(name) or {}).get("rules") or ())) or int(opp.hand_size or 0) < BEHIND:
            return None
        here = [(p.rules, i == 0) for i, seat in enumerate((v.me, *v.opponents)) for p in seat.battlefield]
        more = spelltax.read([*here, ((cat.get(name) or {}).get("rules"), False)]).theirs - spelltax.read(here).theirs
        more = more if permanent(name, cat) else SILENCED
        state = self._mana_state(ctx) if more > 0 else None
        if state is None:
            return None
        raw = next((b for b in (getattr(ctx.req, "observation", None) or {}).get("board") or [] if b.get("name") == opp.name), {})
        seat = clock.seat_of(opp, cat, self.commanders().get(opp.name, ()), self.shown(ctx).get(opp.name), clock.away(v, opp))
        if tonight.mana_left(seat, tonight.tonight_of(opp, seat, raw)) < BEHIND:
            return None
        tax, now = Cost(generic=more), []
        for n in sorted({h.name for h in v.hand if stops_spells(h.name) or card_effect(h.name, cat, hand=True) is not None or self.refills(ctx, h.name)}):
            free, cost = self._payable(ctx, None, n) or self._evokes(ctx, n), mana_of(v, n, cat)
            if self._by_channel(ctx, n) and pay(state, cost) is not None or pay(state, both(cost, tax)) is not None or free and pay(state, tax) is not None:
                return None                             # it can still be cast on that turn: at what they win with
            if free or pay(state, cost) is not None:
                now.append((n, Cost() if free else cost))
        if not now:
            return None
        return opp, more, OURS if any(pay(state, both(a, b)) is not None for i, (_n, a) in enumerate(now) for _m, b in now[i + 1:]) else THEIRS

    def _by_channel(self, ctx: Any, name: str) -> bool:
        """It answers with an ability from the hand, which no tax on spells touches."""
        from .answers import channel_cost
        return bool(channel_cost(name, ctx.catalogue))

    def _evokes(self, ctx: Any, name: str) -> bool:
        """A creature whose trigger we can have for a card of its colour (Endurance)."""
        colour = {c for c in str((ctx.catalogue.get(name) or {}).get("mana_cost") or "") if c in "WUBRG"}
        return name in PITCH_CREATURES and any(h.name != name and not h.is_land and colour & set(str((h.card or {}).get("mana_cost") or "")) for h in ctx.view.hand)

    def last_yard(self, ctx: Any) -> str:
        """The caster of such a permanent whose deck is known for a line that casts from its graveyard, with the cards for it there: we put that
        graveyard away now or not at all."""
        turn, who = ctx.memory.__dict__.get("csi_last_yard") or (None, "")
        if turn == ctx.view.turn:
            return who
        for it in reversed(ctx.view.stack or []) if not self.player.goldfish else ():
            last = self.shut_out(ctx, it)
            if last is None or len(last[0].graveyard or []) < YARD:
                continue
            seat = clock.seat_of(last[0], ctx.catalogue, self.commanders().get(last[0].name, ()))
            if any(ln.from_graveyard and ln.of(seat.deck) and ln.colours <= seat.colours for ln in lines(ctx.catalogue)):
                return last[0].name
        return ""

    def refill_now(self, ctx: Context) -> list[Recommendation]:
        """Endurance in answer to it, at its caster's graveyard."""
        c = next((c for c in ctx.choices if c.get("action") == "cast" and self.refills(ctx, _name(c))), None) if ctx.kind == "priority" else None
        who = self.last_yard(ctx) if c is not None else ""
        if not who:
            return []
        ctx.memory.__dict__["csi_last_yard"] = (ctx.view.turn, who)
        return [self.rec({"choice": choice_key(c)}, 35.0, f"{_name(c)} now: it cannot be paid for later this turn, and {who} wins from a graveyard of that size", purpose=LAST,
                         csi_level=3, target=who)]
