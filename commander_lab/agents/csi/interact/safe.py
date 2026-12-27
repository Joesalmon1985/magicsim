"""Our own win under way: what of ours an opponent aims at is made safe, and no mana of it goes to another opponent's board.

``ours.py`` counters what would end the win. A permanent of ours can also be put out of reach: Legolas's Quick Reflexes gives a creature hexproof
until the end of the turn, and the bounce that has it as its target does nothing. And what stands on an opponent's side is no matter of a turn we are
winning (F-003, tr-v9 ia-seen-05 s3 row 158: over Into the Flood Maw at the Bloom Tender that the whole win turned on, the mana for the next step
went into Abrupt Decay at another opponent's Grand Abolisher, "before their turn").
"""

from __future__ import annotations

import re
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from ..arbiter import level_of
from ..bound import PERMANENT, Aim
from ..port import win_under_way
from ..specialist import _name
from .aim import card_effect
from .ours import STOPPED
from .protect import PROTECT
from .seen import item_key

SHELTERS = re.compile(r"target (creature|permanent)(?: you control)?\b[^|]*\bgains? [^|.]*\b(?:hexproof|shroud)")
BEFORE = "before their turn"         # answers.stop_win: an opponent's shield, removed ahead of its owner's turn


def winning(ctx: Any) -> bool:
    """A win of ours this turn has begun: the coordinator's committed one, or a deck's own."""
    from ..coordinator import win_plan
    plan = win_plan(ctx.memory)
    return bool(ctx.view.my_turn and (win_under_way(ctx) or plan is not None and plan.turn == ctx.view.turn and plan.word == "committed win"))


class Safe:
    def make_safe(self, ctx: Context) -> list[Recommendation]:
        """The instant that makes the permanent safe which the object on top of the stack is aimed at, where our win needs it."""
        it = self.aimed_at_us(ctx) if ctx.kind == "priority" and not self.player.goldfish and winning(ctx) else None
        if it is None:
            return []
        said, used = ctx.memory.__dict__.get(STOPPED), win_under_way(ctx)
        ends = bool(said) and said[0] == ctx.view.turn and said[1] == item_key(it, ctx.view.turn)
        aimed = {str(t.get("id")) for t in it.get("targets") or [] if isinstance(t, dict)}
        hit = next((p for p in ctx.view.me.battlefield if str(p.id) in aimed and (ends or p.name in used)), None)
        if hit is None:
            return []
        out = []
        for c in ctx.choices:
            m = SHELTERS.search(self._rules(ctx, _name(c))) if c.get("action") == "cast" and "Instant" in ((ctx.catalogue.get(_name(c)) or {}).get("types") or ()) else None
            if m and (m[1] == "permanent" or hit.is_creature):
                out.append(self.rec({"choice": choice_key(c)}, 895.0, f"protect our win: {_name(c)} makes our {hit.name} safe from {it.get('name')}",
                                    purpose=PROTECT, csi_level=2, target=hit.name, aim=Aim((hit.name,), PERMANENT, "interact", (str(hit.id),))))
        return out

    def kept_for_the_win(self, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
        """While our win of this turn runs, removal that only its general value asks for waits: the opponents have no next turn, and it may still have to
        clear the way (tr-r23 ia-seen-17 Kinnan rows 262 to 265: Pongify at Shang-Chi and Boseiju at Rhystic Study under our own Transmute Artifact)."""
        if self.player.goldfish or ctx.kind != "priority" or not winning(ctx):
            return []
        out = []
        for c in ctx.choices:
            channel = c.get("action") != "land" and any("hannel" in str(a) for a in c.get("playable_abilities") or [])     # the land of the turn is played
            e = card_effect(_name(c), ctx.catalogue, hand=True) if c.get("action") == "cast" or channel else None
            asks = [r for r in recs if str(r.action.get("choice")) == str(choice_key(c)) and r.score > 0]
            if e is not None and asks and all(level_of(r) > 5 for r in asks):
                out.append(self.rec({"choice": choice_key(c)}, -150.0, f"{_name(c)} stays with our win, which is under way", purpose="keep an answer", csi_level=4))
        return out

    def protect_win(self, ctx: Context) -> list[Recommendation]:
        return self.make_safe(ctx) + super().protect_win(ctx)

    def stop_win(self, ctx: Context) -> list[Recommendation]:
        out = super().stop_win(ctx)
        return [r for r in out if BEFORE not in str(r.reason)] if out and winning(ctx) else out


__all__ = ["Safe", "winning"]
