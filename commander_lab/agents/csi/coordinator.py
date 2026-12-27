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

import re
from collections import Counter
from types import SimpleNamespace
from typing import Any, Callable

from . import card_worth, parts, plan as plans
from .cardfacts import hushes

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


def abandon(ctx: Any, objective: str, reason: Any, step: str = "", kind: str = "abandoned", turn: Any = None) -> None:
    """A live executor ends its loop or plan: the reason is recorded under the objective. ``kind`` is ``abandoned`` (the
    line cannot go on), ``handover`` (another executor takes the board over) or ``done`` (the line finished). Only
    ``abandoned`` counts as an abandonment; every kind counts as explained (M0 counts an executor that went from live to
    not live with none of the three as a silent abandonment)."""
    st = _mem(ctx)
    why = _reason(reason)
    st["ended"].append({"objective": objective, "kind": kind, "reason": why, "step": step})
    st["explained"][objective] = getattr(getattr(ctx, "view", None), "turn", None)
    st["last_end"] = {"turn": turn if turn is not None else st["explained"][objective], "plan": objective, "kind": kind, "reason": why}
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


def ended_in(memory: Any, turn: Any) -> dict[str, Any] | None:
    """The plan that ended last, when that was in this turn (player._turn_owner)."""
    last = _mem(memory).get("last_end")
    return last if last is not None and last["turn"] == turn else None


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
    from .model import pile_in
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
    # the step the question belongs to: asked as the spell resolves, after we waited for it at priority, `issued` is cleared already
    taken = plan.issued or (plan.steps[plan.idx - 1].act if plan.idx else None)
    if taken is not None and taken.card == "Sevinne's Reclamation" and taken.kind == "flashback" and taken.extra:
        # the plan counts the copy's card too: copied, a new target for the copy, and that card (tr-r23 gf-fresh-17 s1 rows 86 to 97)
        second = taken.extra[0]
        if kind == "ask" and msg.startswith(("copy this spell", "change this 1 of 1 target")):
            ctx.memory.__dict__["csi_copy"] = (ctx.view.turn, second)
            tp["prompts"] += 1
            return player.csi.rec({"choice": "yes"}, 1000.0, f"{plan.objective}: the copy of Sevinne's Reclamation returns {second}", csi_level=1), "copy"
        if kind in ("target", "choose_choice") and ctx.memory.__dict__.get("csi_copy") == (ctx.view.turn, second):
            c = next((c for c in ctx.choices or [] if str(c.get("name")) == second), None)
            if c is not None:
                ctx.memory.__dict__.pop("csi_copy")
                tp["prompts"] += 1
                return player.csi.rec({"choice": choice_key(c)}, 1000.0, f"{plan.objective}: the copy of Sevinne's Reclamation returns {second}", csi_level=1), "copy's card"
    if kind == "ask" and msg.startswith("copy this spell") and taken is not None and taken.card == "Sevinne's Reclamation":
        # the plan did not count the copy: a second target returned now (Thassa's Oracle, whose trigger then
        # resolves alone) can break the line (held-out 41421 g82: the copy returned the Oracle before the
        # planned escape, and the trigger resolved with no Consultation; F-212: it returned the Oracle the Breach loop finishes with)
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
        col = {"U": "blue", "B": "black", "R": "red", "W": "white"}.get(plan.issued.target) or player._led_colour(ctx, plan)
        c = next((c for c in ctx.choices if str(c.get("description") or c.get("name") or "").lower() == col), None)
        if c is not None:
            tp["prompts"] += 1
            return player.csi.rec({"choice": choice_key(c)}, 1000.0, f"{plan.objective}: plan crack Lion's Eye "
                                f"Diamond for {col} (the remaining steps' mana)", csi_level=1), f"LED {col}"
    if kind in ("target", "choose_choice") and ctx.choices:
        names = [str(c.get("name")) for c in ctx.choices if c.get("name")]
        pick = prompt_pick(plan, names, ctx.req.message or "")
        if pick:
            named = [c for c in ctx.choices if str(c.get("name")) == pick]
            theirs = plan.picking is not None and "theirs" in plan.picking.extra      # an answer of ours at what bars the win (model.THEIRS)
            c = next((c for c in named if bool(c.get("controller")) == theirs), named[0])        # else a permanent of ours before an opponent's of that name
            tp["prompts"] += 1
            label = plan.picking.label() if plan.picking else ""
            if plan.picking is not None and plan.picking.card == "Beseech the Mirror":
                # its free-cast question follows the pick (held-out 91138 g71: with the step cleared here, the
                # value comparison kept the planned '[free] Underworld Breach' in hand and Wheel discarded it)
                ctx.memory.__dict__["csi_beseech"] = (ctx.view.turn, plan.picking)
            if plan.picking is not None and plan.picking.target != "pile":
                plan.picking = pile_in(plan.picking)     # one search, one pick; then the pile Beseech casts free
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
            return [("sisay_dev", "sisay_dev", spec._sisay_dev, False),
                    ("sisay_convert", "sisay_convert", spec._sisay_convert, False),
                    ("rogthras", "rog_lines", spec._rog_lines, False),
                    ("enters", "enters_dev", spec._enters_dev, False)]
        if kind in ("target", "choose_choice") and ctx.choices:
            return [("answer", "answer_target", spec.interact.answer_target, True),
                    ("sisay_convert", "sisay_convert", spec._sisay_convert, False),
                    ("sisay_dev", "sisay_dev", spec._sisay_dev, False),
                    ("rogthras", "rog_lines", spec._rog_lines, False),
                    ("enters", "enters_dev", spec._enters_dev, False),
                    ("opponent", "opp_choice", spec.interact.opp_choice, True),
                    ("stop", "stop_target", spec.interact.stop_target, True),
                    ("aim", "aim", spec.interact.aim, True)]
        if kind in ("amount", "choose_ability"):
            return [("sisay_dev", "sisay_dev", spec._sisay_dev, False),
                    ("rogthras", "rog_lines", spec._rog_lines, False),
                    ("enters", "enters_dev", spec._enters_dev, False)]
        if kind == "blockers":
            return [("rogthras", "rog_lines", spec._rog_lines, False)]
        if kind == "multi_amount":
            return [("sisay_convert", "sisay_convert", spec._sisay_convert, False),
                    ("sisay_dev", "sisay_dev", spec._sisay_dev, False)]
        return []
    out: list[tuple[str, str, Callable[[Any], Any], bool]] = [
        ("remora", "remora_upkeep", spec._remora_upkeep, True), ("cavern", "cavern_colour", spec._cavern_colour, True)]
    from . import bf_go
    out.append(("dig", "bf_go", lambda c: bf_go.answers(spec, c, getattr(c, "csi", None)), False))
    if kind != "priority":
        out += [("kinnan_loop", "kinnan_prompt", spec._kinnan_prompt, False),
                ("kinnan_loop", "kinnan_dev", lambda c: kinnan_dev.prompt(spec, c), False),
                ("station", "station_prompt", spec._station_prompt, True),
                ("freeze", "freeze_draw_guard", spec._freeze_draw_guard, True),
                ("freeze", "freeze_target", spec._freeze_target, True),
                ("mill", "mill_prompt", spec._mill_prompt, True),
                ("petal", "petal_prompt", spec._petal_prompt, True)]
    return out


def prompt(spec: Any, ctx: Any) -> list[Any]:
    """Runs the registered handlers for this decision until one has an answer; records which one answered
    (``handled``). Empty: no registered handler recognised it and the committee goes on."""
    from . import trigger_order
    order = trigger_order.answer(ctx)
    if order is not None:
        _mem(ctx)["handled"] = {"objective": "triggers", "handler": "trigger_order", "generic": True}
        return [spec.rec(order[0], 1000.0, order[1], csi_level=1)]
    for objective, name, fn, generic in _chain(spec, ctx):
        out = fn(ctx)
        if out:
            _mem(ctx)["handled"] = {"objective": objective, "handler": name, "generic": generic}
            return out
    return []


# ---- per decision: attribution and the unexpected-prompt log ----------------------------------------------------------

def begin(ctx: Any, turn_plan: Any = None) -> None:
    """Called when a decision starts: which step is live, and nothing handled yet."""
    from .win_search import unseen_item, unseen_stack
    if ctx.kind == "priority" and unseen_stack(ctx):
        ctx.view.stack = [unseen_item()]        # every part sees that a stack resolves first: a plan at sorcery speed waits, it does not end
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
    if kind == "priority":              # Lion's Eye Diamond cracked for a colour: its prompt comes next (turbo.prompt)
        colour = (getattr(ctx, "csi_crack", None) or {}).get(str(verdict.action.get("choice"))) if plan_rec is None and verdict.lead == "csi" else None
        ctx.memory.__dict__["csi_crack_for"] = (ctx.view.turn, colour) if colour else None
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


# ---- the committed win (docs/briefs/combo-execution-v1.md; shared by every deck whose engine win_search knows) -----------
# A win verified from the visible state is committed: ``win_step`` runs before the turn plan, the advisers and the
# strategic context, so nothing else spends its mana, changes its tutor targets or develops while it holds. It ends when
# the game is won, or when no route is left from the present state (never because of a count of draws, seconds or
# interactions). The plan is replanned from the state in front of the seat, the steps it still holds first; an engine
# cycle is not replanned at all. What stops a plan that does nothing is the lack of progress: PROGRESS_STALL decisions in a
# row in positions the plan has already been in.

WIN = "csi_win"
PROGRESS_STALL = 60             # decisions without a position not seen before in this plan: it is going nowhere
REFUSED = 2                     # the same action accepted without effect this often is refused for the turn
OBJECTIVE = "committed_win"


REFUSED_HERE = "csi_win_refused"


def _refused_here(mem: dict, turn: Any, sig: Any) -> set:
    """The steps the engine took and that changed nothing in this very position: the next plan is not begun with them either. (A mana tap the table
    showed and the engine did not have was sent 350 times, by one plan after another.)"""
    where, keys = mem.get(REFUSED_HERE) or (None, set())
    return set(keys) if where == (turn, sig) else set()


class WinPlan:
    """The committed win of one turn."""

    def __init__(self, turn: Any, route: Any, whose: Any = None) -> None:
        self.turn = turn
        self.whose = whose                      # the player whose turn it is: the engine counts rounds, one number for all four turns
        self.route = route
        self.first = list(route.labels())       # as committed, for the record
        self.act: Any = None                    # the last action issued (win_exec.Act)
        self.act_sig: Any = None                # the position it was issued in
        self.waiting: Any = None                # the act still on the stack under an answer of the ordinary pilot
        self.hand: Counter = Counter()          # our hand as the last act was issued
        self.over: Any = None                   # the top of the stack it was issued over (stack_top); None: any other priority since
        self.live: Any = None                   # the route's live step while the engine runs towards it
        self.colours: list = []
        self.seen: set = set()
        self.stale = 0
        self.looks: tuple = (None, 0)           # digs since the library last changed size: (its size, how many)
        self.refused: dict = {}
        self.banned: set = set()
        self.attacking = False
        self.reaching = False                   # it digs for an answer above an opposing object (_reach)
        self.stands: dict = {}                  # each such object: whether the win stands once it has resolved
        self.met: set = set()                   # the positions met on the way to an answer
        self.hushed = ""                        # the ban on our spells the route was proved under (win_search.Hate.hushed)
        self.decisions = 0
        self.replans = 0
        self.gave_way = 0                       # how often an answer went before a step of it (player._answer_first)
        self.log: list[str] = []
        self.base = 0                           # on another player's turn: what was on the stack under our steps

    @property
    def rank(self) -> str:
        """A win, or a set-up that ends short of one (kinnan_dev.setup, win_search.look). The search that found the route says which
        (``win_step``); a route that came from elsewhere is read by its text."""
        return getattr(self.route, "rank", "") or (plans.SETUP if str(self.route.why or "").startswith(("a set-up", "a look")) else plans.WIN)

    @property
    def word(self) -> str:
        """The record, the audit and scripts/kept_promises.py read a win only where one was proved."""
        return "committed set-up" if self.rank == plans.SETUP else "committed win"


def win_answer_sent(memory: Any, action: dict) -> None:
    """The ordinary pilot acted while a win is committed (an answer to an opposing spell): the prompts that follow are that
    card's, not the plan's, until the plan issues its next step."""
    plan = win_plan(memory)
    if plan is not None and str(action.get("choice")) != "no":
        if plan.act is not None and plan.act.step is not None:
            plan.waiting = plan.act
        plan.act = plan.live = None


def _resume(ctx: Any, plan: WinPlan | None) -> None:
    """What the plan's own spell or ability asks as it resolves is the plan's again after an answer of ours above it (tr-r15b ia-seen-01:
    Pact of Negation saved Demonic Tutor, and the search took Abrupt Decay instead of the plan's Bloom Tender). Not when the answer
    used up a card the rest of the plan plays: then the plan is proved again first, and this search is the ordinary pilot's."""
    from .specialist import _ours_item
    if plan is None or plan.act is not None or plan.waiting is None or not ctx.view.stack:
        return
    top, step = ctx.view.stack[-1], plan.waiting.step
    if str(top.get("name")) != step.name or not _ours_item(ctx, top):
        return
    if plan.hand - Counter(h.name for h in ctx.view.hand) - Counter([step.name]) & Counter(s.name for s in plan.route.steps):
        return
    plan.act, plan.waiting = plan.waiting, None


def give_way(ctx: Any, plan: WinPlan, why: str) -> str:
    """An answer goes before the set-up's next step (player._answer_first): the step just named was not taken. The set-up stays, and is proved
    again, its steps first, once the answer has resolved."""
    plan.act = plan.act_sig = plan.live = plan.waiting = None
    plan.gave_way += 1
    plan.log.append(f"gave way: {_reason(why)}")
    st = ctx.memory.__dict__["csi_win_stats"]
    st["gave_way"] = st.get("gave_way", 0) + 1
    return f"{plan.word} gives way: {_reason(why)}"


def win_plan(memory: Any) -> WinPlan | None:
    return getattr(memory, "__dict__", {}).get(WIN)


def worth_keeping(spec: Any, ctx: Any) -> tuple:
    """((card, mana), ...): the answers in hand worth their mana on the opponents' turns, the best first. The interaction part's word,
    once a decision."""
    got = getattr(ctx, "_csi_answers", None)
    if got is None:
        got = ctx._csi_answers = tuple(tuple(e[1:3]) for e in spec.interact.worth_keeping(ctx)) if ctx.p("csi_keep_answer", 1) else ()
    return got


def _position_key(view: Any, pool: dict) -> tuple:
    return (view.me.library_size, tuple(sorted(h.name for h in view.hand)),
            tuple(sorted((p.name, p.tapped) for p in view.me.battlefield)), tuple(sorted((k, v) for k, v in pool.items() if v)),
            view.me.life, len(view.me.graveyard), tuple(sorted((o.name, o.life, len(o.battlefield)) for o in view.opponents)))


_NUMBER = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}


def looks_left(plan: WinPlan, library: int) -> int:
    """Digs that count as progress although they found nothing: the cards looked at go to the bottom, so the whole library
    has been seen after its size over the cards per look (one spare for a library that was partly seen in another order)."""
    size, n = plan.looks
    m = re.search(r"top (\w+) cards", str(getattr(getattr(plan.act, "step", None), "text", "") or "").lower()) or \
        next((m for st in plan.route.steps if (m := re.search(r"top (\w+) cards", str(st.text or "").lower()))), None)
    per = _NUMBER.get(m[1], 1) if m else 1
    return max(0, -(-library // per) + 1 - (n if size == library else 0))


def _end_win(ctx: Any, plan: WinPlan, reason: str, kind: str = "abandoned") -> str:
    ctx.memory.__dict__[WIN] = None
    abandon(ctx, OBJECTIVE, reason, step=plan.act.why if plan.act is not None else "", kind=kind)
    st = ctx.memory.__dict__.setdefault("csi_win_stats", {"committed": 0, "decisions": 0, "replans": 0, "ended": {}})
    _bump(st["ended"], f"{kind}: {_reason(reason)}")
    return f"{plan.word} {kind}: {_reason(reason)}"


def _covered(ctx: Any) -> bool:
    """The opposing spell aimed at a step of ours has an answer of ours above it: let that resolve."""
    from .stackread import win_spell_defence
    v = ctx.view
    wc = ctx.memory.__dict__.get("csi_win_casts")
    names = set(wc[1]) if wc and wc[0] == v.turn else set()
    g = win_spell_defence(list(v.stack), v.me.name, names, frozenset(p.name for o in v.opponents for p in o.battlefield),
                          frozenset([v.me.name] + [o.name for o in v.opponents]))
    return g is not None and g[0] != "open"


def _passive(it: dict) -> bool:
    """An opposing trigger (Smothering Tithe, Consecrated Sphinx): it resolves; no answer of ours is wanted."""
    return str(it.get("ability_text") or "").strip().lower().startswith(("when", "at the beginning"))


def _optional_payment(message: str | None, asks: str = "") -> bool:
    """'Pay {G/W} and put a +1/+1 counter on it?': a payment whose refusal costs nothing we have. ``asks``: the ability that asks, for the
    engine may keep the price of a refusal to its text ('Pay {3}{U}{U}?' of Pact of Negation)."""
    low, text = str(message or "").strip().lower(), str(asks or "").lower()
    price = ("sacrifice", "unless", "counter it", "counter that")
    return low.startswith("pay {") and not any(w in low for w in ("lose", *price)) and not any(w in text for w in ("you lose", *price))


def free_target(player: Any, ctx: Any, action: dict, why: str) -> tuple[dict, str]:
    """(action, why) of a committed set-up's choice of a target: the interaction part's, where the set-up needs none of its own."""
    from ..generalist.core import choice_key
    act = getattr(ctx.memory.__dict__.get(WIN), "act", None)
    step = getattr(act, "step", None)
    took = next((c for c in ctx.choices if choice_key(c) == str(action.get("choice"))), None)
    if step is None or step.clear or took is not None and took.get("name") in step.picks:
        return action, why
    try:
        best = next(iter(player.csi.interact.aim(ctx)), None)
    except Exception as e:  # noqa: BLE001 - the set-up goes on with its own choice
        ctx.memory.unsupported[f"aim_error:{type(e).__name__}"] += 1
        best = None
    return (action, why) if best is None or best.action == action else (best.action, f"committed set-up: any target will do, {best.reason}")


def stack_top(view: Any) -> tuple:
    """What lies on top of the stack, and how deep (the view names no ids there)."""
    st = view.stack or []
    return (len(st), str(st[-1].get("name")), str(st[-1].get("ability_text"))) if st else ()


def win_behind(pos: Any, name: str) -> Any:
    """The win this turn that is still certain once this card of our hand is cast and paid for, with that cast as its first step, or None.
    What the card does to our own casts is in the position after it (a one-spell limit, the mana)."""
    from . import win_loops, win_search
    lasting = not {"Instant", "Sorcery"} & set(pos.card(name).get("types") or [])
    for step, after in (win_search._permanent if lasting else win_search._cast)(pos, name):
        if after.life < win_search.LIFE_FLOOR:
            continue
        if after.loops:
            after.items = win_loops.track(after.items, after.pool)
        got = win_search.prove(after)
        if got is not None:
            return win_search.Route([step] + got.steps, got.x, got.why, got.nodes)
    return None


def silence_first(player: Any, ctx: Any) -> bool:
    """Our own Silence waits on the stack with nothing above it but what is ours or passive: nothing of the win goes on top, for under it nobody answers (F-264,
    tr-r24 ia-seen-07 s2 rows 206, 209: a trigger of theirs lay above it, Dark Ritual and Entomb went on top, and Force of Will met Entomb)."""
    from .specialist import _ours_item
    stack = list(ctx.view.stack or [])
    at = next((i for i, it in enumerate(stack) if _ours_item(ctx, it) and not it.get("ability_text")
               and hushes((player.catalogue.get(str(it.get("name"))) or {}).get("rules"))), None)
    return at is not None and not player.goldfish and all(_ours_item(ctx, it) or _passive(it) for it in stack[at:])


def shield_paid(player: Any, ctx: Any, pos: Any, route: Any, moves: Callable, prove: Callable) -> Any:
    """The win behind the land drop, where it plays no land, the drop then pays for a counterspell of ours beside the first spell, and the win is still certain with
    it (F-144, tr-r24 ia-seen-11 s2 row 60: Grim Tutor for the winning card from the last {U} source, Underground Sea and Flusterstorm in hand)."""
    from ..generalist.core import Recommendation, choice_key
    from . import turn_order
    first = route.steps[0]
    c = next((c for c in ctx.choices or [] if c.get("name") == first.name and c.get("action") == "cast"), None)
    if first.kind != "cast" or c is None or any(s.kind == "land" for s in route.steps) or not pos.land_drop:
        return route
    drops = [x for x in turn_order.lands(ctx) if not any(turn_order.ANSWER_LAND.search(r) for r in turn_order._rules(ctx, x.get("name")))]
    brings = tuple(n for n in (getattr(first, "target", ""), *(first.picks or ())) if n)
    aim = {"aim": SimpleNamespace(names=brings)} if brings else {}
    found = turn_order._shield_open(player, ctx, c, [Recommendation({"choice": choice_key(c)}, 1.0, "the win", "csi", aim)] +
                                    [Recommendation({"choice": choice_key(x)}, 1.0, "the land of the turn", "csi") for x in drops])
    if found is None:
        return route
    for step, after in moves(pos):
        got = prove(after) if step.kind == "land" and step.name == found[0].get("name") else None
        if got is not None and getattr(got, "chance", 1.0) >= getattr(route, "chance", 1.0):
            got.steps = [step, *got.steps]
            return got
    return route


def _channel_stays(player: Any, ctx: Any, r: Any) -> Any:
    """A set-up whose land drop is a land with an answer in it (Otawara, Boseiju) plays a fetch land of the hand in its place that finds an untapped land of
    the same colours: the mana is the same, and the answer stays (F-080, tr-r23 ia-seen-09 s0 row 85: Otawara went down beside Flooded Strand)."""
    from dataclasses import replace
    from . import fetch_colours, land_choice, turn_order, win_search
    at = next((i for i, s in enumerate(r.steps) if s.kind == "land"), None)
    if player.goldfish or at is None or not any(turn_order.ANSWER_LAND.search(x) for x in turn_order._rules(ctx, r.steps[at].name)):
        return r
    name, asks = r.steps[at].name, fetch_colours.makes(ctx, r.steps[at].name)
    for n in sorted({str(c.get("name")) for c in ctx.choices or [] if c.get("action") == "land"} - {name}):
        if any(asks <= fetch_colours.makes(ctx, t) and not land_choice.enters_tapped(ctx, t) for t in land_choice.targets(ctx, n)):
            return win_search.Route([*r.steps[:at], replace(r.steps[at], name=n)], r.x, r.why, r.nodes)
    return r


def _slow_land_first(player: Any, ctx: Any, r: Any) -> Any:
    """A set-up that is a land drop and nothing else spends no mana this turn: a land that enters tapped goes down in its place where the next two turns
    cast as much with it (F-112, tr-r23 gf-fresh-11 s1 row 9: Ancient Tomb on the first turn with nothing to cast, Hedge Maze in hand until the fourth)."""
    from dataclasses import replace
    from . import land_choice, win_search
    if len(r.steps) != 1 or r.steps[0].kind != "land":
        return r
    name, slow = r.steps[0].name, [n for c in ctx.choices or [] if c.get("action") == "land" and land_choice.enters_tapped(ctx, n := str(c.get("name")))]
    best = land_choice.drop(player, ctx, name, slow)[0] if slow and not land_choice.enters_tapped(ctx, name) else ""
    return win_search.Route([replace(r.steps[0], name=best)], r.x, r.why, r.nodes) if best else r


def win_step(player: Any, ctx: Any, kind: str) -> tuple[dict | None, str, dict | None]:
    """(the committed win's action for this decision or None, the reason or event, its record). None leaves the decision
    to the ordinary path: no win is committed, an opponent's spell or ability must be weighed, or the prompt is not ours."""
    from . import enters_exec, pace, tax_ways, trigger_order, win_exec, win_loops, win_search
    from .specialist import _commander_cost, _ours_item
    from .stackread import aimed_elsewhere
    if kind != "priority":
        _resume(ctx, win_plan(ctx.memory))
    if enters_deck(player):
        return enters_exec.step(player, ctx, kind)          # wins by entering creatures (win_enters), whoever's turn it is
    order = trigger_order.answer(ctx)                       # every deck: a win check goes under what empties the library
    if order is not None:
        return order[0], f"triggers: {order[1]}", None
    mem = ctx.memory.__dict__
    view = ctx.view
    plan: WinPlan | None = mem.get(WIN)
    event = ""
    if plan is not None and (plan.turn != view.turn or getattr(plan, "whose", None) is not None and plan.whose != view.active_player):
        # (tr-r24 ia-seen-05 s0 row 151: Basalt Monolith tapped in the next player's turn for a Spellskite that only our own main phase casts)
        event = _end_win(ctx, plan, "the turn ended without the win")
        plan = None

    away = not view.my_turn and _instant_deck(player)       # a win at instant speed, on another player's turn

    def position() -> Any:
        p = win_search.position(ctx, player.deck_cards, player.commander_names, commander_cost=_commander_cost,
                                goldfish=player.goldfish)
        if p.loops:                             # the pool in the order it was made, while the step lasts
            where, items = mem.get("csi_pool_items") or (None, None)
            now = (view.turn, view.step, view.me.name)
            p.items = win_loops.track(items if where == now else None, p.pool)
            mem["csi_pool_items"] = (now, p.items)
        p.instant = away
        return p

    def look(p: Any) -> Any:
        """Without a win, the engine still pays for looks at the library (win_search.look)."""
        if {"maker", "digger"} <= win_search._commander_roles(p):       # the decks a set-up turn is searched for
            p.answer = next(iter(worth_keeping(player.csi, ctx)), ())
            p.going = plan is not None and plan.word == "committed set-up" or \
                parts.on(plans.OWNER) and ended_in(ctx.memory, view.turn) is not None       # what is left is planned to the end too
        r = win_search.look(p) if ctx.p("csi_engine_looks", 1) else None
        if r is not None:
            card_worth.note_promise(ctx, getattr(r, "then", ()), getattr(r, "stands", ()))
            r = _slow_land_first(player, ctx, _channel_stays(player, ctx, r))
            r.rank = plans.SETUP
        return r if r is not None and (plan is None or not any(s.key in plan.banned for s in r.steps)) else None

    def record() -> dict:
        return {"rank": plan.rank, "route": plan.first[:14], "steps": len(plan.route.steps), "now": plan.route.labels()[:6], "x": plan.route.x, "why": plan.route.why,
                "nodes": plan.route.nodes, "replans": plan.replans, "decisions": plan.decisions, "stale": plan.stale}

    if kind == "ask" and plan is None and mem.get("csi_win_waits") == view.turn and _optional_payment(ctx.req.message, str(view.stack[-1].get("ability_text") or "") if view.stack else ""):
        # the waiting win needs its mana (bench sp07: {G/W} for Emiel's +1/+1 counter tapped the Bloom Tender it blinks)
        return {"choice": "no"}, "a win is on the board: its mana is kept", None
    if kind != "priority":
        if plan is None or plan.act is None or kind in ("attackers", "attack_target", "blockers", "mulligan"):
            return None, event, None
        if view.stack and not _ours_item(ctx, view.stack[-1]):
            # an opponent's object asks as it resolves; a mana ability of ours, tapped over it, asks at once for the plan's colour
            # (tr-r15 ia-fresh-01: Mox Amber over Ioreth's activation gave green 163 times, and the draw needed blue)
            if win_exec.MANA_COLOUR.search(ctx.req.message or ""):
                got = win_exec.mana_colour(ctx, plan.act, plan.colours) if plan.over == stack_top(view) else None
                return (got[0], f"{plan.word}: {got[1]}", record()) if got is not None else (None, event, None)
            if not _passive(view.stack[-1]):
                return None, event, None
        if view.step == "CLEANUP" and not view.stack:
            return None, event, None            # the hand size asks, no step of ours (tr-r17 ia-fresh-01: "dig takes Nyxbloom Ancient")
        got = win_exec.answer(ctx, plan.act, position(), plan.colours)
        if got is None:
            _bump(mem.setdefault("csi_win_prompts", {}), f"{kind}: {_reason(ctx.req.message)[:80]}")
            return None, event, None
        return got[0], f"{plan.word}: {got[1]}", record()

    if plan is not None:
        plan.over = None
    loops = win_loops.deck_can(player.deck_cards, player.catalogue)     # its wins are abilities: any step will do
    if not view.my_turn and not loops and not away:
        return None, event, None
    ours = [bool(_ours_item(ctx, it)) for it in view.stack or []]

    def held() -> Any:
        """A win the board already holds for our main phase (or for when our triggers are off the stack)."""
        pos = position()
        pos.main, pos.land_drop = True, view.land_drops_used == 0
        return win_search.prove(pos)
    # abilities win above what waits on another player's turn as well: the engine asks us in an upkeep or a draw step only while something is on
    # the stack (tr-r23 ia-fresh-23 rows 1246 to 1248: the win was in play and Mana Vault's triggers were passed)
    above = loops and not away and not view.my_turn and bool(view.stack) and all(o or _passive(it) for o, it in zip(ours, view.stack))
    if away and silence_first(player, ctx):
        return {"choice": "no"}, "our Silence resolves first", None
    if (away or above) and view.stack:
        depth = len(view.stack)
        if plan is not None and depth > plan.base:
            if player.goldfish or ours[-1] or _passive(view.stack[-1]):
                return {"choice": "no"}, f"{plan.word}: let our step resolve", record()
            return None, event, None
        if plan is not None:
            plan.base = depth                   # something under our steps resolved
    elif plan is not None and not view.stack:
        plan.base = 0
    if view.stack and not away and not above:
        if plan is None and loops and view.my_turn and all(o or _passive(it) for o, it in zip(ours, view.stack)):
            key = (view.turn, _position_key(view, _floating(ctx)), "stack")
            if mem.get("csi_win_no_stack") != key:
                got = held()
                if got is not None:
                    mem["csi_win_waits"] = view.turn
                    return {"choice": "no"}, "a win is on the board: our own triggers resolve first", None
                mem["csi_win_no_stack"] = key
        if plan is None:
            return None, event, None
        if player.goldfish or all(o or _passive(it) for o, it in zip(ours, view.stack)) or \
                (ours[-1] and _covered(ctx)) or \
                all(o or _passive(it) or aimed_elsewhere(it, view.stack, view.me.name) for o, it in zip(ours, view.stack)):
            turned = _for_the_taxes(player, ctx, plan, position)
            if turned is not None:
                return *turned, record()
            return {"choice": "no"}, f"{plan.word}: let our step resolve", record()
        got = _reach(player, ctx, plan, position, ours[-1])
        if got is not None:
            return got[0], got[1], record()
        return None, event, None                # an opponent acts: protection and answers are weighed as ever
    if plan is not None and plan.reaching:
        plan.act = plan.live = None             # what the look was for is over: the win is proved again from here
        plan.reaching = False
    if plan is not None and plan.attacking:
        if view.precombat or "COMBAT" in (view.step or "") and "POST" not in (view.step or "") or view.step in (
                "DECLARE_ATTACKERS", "DECLARE_BLOCKERS", "FIRST_COMBAT_DAMAGE", "COMBAT_DAMAGE", "END_COMBAT"):
            return {"choice": "no"}, "committed win: to the attack", record()
        return None, _end_win(ctx, plan, "the attack did not finish every opponent"), None
    if not (view.is_main_phase and view.precombat) and not loops and not away:
        return None, event, None
    pool = _floating(ctx)
    sig = _position_key(view, pool) + ((view.step,) if loops else ())
    if away:
        sig += (view.step, len(view.stack or []), tuple(o.library_size for o in view.opponents))
    if plan is None:
        if mem.get("csi_win_off") == view.turn or mem.get("csi_win_no") == (view.turn, sig) or tax_ways.waits(ctx) or pace.waits(ctx):
            return None, event, None
        pos = position()
        gone = _refused_here(mem, view.turn, sig)
        route = win_search.way_first(pos, win_search.prove(pos, banned=gone) if gone else win_search.prove(pos), win_search.prove)
        behind = None
        if route is not None and view.my_turn and view.is_main_phase and not player.goldfish:
            behind = player.csi.interact.shield_win(ctx, lambda name: win_behind(pos, name))
            route = behind or shield_paid(player, ctx, pos, route, win_search._land_moves, win_search.prove)
        route = route or (look(pos) if not above else None)
        if route is not None and any(s.key in gone for s in route.steps):
            route = None
        if route is not None and pace.of(ctx) and _held(ctx, pos, route, behind, gone):
            return None, pace.WAITS, None
        if route is None:
            if loops and view.my_turn and view.step in ("UPKEEP", "DRAW"):
                # a win that needs our main phase is already on the board: nothing is cast before it (I-049, the draw step's
                # Chord of Calling spent the lands of a won position)
                later = held()
                if later is not None:
                    _bump(mem.setdefault("csi_win_stats", {"committed": 0, "decisions": 0, "replans": 0, "ended": {}}), "held")
                    return {"choice": "no"}, "a win is on the board for our main phase: " + "; ".join(later.labels()[:6]), None
            mem["csi_win_no"] = (view.turn, sig)
            return None, event, None
        if not tax_ways.starts(player, ctx, route, pos.card):
            return None, tax_ways.WAITS, None
        plan = WinPlan(view.turn, route, view.active_player)
        plan.banned |= gone
        plan.base = len(view.stack or []) if away or above else 0
        plan.hushed = pos.hate.hushed
        mem[WIN] = plan
        st = mem.setdefault("csi_win_stats", {"committed": 0, "decisions": 0, "replans": 0, "ended": {}})
        st["committed"] += 1
        steps = route.labels()
        short = plan.word == "committed set-up"
        event = ("set-up: " if short else "committed: ") + (f"({route.why}) " if route.why and (short or route.sigs or steps[-1].startswith("dig ")) else "") + "; ".join(steps[:12] + ["..."] * (len(steps) > 12))
    else:
        pos = position()
        done = plan.act.step if plan.act is not None else None
        if done is not None and done.kind == "finish" and done.name not in {h.name for h in view.hand} and _took_hold(view, done):
            plan.attacking = True
            return {"choice": "no"}, "committed win: to the attack", record()
        if plan.act is not None and plan.act_sig == sig:
            # accepted and nothing changed: tried once more, then refused, and the route found without it
            key = plan.act.step.key if plan.act.step is not None else ("engine", plan.act.why.split(" (")[0])
            plan.refused[key] = plan.refused.get(key, 0) + 1
            if plan.refused[key] >= REFUSED:
                plan.banned.add(key)
                mem[REFUSED_HERE] = ((view.turn, sig), _refused_here(mem, view.turn, sig) | {key})
                plan.live = None
                plan.log.append(f"refused: {key}")
        if done is not None and done.kind == "dig" and plan.act_sig != sig:
            size, n = plan.looks
            if looks_left(plan, view.me.library_size) > 0:
                plan.seen.clear()               # that look moved unseen cards up: positions met before it are new again
            plan.looks = (view.me.library_size, n + 1 if size == view.me.library_size else 1)
        plan.stale = plan.stale + 1 if sig in plan.seen else 0
        if plan.stale > PROGRESS_STALL:
            mem["csi_win_off"] = view.turn
            return None, _end_win(ctx, plan, f"no progress in {plan.stale} decisions at {plan.act.why if plan.act else ''}"), None
        told, plan.hushed = plan.hushed != pos.hate.hushed, pos.hate.hushed
        if told:                                    # Orim's Chant resolved over the running engine: what it was for may be out of reach
            plan.live = None
        running = plan.live is not None and plan.act is not None and plan.act.step is None and \
            pos.pool.get("C", 0) < plan.act.need
        if len(plan.route.sigs) > 1 and plan.act_sig != sig and not told and _as_planned(view, pool, plan.route):
            plan.route.steps, plan.route.sigs = plan.route.steps[1:], plan.route.sigs[1:]
        elif not running:
            hint = [s.key for s in plan.route.steps]
            route = win_search.prove(pos, hint=hint, banned=plan.banned) or look(pos)
            plan.replans += 1
            if route is None:
                return None, _end_win(ctx, plan, f"no route is left after {plan.act.why if plan.act else 'the start'}"), None
            plan.route = route
    plan.seen.add(sig)
    plan.decisions += 1
    mem["csi_win_stats"]["decisions"] += 1
    act, why = None, ""
    for _ in range(4):
        act, why = win_exec.next_action(ctx, pos, plan.route)
        if act is not None:
            break
        step = plan.route.steps[1] if plan.route.steps[0].kind in ("engine", "bounce") and len(plan.route.steps) > 1 else plan.route.steps[0]
        plan.banned.add(step.key)               # impossible as the engine offers it: another route from here
        plan.log.append(why)
        route = win_search.prove(pos, banned=plan.banned)
        if route is None:
            break
        plan.route = route
        plan.replans += 1
    if act is None:
        return None, _end_win(ctx, plan, why or "no route is left"), None
    plan.act, plan.act_sig, plan.colours = act, sig, list(act.colours)
    plan.waiting, plan.hand = None, Counter(h.name for h in view.hand)
    plan.over = stack_top(view)
    if act.step is not None and act.step.kind == "draw" and "each player draws" in (act.step.text or "").lower():
        sd = mem.get("csi_shared_draws") or (None, 0)
        mem["csi_shared_draws"] = (view.turn, (sd[1] if sd[0] == view.turn else 0) + 1)
    plan.live = plan.route if act.step is None else None
    return act.action, (f"{event}; " if event else "") + f"{plan.word}: {act.why}", record()


def _took_hold(view: Any, step: Any) -> bool:
    """The finisher resolved: our creatures have its +X/+X. Countered, it leaves the engine that paid for it, and the next one is looked for (tr-r23
    ia-seen-05 rows 272 to 275: Mindbreak Trap took Finale of Devastation, and the turn went to an attack for two)."""
    def power(p: Any) -> int:
        try:
            return int(p.power or 0)
        except (TypeError, ValueError):
            return 0
    return any(p.is_creature and power(p) >= step.x for p in view.me.battlefield)


def _held(ctx: Any, pos: Any, route: Any, behind: Any, gone: Any) -> bool:
    """The pace of this seat (pace.py) holds the win just proved, or the set-up just found."""
    from . import pace, plan as plans, win_search
    cards = pace.names_of(route) | {p.name for p in ctx.view.me.battlefield if p.is_commander or p.name in ((getattr(ctx, "csi_deck", None) or ((), ()))[1] or ())}
    if route.rank == plans.SETUP:
        return pace.holds_setup(ctx, cards, pace.beside_route(ctx, pos, win_search.look))
    return pace.holds(ctx, cards, covered=behind.steps[0].name if behind is not None else "",
                      beside=pace.beside_route(ctx, pos, lambda p: win_search.prove(p, banned=gone) if gone else win_search.prove(p)))


def _for_the_taxes(player: Any, ctx: Any, plan: WinPlan, position: Any) -> tuple[dict, str] | None:
    """Our draws have put taxes on the stack and nothing of ours lies under them: the engine goes on above them until it pays the top one
    (tr-r22 ia-fresh-18 rows 1139 to 1254: 58 cards drawn at once with four mana floating, and Smothering Tithe made 58 Treasures)."""
    from . import tax_ways, win_exec, win_search
    view, me = ctx.view, ctx.view.me.name
    asks = [tax_ways.price_of(it, me) for it in view.stack]
    if player.goldfish or not (view.my_turn and view.is_main_phase) or not all(asks) or budget_left(ctx, "kill_turn_budget", 5990) < REACH_BUDGET:
        return None
    pos = position()
    rocks = win_search.engines(pos)
    if not rocks:
        return None
    perm = rocks[0][1]
    need = asks[-1] + win_exec._turns_over(pos)
    if pos.pool.get("C", 0) >= need:
        return None
    act = win_exec.tick(ctx, win_exec.live(pos, win_search.Step("engine", perm.name, pid=str(perm.id))), need)
    if act is None:
        return None
    plan.act, plan.act_sig, plan.live, plan.waiting = act, None, None, None
    plan.colours, plan.over = list(act.colours), stack_top(view)
    plan.decisions += 1
    return act.action, f"{plan.word}: {act.why}, for the tax on the stack"


REACH_BUDGET = 800              # interactions kept for the answer and the rest of the win


def _reach(player: Any, ctx: Any, plan: WinPlan, position: Any, ours: bool) -> tuple[dict, str] | None:
    """An opponent's object on the stack ends the committed win, and nothing we hold stops it: the engine under way goes on above it, one
    look at a time, until an answer is in hand (win_search.reach). None: the win stands without one, the interaction part can answer it
    now, or no look is worth it. ``ours``: the top of the stack is ours."""
    from . import silenced, win_exec, win_search
    from .specialist import _ours_item
    from .stackread import names_target
    view, mem = ctx.view, ctx.memory.__dict__
    if player.goldfish or not (view.my_turn and view.is_main_phase) or plan.word != "committed win":
        return None
    if ours:
        return ({"choice": "no"}, f"{plan.word}: let our step resolve") if plan.reaching else None
    got = player.csi.interact.wanted(ctx)
    if got is None:
        return None
    item, names, ready = got
    key = str(item.get("id") or f"{item.get('controller') or item.get('owner')}:{item['name']}:{view.turn}")
    pos = position()
    if key not in plan.stands:
        below = [it for it in view.stack[:-1] if _ours_item(ctx, it)]
        step = plan.act.step if plan.act is not None else None
        cast = step is not None and step.kind == "finish" and any(str(it.get("name")) == step.name for it in below) and not names_target(item, step.name)
        after = win_search.without(pos, item, silenced.reaches(item, view.me.name, ctx.catalogue), below)
        plan.stands[key] = cast or win_search.prove(after) is not None          # a finisher that is cast already wins as it resolves
    if plan.stands[key]:
        return None
    mem["csi_win_stopped"] = (view.turn, key)
    met = (_position_key(view, _floating(ctx)), len(view.stack))
    if ready or met in plan.met or budget_left(ctx, "kill_turn_budget", 5990) < REACH_BUDGET:
        return None
    while True:
        route = win_search.reach(pos, names, str(item["name"]))
        act = win_exec.reach_action(ctx, pos, route)[0] if route is not None else None
        if act is not None:
            break
        if route is None or route.steps[1].kind != "cast":
            return None
        names -= {route.steps[1].name}      # in hand, and the engine does not let us cast it: on to another
    plan.met.add(met)
    plan.reaching, plan.act, plan.act_sig, plan.live, plan.waiting = True, act, None, None, None
    plan.colours, plan.over = list(act.colours), stack_top(view)
    plan.decisions += 1
    return act.action, f"{plan.word}: {item['name']} would end it, {route.why}: {act.why}"


def enters_deck(player: Any) -> bool:
    """The decklist wins by what creatures do as they enter (asked once a pilot)."""
    got = getattr(player, "_csi_enters_deck", None)
    if got is None:
        from . import win_enters
        got = player._csi_enters_deck = win_enters.deck_can(getattr(player, "deck_cards", None) or (), getattr(player, "catalogue", None))
    return got


def _instant_deck(player: Any) -> bool:
    """The decklist holds a win at instant speed (asked once a pilot)."""
    got = getattr(player, "_csi_instant_deck", None)
    if got is None:
        from . import win_deckout
        got = player._csi_instant_deck = win_deckout.deck_can(player.deck_cards, player.catalogue)
    return got


def _as_planned(view: Any, pool: dict, route: Any) -> bool:
    """A blink engine's last action did exactly what its plan says, so the next one stands without a new search."""
    nxt = route.steps[1].act
    if nxt is None or any(str(i).startswith("~") for i in (nxt.pid, nxt.target, nxt.untap, *nxt.targets)):
        return False
    return route.sigs[1] == (tuple(sorted((c, n) for c, n in pool.items() if n > 0)),
                             frozenset(str(p.id) for p in view.me.battlefield if p.tapped))


def _floating(ctx: Any) -> dict:
    from .resources import floating
    return dict(floating(ctx))


# ---- the loop's own mana is reserved (shared) ----------------------------------------------------------------------------

def spend_ok(pool: int, price: int, reserve: int, gain: int = 0) -> bool:
    """Whether a payoff or side cast may take ``price`` from a pool of ``pool`` with the loop's next step costing
    ``reserve``: what is left, with what the cast itself gives back, still pays that step."""
    return pool - price + gain >= reserve


def loop_reserve(pos: Any) -> tuple[int, str]:
    """The generic mana the next step of an engine in play needs (its rock's untap when tapped), and why; (0, "") when
    nothing is running. ``pos``: win_search.Pos. A deck with another kind of loop registers its own number with
    ``set_reserve``."""
    from . import win_search
    for _n, p, rock in win_search.engines(pos):
        if p.tapped:
            return rock.untap, f"{p.name}'s next untap"
        return 0, ""
    return 0, ""


def set_reserve(memory: Any, turn: Any, mana: int, why: str, keep: tuple = ()) -> None:
    """A live loop of any executor announces what its next step costs this turn (``keep``: the cards it is spent on)."""
    _mem(memory)["reserve"] = {"turn": turn, "mana": int(mana), "why": why, "keep": tuple(keep)}


def reserved_mana(ctx: Any, pos: Any = None) -> tuple[int, str, tuple]:
    got = _mem(ctx).get("reserve") or {}
    if got.get("turn") == getattr(ctx.view, "turn", None) and got.get("mana"):
        return got["mana"], got["why"], got["keep"]
    if pos is None:
        return 0, "", ()
    n, why = loop_reserve(pos)
    return n, why, ()


def reserve_vetoes(ctx: Any, pos: Any, rec: Callable, price_of: Callable) -> list:
    """The side casts that would leave the running loop without its next step's mana (null-casts.md: Kinnan left a
    running Basalt loop for a ramp creature with {C}{C}{C} floating and the untap offered; RogThras spent its loop's mana on
    Squirrel Girl and Springleaf Drum). ``price_of``: a choice's total cost, or None when unknown."""
    from ..generalist.core import choice_key
    need, why, keep = reserved_mana(ctx, pos)
    if not need or ctx.view.stack:
        return []
    have = sum(_floating(ctx).values())
    if have < need:
        return []                               # the pool cannot pay it either way: nothing is lost
    out = []
    for c in ctx.choices:
        if c.get("action") not in ("cast", "commander") or str(c.get("name")) in keep:
            continue
        price = price_of(c)
        if price is None or price <= 0:
            continue
        # what the untapped permanents pay leaves the pool alone
        other = sum(max(0, s.amount - s.cost.total) for s in {s.key: s for s in pos.sources()}.values()) if pos is not None else 0
        if not spend_ok(have + other, price, need):
            out.append(rec({"choice": choice_key(c)}, -1000.0, f"{c.get('name')}: {need} of the {have} floating is kept for {why}"))
    return out


_KEPT = re.compile(r"would spend mana reserved for .*\(((?:\{[^}]+\})+)\)$")


MANA_ORDERS = 80         # positions looked at for a way to pay
MAKES_MANA = ("rock", "mox_opal", "mox_diamond", "mox_chrome", "petal", "guide", "led", "ritual", "ritual_cabal")


def void_reserves(player: Any, ctx: Any, recs: list) -> list:
    """The recommendations that keep mana for a line whose cost nothing of ours can pay, now or next turn: nothing is kept by them.
    Counted for the line: every source untapped, Treasures and other mana spent once, the card known on top, and the lands and cheap
    mana in hand. With a second tutor in hand, one may still find the missing source. (tr-r16 ia-seen-01 rows 72 to 186: Rhystic
    Study, Faerie Mastermind and Opposition Agent waited four turns for {U}{U}, with one blue source, and were discarded.)"""
    if ctx.kind != "priority":
        return []
    kept = [(r, m[1]) for r in recs if r.score < 0 and (m := _KEPT.search(str(r.reason)))]
    if not kept:
        return []
    from .knowledge import knowledge
    s = player._plan_state(ctx)
    if sum(1 for h in s.hand if (k := knowledge(h)) is not None and k.fx == "tutor") > 1:
        return []
    return [r for r, cost in kept if not _ever_pays(s, cost, ctx.catalogue)]


def _ever_pays(s: Any, cost: str, cat: Any) -> bool:
    from .knowledge import knowledge
    from .model import actions, apply, lasting, parse, pay, replace
    todo = [replace(s, sources=lasting(s), tapped=(), pool=(), hand=s.hand + s.top[:1], top=s.top[1:], land_drop=True, my_turn=True,
                    main=True, sorcery=True)]
    for x in todo:                              # the list grows: every order of a few mana plays, bounded
        if pay(x, parse(cost)) is not None:
            return True
        if len(todo) < MANA_ORDERS:
            for a in actions(x, cat, set()):
                k = knowledge(a.card)
                if (a.kind in ("land", "fetch") or a.kind == "cast" and k is not None and k.fx in MAKES_MANA) and (n := apply(x, a, cat)) is not None:
                    todo.append(n)
    return False
