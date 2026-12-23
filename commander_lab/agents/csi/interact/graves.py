"""Exiling a card from a graveyard (Extirpate) as the answer to an opposing spell that wins with it: a creature about to return, an exiler
about to be cast again. It is read from the rules text; with nothing on the stack that needs the card, the answer waits.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from ..specialist import _name, _ours_item

AIM = "aim an answer"
PRICE = 0.3                      # it hits few things, and those late


class Graves:
    def takes_from_graveyard(self, ctx: Any, name: str) -> bool:
        text = self._rules(ctx, name).lower()
        return "target card in a graveyard" in text and "exile" in text

    def grave_answer(self, ctx: Any, case: Any) -> str:
        """The card in its caster's graveyard without which the spell does not win, "" when there is none."""
        opp = next((o for o in ctx.view.opponents if o.name == (case.item.get("controller") or case.item.get("owner"))), None)
        if opp is None or case.ours or case.turns >= 0 or case.item.get("ability_text"):
            return ""
        names = sorted({str(g.get("name")) for g in opp.graveyard or [] if isinstance(g, dict)})
        for n in names:
            if "Basic" in ((ctx.catalogue.get(n) if ctx.catalogue is not None else None) or {}).get("supertypes", ()):
                continue
            left = SimpleNamespace(**{k: getattr(opp, k) for k in ("name", "battlefield", "commanders", "hand_size", "library_size", "life")},
                                   graveyard=[g for g in opp.graveyard if not isinstance(g, dict) or str(g.get("name")) != n])
            then = self._opposing(ctx, case.item, False, left)
            if then is not None and then.turns >= 0:
                return n
        return ""

    def grave_target(self, ctx: Context) -> list[Recommendation]:
        turn, name = ctx.memory.__dict__.get("csi_grave_target") or (None, "")
        top = next((it for it in reversed(ctx.view.stack or []) if _ours_item(ctx, it)), None)
        if ctx.kind != "target" or turn != ctx.view.turn or top is None or not self.takes_from_graveyard(ctx, str(top.get("name"))):
            return []
        return [self.rec({"choice": choice_key(c)}, 800.0, f"{top.get('name')} at {name}: they win with it", purpose=AIM, csi_level=2)
                for c in ctx.choices if _name(c) == name][:1]
