"""How far down our life may be paid for cards (Necropotence): one limit, read by whoever casts it and by whoever uses it.

The cast was valued down to 10 life and the payments were then refused below 25, the staple module's floor, which counts every creature
in play at full power (tr-r16 ia-seen-03 row 382: cast at 21 life, no card drawn in three turns). In a race the floor is the owner's 10.
Against opponents who play it lies between that and 25: what their creatures can deal before our next turn must not kill us."""
from __future__ import annotations

from typing import Any

from . import posture

NECRO = 10          # Necropotence: csi_necro_life_floor (planner.Params for a race, `floor` for a table of opponents)
NAUSEAM = 10        # Ad Nauseam with no win yet: csi_adn_life_floor (`nauseam`); at most down to csi_adn_life_min, 3, for a likely win
FULL = 25           # the old floor's top: above this nobody asks what the board can do


def _hits(p: Any) -> int:
    n = max(0, int(getattr(p, "power", 0) or 0))
    return 2 * n if "double strike" in p.keywords else n


def coming(view: Any) -> int:
    """The combat damage the living opponents can deal us before our next turn, from what everyone sees: every creature attacks us,
    and each of ours stops one of them for the whole round, the biggest it can block."""
    ours = [p for p in view.me.battlefield if p.is_creature]
    air = sum(1 for p in ours if p.keywords & {"flying", "reach"})
    ground = len(ours) - air
    left = 0
    for p in sorted((p for o in view.opponents if o.alive for p in o.battlefield if p.is_creature and "defender" not in p.keywords),
                    key=_hits, reverse=True):
        if "flying" not in p.keywords and ground:
            ground -= 1
        elif air:
            air -= 1
        else:
            left += _hits(p)
    return left


def today(ctx: Any) -> int:
    """The life our payments for cards leave us at least, before the posture is asked."""
    base = int(ctx.p("csi_necro_life_floor", NECRO))
    return base if ctx.p("csi_goldfish", 0) else max(base, min(FULL, coming(ctx.view) + 1))


def floor(ctx: Any) -> int:
    """The same, moved by how readily we pay life (posture.py). In a race it is the owner's limit and does not move."""
    return today(ctx) if ctx.p("csi_goldfish", 0) else posture.floor(ctx, today(ctx))


def nauseam(ctx: Any) -> float:
    """The life Ad Nauseam's reveals leave us while no win is found: its own limit, and against opponents never less than `floor`."""
    own = ctx.p("csi_adn_life_floor", NAUSEAM)
    return own if ctx.p("csi_goldfish", 0) else max(own, floor(ctx))
