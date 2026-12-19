"""The mana cushion and Finale of Devastation at large X (Joe's rule, 19 Dec 2026).

Joe: "once infinite mana can be produced at least 50 of each colour is created. That way there is a cushion in case
mistakes are made. Also the Finale of devastation kill should be easy, it can be cast with an x value of say 500".

Shared by the three loop executors (Kinnan: specialist._kinnan_step; RogThras: rogthras.next_step; Sisay:
sisay_convert.simulate):

* once an executor has a verified net-positive loop (unbounded for the turn), it keeps looping before it spends on
  the outlet until the floating pool holds ``PER_COLOUR`` of each colour the loop makes (``COLOURLESS`` for a
  colourless-only loop such as Kinnan + Basalt Monolith); colours the loop cannot make are not required;
* the cushion is bounded by the turn's interaction budget (the bridge's per-turn cap, config.py
  ``bridge_max_interactions_per_turn``): the kill's own decisions, with a margin, are always kept, so the cushion
  never makes the cap cut the turn off. It stops early when the next iteration would eat into that reserve, and says
  why;
* XMage empties the mana pool between steps, so the cushion is built in the main phase where it is spent;
* Finale of Devastation with unbounded mana: X = min(``X_CAP``, what the pool pays after {G}{G} and any reserve),
  never below 10 (Finale: "If X is 10 or more, creatures you control get +X/+X and gain haste until end of turn",
  data/catalogue/lab-decks-v1.json) nor below the highest opposing life.

Every decision the cushion shapes records its target, the amounts reached and the reason it stopped
(``note``: the decision record's plan JSON, key ``cushion``; player.py).
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Iterable

PER_COLOUR = 50
COLOURLESS = 250
X_CAP = 500
X_FLOOR = 10
MARGIN = 40                  # decisions kept beyond the kill's own estimate
COLOURS = "WUBRG"
MEM = "csi_cushion"


def target(colours: Iterable[str], per_colour: int = PER_COLOUR, colourless: int = COLOURLESS) -> dict[str, int]:
    """The cushion for a loop that makes ``colours`` ("C" for colourless): ``per_colour`` of each colour it makes,
    or ``colourless`` when it makes no colour at all."""
    cols = [c for c in COLOURS if c in set(colours)]
    if cols:
        return {c: per_colour for c in cols}
    return {"C": colourless}


def short(pool: dict[str, int], want: dict[str, int]) -> dict[str, int]:
    """What the pool still lacks of the cushion, per colour. A colourless target counts every mana in the pool (any
    mana pays generic costs)."""
    out = {}
    for c, n in want.items():
        have = sum(int(v) for v in pool.values()) if c == "C" else int(pool.get(c, 0))
        if have < n:
            out[c] = n - have
    return out


def reached(pool: dict[str, int], want: dict[str, int]) -> dict[str, int]:
    return {c: (sum(int(v) for v in pool.values()) if c == "C" else int(pool.get(c, 0))) for c in want}


def keep_building(pool: dict[str, int], want: dict[str, int], budget: int, per_iteration: int, kill: int,
                  margin: int = MARGIN) -> tuple[bool, str]:
    """(True, '') while another loop iteration fits before the kill; else (False, why the cushion stops):
    'reached' or the interaction budget (the kill's decisions and ``margin`` are always kept)."""
    if not short(pool, want):
        return False, "cushion reached"
    if budget - per_iteration < kill + margin:
        return False, (f"interaction budget: {budget} left, the kill needs about {kill} (+{margin} margin), an "
                       f"iteration {per_iteration}: cushion stopped short")
    return True, ""


def finale_x(available: int, lives: Iterable[int], cap: int = X_CAP) -> int:
    """Finale's X from ``available`` mana (the pool after {G}{G} and any reserve): as large as it pays, up to
    ``cap``; 0 when it cannot reach 10 and the highest opposing life."""
    need = max([X_FLOOR] + [int(x) for x in lives])
    x = min(int(cap), int(available))
    return x if x >= need else 0


def note(ctx: Any, deck: str, want: dict[str, int], pool: dict[str, int], why: str, **extra: Any) -> dict[str, Any]:
    """Record the cushion for the decision record (player.py puts it in the plan JSON as ``cushion``) and remember
    the turn's last state."""
    rec = {"deck": deck, "target": dict(want), "reached": reached(pool, want), "stop": why}
    rec.update(extra)
    ctx.memory.__dict__["cushion_record"] = rec
    ctx.memory.__dict__[MEM] = dict(rec, turn=getattr(ctx.view, "turn", None))
    return rec


def pool_total(pool: dict[str, int] | Counter) -> int:
    return sum(int(v) for v in pool.values())


def budget_left(ctx: Any) -> int:
    """Interactions left this turn under the bridge's cap, counted like sisay_convert's: the seat's decision counter
    (``req.seq``) since our first decision of this turn seen here, else this module's own count. The cap is the
    loop executors' shared parameter (``sisay_convert_budget``: 2990 in the training configs, just under
    bridge_max_interactions_per_turn = 3000; 496 when unset, the old cap of 500)."""
    mem = ctx.memory.__dict__.setdefault(MEM + "_budget", {})
    key = [getattr(ctx.view, "turn", None), str(getattr(ctx.req, "active_player", "") or "")]
    seq = int(getattr(ctx.req, "seq", 0) or 0)
    if mem.get("key") != key:
        mem.clear()
        mem.update(key=key, seq0=seq, n=0)
    mem["n"] += 1
    used = max(mem["n"], seq - mem["seq0"] + 1)
    return int(ctx.p("sisay_convert_budget", 496)) - used


__all__ = ["PER_COLOUR", "COLOURLESS", "X_CAP", "X_FLOOR", "MARGIN", "target", "short", "reached", "keep_building",
           "finale_x", "note", "pool_total"]
