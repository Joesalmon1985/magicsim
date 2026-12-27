"""A card an opponent has put on top of a library is drawn on that player's next turn. Until then a spell that shuffles or mills that library takes it away.

No counterspell reaches such a card once the search has resolved, and what it wins with may be abilities (Hashaton with The Underworld Cookbook). tr-r24
ia-seen-16 RogSi row 56: Scheming Symmetry had put Hashaton's card there, and the turn was passed with Timetwister and its three mana in hand.
"""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from ..specialist import _name, _ours_item
from . import clock
from .fetch import WORKS
from .lines import clean

TAKES = "take the card on top"
MEM = "csi_laid"                 # (turn, our card, the player whose library it is for)
ALL = re.compile(r"each player (?:shuffles [^|]*into (?:their|his or her) library|mills )")
ONE = re.compile(r"target player mills |search target (?:opponent|player)'s library for [^|]*shuffles?")


class Laid:
    def _ours_breaks(self, ctx: Any, name: str) -> str:
        """"all" or "one": whose library this spell shuffles or mills the top of; "" for none."""
        text = " | ".join(clean(tuple(str(r) for r in (ctx.catalogue.get(name) or {}).get("rules") or ())))
        return "all" if ALL.search(text) else "one" if ONE.search(text) else ""

    def laid_win(self, ctx: Any) -> tuple[Any, clock.Clock, float] | None:
        """(the player who wins next with the card on top of their library, their clock, the turns it takes them without that card)."""
        race = self._race(ctx)
        if not race or race[0][2].turns >= clock.NEAR or race[0][2].missing:
            return None
        opp, seat, now = race[0]
        if opp.name not in self.ledger.laid:
            return None
        rest = replace(seat, found=tuple(f for f in seat.found if f[0].by or f[0].sure))
        then = clock.read_seat(rest, ctx.catalogue, clock._locked(ctx.view))
        return (opp, now, then.turns) if then.turns - now.turns >= WORKS else None

    def take_laid(self, ctx: Context) -> list[Recommendation]:
        """On our turn, with nothing in hand that stops that win: the spell that shuffles or mills it away."""
        v = ctx.view
        if self.player.goldfish:
            return []
        if ctx.kind == "target":
            turn, card, who = ctx.memory.__dict__.get(MEM) or (None, "", "")
            top = next((it for it in reversed(v.stack or []) if _ours_item(ctx, it)), None)
            if turn != v.turn or not who or top is None or str(top.get("name")) != card or top.get("targets"):
                return []
            return [self.rec({"choice": choice_key(c)}, 800.0, f"{card} at {who}: the card on top of that library goes", purpose=TAKES, csi_level=2) for c in ctx.choices if _name(c) == who][:1]
        csi = getattr(ctx, "csi", None)
        if ctx.kind != "priority" or v.stack or not v.my_turn or not v.is_main_phase or csi is not None and csi.base.win_now.won:
            return []
        ways = [(k != "all", c) for c in ctx.choices if c.get("action") == "cast" and (k := self._ours_breaks(ctx, _name(c)))]
        found = self.laid_win(ctx) if ways else None
        if found is None:
            return []
        opp, now, then = found
        if self._best(ctx, {h.name for h in v.hand}, self._race(ctx), self._mana_state(ctx))[1]:
            return []
        one, c = max(ways, key=lambda w: (w[0], _name(w[1])))              # one player's library alone gives nobody a new hand
        ctx.memory.__dict__[MEM] = (v.turn, _name(c), opp.name if one else "")
        return [self.rec({"choice": choice_key(c)}, 60.0, f"{_name(c)} takes the card that {opp.name} has put on top: with it {opp.name} wins in {now.turns:.1f} turns ({now.line}), "
                         f"without it in {then:.1f}, and nothing we hold stops it", purpose=TAKES, csi_level=2, target=opp.name)]


__all__ = ["Laid"]
