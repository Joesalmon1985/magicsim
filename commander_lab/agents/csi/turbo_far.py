"""The turns after the next one for a kit state (turbo.py).

``bf_far.Far`` plays the next turns with the cards we know. Two things it misses decide the first turns of a deck built on
speed; they are read here, for kit states alone:

* its list of development turns is cut at a fixed length and a tutor's targets fill it before the land drop is made, so the
  land in hand was never played in the look: the land comes first here;
* the cards Necropotence draws this turn are unknown, so a turn's delay cost nothing: a play that keeps Necropotence for next
  turn is never worth more, for what Necropotence wins, than the play that casts it now.
"""
from __future__ import annotations

from dataclasses import replace
from typing import Any

from .bf_far import TARGETS, Far
from .bf_model import actions, apply
from .model import AState, pending

NECRO = "Necropotence"
LANDS = 4                       # land drops a development turn is tried with
FULL = 7                        # cards Necropotence must have life for: what the cleanup leaves us


def land_drops(s: AState, cat: Any) -> list[tuple[Any, AState]]:
    """Each land drop with the position it leaves. No fetch while a card we put on top waits to be drawn."""
    if not s.land_drop:
        return []
    out: dict[tuple, tuple[Any, AState]] = {}
    for a in actions(s, cat, TARGETS):
        if a.kind == "land" and not (s.top and a.target):
            n = apply(s, a, cat)
            if n is not None:
                out.setdefault(n.key(), (a, n))
    return list(out.values())


class Look(Far):
    """The same look with the land drop made first: a land before the spells costs nothing."""

    def ends(self, s: AState, limit: int) -> list[AState]:
        lands = [n for _a, n in land_drops(s, self.V.catalogue)]
        self.left -= len(lands)
        if not lands:
            return super().ends(s, limit)
        lands = sorted(lands, key=lambda n: -self.V.progress(n))[:LANDS]
        out = {e.key(): e for e in [s]}
        for n in lands:
            for e in super().ends(n, max(4, limit // len(lands))):
                out.setdefault(e.key(), e)
        return list(out.values())


def draws(V: Any, s: AState) -> int:
    """The cards Necropotence in play pays for before our next turn, with the owner's limits on life and hand."""
    return max(0, min(s.life - V.p.necro_life_floor, V.p.necro_hand - len(s.hand), s.library_size)) if NECRO in s.battlefield else 0


def delayed(look: Far, valued: list, out: list[float]) -> list[float]:
    """The values of the plays ((position, valuation) pairs), where Necropotence cast now is worth at least what it wins a turn later."""
    V = look.V
    now = [i for i, (s, val) in enumerate(valued) if not val.win_now.won and not pending(s) and draws(V, s) >= FULL]
    later = [i for i, (s, val) in enumerate(valued) if not val.win_now.won and NECRO in s.hand and out[i] > val.value]
    if not now or not later:
        return out
    # tr-r16 gf-fresh-04 rows 23 and 35: Culling the Weak would have cast it on turn 2, and Vampiric Tutor took the {B}, then
    # passing kept it in hand, each for Necropotence a turn later
    i = max(later, key=lambda k: out[k] - valued[k][1].value)
    s, val = valued[i]
    hand = list(s.hand)
    hand.remove(NECRO)
    gain = out[i] - val.value - look.worth(replace(s, hand=tuple(hand)), val.p_next)
    return [max(v, valued[k][1].value + gain) if k in now else v for k, v in enumerate(out)]


__all__ = ["Look", "delayed", "draws", "land_drops"]
