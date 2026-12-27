"""Removal against a win that no single target stops: what one spell with several targets, or two spells that are payable together, take at once.

Each removal was judged by one target (rescue._saves, moment.strike), and each alone did not stop the win: tr-r24 ia-fresh-14 RogThras row 270, Snap and This
Town Ain't Big Enough in hand with the mana for both, Sisay's Derevi and Emiel running, and the turn was passed.
"""

from __future__ import annotations

import re
from itertools import combinations
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from ..model import parse, pay
from ..specialist import _name, _ours_item
from . import clock
from .aim import card_effect, may_hit
from .answers import full_cost

PURPOSE = "stop a win"
MEM = "csi_together"             # (turn, {our card: the permanents it is for})
MANY = re.compile(r"\b(two|three) target (?:nonland |other )?(?:permanents|creatures|artifacts)")
COUNT = {"two": 2, "three": 3}
MOST = 10                        # the permanents looked at: those whose loss alone changes the reading, then the rest of its line


class Together:
    def together(self, ctx: Context, danger: tuple, state: Any) -> list[Recommendation]:
        """The first of the spells that stop them together. ``danger``, ``state``: as ``rescue`` read them."""
        opp, item, seat, read, _casts = danger
        cat, offered = ctx.catalogue, {}
        for c in ctx.choices:
            e = card_effect(_name(c), cat, hand=True) if c.get("action") == "cast" and "Instant" in ((cat.get(_name(c)) or {}).get("types") or ()) else None
            if e is not None and not e.damage:
                offered.setdefault(_name(c), (c, e, COUNT.get(m.group(1), 1) if (m := MANY.search(self._rules(ctx, _name(c)).lower())) else 1))
        if item is not None or state is None or not offered:
            return []
        now = read(seat)
        there = [p for p in opp.battlefield if any(may_hit(e, p) for _c, e, _n in offered.values())]
        # what alone moves the reading comes first: the engine's pieces, and what brings the next one
        alone = {str(p.id): read(clock.without(seat, str(p.id))) for p in there}
        there = sorted(there, key=lambda p: (-alone[str(p.id)].turns, len(alone[str(p.id)].missing) == len(now.missing), p.is_land, p.name))[:MOST]
        ways = [(n,) for n, (_c, _e, k) in sorted(offered.items()) if k > 1] + list(combinations(sorted(offered), 2))
        for names in ways:
            price = parse("".join(full_cost(ctx.view, n, cat) for n in names))
            if len(names) > 1 and pay(state, price) is None:
                continue
            slots = [n for n in names for _k in range(offered[n][2])]
            for k in range(2, len(slots) + 1):
                for gone in combinations(there, k):
                    aims = self._shared(slots, gone, offered)
                    if aims is None or len(aims) < len(names):
                        continue
                    left = seat
                    for n, ps in aims.items():
                        for p in ps:
                            left = clock.without(left, str(p.id), offered[n][1].to)
                    if (then := read(left)).turns < 0:
                        continue
                    ctx.memory.__dict__[MEM] = (ctx.view.turn, {n: tuple(str(p.id) for p in ps) for n, ps in aims.items()})
                    first = max(aims, key=lambda n: (len(aims[n]), n))
                    return [self.rec({"choice": choice_key(offered[first][0])}, 455.0, f"{' and '.join(aims)} at {', '.join(p.name for p in gone)}: {opp.name} wins this turn ({now.line}), "
                                     f"and without them together in {then.turns:.1f} turns; no one of them is enough", purpose=PURPOSE, csi_level=2, target=aims[first][0].name)]
        return []

    @staticmethod
    def _shared(slots: list[str], gone: tuple, offered: dict) -> dict[str, list] | None:
        """Which spell takes which of these; None where one of them is out of reach."""
        def give(left: list, free: list[str]) -> list[tuple[str, Any]] | None:
            if not left:
                return []
            for i, n in enumerate(free):
                if may_hit(offered[n][1], left[0]) and (rest := give(left[1:], free[:i] + free[i + 1:])) is not None:
                    return [(n, left[0]), *rest]
            return None
        got = give(list(gone), slots)
        if got is None:
            return None
        out: dict[str, list] = {}
        for n, p in got:
            out.setdefault(n, []).append(p)
        return out

    def together_target(self, ctx: Context) -> list[Recommendation]:
        turn, aims = ctx.memory.__dict__.get(MEM) or (None, {})
        top = next((it for it in reversed(ctx.view.stack or []) if _ours_item(ctx, it) and not it.get("ability_text")), None)
        if ctx.kind != "target" or turn != ctx.view.turn or top is None or str(top.get("name")) not in aims:
            return []
        said = {str(t.get("id")) for t in top.get("targets") or [] if isinstance(t, dict)}
        c = next((c for i in aims[str(top["name"])] if i not in said for c in ctx.choices if str(choice_key(c)) == i), None)
        return [self.rec({"choice": choice_key(c)}, 900.0, f"{top['name']} at {_name(c)}: with the others they do not win this turn", purpose=PURPOSE, csi_level=2)] if c is not None else []


__all__ = ["Together"]
