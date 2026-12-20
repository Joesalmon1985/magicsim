"""CsiPlayer: CSI-001, the card-centric strategic intelligence pilot (docs/briefs/csi-001-card-centric-intelligence.md).

It reuses the frozen reference pilot (CCA-001 + SCS-001, BlueFarm-Reference-v1) for tactical execution: the
generalist and cEDH specialists, the Staple Card Specialist, the line and mana machinery, the mana plans sent to
the bridge. On top of that, every decision first builds the shared strategic context (context.py): an evaluation
of every registry card from its location and the state, the routes worked backwards from victory, the dependency
chains and the ranked plans. The CSI specialist then judges the actions XMage offers against those plans, and
the precedence arbiter (arbiter.py) decides by level instead of by a flat weighted sum.

Enable with ``csi_enabled = 1`` in an agent config's [params] (configs/agents/csi-001.toml). No LLM, network,
neural network or random choice is used; the same request always yields the same decision.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from ...decisions import Decision, DecisionRequest
from ...players.base import SeatInfo
from ..competitive.player import BULK, SOURCE, CompetitivePlayer, _prune_bulk
from ..competitive.combo import pool
from ..competitive.mana import _taps as mana_taps, explicit_mana_plan, parse_cost
from ..competitive.specialists import CedhState
from ..generalist.core import AgentConfig, Context, Recommendation, choice_key, classify_request
from ..generalist.player import _pattern
from ..generalist.view import build_view
from .arbiter import arbitrate_levels, decided_level
from .context import StrategicContext, build_context
from .knowledge import knowledge
from .planner import Params, Valuer
from .specialist import CsiSpecialist, _acts_for_choice, _note_payment, _resolving_source, payment_prompt, note_cast_try
from .strategy import choose as choose_strategy
from .turnplan import TurnPlan, make_plan, next_action, plan_development, prompt_pick
from .state import build_state, fingerprint
from .model import HAND_GUIDES, POOL, SACRIFICE, card_cost, pay

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG = ROOT / "configs" / "agents" / "csi-001.toml"
VERSION = "CSI-001"
LOOP_LIGHT_REFRESH = 60     # Kinnan loop steps between full strategic contexts (_csi_context)
SIGNIFICANT = ("priority", "target", "choose_choice", "mulligan", "pile")



def _draws(catalogue, name: str) -> bool:
    """Whether resolving the card makes us draw (its rules text says 'draw')."""
    entry = (catalogue.get(name) if catalogue else None) or {}
    return any("draw" in str(r).lower() for r in entry.get("rules") or [])

class CsiPlayer(CompetitivePlayer):
    kind = "csi"

    def __init__(self, config: AgentConfig | None = None, catalogue=None, config_path: str | Path | None = None,
                 disabled: set[str] | None = None):
        cfg = config or AgentConfig.load(config_path or DEFAULT_CONFIG)
        super().__init__(config=cfg, catalogue=catalogue, disabled=disabled)
        self.csi_params = Params.from_config(self._param)
        self.csi = CsiSpecialist(self._param)
        self.specialists = list(self.specialists) + [self.csi]
        from .metrics import wrap_planners
        wrap_planners()                           # M0 planning-call counters (metrics.py; no behaviour change)

    def _param(self, key: str, default: float) -> float:
        return float(self.config.params.get(key, default))

    def on_game_start(self, info: SeatInfo) -> None:
        super().on_game_start(info)
        self.csi_top: list[str] = []
        self.csi_last: StrategicContext | None = None
        self.csi_valuer: Valuer | None = None
        self.csi_valuer_turn = -1
        self.csi_snapshots: set[str] = set()
        self.csi_stats: dict[str, Any] = {"full": 0, "incremental": 0, "cached": 0, "full_ms": 0.0,
                                          "incremental_ms": 0.0, "errors": 0, "levels": {}, "tutor_targets": [],
                                          "first_win_seen": None, "plans": {},
                                          "turn_plans": {"made": 0, "steps": 0, "passes": 0, "done": 0,
                                                         "aborted": {}, "prompts": 0}}
        self.turn_plan: TurnPlan | None = None
        self.turn_plans_enabled = bool(self._param("csi_turn_plan", 1.0))
        self.dev_plans_enabled = bool(self._param("csi_dev_plan", 0.0))
        # the card model (Blue Farm, Kinnan): off for a deck it does not model (RogThras, Sisay), which then plays the
        # reference pilot's way with the shared strategy experts on top (pod brief phase 3)
        self.model_enabled = bool(self._param("csi_model", 1.0))
        self.dev_planned: tuple | None = None
        from .metrics import M0
        self.m0 = M0()                            # M0 counters (metrics.py), csi_stats['m0'] at game end

    def describe(self) -> dict[str, Any]:
        d = super().describe()
        d.update({"kind": self.kind, "csi": VERSION})
        return d

    # -- the shared strategic context ------------------------------------------------------------------------
    def _csi_context(self, ctx: Context) -> StrategicContext | None:
        # the floating mana is part of the state (a context cached across a change of pool saw none floating)
        fp = fingerprint(ctx, ",".join(self.csi_top) + "|" + ",".join(f"{k}{v}" for k, v in sorted(pool(ctx).items())))
        if self.csi_last is not None and self.csi_last.fingerprint == fp:
            self.csi_stats["cached"] += 1
            return self.csi_last
        loop = self.memory.__dict__.get("csi_kinnan") or {}
        if (self.csi_last is not None and self.csi_valuer is not None and self.csi_valuer_turn == ctx.view.turn
                and ctx.view.my_turn and loop.get("turn") == ctx.view.turn and loop.get("steps", 0) > 0
                and not loop.get("ended") and self.csi_stats.get("loop_light_run", 0) < LOOP_LIGHT_REFRESH):
            # the Kinnan loop under way (csi_kinnan steps this turn): its executor reads only the card-model state,
            # rebuilt here each step; the strategic context (win search, every card's evaluation, tutor targets)
            # is carried from the loop's start instead of re-searched each iteration (tr-r08fix-mana ia-seen
            # g01-fde3: 0.6-16 s a loop decision, the cushion ran past the 20-minute stall watchdog). Refreshed in
            # full every LOOP_LIGHT_REFRESH steps.
            # Only mana and tapped state may differ: a card drawn or put onto the battlefield (a Thrasios draw, a
            # rock cast) gets a full context, where the planner may find a new verified win (fde3 rows 363, 380:
            # Chrome Mox and Fellwar Stone for Finale's green)
            import dataclasses
            s = build_state(ctx, self.deck_cards, self.commander_names, tuple(self.csi_top), pool(ctx))
            last = self.csi_last.state
            if sorted(s.hand) == sorted(last.hand) and sorted(s.battlefield) == sorted(last.battlefield) \
                    and s.library_size == last.library_size and sorted(s.graveyard) == sorted(last.graveyard):
                # the verified-win search itself is redone (one search: the pool decides what the planner can
                # cast, fde3 row 363 Chrome Mox for green at pool 1); the card evaluations and tutor targets carry
                base = self.csi_valuer.value(s)
                c = dataclasses.replace(self.csi_last, state=s, base=base, fingerprint=fp, full=False)
                self.csi_stats["loop_light"] = self.csi_stats.get("loop_light", 0) + 1
                self.csi_stats["loop_light_run"] = self.csi_stats.get("loop_light_run", 0) + 1
                self.csi_last = c
                return c
        self.csi_stats["loop_light_run"] = 0
        if self.csi_valuer is None or self.csi_valuer_turn != ctx.view.turn:
            # a full evaluation at the start of every turn (and the first decision after a mulligan)
            self.csi_valuer = Valuer(self.catalogue, self.csi_params)
            self.csi_valuer_turn = ctx.view.turn
            previous = None
        else:
            previous = self.csi_last
        s = build_state(ctx, self.deck_cards, self.commander_names, tuple(self.csi_top), pool(ctx))
        opp_public = {}
        for o in ctx.view.opponents:
            for p in o.battlefield:
                if knowledge(p.name) is not None:
                    opp_public.setdefault(p.name, f"{o.name}:battlefield")
        late0, cut0 = self.csi_valuer.late_cuts, self.csi_valuer.exhausted
        c = build_context(s, self.csi_valuer, self.catalogue, self.deck_cards, self.commander_names, opp_public,
                          threat_fn=self._threat, fp=fp, previous=previous)
        # how often the wall-time cap (csi_decision_ms) rather than the node budget cut a decision's searches short
        # (pod brief phase 1: concurrency is chosen so the cap rarely binds)
        if self.csi_valuer.late_cuts > late0:
            self.csi_stats["late_decisions"] = self.csi_stats.get("late_decisions", 0) + 1
        if self.csi_valuer.exhausted > cut0:
            self.csi_stats["cut_decisions"] = self.csi_stats.get("cut_decisions", 0) + 1
        key = "full" if c.full else "incremental"
        self.csi_stats[key] += 1
        self.csi_stats[f"{key}_ms"] += c.timings.get("total", 0.0)
        if c.base.win_now.won and self.csi_stats["first_win_seen"] is None:
            self.csi_stats["first_win_seen"] = ctx.view.turn
        self.csi_stats["plans"][c.plan] = self.csi_stats["plans"].get(c.plan, 0) + 1
        self.csi_last = c
        return c

    def _threat(self, name: str, controller: str, zone: str) -> tuple[float, str]:
        """Opposing public cards: the SCS-001 adviser's threat knowledge, reused (brief section 3)."""
        try:
            from ..staple import build_registry
            from ..competitive.specialists import danger_of
        except Exception:  # noqa: BLE001
            return 0.0, ""
        reg = build_registry()
        r = reg.registration(name)
        return 0.0, f"opposing {name} ({r.category if r else 'unknown'}) on {controller}'s {zone}"

    def _note_tutor_pick(self, ctx: Context, action: dict[str, Any]) -> None:
        if ctx.kind not in ("target", "choose_choice"):
            return
        src = _resolving_source(ctx)
        k = knowledge(src) if src else None
        if k is None or k.fx not in ("tutor", "fetch"):
            return
        chosen = str(action.get("choice", ""))
        name = next((str(c.get("name")) for c in ctx.choices if choice_key(c) == chosen), None)
        if not name:
            return
        if k.params.get("kind") == "top":
            self.csi_top = [name]                     # the search shuffled the rest; the target is on top
        else:
            self.csi_top = []                         # any other search shuffles the library
        self.csi_stats["tutor_targets"].append(f"T{ctx.view.turn} {src}->{name}")

    # -- decisions ----------------------------------------------------------------------------------------------
    def strategy_weights(self) -> dict[str, float]:
        """The deck's executioner weights from the agent config: sw_<deck>_<executioner> (scripts/csi_config.py)."""
        from .strategy import DEFAULT_WEIGHTS
        deck = self.deck or "any"
        w = {e: float(self._param(f"sw_{deck}_{e}", v)) for e, v in DEFAULT_WEIGHTS.items()}
        if self.goldfish:
            # pure goldfish mode (brief addendum 1): no waiting for protection, preserving or disrupting
            for e in ("protect", "disrupt", "conserve"):
                w[e] = 0.0
        return w

    @property
    def goldfish(self) -> bool:
        return bool(self._param("csi_goldfish", 0))

    def decide(self, req: DecisionRequest) -> Decision:
        t0 = time.perf_counter()
        view = build_view(req, self.catalogue)
        view.stack = list(reversed(view.stack or []))
        me = next((pl for pl in (req.observation or {}).get("board") or [] if pl.get("is_you")), None)
        view.my_exile = [c for c in ((me or {}).get("exile") or []) if isinstance(c, dict)]  # type: ignore[attr-defined]
        kind = classify_request(req)
        ctx = Context(req=req, view=view, kind=kind, catalogue=self.catalogue, valuer=self.valuer, profile=self.profile,
                      config=self.config, memory=self.memory, seat_name=req.player_name)
        try:
            ctx.cedh = self._cedh_state(view, pool(ctx))  # type: ignore[attr-defined]
        except Exception as e:  # noqa: BLE001
            ctx.cedh = None  # type: ignore[attr-defined]
            self.memory.unsupported[f"cedh_state_error:{type(e).__name__}"] += 1
        m0 = getattr(self, "m0", None)
        if m0 is not None:
            m0.begin(self.memory.unsupported, self.csi_stats["turn_plans"], self.turn_plan is not None)
        csi = None
        if kind == "priority":
            self.memory.__dict__.pop("csi_defend", None)   # set afresh by the plan monitor for this decision only
        plan_rec, plan_event = self._plan_execute(ctx, kind)
        if kind == "priority" and plan_rec is None and "csi_defend" not in self.memory.__dict__:
            self._loop_defence(ctx)
        if self.csi_valuer is not None:
            self.csi_valuer.start_decision()
        free_cast = kind == "ask" and ("without paying" in (req.message or "") or
                                       (req.message or "").lower().startswith(("bargain", "discard land", "reveal the top card", "put ",
                                                                               "pay {4} to untap mana vault")))
        # an opposing tax prompt ('Pay {2} to prevent this effect?'): the tax rule reads the card model's untapped
        # mana and our hand (cushion.untapped_tax_answer; game 5 82bd, three Kinnan Tithe taxes declined)
        free_cast = free_cast or (kind == "ask" and (req.message or "").lower().startswith("pay {"))
        if plan_rec is None and self.model_enabled and (kind in SIGNIFICANT or free_cast) and kind != "mulligan" \
                and len(ctx.choices) <= BULK:
            try:
                csi = self._csi_context(ctx)
            except Exception as e:  # noqa: BLE001 - the reference layer still plays if CSI breaks
                self.csi_stats["errors"] += 1
                self.memory.unsupported[f"csi_error:{type(e).__name__}:{str(e)[:60]}"] += 1
        ctx.csi = csi  # type: ignore[attr-defined]
        ctx.csi_deck = (self.deck_cards, self.commander_names)  # type: ignore[attr-defined]
        strategy = None
        if kind == "priority" and plan_rec is None:
            # the strategy layer (strategy.py): one overall strategy for this decision, from public information
            try:
                strategy = choose_strategy(view, kind, csi, ctx.choices, self.catalogue, self.strategy_weights(),
                                           defend=self.memory.__dict__.get("csi_defend"))
                ss = self.csi_stats.setdefault("strategies", {})
                ss[strategy.name] = ss.get(strategy.name, 0) + 1
            except Exception as e:  # noqa: BLE001
                self.memory.unsupported[f"strategy_error:{type(e).__name__}:{str(e)[:60]}"] += 1
        elif kind == "priority" and plan_rec is not None:
            ss = self.csi_stats.setdefault("strategies", {})
            ss["win"] = ss.get("win", 0) + 1
        ctx.csi_strategy = strategy  # type: ignore[attr-defined]
        ctx.csi_model_enabled = self.model_enabled  # type: ignore[attr-defined]
        tplan = self.turn_plan
        ctx.csi_reserved = tplan.reserved() if tplan is not None and tplan.turn == view.turn else set()  # type: ignore[attr-defined]
        ctx.csi_valuer = self.csi_valuer  # type: ignore[attr-defined]
        if kind == "attackers":
            self._sync_declared(req)
        if plan_rec is None and csi is not None and kind == "priority" and self.turn_plan is None \
                and csi.base.win_now.won and self.turn_plans_enabled:
            # a planning point with a verified win this turn: commit to it as the turn plan
            plan_rec, started = self._plan_start(ctx, csi)
            plan_event = "; ".join(x for x in (plan_event, started) if x)
        elif plan_rec is None and csi is not None and kind == "priority" and self.turn_plan is None \
                and self.dev_plans_enabled and ctx.view.my_turn and ctx.view.is_main_phase and not ctx.view.stack \
                and self.dev_planned != (ctx.view.turn, csi.fingerprint):
            # a planning point on a development turn: the sequence that most raises the chance to win later
            self.dev_planned = (ctx.view.turn, csi.fingerprint)
            plan_rec, started = self._plan_development(ctx, csi)
            plan_event = "; ".join(x for x in (plan_event, started) if x)
        recs: list[Recommendation] = []
        bulk = len(ctx.choices) > BULK
        for sp in ([] if plan_rec is not None else self.specialists):
            if bulk and sp.id in ("sequencing", "csi") and kind not in ("attackers", "attack_target"):
                continue            # (a 500-token army is a bulk prompt, and the lethal split needs the csi specialist)
            try:
                recs.extend(sp.recommend(ctx))
            except Exception as e:  # noqa: BLE001
                self.memory.unsupported[f"specialist_error:{sp.id}:{type(e).__name__}"] += 1
        if plan_rec is not None:
            recs = [plan_rec]
        kab = (self.memory.__dict__.get("csi_kinnan") or {}).pop("abandoned", None)
        if kab:
            # the Kinnan loop executor had no step for the model's win: logged, not a silent hand-over
            plan_event = "; ".join(x for x in (plan_event, f"Kinnan loop abandoned: {kab}") if x)
        recs = _prune_bulk(recs)
        if self.goldfish and plan_rec is None:
            # active goldfish: no counters, removal, bounce, theft or hate against opponents (goldfish.py); a line
            # step (win_planner / loops / csi level 1 or 3) on the same action keeps it
            from .goldfish import goldfish_vetoes
            recs = recs + goldfish_vetoes(ctx.choices, recs, self.csi, kind)
            from .goldfish import goldfish_pitch_vetoes
            recs = recs + goldfish_pitch_vetoes(self, ctx, recs, kind)
        if plan_rec is None:
            from .card_use import card_use_vetoes       # Rain of Filth, channel lands, Pact of Negation, evoke (card_use.py)
            recs = recs + card_use_vetoes(self, ctx, recs, kind)
        weights = dict(self.config.weights)
        for k, v in self.profile.weights.items():
            weights[k] = weights.get(k, 1.0) * v
        verdict = arbitrate_levels(recs, weights, req.legal)
        if verdict.fallback or kind == "unknown":
            self.memory.unsupported[f"{req.action_type}:{kind}:{_pattern(req.message)}"] += 1
        self._remember(ctx, verdict.action)
        if kind == "target":
            from .optional_pay import note_pick
            note_pick(ctx, verdict.action)              # the card Transmute Artifact fetches (its {X} prompt)
        if kind == "priority":
            note_cast_try(ctx, verdict.action)          # a rolled-back cast is not retried (specialist._rollback_guard)
            self._note_answer_intent(ctx, verdict)
            ch = next((c for c in ctx.choices if choice_key(c) == str(verdict.action.get("choice"))), None)
            if ch is not None and ch.get("action") == "cast" and decided_level(verdict) == 1 and verdict.lead == "csi":
                # a win step's cast (a plan step, the Kinnan loop's Finale ...): defended if an opponent aims at it
                wc = self.memory.__dict__.get("csi_win_casts")
                if not wc or wc[0] != view.turn:
                    wc = (view.turn, set())
                    self.memory.__dict__["csi_win_casts"] = wc
                wc[1].add(str(ch.get("name")))
        if kind == "priority" and verdict.action.get("choice") not in (None, "no"):
            # our noncreature casts this turn, for Deafening Silence (state.build_state)
            ch = next((c for c in ctx.choices if choice_key(c) == str(verdict.action.get("choice"))), None)
            if ch is not None and ch.get("action") == "cast":
                # every spell of ours cast this turn: a floor for storm (rogthras.py: Chatterstorm's copies)
                ca = self.memory.__dict__.get("csi_casts") or (None, 0)
                self.memory.__dict__["csi_casts"] = (view.turn, (ca[1] if ca[0] == view.turn else 0) + 1)
                from .model import card_types as _ct
                ts = _ct(str(ch.get("name")), self.catalogue)
                if "Creature" not in ts and "Land" not in ts:
                    nc = self.memory.__dict__.get("csi_noncreature") or (None, 0)
                    self.memory.__dict__["csi_noncreature"] = (view.turn, (nc[1] if nc[0] == view.turn else 0) + 1)
        self._record(ctx, verdict)
        self.memory.specialist_counts[verdict.lead] += 1
        level = decided_level(verdict)
        self.csi_stats["levels"][str(level)] = self.csi_stats["levels"].get(str(level), 0) + 1
        if csi is not None:
            self._note_tutor_pick(ctx, verdict.action)
        if kind == "ask" and (req.message or "").lower().startswith("bargain") and verdict.action.get("choice") == "yes":
            # Beseech the Mirror on the stack now casts its find free (model.resolve_stack; csi-dev40e g34: the
            # bargained Beseech was valued as a tutor to hand, a win next turn, and Intuition in response took the
            # Oracle it was to find)
            self.memory.__dict__["csi_bargained"] = (ctx.view.turn, "Beseech the Mirror")
        st: CedhState | None = getattr(ctx, "cedh", None)
        details: dict[str, Any] = {"kind": kind, "lead": verdict.lead, "total": verdict.total,
                                   "contributions": [{k: v for k, v in c.items() if k != "features"}
                                                     for c in verdict.contributions[:5]],
                                   "rejected": verdict.rejected[:4], "candidates": len({r.key for r in recs}),
                                   "level": level}
        if st is not None:
            details["plan"] = {"line": st.plan.line_id if st.plan else None,
                               "stage": st.plan.stage if st.plan else None,
                               "lines": {s.line.id: s.stage for s in st.statuses if s.stage != "dormant"},
                               "mana": st.mana.total}
        if getattr(ctx, "sisay_dev", None):
            details["sisay_dev"] = ctx.sisay_dev  # type: ignore[attr-defined]   (sisay_dev.py's plan)
        if getattr(ctx, "kinnan_dev", None):
            details["kinnan_dev"] = ctx.kinnan_dev  # type: ignore[attr-defined]   (kinnan_dev.py's plan)
        rog = self.memory.__dict__.pop("rog_record", None)
        if rog:
            # RogThras's line planner (rogthras.py): the chosen line, its missing pieces, the step or the abandonment
            details["rog_lines"] = rog
        cush = self.memory.__dict__.pop("cushion_record", None)
        if cush:
            # the mana cushion (csi/cushion.py): target, amounts reached, why it stopped
            details["cushion"] = cush
        dig = self.memory.__dict__.pop("kinnan_dig_record", None)
        if dig:
            # Kinnan's draw-the-deck dig (specialist._kinnan_dig): draws, library left, why it stopped
            details["kinnan_dig"] = dig
        if plan_event or self.turn_plan is not None:
            details["turn_plan"] = dict(self.turn_plan.record() if self.turn_plan else {}, event=plan_event)
        if strategy is not None:
            details["strategy"] = dict(strategy.record(), acted=verdict.lead)
        if csi is not None:
            rec = {"fp": csi.fingerprint, "plan": csi.plan, "obstacle": csi.obstacle,
                   "candidates": getattr(ctx, "csi_candidates", None), "baseline": getattr(ctx, "csi_baseline", None),
                   "value": round(csi.base.value, 2), "p_next": round(csi.base.p_next, 3)}
            if csi.fingerprint not in self.csi_snapshots and (kind != "priority" or len(ctx.choices) > 0):
                self.csi_snapshots.add(csi.fingerprint)
                rec["snapshot"] = csi.snapshot()
            details["csi"] = rec
        source = "fallback" if verdict.fallback else SOURCE
        if kind == "priority" and st is not None:
            mp = self._mana_plan(ctx, st, verdict.action)
            if mp:
                from . import sisay_dev
                if sisay_dev.bad_plan(ctx, verdict.action, mp):
                    details["mana_plan_failed_before"] = mp       # the search drew no prompt with this payment
                    mp = None
            if kind == "priority":
                from . import sisay_dev
                sisay_dev.note_sent_plan(ctx, verdict.action, mp)
            if mp:
                verdict.action = dict(verdict.action, mana_plan=mp)
                details["mana_plan"] = mp
            elif "mana_plan" in verdict.action:
                verdict.action = {k: v for k, v in verdict.action.items() if k != "mana_plan"}
            if not mp and self._picker_takes_mana_ability(ctx, verdict.action):
                verdict.action = dict(verdict.action, auto_tap=True)
            if "Rograkh, Son of Rohgahh" in (self.commander_names or ()):
                # RogThras X tutors (F-079): an explicit payment and the X it pays, so the engine cannot roll back
                from .rogthras import guard_x_cast
                gx = guard_x_cast(ctx, verdict.action)
                if gx:
                    verdict.action = {k: v for k, v in dict(verdict.action, mana_plan=gx[0]).items() if k != "auto_tap"}
                    details["mana_plan"] = gx[0]
                    details["rog_lines"] = dict(details.get("rog_lines") or {}, x_cast=gx[1])
        tag = f"[{strategy.name}] " if strategy is not None else ("[win] " if plan_rec is not None and kind == "priority" else "")
        plan_json = json.dumps(details, separators=(",", ":"), default=str)
        if m0 is not None:
            # M0 (metrics.py): appended as the last key, and only when the record stays whole; the rest of the
            # decision JSON is byte for byte what it was before the counters
            m0rec = m0.end(mem=self.memory.__dict__, unsupported=self.memory.unsupported,
                           turn_plans=self.csi_stats["turn_plans"], turn=view.turn, my_turn=view.my_turn, kind=kind,
                           message=req.message or "", model_win=bool(csi is not None and csi.base.win_now.won),
                           life=getattr(view.me, "life", None), library=getattr(view.me, "library_size", None))
            if m0rec and len(plan_json) < 24000 and plan_json.endswith("}"):
                extra = json.dumps(m0rec, separators=(",", ":"), default=str)
                if len(plan_json) + len(extra) + 6 <= 24000:
                    plan_json = plan_json[:-1] + (',' if len(plan_json) > 2 else '') + '"m0":' + extra + "}"
        return Decision(params=verdict.action, source=source, rationale=f"{tag}{verdict.lead}: {verdict.reason}"[:600],
                        latency_ms=(time.perf_counter() - t0) * 1000,
                        plan=plan_json[:24000])

    def _loop_defence(self, ctx: Context) -> None:
        """A win step cast this turn outside a turn plan (the Kinnan loop executor's Finale of Devastation) with an
        opposing spell aimed at it: the same defence as a plan's (turnplan.win_spell_defence), for the protect
        executioner. Never in goldfish mode."""
        wc = self.memory.__dict__.get("csi_win_casts")
        if self.goldfish or not wc or wc[0] != ctx.view.turn or not ctx.view.stack:
            return
        from .interaction import answer_options
        from .turnplan import win_spell_defence
        opp_perms = frozenset(p.name for o in ctx.view.opponents for p in o.battlefield)
        g = win_spell_defence(list(ctx.view.stack), ctx.view.me.name, set(wc[1]), opp_perms,
                              frozenset([ctx.view.me.name] + [o.name for o in ctx.view.opponents]))
        if g is None or g[0] != "open":
            return
        opts = answer_options(ctx, g[1], True)
        if opts:
            self.memory.__dict__["csi_defend"] = (ctx.view.turn, g[2], dict(g[1]), [cn for _c, cn, _h in opts])

    def _note_answer_intent(self, ctx: Context, verdict) -> None:
        """A counter, bounce-as-counter, theft or redirect cast while an opposing spell is on the stack: remember the
        stack object it was cast for, so its target prompt(s) choose that object (tr-r02 g01-3c87 row 323: Sink into
        Stupor was cast to 'counter Commandeer (danger 9.0)', and the target prompt that followed took Kinnan, Bonder
        Prodigy, the reference's most dangerous permanent). The object is the one the deciding recommendation names
        (a 'target' feature: the stack specialist, the protect / stop-win experts), else the defended threat, else
        the topmost opposing spell the card can answer. Seat-visible stack only; kept for this turn."""
        from ..competitive.roles import role_of
        from ..competitive.specialists import counter_applies
        from .specialist import _ours_item
        mem = self.memory.__dict__
        ch = next((c for c in ctx.choices if choice_key(c) == str(verdict.action.get("choice"))), None)
        if ch is None or ch.get("action") != "cast":
            return
        card = str(ch.get("name") or "")
        role = role_of(card, self.catalogue)
        if role.adviser not in ("counterspell", "redirect"):
            return
        stack = list(ctx.view.stack or [])          # top last
        theirs = [it for it in stack if not _ours_item(ctx, it)]
        if not theirs:
            return
        named = [str(c.get("features", {}).get("target")) for c in verdict.contributions
                 if isinstance(c.get("features"), dict) and c["features"].get("target")]
        d = mem.get("csi_defend")
        if d and d[0] == ctx.view.turn:
            named.append(str(d[2].get("name")))
        for key in ("csi_counter_target",):
            m = mem.get(key)
            if m and m[0] == ctx.view.turn:
                named.append(str(m[1]))
        m = (mem.get("cedh_counter_target") or {}).get(ctx.view.turn)
        if m:
            named.append(str(m))
        target = None
        for n in named:
            target = next((it for it in reversed(theirs) if str(it.get("name")) == n), None)
            if target is not None:
                break
        if target is None and not named:
            redirect = role.adviser == "redirect"
            target = next((it for it in reversed(theirs) if (len(it.get("targets") or []) == 1 if redirect
                                                             else counter_applies(ctx, card, it))), None)
        if target is None:
            mem.pop("csi_answer_intent", None)
            return
        mem["csi_answer_intent"] = {"turn": ctx.view.turn, "card": card, "target": str(target.get("name")),
                                    "redirect": role.adviser == "redirect", "picked": False}

    # -- the committed turn plan (turnplan.py) -----------------------------------------------------------------------
    def _plan_state(self, ctx: Context):
        return build_state(ctx, self.deck_cards, self.commander_names, tuple(self.csi_top), pool(ctx))

    def _led_colour(self, ctx: Context, plan: TurnPlan) -> str:
        """The colour of Lion's Eye Diamond's three mana with which the plan's remaining steps all apply in the model
        (blue first, the model's own assumption)."""
        from .model import apply as m_apply, replace as m_replace
        s = self._plan_state(ctx)
        s = m_replace(s, hand=(), graveyard=s.graveyard | set(s.hand) | {"Lion's Eye Diamond"},
                      battlefield=s.battlefield - {"Lion's Eye Diamond"})
        names = {"U": "blue", "B": "black", "R": "red", "W": "white", "G": "green"}
        for col in "UBRWG":
            c = s.pool_counter()
            c[col] += 3
            st = s.with_pool(c)
            for step in plan.steps[plan.idx:]:
                st = m_apply(st, step.act, self.catalogue)
                if st is None:
                    break
            if st is not None:
                return names[col]
        return "blue"

    def _plan_abandon(self, reason: str) -> str:
        tp = self.csi_stats["turn_plans"]
        key = reason.split(":")[0]
        tp["aborted"][key] = tp["aborted"].get(key, 0) + 1
        self.turn_plan = None
        return f"abandoned: {reason}"

    def _plan_start(self, ctx: Context, csi: StrategicContext) -> tuple[Recommendation | None, str]:
        res = csi.base.win_now
        if res.risk > 0:
            # a win that rests on a random outcome (Ad Nauseam's dig, Gamble's discard) is not committed to: each
            # step after the reveal is planned afresh (csi-dev40h g10: an Ad Nauseam plan would have replaced the
            # Breach loop already under way)
            return None, ""
        acts = tuple(res.acts)
        self.win_mode_note = ""
        shielded = self._shield_first(ctx, csi, acts)
        if shielded is not None:
            acts, res = shielded
        plan = make_plan(csi.state, acts, self.catalogue, ctx.view.turn,
                         f"verified win ({res.won})" + (f" {self.win_mode_note}" if self.win_mode_note else ""))
        if plan is None:
            return None, ""
        self.turn_plan = plan
        self.csi_stats["turn_plans"]["made"] += 1
        plan.log.append(f"T{ctx.view.turn} planned {plan.objective}: " + " ; ".join(plan.labels()))
        rec, event = self._plan_execute(ctx, "priority")
        return rec, (f"planned {plan.objective}; " + event) if event else f"planned {plan.objective}"

    def _shield_first(self, ctx: Context, csi: StrategicContext, acts: tuple):
        """Speed win or protected win (Joe, 17 Dec 21:50; strategy.win_mode): with Voice of Victory or Grand
        Abolisher castable, decide from public information whether to go now, cast the shield first (when the win
        still verifies after it), or cast the shield and win next turn. Returns (acts, result) for a changed plan,
        or None to go now; the mode is logged in the plan's objective and counted in csi_stats['win_mode']."""
        from .model import Act, apply
        from .planner import SearchResult
        from .strategy import ALL_IN_LINES, PROTECT_SPELLS, SHIELDS, responders, win_mode
        view = ctx.view
        res = csi.base.win_now
        if self.goldfish:
            return None                       # goldfish mode: always the speed win
        if not view.my_turn or any(p.name in SHIELDS for p in view.me.battlefield) or any(a.card in SHIELDS | PROTECT_SPELLS for a in acts):
            return None
        shield, after = None, None
        for c in ctx.choices:
            if c.get("action") != "cast" or str(c.get("name")) not in SHIELDS | PROTECT_SPELLS:
                continue
            first = Act("cast", str(c.get("name")))
            s2 = apply(csi.state, first, self.catalogue)
            if s2 is None:
                continue
            r2 = self.csi_valuer.win(s2)
            if shield is None or (r2.won and r2.risk <= 0 and after is None):
                shield = first
            if r2.won and r2.risk <= 0:
                shield, after = first, r2
                break
        if shield is None:
            return None
        # a one-turn spell (Silence) shields only the turn it is cast: no 'protect now, win next turn'
        temporary = shield.card in PROTECT_SPELLS
        # all-in: the attempt cannot be retried (Final Fortune's extra turn loses at its end; a library-exiling line)
        seen = self.memory.__dict__.get("csi_opp_spells")
        extra_turn = "Final Fortune" in csi.state.graveyard
        all_in = extra_turn or any(x in str(res.won) for x in ALL_IN_LINES)
        resp = responders(view, seen)
        deck = self.deck or "any"
        weights = {m: float(self._param(f"sw_{deck}_{m}", 1.0)) for m in ("speed", "protected", "wait")}
        forced = ""
        if after is not None and (all_in or (resp and weights["speed"] <= weights["protected"])):
            forced = "protected"
        mode, info = win_mode(view, str(res.won), after is not None, after is None and not temporary,
                              seen, weights, forced)
        modes = self.csi_stats.setdefault("win_mode", {})
        modes[mode] = modes.get(mode, 0) + 1
        why = ""
        if forced:
            why = " forced: " + ("all-in" + (" (extra turn)" if extra_turn else "") if all_in else "responders " + ",".join(resp))
        elif after is None and mode == "speed" and (all_in or resp):
            # the mana (or the line) cannot take the protection as well: the choice is kept and recorded
            why = f" {shield.card} unaffordable with the line" + (" (all-in)" if all_in else "")
            pu = self.csi_stats.setdefault("protect_unaffordable", {})
            pu[shield.card] = pu.get(shield.card, 0) + 1
        self.win_mode_note = f"[{mode} r={info['risk']:.2f} " + " ".join(f"{k}={v:.2f}" for k, v in info["utilities"].items()) + why + "]"
        if mode == "protected":
            return (shield,) + tuple(after.acts), after
        if mode == "wait":
            # the shield now; the win is planned afresh next turn under it
            return (shield,), SearchResult(won=f"protection first, win next turn ({res.won})")
        return None

    def _plan_development(self, ctx: Context, csi: StrategicContext) -> tuple[Recommendation | None, str]:
        from .planner import _tutor_relevance
        relevant = _tutor_relevance(csi.state, self.catalogue) | {n for n, _v in csi.tutor_targets}
        plan = plan_development(csi.state, self.csi_valuer, self.catalogue, relevant, ctx.view.turn,
                                max_steps=int(self._param("csi_dev_plan_steps", 5)),
                                margin=self._param("csi_progress_margin", 1.0))
        from .card_use import development_plan_sacrifices
        if plan is None or development_plan_sacrifices(plan):      # Rain of Filth is for a verified win only
            return None, ""
        self.turn_plan = plan
        self.csi_stats["turn_plans"]["made"] += 1
        self.csi_stats["turn_plans"]["development"] = self.csi_stats["turn_plans"].get("development", 0) + 1
        plan.log.append(f"T{ctx.view.turn} planned {plan.objective}")
        rec, event = self._plan_execute(ctx, "priority")
        return rec, (f"planned {plan.objective}; " + event) if event else f"planned {plan.objective}"

    def _plan_execute(self, ctx: Context, kind: str) -> tuple[Recommendation | None, str]:
        """The executor and monitor: the script's answer to this decision, or None for the advisers."""
        plan = self.turn_plan
        if plan is None:
            return None, ""
        if plan.turn != ctx.view.turn:
            self.turn_plan = None
            return None, ""
        tp = self.csi_stats["turn_plans"]
        if ctx.req.action_type == "GAME_PLAY_MANA":
            # paying a step's cost from the pool is not a priority decision: a pass cancels the cast (csi-dev40n g04:
            # 'Pay {2} Gifts Ungiven' with white and black floating was answered with the plan's 'waiting' pass)
            return None, ""
        if kind == "priority":
            s = self._plan_state(ctx)
            opp_perms = frozenset(p.name for o in ctx.view.opponents for p in o.battlefield)
            mv = next_action(plan, s, ctx.choices, list(ctx.view.stack or []), ctx.view.me.name, self.catalogue,
                             _acts_for_choice, opp_perms,
                             frozenset([ctx.view.me.name] + [o.name for o in ctx.view.opponents]))
            if mv.kind == "defend":
                # an opposing spell aimed at the plan's spell: the plan is kept while an answer can be cast now, and
                # the protect executioner (strategy.our_win_under_counter, specialist._protect_win) casts it; the
                # plan resumes when our spell resolves. Goldfish mode never defends (its opponents cast nothing:
                # the plan is abandoned as before, and the goldfish veto on counters is untouched)
                from .interaction import answer_options
                opts = [] if self.goldfish else answer_options(ctx, mv.threat or {}, plan.kind == "victory")
                if not opts:
                    plan.log.append(mv.fallback)
                    return None, self._plan_abandon(mv.fallback)
                names = [cn for _c, cn, _how in opts]
                self.memory.__dict__["csi_defend"] = (ctx.view.turn, mv.guarded, dict(mv.threat or {}), names)
                tp["defended"] = tp.get("defended", 0) + 1
                plan.log.append(f"defend: {mv.reason}")
                return None, f"plan kept: {mv.reason}; answers castable: {', '.join(names)}"
            if mv.kind in ("abandon", "done", "handover"):
                plan.log.append(mv.reason)
                if mv.kind == "handover":
                    tp["handover"] = tp.get("handover", 0) + 1
                    self.turn_plan = None
                    return None, f"plan handed over: {mv.reason}"
                if mv.kind == "done":
                    tp["done"] += 1
                    self.turn_plan = None
                    return None, f"plan done: {mv.reason}"
                return None, self._plan_abandon(mv.reason)
            if mv.kind == "pass":
                tp["passes"] += 1
                return self.csi.rec({"choice": "no"}, 1000.0, f"{plan.objective}: plan {mv.reason}",
                                    csi_level=1), mv.reason
            a = mv.act
            if a.kind in ("cast", "escape") and s.library_size == 0 and not s.library_gone \
                    and _draws(self.catalogue, a.card):
                # held-out 60221 g04: the plan was written while Brain Freeze was on the stack, counting one copy's
                # three cards, not the storm copies'; the copies milled the library and the plan's next step, Borne
                # Upon a Wind, drew from the empty library. Replan from what is there (the Oracle escapes and wins)
                plan.log.append(f"the library is empty: {a.card} would draw from it")
                return None, self._plan_abandon(f"the library is empty: {a.card} would draw from it")
            key = choice_key(mv.choice)
            if a.kind in ("cast", "escape", "flashback"):
                _note_payment(ctx, key, s, a)          # the step's own payment, from the model's allocation
            if a.target:
                pend = ctx.memory.__dict__.setdefault("csi_pending", {})
                pend[a.card] = (ctx.view.turn, a.target, tuple(a.extra))
            plan.issued = a
            plan.issued_gy = len(s.graveyard)
            plan.picking = a if a.target else None
            plan.idx += 1
            tp["steps"] += 1
            why = f"{plan.objective}: plan {mv.reason} {a.label()}"
            plan.log.append(why)
            return self.csi.rec({"choice": key}, 1000.0, why, csi_level=1), f"{mv.reason}: {a.label()}"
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
            return self.csi.rec({"choice": ans}, 1000.0, f"{plan.objective}: plan {beseech.label()} answers {ans}",
                                csi_level=1), f"beseech {ans}"
        if kind == "ask" and msg.startswith("copy this spell") and plan.issued is not None \
                and plan.issued.card == "Sevinne's Reclamation":
            # the plan did not count the copy: a second target returned now (Thassa's Oracle, whose trigger then
            # resolves alone) can break the line (held-out 41421 g82: the copy returned the Oracle before the
            # planned escape, and the trigger resolved with no Consultation)
            tp["prompts"] += 1
            return self.csi.rec({"choice": "no"}, 1000.0, f"{plan.objective}: plan does not copy Sevinne's "
                                "Reclamation", csi_level=1), "no copy"
        if kind == "amount" and plan.issued is not None and plan.issued.target and \
                f"(source: {plan.issued.card.lower()})" in msg:
            # an X tutor the plan issued (Finale of Devastation, Green Sun's Zenith, Chord of Calling, Nature's
            # Rhythm): X is its target's mana value, as the model paid it (bench k3 kb-l2: the reference announced
            # X=8 from all our mana for Finale -> Thrasios and Basalt Monolith could not be cast after)
            e = self.catalogue.get(plan.issued.target) if self.catalogue else None
            mv = (e or {}).get("mana_value")
            if mv is not None:
                lo = ctx.req.legal.min or 0
                x = max(int(lo), int(mv))
                tp["prompts"] += 1
                return self.csi.rec({"amount": x}, 1000.0, f"{plan.objective}: plan {plan.issued.label()} X={x}",
                                    csi_level=1), f"X={x}"
        if msg.startswith("select a color of mana to add 3") and plan.issued is not None \
                and plan.issued.kind == "crack" and ctx.choices:
            # the plan's own Lion's Eye Diamond: the colour its remaining steps can be paid with (held-out 41421
            # g10: the Wheel loop's red was taken for 'crack LED, escape Diabolic Intent -> Oracle, Oracle,
            # escape Consultation' and the Consultation could not be paid with the trigger on the stack)
            col = self._led_colour(ctx, plan)
            c = next((c for c in ctx.choices if str(c.get("description") or c.get("name") or "").lower() == col), None)
            if c is not None:
                tp["prompts"] += 1
                return self.csi.rec({"choice": choice_key(c)}, 1000.0, f"{plan.objective}: plan crack Lion's Eye "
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
                return self.csi.rec({"choice": choice_key(c)}, 1000.0, f"{plan.objective}: plan "
                                    f"{label} picks {pick}",
                                    csi_level=1), f"picked {pick}"
        return None, ""

    def _mana_plan_for(self, ctx: Context, st: CedhState, action: dict[str, Any]) -> str | None:
        """The plan below, repaired for an activated ability (csi/payment.py: never the permanent being activated,
        never spell-only mana, Agatha's Soul Cauldron's any-colour payment)."""
        from .payment import repair
        return repair(ctx, st, action, self._mana_plan_for_raw(ctx, st, action))

    def _mana_plan_for_raw(self, ctx: Context, st: CedhState, action: dict[str, Any]) -> str | None:
        """The competitive plan, and also the explicit one whenever paying takes a source's painful ability while the
        same source has a painless one: XMage's auto-pay picks the ability itself, the painless one, without asking
        (csi-dev40a g09: Starting Town made {C} for Tainted Pact's {B}, the cast was undone and Oracle's trigger
        resolved for nothing). The reference keeps the shared code unchanged. A cast CSI verified as part of a
        win this turn is paid the way the model paid it (csi_payment)."""
        self._sac_entries = set()
        if action.get("mana_plan") and action["mana_plan"] == ctx.memory.__dict__.get("csi_ordered_plan"):
            # a plan whose order is its meaning: a pool filter's activation followed by its own payment from the pool
            # (Kinnan's Finale with Stonework Packbeast); _tap_order would put the pool words first
            return str(action["mana_plan"])
        if not self.model_enabled:
            return super()._mana_plan_for(ctx, st, action) or self._autotap_rescue(ctx, st, action)
        modelled = self._modelled_plan(ctx, st, action)
        if modelled:
            ordered = _tap_order(modelled, mana_taps(ctx.view, st.mana)).split(",")
            # Rain of Filth sacrifices after every tap: a land the plan also taps is tapped first
            sac = [e for e in ordered if e in self._sac_entries]
            return ",".join([e for e in ordered if e not in self._sac_entries] + sac)
        rain = self._rain_plan(ctx, st, action)
        if rain:
            return rain
        floating = self._pool_plan(ctx, action)
        if floating:
            return floating
        plan = super()._mana_plan_for(ctx, st, action)
        if plan:
            plan = self._checked_plan(ctx, st, action, plan)
            return _tap_order(plan, mana_taps(ctx.view, st.mana))
        chosen = str(action.get("choice", ""))
        c = next((c for c in ctx.choices if choice_key(c) == chosen), None)
        # a commander from the command zone is offered as 'activate: Cast Tymna the Weaver' (held-out 52817 g06:
        # Tymna's {W} needed Starting Town's pay-1-life ability, auto-pay took its {C}, and the cast was undone on
        # eight turns running)
        command = c is not None and c.get("action") == "activate" and any(
            str(t).lower().startswith("cast ") for t in c.get("playable_abilities") or [])
        if c is None or (c.get("action") not in ("cast", "commander") and not command):
            return None
        e = self.catalogue.get(str(c.get("name") or "")) if self.catalogue else None
        cost = (e or {}).get("mana_cost") or str(c.get("mana_cost") or "")
        if command:
            # paid the model's way: the competitive mana model leaves out Chrome Mox's imprint and pay-life colours
            from .specialist import _commander_cost
            from .model import parse as model_parse
            cost = _commander_cost(ctx, str(c.get("name") or ""))
            trace: list = []
            if pay(self._plan_state(ctx), model_parse(cost), trace=trace) is not None and trace:
                plan = self._trace_plan(ctx, st, trace)
                if plan:
                    return _tap_order(plan, mana_taps(ctx.view, st.mana))
        if not cost:
            return None
        cost_p = parse_cost(cost)
        if cost_p.x or cost_p.phyrexian or not cost_p.total:
            return None
        explicit = explicit_mana_plan(ctx.view, st.mana, cost_p, None)
        if not explicit:
            return None
        taps = mana_taps(ctx.view, st.mana)
        from ..competitive.mana import auto_tap_outcome
        if auto_tap_outcome(ctx.view, st.mana, cost_p) is None:
            return _tap_order(explicit, taps)        # the auto-tap would fail (see _autotap_rescue)
        for entry in explicit.split(","):
            sid, _, idx = entry.partition(":")
            opts = taps.get(sid) or []
            t = next((t for t in opts if str(t.index) == idx), None)
            if t is not None and t.pain and any(not o.pain for o in opts):
                return _tap_order(explicit, taps)
        return None

    def _autotap_rescue(self, ctx: Context, st: CedhState, action: dict[str, Any]) -> str | None:
        """An explicit plan for a cast the bridge's auto-tap would fail to pay (competitive.mana.auto_tap_outcome)
        while an explicit plan pays it. Joe's human pod game 3 (17 Dec 21:51): Sisay's Force of Will, {3}{U}{U}: the
        auto-tap paid {U} with Command Tower and the generic with Savannah, Plateau and Gemstone Caverns, then
        cancelled with Mox Diamond and Loki's Scepter untapped, three times, the last on Joe's winning turn."""
        from ..competitive.mana import auto_tap_outcome
        chosen = str(action.get("choice", ""))
        c = next((c for c in ctx.choices if choice_key(c) == chosen), None)
        if c is None or c.get("action") != "cast":
            return None
        e = self.catalogue.get(str(c.get("name") or "")) if self.catalogue else None
        cost = (e or {}).get("mana_cost") or str(c.get("mana_cost") or "")
        if not cost:
            return None
        cost_p = parse_cost(cost)
        if cost_p.x or cost_p.phyrexian or not cost_p.total or dict(pool(ctx)):
            return None
        from .interaction import COUNTERS
        from .strategy import COMBAT_ANSWERS
        answer = str(c.get("name") or "") in COUNTERS or str(c.get("name") or "") in COMBAT_ANSWERS
        # an answer always goes with an explicit plan: the auto-tap simulation judged the Force of Will above payable
        # (it used Mox Diamond and Loki's Scepter); the engine's auto-pay did not
        if not answer and auto_tap_outcome(ctx.view, st.mana, cost_p) is not None:
            return None
        explicit = explicit_mana_plan(ctx.view, st.mana, cost_p, None)
        return _tap_order(explicit, mana_taps(ctx.view, st.mana)) if explicit else None

    def _pool_plan(self, ctx: Context, action: dict[str, Any]) -> str | None:
        """A cast or escape the floating mana pays in full is paid from the pool: the bridge's auto-pay taps sources
        first (held-out 52817 g29: Thassa's Oracle's escape tapped Underground Sea with {U}{U}{U} from Lion's Eye
        Diamond floating, and Demonic Consultation's escape in response to the trigger had no {B})."""
        from ..competitive.combo import pool_mana_plan
        if not dict(pool(ctx)):
            return None
        chosen = str(action.get("choice", ""))
        c = next((c for c in ctx.choices if choice_key(c) == chosen), None)
        if c is None:
            return None
        escape = c.get("action") == "activate" and any("escape" in str(a).lower()
                                                       for a in c.get("playable_abilities") or [])
        if c.get("action") != "cast" and not escape:
            return None
        e = self.catalogue.get(str(c.get("name") or "")) if self.catalogue else None
        cost = (e or {}).get("mana_cost") or str(c.get("mana_cost") or "")
        if not cost or "X" in cost.upper() or "/" in cost:
            return None
        return pool_mana_plan(ctx, cost)

    def _rain_plan(self, ctx: Context, st: CedhState, action: dict[str, Any]) -> str | None:
        """With Rain of Filth's sacrifice mana out, any cast whose model payment needs it is paid the model's way: the
        competitive plan and XMage's auto-pay only tap (bench b2 bug-rain-of-filth: Necropotence's third {B} went
        unpaid and the cast was refused)."""
        s = self._plan_state(ctx)
        if not any(x.name.endswith(SACRIFICE) for x in s.sources):
            return None
        chosen = str(action.get("choice", ""))
        c = next((c for c in ctx.choices if choice_key(c) == chosen), None)
        if c is None or c.get("action") not in ("cast", "commander", "activate"):
            return None
        name = str(c.get("name") or "")
        if c.get("action") == "activate" and not any("escape" in str(t).lower() for t in c.get("playable_abilities") or []):
            return None
        trace: list = []
        if pay(s, card_cost(name, self.catalogue), trace=trace) is None or not any(n.endswith(SACRIFICE) for n, _c in trace):
            return None
        self._sac_entries = set()
        plan = self._trace_plan(ctx, st, trace)
        if not plan:
            return None
        ordered = _tap_order(plan, mana_taps(ctx.view, st.mana)).split(",")
        sac = [e for e in ordered if e in self._sac_entries]
        return ",".join([e for e in ordered if e not in self._sac_entries] + sac)

    def _checked_plan(self, ctx: Context, st: CedhState, action: dict[str, Any], plan: str) -> str:
        """The competitive plan when its taps can pay the spell; otherwise the model's own payment, when that can
        (csi-fresh100 g43: the Breach loop's Brain Freeze, {1}{U}, was to be paid with Gemstone Caverns, which makes
        a colour only with a luck counter, and Starting Town's {C} ability; XMage undid the cast and the loop ran
        out of fuel). The tap options count Caverns without a luck counter as {C}."""
        if pool(ctx):
            return plan                     # floating mana may pay what the plan does not list
        chosen = str(action.get("choice", ""))
        c = next((c for c in ctx.choices if choice_key(c) == chosen), None)
        if c is None or c.get("action") not in ("cast", "activate", "commander"):
            return plan
        name = str(c.get("name") or "")
        e = self.catalogue.get(name) if self.catalogue else None
        cost = (e or {}).get("mana_cost") or ""
        if not cost:
            return plan
        cost_p = parse_cost(cost)
        if cost_p.x or cost_p.phyrexian or not cost_p.pips:
            return plan
        taps = _true_taps(ctx, mana_taps(ctx.view, st.mana))
        if _plan_pays(plan, taps, cost_p) is not False:
            return plan
        from .model import card_cost, pay as model_pay
        trace: list = []
        if model_pay(self._plan_state(ctx), card_cost(name, self.catalogue), trace=trace) is None or not trace:
            return plan
        alt = self._trace_plan(ctx, st, trace)
        if alt and _plan_pays(alt, taps, cost_p):
            return alt
        return plan

    def _modelled_plan(self, ctx: Context, st: CedhState, action: dict[str, Any]) -> str | None:
        """The model's payment (source, colour) as the bridge's mana_plan: each source by permanent id, with the
        ability that makes the colour when it has several. None when a source cannot be matched (a spirit guide
        exiled from hand is not a permanent): the competitive plan then applies."""
        if action.get("mana_plan"):
            return None
        book = ctx.memory.__dict__.get("csi_payment")
        trace = None
        if book and book[0] == payment_prompt(ctx):
            trace = book[1].get(str(action.get("choice", "")))
        if not trace:
            trace = self._guide_trace(ctx, action)
        if not trace:
            return None
        return self._trace_plan(ctx, st, trace)

    def _trace_plan(self, ctx: Context, st: CedhState, trace: list) -> str | None:
        """A model payment trace [(source, colour)] as the bridge's mana_plan, or None when a source cannot be
        matched."""
        taps = mana_taps(ctx.view, st.mana)
        free = [p for p in ctx.view.me.battlefield if not p.tapped]
        out = []
        floating = dict(pool(ctx))
        in_hand = list(ctx.view.hand)
        sac = []
        for name, colour in trace:
            if name.endswith(SACRIFICE):
                # Rain of Filth: the land's 'Sacrifice this land: Add {B}.' by its index among the land's mana
                # abilities while it is untapped (XMage offers its tap abilities too), by id alone once tapped (the
                # sacrifice is its only one). After every tap in the plan, so a land is tapped before it goes
                land = name[:-len(SACRIFICE)]
                perm = next((p for p in ctx.view.me.battlefield if p.name == land and p.is_land), None)
                if perm is None:
                    return None
                adds = [str(r) for r in (perm.rules or []) if ":" in str(r) and "add" in str(r).split(":", 1)[1].lower()]
                idx = next((i for i, r in enumerate(adds) if r.lower().startswith("sacrifice this land")), None)
                if idx is None:
                    return None
                tapped_now = perm.tapped or perm not in free
                sac.append(str(perm.id) if tapped_now or len(adds) == 1 else f"{perm.id}:{idx}")
                continue
            if name in HAND_GUIDES:
                # a spirit guide by its card id in hand: XMage activates its mana ability from the hand zone
                card = next((h for h in in_hand if h.name == name and h.id), None)
                if card is None:
                    return None
                in_hand.remove(card)
                out.append(str(card.id))
                continue
            if name == POOL:
                # floating mana (Lion's Eye Diamond's three, a ritual's) by its type, so the engine's auto-pay does
                # not sacrifice Lotus Petal for a pip the pool covers (csi-dev40i g38: Oracle's escape took Petal,
                # and Demonic Consultation then had no {B})
                if floating.get(colour, 0) <= 0:
                    return None
                floating[colour] -= 1
                out.append(MANA_TYPE[colour])
                continue
            perm = next((p for p in free if p.name == name and str(p.id) in taps), None)
            if perm is None:
                # a permanent the competitive mana model leaves out (Chrome Mox): by id when it has one mana ability
                perm = next((p for p in free if p.name == name), None)
                adds = [r for r in (perm.rules or []) if ":" in str(r) and "add" in str(r).split(":", 1)[1].lower()] \
                    if perm is not None else []
                if perm is None or len(adds) != 1:
                    return None
                free.remove(perm)
                out.append(str(perm.id))
                continue
            free.remove(perm)
            opts = taps[str(perm.id)]
            fit = [t for t in opts if any(colour in u.colors for u in t.units)]
            if not fit and colour == "C":
                fit = list(opts)
            if not fit:
                return None
            t = min(fit, key=lambda t: (t.pain, t.index))
            out.append(f"{perm.id}:{t.index}" if len(opts) > 1 else str(perm.id))
        self._sac_entries = set(sac)
        return ",".join(out + sac)

    def _guide_trace(self, ctx: Context, action: dict[str, Any]) -> list | None:
        """The model's payment for a cast that needs a spirit guide in hand: the bridge's auto-pay never exiles one,
        so the cast is paid the model's way or the mana the model counted is not there."""
        if not any(h.name in HAND_GUIDES for h in ctx.view.hand):
            return None
        chosen = str(action.get("choice", ""))
        c = next((c for c in ctx.choices if choice_key(c) == chosen), None)
        if c is None or c.get("action") not in ("cast", "commander") or str(c.get("name")) in HAND_GUIDES:
            return None
        s = self._plan_state(ctx)
        trace: list = []
        if pay(s, card_cost(str(c.get("name")), self.catalogue), trace=trace) is None:
            return None
        return trace if any(n in HAND_GUIDES for n, _c in trace) else None

    def game_stats(self) -> dict[str, Any]:
        d = super().game_stats()
        d["csi"] = {k: (round(v, 1) if isinstance(v, float) else v) for k, v in self.csi_stats.items()}
        m0 = getattr(self, "m0", None)
        if m0 is not None:
            res = getattr(self, "last_result", None) or {}
            me = self.info.name if getattr(self, "info", None) is not None else None
            won = (res.get("winner") == me) if res.get("winner") is not None and me else (False if res else None)
            d["csi"]["m0"] = m0.summary(won)
        return d


MANA_TYPE = {"W": "WHITE", "U": "BLUE", "B": "BLACK", "R": "RED", "G": "GREEN", "C": "COLORLESS"}


def _true_taps(ctx: Context, taps: dict) -> dict:
    """The tap options with Gemstone Caverns making {C} when it has no luck counter (the competitive tap options read
    its rules text, which names any colour)."""
    from dataclasses import replace as dc_replace
    from ..competitive.mana import Unit
    out = dict(taps)
    for p in ctx.view.me.battlefield:
        if str(p.id) in out and any("luck counter on it, instead add" in str(r).lower() for r in (p.rules or [])) \
                and not any("luck" in str(k).lower() and v for k, v in (p.counters or {}).items()):
            out[str(p.id)] = [dc_replace(t, units=[Unit(p.name, frozenset({"C"}))]) for t in out[str(p.id)]]
    return out


def _plan_pays(plan: str, taps: dict, cost) -> bool | None:
    """Whether the taps a mana plan names can pay `cost`'s coloured pips and its generic: None when an entry cannot
    be judged (a card in hand, an unknown source or ability)."""
    colour_of = {v: k for k, v in MANA_TYPE.items()}
    units: list[frozenset] = []
    for entry in (e for e in plan.split(",") if e):
        sid, _, idx = entry.partition(":")
        if sid.isupper():
            if sid not in colour_of:
                return None
            units.append(frozenset({colour_of[sid]}))
            continue
        opts = taps.get(sid)
        if not opts:
            return None
        if idx == "":
            # XMage picks the ability: any colour one of them makes
            best = max(opts, key=lambda o: len(o.units))
            cols = frozenset().union(*(u.colors for o in opts for u in o.units))
            units += [cols] * len(best.units)
            continue
        t = next((o for o in opts if str(o.index) == idx), None)
        if t is None:
            return None
        units += [frozenset(u.colors) for u in t.units]
    pips = sorted(cost.pips, key=len)

    def fit(i: int, used: frozenset) -> bool:
        if i == len(pips):
            return len(units) - len(used) >= cost.generic
        return any(fit(i + 1, used | {j}) for j, u in enumerate(units) if j not in used and u & pips[i])
    return fit(0, frozenset())


def _tap_order(plan: str, taps: dict) -> str:
    """The plan's taps reordered so XMage applies each source's mana where the plan meant it: pool mana, then sources
    that make only colourless (they pay generic), then fixed colours, then sources with a choice of colour, and last
    a source whose chosen ability has a painless colourless twin. XMage pays with that twin by itself while generic
    is still owed, ignoring the ability index (csi-dev40e g25: Underground Sea, Starting Town, Mana Vault for Ad
    Nauseam's {3}{B}{B} - Starting Town made {C}, Mana Vault overpaid the generic, the last {B} went unpaid and the
    cast was cancelled every turn from 4 to 9; Kraum and Tymna failed the same way)."""
    def band(entry: str) -> int:
        sid, _, idx = entry.partition(":")
        opts = taps.get(sid) or []
        if not opts:
            return 0 if sid.isupper() else 1        # pool mana (a colour letter) first; an unknown source keeps band 1
        t = next((o for o in opts if str(o.index) == idx), opts[0])
        colours = set().union(*(u.colors for u in t.units)) if t.units else set()
        if colours <= {"C"} and len(opts) == 1:
            return 1
        if any(o is not t and not o.pain and set().union(*(u.colors for u in o.units)) <= {"C"} for o in opts):
            return 4
        if len(colours - {"C"}) > 1 or len(opts) > 1:
            return 3
        return 2
    entries = [e for e in plan.split(",") if e]
    return ",".join(sorted(entries, key=lambda e: band(e)))   # stable: the plan's order within a band

