"""Two answers lie at one spell of ours, and one of them we cannot stop: the spell is lost whatever becomes of the other, so nothing is spent on it.

tr-v9 ia-fresh-08 s0 rows 310 and 324: over our Snap lay Ertai Resurrected, a creature that counters as it enters, and An Offer You Can't Refuse.
Flusterstorm and Mental Misstep both went at the Offer; neither reaches a creature spell or its trigger, and Ertai countered the Snap.
"""

from __future__ import annotations

import re
from typing import Any

from ...generalist.core import Context, Recommendation
from ..cardfacts import COUNTER_BODIES, can_counter, stops_spells
from ..specialist import _name, _ours_item
from ..stackread import handled, names_target
from .answers import answer_options

STOPS = re.compile(r"\bcounter target\b|\bcounter up to\b", re.I)
FIRM = re.compile(r"spells you control can't be countered this turn", re.I)


def _spell(it: dict) -> bool:
    return bool(it.get("name")) and not it.get("ability_text")


class InVain:
    def lost(self, ctx: Any) -> dict[str, dict]:
        """Spell of ours on the stack -> the opposing answer that takes it and that none of the answers we can cast now stops: a counterspell or
        a counter trigger aimed at it, or a creature on the stack above it that will counter as it enters. Its target is not known before that,
        so it counts only while its caster has no other player's spell to use it on."""
        stack = list(ctx.view.stack or [])
        mine = [i for i, it in enumerate(stack) if _spell(it) and _ours_item(ctx, it)]
        if self.player.goldfish or ctx.kind != "priority" or not mine or \
                any(c.get("action") == "cast" and FIRM.search(self._rules(ctx, _name(c))) for c in ctx.choices):
            return {}
        out: dict[str, dict] = {}
        for i, it in enumerate(stack):
            if _ours_item(ctx, it) or handled(i, stack) or i < mine[0]:
                continue
            who, name = it.get("controller") or it.get("owner"), str(it.get("name"))
            entering = _spell(it) and name in COUNTER_BODIES
            if entering:
                hit = [n for k in mine if k < i and can_counter(name, n := str(stack[k].get("name")), ctx.catalogue)][:1]
                if any(_spell(o) and not _ours_item(ctx, o) and (o.get("controller") or o.get("owner")) != who for o in stack[:i]):
                    continue
            elif _spell(it) and stops_spells(name) or not _spell(it) and STOPS.search(str(it.get("ability_text"))):
                hit = [n for k in mine if names_target(it, n := str(stack[k].get("name")))]
            else:
                continue
            if not hit or answer_options(ctx, it, True):
                continue
            if entering:                            # the creature resolves; its trigger may still be stopped or turned
                text = next((str(r) for r in ((ctx.catalogue.get(name) or {}).get("rules") or ()) if str(r).lower().startswith("when")), "")
                if answer_options(ctx, {"name": name, "owner": who, "ability_text": text, "targets": [{"name": hit[0]}]}, True):
                    continue
            for n in hit:
                out.setdefault(n, it)
        return out

    def _vain(self, ctx: Any, item: dict, lost: dict[str, dict]) -> bool:
        """All that this opposing object is aimed at of ours is lost to another one."""
        ours = {str(it.get("name")) for it in ctx.view.stack or [] if _spell(it) and _ours_item(ctx, it)}
        hit = [n for n in ours if names_target(item, n)]
        return bool(hit) and all(n in lost and lost[n] is not item for n in hit)

    def protect_win(self, ctx: Context) -> list[Recommendation]:
        out = super().protect_win(ctx)
        lost = self.lost(ctx) if out else {}
        if not lost:
            return out
        vain = {str(it.get("name")) for it in ctx.view.stack or [] if not _ours_item(ctx, it) and self._vain(ctx, it, lost)}
        return [r for r in out if (r.features or {}).get("target") not in vain]

    def cases(self, ctx: Any, abilities: bool = False) -> list:
        out = super().cases(ctx, abilities)
        lost = self.lost(ctx) if any(c.ours for c in out) else {}
        return [c for c in out if not c.ours or not self._vain(ctx, c.item, lost)] if lost else out


__all__ = ["InVain"]
