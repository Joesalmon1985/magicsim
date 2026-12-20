"""M4 (docs/cedh/architecture/AUDIT.md section 3.5 and 4 M4): the stack coordinator, version 1.

One component that knows, for the decision in front of the pilot, which objective and step is live (``live_step``), owns
the turn's interaction budget (``interactions_used``: one counter where the cushion, ``sisay_convert`` and
``rogthras`` each kept their own), routes every prompt of a live step to the handlers registered for it
(``prompt_chain``), and logs what it cannot place:

* ``unexpected_prompt {objective, step, kind, message, choices, answered_by}``: a prompt that arrived while a step was live
  and that no handler of the live objective recognised (the committee answered it). Counted per ``objective/step/kind``
  in ``csi_stats['m0']['coord']['unexpected']`` and sampled with the message and the choices, so each one can become an
  issue with a test;
* an abandonment with its reason (``abandon``): every end of a live executor goes through ``abandon`` (or ``complete``),
  so ``coord.abandoned`` carries the reason by objective, and ``coord.silent_abandonments`` counts the ends the executor
  made without one (target 0).

Behaviour: this layer changes no answer. The handlers keep their bodies in the executor modules and are registered here
(``HANDLERS``), in the order the specialist called them before; the turn plan's prompt branch lives here
(``plan_prompt``, moved out of ``player._plan_execute``).
"""

from __future__ import annotations

from typing import Any, Callable

MEM = "csi_coord"
PROMPT_KINDS = ("ask", "target", "choose_choice", "amount", "multi_amount", "choose_ability", "pile", "unknown")
MAX_SAMPLES = 20
MAX_KEYS = 60


# ---- state ----------------------------------------------------------------------------------------------------------

def _mem(ctx_or_memory: Any) -> dict[str, Any]:
    memory = getattr(ctx_or_memory, "memory", ctx_or_memory)
    d = memory.__dict__
    st = d.get(MEM)
    if st is None:
        st = d[MEM] = {"budget": {}, "stats": {"prompts": 0, "handled": {}, "unexpected": {"count": 0, "by_key": {},
                                                                                         "samples": []},
                                               "abandoned": {"count": 0, "silent": 0, "by_objective": {}},
                                               "completed": {}},
                       "pending": None, "ended": []}
    return st


def stats(memory: Any) -> dict[str, Any]:
    return _mem(memory)["stats"]


def _bump(d: dict, key: str, n: int = 1) -> None:
    if key not in d and len(d) >= MAX_KEYS:
        key = "other"
    d[key] = d.get(key, 0) + n


# ---- the interaction budget (one counter) ---------------------------------------------------------------------------

def interactions_used(ctx: Any) -> int:
    """This turn's interactions so far under the bridge's cap: the seat's decision counter (``req.seq``) since the
    first decision of this (turn, active player) that asked, else the count of decisions that asked. One counter for the
    cushion, Sisay's and RogThras's executors and Kinnan's dig and X build (each used to keep its own, and the
    decision's own count could differ by the order the modules were first reached in). A decision counts once however
    many modules ask."""
    b = _mem(ctx)["budget"]
    key = [getattr(ctx.view, "turn", None), str(getattr(ctx.req, "active_player", "") or "")]
    seq = int(getattr(ctx.req, "seq", 0) or 0)
    if b.get("key") != key:
        b.clear()
        b.update(key=key, seq0=seq, n=0, last=None)
    mark = (id(ctx.req), seq)
    if b.get("last") != mark:
        b["n"] += 1
        b["last"] = mark
    return max(b["n"], seq - b["seq0"] + 1)


def budget_left(ctx: Any, key: str = "sisay_convert_budget", default: float = 496) -> int:
    """Interactions left under the cap named ``key`` (the loop executors' shared parameter by default)."""
    return int(ctx.p(key, default)) - interactions_used(ctx)


def seed_budget(memory: Any, turn: Any, active_player: str, n: int, seq0: int = 0) -> None:
    """Sets the counter as if ``n`` decisions had been counted this turn (tests)."""
    b = _mem(memory)["budget"]
    b.clear()
    b.update(key=[turn, str(active_player or "")], seq0=seq0, n=n, last=None)
