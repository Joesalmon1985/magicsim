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
                       "pending": None, "ended": [], "explained": {}}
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


# ---- abandonments with their reasons ---------------------------------------------------------------------------------

def _reason(reason: Any) -> str:
    return " ".join(str(reason or "").split())[:120] or "(no reason given)"


def abandon(ctx: Any, objective: str, reason: Any, step: str = "", kind: str = "abandoned") -> None:
    """A live executor ends its loop or plan: the reason is recorded under the objective. ``kind`` is ``abandoned`` (the
    line cannot go on), ``handover`` (another executor takes the board over) or ``done`` (the line finished). Only
    ``abandoned`` counts as an abandonment; every kind counts as explained (M0 counts an executor that went from live to
    not live with none of the three as a silent abandonment)."""
    st = _mem(ctx)
    why = _reason(reason)
    st["ended"].append({"objective": objective, "kind": kind, "reason": why, "step": step})
    st["explained"][objective] = getattr(getattr(ctx, "view", None), "turn", None)
    s = st["stats"]
    if kind == "abandoned":
        a = s["abandoned"]
        a["count"] += 1
        _bump(a["by_objective"].setdefault(objective, {}), why)
    else:
        _bump(s["completed"], f"{objective}:{kind}")


def end_loop(ctx: Any, objective: str, mem: dict[str, Any], reason: Any, kind: str = "abandoned",
             key: str = "active") -> bool:
    """``mem[key] = False``, and ``abandon`` when it was live. True when it was live."""
    was = bool(mem.get(key))
    mem[key] = False
    if was:
        abandon(ctx, objective, reason, step=str((mem.get("step") or {}).get("kind") or mem.get("step_kind") or ""),
                kind=kind)
    return was


def take_ended(memory: Any) -> list[dict[str, Any]]:
    """The ends recorded since the last call (M0 reads them once a decision)."""
    st = _mem(memory)
    out, st["ended"] = st["ended"], []
    return out


# ---- the turn plan's prompts (moved from player._plan_execute) -----------------------------------------------------------

def plan_prompt(player: Any, ctx: Any, kind: str, plan: Any, tp: dict[str, Any]) -> tuple[Any, str]:
    """A prompt of the committed turn plan's live step: the plan answers it by what it issued (a Beseech's free-cast
    question, a copy of Sevinne's Reclamation, an X tutor's X, the colour of a Lion's Eye Diamond, a tutor's pick). Keyed
    by (objective ``turn_plan``, the issued step); None, "" when the plan has no answer and the advisers play."""
    from ..generalist.core import choice_key
    from .turnplan import prompt_pick
    msg = (ctx.req.message or "").lower()
    kept = ctx.memory.__dict__.get("csi_beseech")
    kept = kept[1] if kept and kept[0] == ctx.view.turn else None
    beseech = next((x for x in (plan.picking, plan.issued, kept) if x is not None
                    and x.card == "Beseech the Mirror"), None)
    if kind == "ask" and beseech is not None and (msg.startswith("bargain") or (
            "without paying" in msg and beseech.target and beseech.target.lower() in msg)):
        # the plan's Beseech says whether its card is cast free: the bargain and the free cast follow it
        # (held-out 70711 g94: '[free] Underworld Breach' was planned, the bargain declined by the value
        # comparison, Breach went to hand and the Oracle's trigger resolved with no Consultation to escape)
        ans = "yes" if "free" in beseech.extra else "no"
        if not msg.startswith("bargain"):
            ctx.memory.__dict__.pop("csi_beseech", None)
        tp["prompts"] += 1
        return player.csi.rec({"choice": ans}, 1000.0, f"{plan.objective}: plan {beseech.label()} answers {ans}",
                            csi_level=1), f"beseech {ans}"
    if kind == "ask" and msg.startswith("copy this spell") and plan.issued is not None \
            and plan.issued.card == "Sevinne's Reclamation":
        # the plan did not count the copy: a second target returned now (Thassa's Oracle, whose trigger then
        # resolves alone) can break the line (held-out 41421 g82: the copy returned the Oracle before the
        # planned escape, and the trigger resolved with no Consultation)
        tp["prompts"] += 1
        return player.csi.rec({"choice": "no"}, 1000.0, f"{plan.objective}: plan does not copy Sevinne's "
                            "Reclamation", csi_level=1), "no copy"
    if kind == "amount" and plan.issued is not None and plan.issued.target and \
            f"(source: {plan.issued.card.lower()})" in msg:
        # an X tutor the plan issued (Finale of Devastation, Green Sun's Zenith, Chord of Calling, Nature's
        # Rhythm): X is its target's mana value, as the model paid it (bench k3 kb-l2: the reference announced
        # X=8 from all our mana for Finale -> Thrasios and Basalt Monolith could not be cast after)
        e = player.catalogue.get(plan.issued.target) if player.catalogue else None
        mv = (e or {}).get("mana_value")
        if mv is not None:
            lo = ctx.req.legal.min or 0
            x = max(int(lo), int(mv))
            tp["prompts"] += 1
            return player.csi.rec({"amount": x}, 1000.0, f"{plan.objective}: plan {plan.issued.label()} X={x}",
                                csi_level=1), f"X={x}"
    if msg.startswith("select a color of mana to add 3") and plan.issued is not None \
            and plan.issued.kind == "crack" and ctx.choices:
        # the plan's own Lion's Eye Diamond: the colour its remaining steps can be paid with (held-out 41421
        # g10: the Wheel loop's red was taken for 'crack LED, escape Diabolic Intent -> Oracle, Oracle,
        # escape Consultation' and the Consultation could not be paid with the trigger on the stack)
        col = player._led_colour(ctx, plan)
        c = next((c for c in ctx.choices if str(c.get("description") or c.get("name") or "").lower() == col), None)
        if c is not None:
            tp["prompts"] += 1
            return player.csi.rec({"choice": choice_key(c)}, 1000.0, f"{plan.objective}: plan crack Lion's Eye "
                                f"Diamond for {col} (the remaining steps' mana)", csi_level=1), f"LED {col}"
    if kind in ("target", "choose_choice") and ctx.choices:
        names = [str(c.get("name")) for c in ctx.choices if c.get("name")]
        pick = prompt_pick(plan, names, ctx.req.message or "")
        if pick:
            c = next(c for c in ctx.choices if str(c.get("name")) == pick)
            tp["prompts"] += 1
            label = plan.picking.label() if plan.picking else ""
            if plan.picking is not None and plan.picking.card == "Beseech the Mirror":
                # its free-cast question follows the pick (held-out 91138 g71: with the step cleared here, the
                # value comparison kept the planned '[free] Underworld Breach' in hand and Wheel discarded it)
                ctx.memory.__dict__["csi_beseech"] = (ctx.view.turn, plan.picking)
            if plan.picking is not None and plan.picking.target != "pile":
                plan.picking = None             # one search, one pick
            return player.csi.rec({"choice": choice_key(c)}, 1000.0, f"{plan.objective}: plan "
                                f"{label} picks {pick}",
                                csi_level=1), f"picked {pick}"
    return None, ""


# ---- which step is live ---------------------------------------------------------------------------------------------

def live_step(ctx: Any, turn_plan: Any = None) -> tuple[str, str] | None:
    """The (objective, step) being served when this decision arrives, read from the executors' memory (nothing is
    written): the committed turn plan, Kinnan's loop, Sisay's untap loops and conversion, RogThras's line. None: no
    step is live (development, a decision outside our turn)."""
    view = ctx.view
    d = ctx.memory.__dict__
    turn = getattr(view, "turn", None)
    if turn_plan is not None and getattr(turn_plan, "turn", None) == turn:
        iss = getattr(turn_plan, "issued", None)
        return "turn_plan", f"{getattr(turn_plan, 'objective', '')}:{getattr(iss, 'kind', 'start') if iss else 'start'}"
    if not getattr(view, "my_turn", False):
        return None
    k = d.get("csi_kinnan")
    if isinstance(k, dict) and k.get("turn") == turn and int(k.get("steps", 0) or 0) > 0 and not k.get("ended"):
        return "kinnan_loop", "finale" if k.get("finale_cast") else ("dig" if not k.get("dig_stop") else "build")
    for key, name in (("sisay_loops", "sisay_loops"), ("sisay_convert", "sisay_convert"), ("rog_lines", "rogthras")):
        m = d.get(key)
        if isinstance(m, dict) and m.get("active"):
            step = str((m.get("step") or {}).get("kind") or m.get("step_kind") or "loop") \
                if isinstance(m.get("step"), dict) or m.get("step_kind") else "loop"
            return name, step
    return None


# ---- prompt handlers, keyed by objective ---------------------------------------------------------------------------

def _chain(spec: Any, ctx: Any) -> list[tuple[str, str, Callable[[Any], Any], bool]]:
    """The handlers for this prompt, in the order the specialist called them before M4: (objective, name, call,
    generic). ``generic`` handlers answer prompts of the committee (an answer cast's target, an opponent choice, a
    station) rather than of a deck's live objective."""
    kind = ctx.kind
    from . import kinnan_dev
    if not getattr(ctx, "csi_model_enabled", True):
        # a deck the card model does not cover (RogThras, Sisay): the executors' handlers
        if kind == "ask":
            return [("sisay_convert", "sisay_convert", spec._sisay_convert, False),
                    ("rogthras", "rog_lines", spec._rog_lines, False)]
        if kind in ("target", "choose_choice") and ctx.choices:
            return [("answer", "answer_target", spec._answer_target, True),
                    ("sisay_convert", "sisay_convert", spec._sisay_convert, False),
                    ("sisay_dev", "sisay_dev", spec._sisay_dev, False),
                    ("rogthras", "rog_lines", spec._rog_lines, False),
                    ("opponent", "opp_choice", spec._opp_choice, True),
                    ("stop", "stop_target", spec._stop_target, True)]
        if kind in ("amount", "choose_ability"):
            return [("rogthras", "rog_lines", spec._rog_lines, False)]
        if kind == "multi_amount":
            return [("sisay_convert", "sisay_convert", spec._sisay_convert, False),
                    ("sisay_dev", "sisay_dev", spec._sisay_dev, False)]
        return []
    out: list[tuple[str, str, Callable[[Any], Any], bool]] = [
        ("remora", "remora_upkeep", spec._remora_upkeep, True), ("cavern", "cavern_colour", spec._cavern_colour, True)]
    if kind != "priority":
        out += [("kinnan_loop", "kinnan_prompt", spec._kinnan_prompt, False),
                ("kinnan_loop", "kinnan_dev", lambda c: kinnan_dev.prompt(spec, c), False),
                ("station", "station_prompt", spec._station_prompt, True),
                ("freeze", "freeze_draw_guard", spec._freeze_draw_guard, True),
                ("freeze", "freeze_target", spec._freeze_target, True),
                ("mill", "mill_prompt", spec._mill_prompt, True)]
    return out


def prompt(spec: Any, ctx: Any) -> list[Any]:
    """Runs the registered handlers for this decision until one has an answer; records which one answered
    (``handled``). Empty: no registered handler recognised it and the committee goes on."""
    for objective, name, fn, generic in _chain(spec, ctx):
        out = fn(ctx)
        if out:
            _mem(ctx)["handled"] = {"objective": objective, "handler": name, "generic": generic}
            return out
    return []


# ---- per decision: attribution and the unexpected-prompt log ----------------------------------------------------------

def begin(ctx: Any, turn_plan: Any = None) -> None:
    """Called when a decision starts: which step is live, and nothing handled yet."""
    st = _mem(ctx)
    st["handled"] = None
    st["live"] = live_step(ctx, turn_plan)


def finish(ctx: Any, verdict: Any, plan_rec: Any = None) -> None:
    """Called with the decision's verdict. A prompt that arrives while a step is live is counted under its
    ``objective/step/kind`` and the handler that answered it; when no registered handler did (the committee did), it is
    logged as ``unexpected_prompt`` with the message, the choices and who answered."""
    st = _mem(ctx)
    live = st.get("live")
    kind = ctx.kind
    if not live or kind not in PROMPT_KINDS:
        return
    s = st["stats"]
    s["prompts"] += 1
    objective, step = live
    handled = st.get("handled")
    if plan_rec is not None:
        _bump(s["handled"], "turn_plan:plan_prompt")
        return
    if handled:
        _bump(s["handled"], f"{handled['objective']}:{handled['handler']}")
        return
    u = s["unexpected"]
    u["count"] += 1
    _bump(u["by_key"], f"{objective}/{step}/{kind}")
    if len(u["samples"]) < MAX_SAMPLES:
        act = getattr(verdict, "action", None) or {}
        lead = getattr(verdict, "lead", "")
        u["samples"].append({
            "turn": getattr(ctx.view, "turn", None), "objective": objective, "step": step, "kind": kind,
            "message": str(ctx.req.message or "")[:160],
            "choices": [str(c.get("name") or c.get("description") or c.get("id") or "")[:40]
                        for c in (ctx.choices or [])[:8]],
            "answered_by": str(lead), "answer": {k: v for k, v in act.items() if k in ("choice", "amount", "amounts")}})
