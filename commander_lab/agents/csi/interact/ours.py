"""An opposing object on the stack that would end the win we have committed to: what stops it, and the counter to one that is aimed at us.

``protect.py`` reads what is aimed at a spell of ours. A Silence, or an Orim's Chant aimed at us, is aimed at none, and still leaves a line
that has a spell to cast with nothing (tr-r17 ia-fresh-01 row 193). Whether the win stands without an answer is the win search's to say
(``coordinator.win_step`` leaves its verdict in ``STOPPED``); which cards are an answer is said here, once, for the cards in our hand and for
those the win part may still dig for (``win_search.reach``).
"""

from __future__ import annotations

from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from .. import silenced
from ..cardfacts import COUNTER_BODIES, REDIRECTS, stops_spells
from ..port import win_under_way
from ..specialist import _ours_item
from ..stackread import handled, names_target
from . import clock, tonight
from .answers import answer_options, applies
from .protect import PROTECT
from .seen import item_key

STOPPED = "csi_win_stopped"      # (turn, the object that would end our committed win)


class Ours:
    def aimed_at_us(self, ctx: Any) -> dict | None:
        """The object on top of the stack, when it is an opponent's, unanswered, and says that we cast no more spells or names a spell or a
        permanent of ours."""
        v = ctx.view
        stack = list(v.stack or [])
        if not stack or _ours_item(ctx, stack[-1]) or handled(len(stack) - 1, stack):
            return None
        it = stack[-1]
        if silenced.reaches(it, v.me.name, ctx.catalogue):
            return it
        mine = {str(p.id) for p in v.me.battlefield}
        spells = [str(x.get("name")) for x in stack if _ours_item(ctx, x) and not x.get("ability_text")]
        hit = any(str(t.get("id")) in mine for t in it.get("targets") or [] if isinstance(t, dict)) or any(names_target(it, n) for n in spells)
        return it if hit else None

    def wanted(self, ctx: Any) -> tuple[dict, frozenset, bool] | None:
        """(the object that threatens our win, the instants of our deck that counter it, whether one we hold can be cast now). None: nothing
        does, or no instant may be cast now."""
        if self.player.goldfish or ctx.kind != "priority":
            return None
        it = self.aimed_at_us(ctx)
        if it is None or silenced.sorcery_speed(ctx.view) or silenced.ban(ctx.view).what:
            return None
        cat = ctx.catalogue
        names = frozenset(n for n in self.player.deck_cards if "Instant" in ((cat.get(n) or {}).get("types") or [])
                          and stops_spells(n) and n not in REDIRECTS and n not in COUNTER_BODIES and applies(ctx, n, it))
        return it, names, bool(answer_options(ctx, it, True))

    def protect_win(self, ctx: Context) -> list[Recommendation]:
        """What is aimed at a spell of ours first (protect.py); then what ends our win in another way."""
        out = super().protect_win(ctx)
        said = ctx.memory.__dict__.get(STOPPED)
        if out or self.player.goldfish or ctx.kind != "priority":
            return out
        out = self.protect_line(ctx) or self.protect_engine(ctx)
        if out or not said or said[0] != ctx.view.turn:
            return out
        it = self.aimed_at_us(ctx)
        if it is None or item_key(it, ctx.view.turn) != said[1]:
            return out
        name = str(it.get("name"))
        return [self.rec({"choice": choice_key(c)}, 890.0 - i, f"protect our win: {cn} ({how}) at {name}, which ends it", purpose=PROTECT, csi_level=2, target=name, at=self.place(ctx, it))
                for i, (c, cn, how) in enumerate(answer_options(ctx, it, True))]

    def protect_engine(self, ctx: Context) -> list[Recommendation]:
        """Endless mana of ours runs, and what it wins with is still looked for: an object that ends our casting this turn ends that search too, and no
        later turn is worth more to the answer (F-328, tr-r23 ia-fresh-04 Kinnan row 162: Swan Song stayed "held to protect kinnan_basalt" under
        Silence, with that engine running)."""
        from ..coordinator import win_plan
        plan, v = win_plan(ctx.memory), ctx.view
        it = self.aimed_at_us(ctx) if v.my_turn and v.is_main_phase else None
        if it is None or not silenced.reaches(it, v.me.name, ctx.catalogue):
            return []
        committed = plan is not None and plan.turn == v.turn and plan.word == "committed set-up"
        if not committed and not any(_ours_item(ctx, x) and x.get("ability_text") for x in v.stack):
            return []                       # an engine that nobody has begun to use
        seat = self._our_seat(ctx)
        raw = next((b for b in (getattr(ctx.req, "observation", None) or {}).get("board") or [] if b.get("is_you")), {})
        steps = frozenset(str(x.get("name")) for x in v.stack if _ours_item(ctx, x) and x.get("ability_text"))
        if not tonight.endless(seat, ctx.catalogue, clock._locked(v)) or not tonight.turning(seat, ctx.catalogue, tonight.tonight_of(v.me, seat, raw), steps):
            return []
        name = str(it.get("name"))
        return [self.rec({"choice": choice_key(c)}, 890.0 - i, f"protect our win: {cn} ({how}) at {name}, after which our endless mana pays for no spell", purpose=PROTECT,
                         csi_level=2, target=name, at=self.place(ctx, it)) for i, (c, cn, how) in enumerate(answer_options(ctx, it, False))]

    def protect_line(self, ctx: Context) -> list[Recommendation]:
        """The same for a win that a deck's own search has under way this turn (port.win_under_way): what is aimed at a card it still uses, or
        ends our casting (tr-r20 ia-fresh-05 Sisay row 140: Into the Flood Maw at the commander, and Pact of Negation "only protects ours")."""
        cards = win_under_way(ctx)
        it = self.aimed_at_us(ctx) if cards else None
        if it is None:
            return []
        mine = {str(p.id): p.name for p in ctx.view.me.battlefield}
        hit = next((n for t in it.get("targets") or [] if isinstance(t, dict) and (n := mine.get(str(t.get("id")))) in cards), None) or \
            next((n for x in ctx.view.stack if _ours_item(ctx, x) and not x.get("ability_text") and (n := str(x.get("name"))) in cards and names_target(it, n)), None)
        if hit is None and not silenced.reaches(it, ctx.view.me.name, ctx.catalogue):
            return []
        name = str(it.get("name"))
        return [self.rec({"choice": choice_key(c)}, 890.0 - i, f"protect our win under way: {cn} ({how}) at {name}, " + (f"aimed at our {hit}" if hit else "which ends it"),
                         purpose=PROTECT, csi_level=2, target=name, at=self.place(ctx, it)) for i, (c, cn, how) in enumerate(answer_options(ctx, it, True))]
