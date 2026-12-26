"""The damage already dealt to a creature this turn. The engine's board shows power and toughness and not the damage marked: a 4/6 that Orcish
Bowmasters has hit twice dies to a 5/5 it was to block for nothing (tr-v9 ia-fresh-18 s0 rows 257 to 264).

What is on the stack names its targets for everybody. An object that deals N damage to a creature and is gone at a later prompt of the turn has done
so; one that was countered counts too, which makes a block look dearer than it is, not cheaper.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

MEM = "csi_marked"
DEALS = re.compile(r"\bdeals (\d+) damage to (?:any|(?:up to one |another )?target)\b", re.I)


def _aimed(stack: list) -> Counter:
    """(creature id, damage) of every object on the stack, counted."""
    out: Counter = Counter()
    for it in stack or []:
        if m := DEALS.search(str(it.get("ability_text") or "")):
            out.update((str(t["id"]), int(m[1])) for t in it.get("targets") or [] if isinstance(t, dict) and t.get("id"))
    return out


def note(memory: Any, req: Any) -> None:
    """Every prompt of the seat, asked or not."""
    turn = (getattr(req, "turn", 0), getattr(req, "active_player", ""))
    now = _aimed((getattr(req, "observation", None) or {}).get("stack") or [])
    mem = memory.__dict__.get(MEM)
    if mem is None or mem["turn"] != turn:
        if mem is None and not now:
            return
        mem = memory.__dict__[MEM] = {"turn": turn, "aimed": Counter(), "dealt": Counter()}
    for (i, n), k in (mem["aimed"] - now).items():
        mem["dealt"][i] += n * k
    mem["aimed"] = now


def on(ctx: Any, i: str) -> int:
    """The damage this creature has taken this turn, as far as we saw."""
    mem = ctx.memory.__dict__.get(MEM)
    return mem["dealt"][str(i)] if mem is not None and mem["turn"] == (getattr(ctx.req, "turn", 0), getattr(ctx.req, "active_player", "")) else 0


__all__ = ["note", "on"]
