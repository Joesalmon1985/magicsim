"""What the engine did not take. A pick at a target question that comes back word for word, with the same choices and nothing changed on the table,
was refused, and the same pick is refused again. (tr-v9 ia-fresh-06 s0 rows 186 to 194: Demonic Counsel asked for a Demon card and listed the
whole library; Pact of Negation was named seven times, until the loop guard passed for us.)

Such a pick is not named again at that question. The list may hold much that the question does not take, so a question that may go without is
left without after two refusals."""
from __future__ import annotations

import json
from typing import Any

from ..generalist.core import Recommendation, choice_key

MEM = "csi_not_taken"          # (specialist._library_pick keeps "csi_refused", for its own picks alone)
ENOUGH = 2


def _question(req: Any) -> tuple:
    seen = getattr(req, "observation", None) or {}
    return (req.turn, req.step, req.action_type, req.message, tuple(sorted(map(str, req.legal.choice_keys))),
            json.dumps([seen.get("board"), seen.get("stack")], sort_keys=True, default=str))


def picks(ctx: Any) -> set[str]:
    """The picks the engine refused at the question asked now."""
    if ctx.kind != "target":
        return set()
    mem = ctx.memory.__dict__.get(MEM) or {}
    return mem["picks"] if mem and mem["question"] == _question(ctx.req) else set()


def note(ctx: Any, action: dict) -> None:
    """Our answer to a target question; if the same question is the next one, it was refused. Any other question ends the account."""
    pick = str(action.get("choice"))
    if ctx.kind != "target" or pick == "no" or "choice" not in action:
        ctx.memory.__dict__.pop(MEM, None)
        return
    before = picks(ctx)
    ctx.memory.__dict__[MEM] = {"question": _question(ctx.req), "picks": before | {pick}}


def left_out(ctx: Any, recs: list) -> list:
    """``recs`` without the refused picks, each of them vetoed, and "no" where two were refused and none is needed."""
    if not (gone := picks(ctx)):
        return recs
    kept = [r for r in recs if str(r.action.get("choice")) not in gone]
    out = [Recommendation({"choice": choice_key(c)}, -950.0, f"{c.get('name')}: the engine did not take it at this question", "csi", {"csi_level": 1})
           for c in ctx.choices if str(choice_key(c)) in gone]
    if len(gone) >= ENOUGH and ctx.req.legal.can_pass:
        out.append(Recommendation({"choice": "no"}, 950.0, "what we want is not among the cards this question takes", "csi", {"csi_level": 1}))
    return kept + out


__all__ = ["left_out", "note", "picks"]
