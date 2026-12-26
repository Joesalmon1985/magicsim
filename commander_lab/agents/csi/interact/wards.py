"""Where a small hit goes when nothing it can reach is near a win, and the wards we cannot pay.

``aim.py`` prices what each permanent's loss costs the nearest win. Where that is nothing for all of them the general value decided, and it knows
neither toughness nor ward (F-186 again, tr-v9 ia-fresh-18 s2 rows 131 and 133: Orcish Bowmasters' one damage at Colossal Skyturtle, 6/5 with
ward {2} and no mana of ours up, beside Fyndhorn Elves). Damage wears off with the turn: it kills, or it goes to a player.
"""

from __future__ import annotations

import re
from typing import Any

from ...generalist.core import Recommendation, choice_key
from .. import resources
from ..specialist import _name

WARD = re.compile(r"(?:^|\| )ward ?(?:&mdash;|\u2014|-)? ?((?:\{[^}]+\})+)?(?:pay (\d+) life)?")
PURPOSE = "aim an answer"


def unpaid_ward(ctx: Any, p: Any) -> bool:
    """What we aim at this permanent is countered: it has ward, and we have not what it asks."""
    m = WARD.search(" | ".join(re.sub(r"<[^>]+>", "", str(r)).strip().lower() for r in p.rules or ()))
    if m is None:
        return False
    if m[1]:
        return resources.pay(m[1].upper(), resources.read(ctx), resources.floating(ctx)) is None
    return bool(m[2]) and int(m[2]) >= int(ctx.view.me.life)


class Warding:
    def small_hit(self, ctx: Any, name: str, hit: int, cands: list, theirs: dict, dealt: dict, run: float = 0.0) -> list[Recommendation]:
        """``hit``: the damage that comes before their creatures heal, ``dealt`` what they have taken already. The best creature that dies of it; where
        none does and a player may be chosen, no creature. ``run``: the triggers come one after another (a wheel under Orcish Bowmasters), and this
        is the chance of each further one: then a creature that needs several counts as well."""
        def left(c: dict) -> int:
            p = theirs[str(choice_key(c))][1]
            return int(p.toughness or 0) - dealt.get(str(p.id), 0) if p.is_creature else 99
        dies = [c for c in cands if 0 < left(c) and (left(c) <= hit or run and left(c) < 99) and not unpaid_ward(ctx, theirs[str(choice_key(c))][1])]
        if dies:
            def value(c: dict) -> tuple[float, str]:
                p = theirs[str(choice_key(c))][1]
                return ctx.valuer.permanent(p, ctx.view) * (0.5 if p.is_commander else 1.0) * run ** max(0, left(c) - hit), _name(c)     # a commander is cast again
            c = max(dies, key=value)
            return [self.rec({"choice": choice_key(c)}, 60.0, f"{name} at {_name(c)} ({theirs[str(choice_key(c))][0].name}): it dies" + ("" if left(c) <= hit else f" of {left(c)} hits"), purpose=PURPOSE, csi_level=4)]
        players = {o.name for o in ctx.view.opponents}
        if not any(_name(c) in players for c in ctx.choices):
            return []
        return [self.rec({"choice": choice_key(c)}, -150.0, f"{name} does not kill {_name(c)}: the damage wears off", purpose=PURPOSE, csi_level=4) for c in cands]


__all__ = ["Warding", "unpaid_ward"]
