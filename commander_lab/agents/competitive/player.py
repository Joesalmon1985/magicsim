"""CompetitivePlayer: CCA-001, the Competitive Commander Agent.

Architecture (brief, section 6): XMage -> seat-visible observation -> legal decision specification -> shared
specialist agents (the 20 generalist specialists, unchanged) + cEDH specialists -> card advisers -> strategic
planner -> deterministic arbiter -> XMage. The generalist code (GCA-001) is imported, not modified.

No LLM, network, neural network or random choice is used: the same request always yields the same decision. All
state the agent keeps is about its own past choices and public information.
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from ...catalogue import Catalogue, fold
from ...decisions import Decision, DecisionRequest
from ...players.base import SeatInfo
from ..generalist.arbiter import arbitrate
from ..generalist.core import AgentConfig, Context, Recommendation, choice_key, classify_request
from ..generalist.player import GeneralistPlayer, _compact, _key, _pattern
from ..generalist.specialists import ALL_SPECIALISTS
from ..generalist.view import build_view
from .mana import ManaPlan, ManaSource, Unit, build_plan, cost_minus, filter_mana_plan, hand_fast_mana_units, parse_cost, plan_if_needed
from .plans import READY, RISKY, Plan, deck_of, evaluate_line, lines_for_deck, load_lines, read_zones
from .combo import cost_of_text, paid, pool, pool_mana_plan, start_payment, store_intent
from .roles import role_of
from .mana import _taps


def pool_total_of(ctx) -> int:
    return sum(pool(ctx).values())


def _taps_cached(ctx, st):
    return _taps(ctx.view, st.mana)
from .specialists import ALL_CEDH_SPECIALISTS, CedhState

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG = ROOT / "configs" / "agents" / "cca-001.toml"
SOURCE = "competitive"


def _names_from_decklist(decklist: list[str]) -> tuple[list[str], list[str]]:
    cards, commanders = [], []
    for line in decklist or []:
        m = re.match(r"^\s*(\d+)\s+(.+?)\s*$", str(line))
        name = m.group(2) if m else str(line)
        if name.endswith("(commander)"):
            name = name[: -len("(commander)")].strip()
            commanders.append(name)
        cards.append(name)
    return cards, commanders


class CompetitivePlayer(GeneralistPlayer):
    kind = "competitive"

    def __init__(self, config: AgentConfig | None = None, catalogue: Catalogue | None = None,
                 config_path: str | Path | None = None, disabled: set[str] | None = None):
        cfg = config or AgentConfig.load(config_path or DEFAULT_CONFIG)
        specialists = list(ALL_SPECIALISTS) + list(ALL_CEDH_SPECIALISTS)
        self.disabled = set(disabled or ()) | {k for k, v in cfg.params.items() if k.startswith("disable_") and v}
        specialists = [s for s in specialists if s.id not in self.disabled and f"disable_{s.id}" not in self.disabled]
        if cfg.params.get("scs_enabled"):   # SCS-001 Staple Card Specialist (commander_lab/agents/staple), default off
            from ..staple import install
            specialists = install(specialists, cfg.params, player=self)
        super().__init__(config=cfg, catalogue=catalogue, specialists=specialists)
        self.lines = load_lines()
        self.deck = ""
        self.deck_cards: list[str] = []
        self.commander_names: list[str] = []
        self.plan: Plan | None = None
        self.stats: dict[str, Any] = {}

    def on_game_start(self, info: SeatInfo) -> None:
        super().on_game_start(info)
        self.deck = deck_of(info.commander)
        self.deck_cards, self.commander_names = _names_from_decklist(info.decklist)
        if not self.commander_names:
            self.commander_names = [c.strip() for c in (info.commander or "").split("+") if c.strip()]
        self.plan = None
        self.stats = {"plan_selected": {}, "plan_attempts": {}, "plan_ready_turns": {}, "counters": 0,
                      "tutor_targets": [], "loops": 0, "holds": 0, "mulligans": 0, "abandoned": 0,
                      "first_ready_turn": None, "first_attempt_turn": None}

    def describe(self) -> dict[str, Any]:
        d = super().describe()
        d.update({"kind": self.kind, "agent": self.config.name, "deck": self.deck or None,
                  "lines": [ln.id for ln in lines_for_deck(self.lines, self.deck)], "llm": False})
        return d

    # -- state ---------------------------------------------------------------------------------------------------------
    def _cedh_state(self, view, floating: dict[str, int] | None = None) -> CedhState:
        zones = read_zones(view, self.deck_cards, self.commander_names)
        identity = self.profile.colors or ""
        mana = build_plan(view, self.catalogue, identity)
        # floating mana counts for the lines: gate run g7 (BlueFarm g02-4565, round 10) paid Grand Abolisher with
        # Mana Vault and Sol Ring, floated B, U, U and five colourless, exactly Demonic Consultation and Thassa's
        # Oracle, and the line read 'develop' (2 mana from untapped sources) and Gamble went for Tainted Pact
        # instead. Pool units are not permanents, so explicit mana plans skip them and the auto-payment spends them.
        # The loops keep ``mana`` without the pool, which they count themselves
        now = ManaPlan(sources=list(mana.sources), life=mana.life, kinnan=mana.kinnan)
        for k, n in sorted((floating or {}).items()):
            if k in "WUBRGC" and n > 0:
                for i in range(int(n)):
                    now.sources.append(ManaSource(id=f"pool:{k}:{i}", name="floating mana",
                                                  options=[[Unit("floating mana", frozenset(k))]], nonland=False,
                                                  one_shot=True))
        deck_lines = lines_for_deck(self.lines, self.deck)
        units, cards = hand_fast_mana_units(view, mana, {p for ln in deck_lines for p in ln.pieces})
        opposing = {p.name for o in view.opponents for p in o.battlefield}
        statuses = [evaluate_line(ln, zones, now, view, self.catalogue, opposing, extra_units=len(units),
                                  hand_cards=cards)
                    for ln in deck_lines]
        risk = self._risk(view)
        tolerance = float(self.config.params.get("combo_risk_tolerance", 0.6))
        protection = [h.name for h in view.hand if role_of(h.name, self.catalogue).adviser in ("counterspell", "silence")]
        for s in statuses:
            if s.stage == READY and s.line.protection and risk > tolerance and not protection:
                s.stage = RISKY
                s.risk = risk
        st = CedhState(deck=self.deck, zones=zones, mana=mana, hand_units=units, hand_mana_cards=cards,
                       statuses=statuses, plan=self.plan, opposing_names=opposing, risk=risk,
                       protection_in_hand=protection, mana_now=now)
        self._update_plan(st, view)
        st.plan = self.plan
        return st

    def _risk(self, view) -> float:
        """Win-window risk from legally observable information: each opponent with cards in hand and untapped
        blue sources (or a free counter's commander condition) may interact; Grand Abolisher, Silence-like effects
        and Voice of Victory on our side remove that on our turn. Never looks at hidden cards."""
        mine = {p.name for p in view.me.battlefield}
        if view.my_turn and mine & {"Grand Abolisher", "Voice of Victory"}:
            return 0.0
        r = 0.0
        for o in view.opponents:
            if o.hand_size <= 0:
                continue
            untapped = [p for p in o.battlefield if not p.tapped and (p.is_land or "mana_production" in p.classes)]
            blue = sum(1 for p in untapped if "U" in "".join(p.rules) or "any color" in " ".join(p.rules).lower())
            commander_out = any(p.is_commander for p in o.battlefield)
            part = 0.15 + 0.1 * min(o.hand_size, 5) / 5 + (0.25 if blue else 0.0) + (0.15 if commander_out else 0.0)
            r = 1 - (1 - r) * (1 - min(part, 0.7))
        return round(r, 3)

    def _update_plan(self, st: CedhState, view) -> None:
        best = st.best
        turn = view.turn
        if best is None:
            return
        if best.stage in (READY, RISKY) and self.stats["first_ready_turn"] is None:
            self.stats["first_ready_turn"] = turn
        if self.plan is None or self.plan.line_id != best.line.id:
            if self.plan is not None and self.plan.status in ("active", "executing"):
                self.plan.status = "abandoned"
                self.stats["abandoned"] += 1
            self.plan = Plan(line_id=best.line.id, stage=best.stage, started_turn=turn,
                             reserved=[p for p in best.line.pieces])
            self.stats["plan_selected"][best.line.id] = self.stats["plan_selected"].get(best.line.id, 0) + 1
        self.plan.stage = best.stage

    # -- decisions -----------------------------------------------------------------------------------------------------
    def decide(self, req: DecisionRequest) -> Decision:
        t0 = time.perf_counter()
        view = build_view(req, self.catalogue)
        # The engine lists the stack top first (a counterspell comes before the spell it targets; observed in every
        # pod of iteration 08). Every specialist, generalist ones included, reads the last item as the top, so CCA
        # flips it here: the stack specialist had been weighing the bottom object and never saw a counter aimed at
        # our spell. (GCA-001 is frozen and keeps the engine order.)
        view.stack = list(reversed(view.stack or []))
        # our exile zone (public), which the frozen GCA view leaves out. The planner, the Breach specialist and the
        # SCS read ``view.my_exile``, which nothing had set: gate run bf-v6 (BlueFarm g01-0d2d, round 10) named
        # Demonic Tutor for Demonic Consultation just after Tainted Pact exiled it, and lost the whole library
        me = next((pl for pl in (req.observation or {}).get("board") or [] if pl.get("is_you")), None)
        view.my_exile = [c for c in ((me or {}).get("exile") or []) if isinstance(c, dict)]  # type: ignore[attr-defined]
        kind = classify_request(req)
        ctx = Context(req=req, view=view, kind=kind, catalogue=self.catalogue, valuer=self.valuer, profile=self.profile,
                      config=self.config, memory=self.memory, seat_name=req.player_name)
        try:
            ctx.cedh = self._cedh_state(view, pool(ctx))  # type: ignore[attr-defined]
        except Exception as e:  # noqa: BLE001 - the generalist layer still plays if the planner breaks
            ctx.cedh = None  # type: ignore[attr-defined]
            self.memory.unsupported[f"cedh_state_error:{type(e).__name__}"] += 1
        if kind == "attackers":
            self._sync_declared(req)
        recs: list[Recommendation] = []
        bulk = len(ctx.choices) > BULK
        for sp in self.specialists:
            if bulk and sp.id == "sequencing":
                continue    # 'first listed' for each of ~33,000 card names; the conservative fallback says the same
            try:
                recs.extend(sp.recommend(ctx))
            except Exception as e:  # noqa: BLE001 - one broken specialist must not lose the game
                self.memory.unsupported[f"specialist_error:{sp.id}:{type(e).__name__}"] += 1
        recs = _prune_bulk(recs)
        weights = dict(self.config.weights)
        for k, v in self.profile.weights.items():
            weights[k] = weights.get(k, 1.0) * v
        verdict = arbitrate(recs, weights, req.legal)
        if verdict.fallback or kind == "unknown":
            self.memory.unsupported[f"{req.action_type}:{kind}:{_pattern(req.message)}"] += 1
        self._remember(ctx, verdict.action)
        self._record(ctx, verdict)
        self.memory.specialist_counts[verdict.lead] += 1
        st: CedhState | None = getattr(ctx, "cedh", None)
        details = {"kind": kind, "lead": verdict.lead, "total": verdict.total,
                   "contributions": verdict.contributions[:6], "rejected": verdict.rejected[:3],
                   "candidates": len({r.key for r in recs})}
        if st is not None:
            details["plan"] = {"line": st.plan.line_id if st.plan else None,
                               "stage": st.plan.stage if st.plan else None,
                               "lines": {s.line.id: s.stage for s in st.statuses if s.stage != "dormant"},
                               "mana": st.mana.total, "risk": st.risk}
            eng = self.stats.get("engine")
            if eng and eng.get("turn") == ctx.view.turn:
                details["plan"]["engine"] = eng
        source = "fallback" if verdict.fallback else SOURCE
        if kind == "priority" and st is not None:
            mp = self._mana_plan(ctx, st, verdict.action)
            if mp:
                verdict.action = dict(verdict.action, mana_plan=mp)
                details["mana_plan"] = mp
            elif "mana_plan" in verdict.action:
                verdict.action = {k: v for k, v in verdict.action.items() if k != "mana_plan"}
            if not mp and self._picker_takes_mana_ability(ctx, verdict.action):
                # the bridge keeps a mana_plan that a payment used up exactly (Gaea's Cradle paying all of Emiel's
                # {3}) and answers the next 'choose ability' prompt with the first ability: gate run g5 (Sisay
                # g02-8381) still tapped Mount Doom for mana on every ping. auto_tap with no plan clears it
                verdict.action = dict(verdict.action, auto_tap=True)
        return Decision(params=verdict.action, source=source, rationale=f"{verdict.lead}: {verdict.reason}"[:600],
                        latency_ms=(time.perf_counter() - t0) * 1000, plan=_compact(details))

    def _mana_plan(self, ctx: Context, st: CedhState, action: dict[str, Any]) -> str | None:
        plan = self._mana_plan_for(ctx, st, action)
        if plan and self._picker_takes_mana_ability(ctx, action):
            return None
        return plan

    @staticmethod
    def _picker_takes_mana_ability(ctx: Context, action: dict[str, Any]) -> bool:
        """With a mana_plan the bridge answers 'Choose spell or ability to play' itself, with the permanent's first
        ability; without one the prompt comes to us. Gate run g4 (Sisay, all five games): every Mount Doom ping
        carried a plan and the bridge chose '{T}, Pay 1 life: Add {B}' - 52 activations, 52 life lost, no damage. A
        land whose first ability makes mana, activated for another ability, goes without a plan (and with auto_tap,
        which clears a plan the bridge still holds)."""
        chosen = str(action.get("choice", ""))
        c = next((c for c in ctx.choices if choice_key(c) == chosen), None)
        if c is None or c.get("action") != "activate":
            return False
        perm = next((p for p in ctx.view.me.battlefield if str(p.id) == str(c.get("id"))), None) \
            or next((p for p in ctx.view.me.battlefield if p.name == c.get("name")), None)
        if perm is None or not perm.is_land:
            return False
        acts = [r for r in (perm.rules or []) if ":" in r and "{" in r.split(":", 1)[0]]
        if len(acts) < 2 or not acts[0].split(":", 1)[1].strip().lower().startswith("add"):
            return False
        texts = [str(t) for t in (c.get("playable_abilities") or [])]
        return not texts or not texts[0].split(":", 1)[-1].strip().lower().startswith("add")

    def _mana_plan_for(self, ctx: Context, st: CedhState, action: dict[str, Any]) -> str | None:
        """A mana_plan for a chosen spell whose cost needs a filter source (mana.filter_mana_plan)."""
        if action.get("mana_plan"):
            return str(action["mana_plan"])     # a specialist's own plan (the Sisay engine's first blink)
        chosen = str(action.get("choice", ""))
        c = next((c for c in ctx.choices if choice_key(c) == chosen), None)
        if c is None:
            return None
        texts = [str(t) for t in (c.get("playable_abilities") or [])]
        commander_cast = c.get("action") == "activate" and len(texts) == 1 and texts[0].lower().startswith("cast ")
        if c.get("action") == "activate" and not commander_cast:
            # an activated ability the floating mana pays in full is paid from the pool by plan (combo.pool_mana_plan)
            if len(texts) == 1 and ":" in texts[0] and not texts[0].split(":", 1)[1].strip().lower().startswith("add"):
                ab_cost = cost_of_text(texts[0])
                pp = pool_mana_plan(ctx, ab_cost)
                if pp or not ab_cost or pool_total_of(ctx):
                    return pp       # floating mana: the bridge pays from the pool first, as before
                if any(t.pain for opts in _taps_cached(ctx, st).values() for t in opts):
                    return plan_if_needed(ctx.view, st.mana, ab_cost, None)
            return None
        if c.get("action") not in ("cast", "commander") and not commander_cast:
            return None
        e = self.catalogue.get(str(c.get("name") or "")) if self.catalogue else None
        cost = (e or {}).get("mana_cost") or str(c.get("mana_cost") or "")
        if not cost:
            return None
        fp = filter_mana_plan(ctx.view, st.mana, cost)
        if fp:
            return fp
        # a full plan, painless sources first, keeping what the best line still needs (mana.explicit_mana_plan)
        name = str(c.get("name") or "")
        reserve = None
        best = st.best
        if best is not None and best.stage in (READY, RISKY) and best.mana_needed:
            line_cost = parse_cost(best.mana_needed)
            reserve = cost_minus(line_cost, parse_cost(cost)) if name in best.line.pieces else line_cost
            if not reserve.total:
                reserve = None
        painful = any(t.pain for opts in _taps_cached(ctx, st).values() for t in opts)
        if reserve is None and not painful:
            return None
        return plan_if_needed(ctx.view, st.mana, cost, reserve)

    def _record(self, ctx: Context, verdict) -> None:
        lead = verdict.lead
        feats = [c.get("features") or {} for c in verdict.contributions]
        s = self.stats
        s["last_turn"] = ctx.view.turn
        self._track_payment(ctx, verdict, feats)
        for f in feats[:1]:     # the leading contribution's planned follow-ups (combo.py intents)
            if isinstance(f.get("combo_intent"), dict):
                store_intent(ctx, f["combo_intent"])
            if f.get("engine"):
                s["engine"] = dict(f["engine"], turn=ctx.view.turn)
                s["engine_actions"] = s.get("engine_actions", 0) + 1
        if ctx.kind == "mulligan" and verdict.action.get("choice") == "yes":
            s["mulligans"] += 1
        if lead == "win_planner":
            line = next((f.get("line") for f in feats if f.get("line")), None)
            if line:
                s["plan_attempts"][line] = s["plan_attempts"].get(line, 0) + 1
                if s["first_attempt_turn"] is None:
                    s["first_attempt_turn"] = ctx.view.turn
                s["last_attempt"] = {"turn": ctx.view.turn, "line": line}
        if ctx.kind == "amount" and "amount" in verdict.action:
            m = re.search(r"\(source: (.+?)\)", ctx.req.message or "")
            if m:   # remember X for the search that follows (an X tutor finds mana value <= X)
                self.memory.__dict__.setdefault("cedh_x", {})[m.group(1).strip()] = (ctx.view.turn,
                                                                                   int(verdict.action["amount"]))
        if lead == "stack":
            s["counters"] += 1
        if lead == "loop":
            s["loops"] += 1
        if lead == "cedh_target" and ctx.kind == "target":
            reason = verdict.reason
            if "tutor target" in reason:
                s["tutor_targets"].append({"turn": ctx.view.turn, "reason": reason[:120]})

    def _track_payment(self, ctx: Context, verdict, feats: list[dict[str, Any]]) -> None:
        """Remember the cost of the spell or ability we just chose, so the colour prompts that follow pay it
        (combo.PaymentSpecialist); count each colour paid."""
        chosen = str(verdict.action.get("choice", ""))
        if verdict.lead == "mana_pay":
            col = next((f.get("colour") for f in feats if f.get("colour")), "")
            paid(ctx, col)
            return
        if ctx.kind == "choose_ability" and "to play:" in (ctx.req.message or "").lower():
            c = next((c for c in ctx.choices if choice_key(c) == chosen), None)
            d = str((c or {}).get("description") or "")
            tail = d.split(":", 1)[1].lower() if ":" in d else ""
            if not tail.strip().startswith("add"):
                start_payment(ctx, cost_of_text(d))
            return
        if ctx.kind == "priority":
            c = next((c for c in ctx.choices if choice_key(c) == chosen), None)
            if c is None:
                return
            if c.get("action") in ("cast", "commander"):
                e = self.catalogue.get(str(c.get("name") or "")) if self.catalogue else None
                start_payment(ctx, (e or {}).get("mana_cost") or str(c.get("mana_cost") or ""))
            elif c.get("action") == "activate":
                texts = [str(t) for t in (c.get("playable_abilities") or [])]
                if len(texts) == 1 and texts[0].lower().startswith("cast "):
                    # a commander cast from the command zone comes as an 'activate' ('Cast Kinnan, Bonder Prodigy');
                    # iteration 04 (Kinnan goldfish g01-5696) failed it twice for want of the cost's colours
                    e = self.catalogue.get(str(c.get("name") or "")) if self.catalogue else None
                    start_payment(ctx, (e or {}).get("mana_cost") or "")
                elif len(texts) == 1:
                    start_payment(ctx, cost_of_text(texts[0]))

    def game_stats(self) -> dict[str, Any]:
        d = super().game_stats()
        d["cedh"] = dict(self.stats)
        d["cedh"]["final_plan"] = None if self.plan is None else {
            "line": self.plan.line_id, "stage": self.plan.stage, "status": self.plan.status,
            "attempts": self.plan.attempts, "history": self.plan.history[-10:]}
        return d


BULK = 400


def _prune_bulk(recs: list[Recommendation]) -> list[Recommendation]:
    """A huge choice list (Demonic Consultation's 'Choose a card name': ~33,000 names) gets one low 'first listed'
    opinion per name from the sequencing specialist; the arbiter then serialises every one (iteration 04 Blue Farm
    g01-587a: 496 ms for that decision). Opinions on choices nobody else scored, beyond the first few, cannot win
    against a real recommendation: only the 20 best of them are kept for arbitration. Small prompts are untouched."""
    if len(recs) <= BULK:
        return recs
    def ch(r):
        return str(r.action.get("choice")) if isinstance(r.action, dict) and len(r.action) == 1 else None
    counts: dict[str, int] = {}
    for r in recs:
        counts[r.specialist] = counts.get(r.specialist, 0) + 1
    bulk = {sp for sp, n in counts.items() if n > BULK}
    named = {ch(r) for r in recs if r.specialist not in bulk}
    keep_bulk = {id(r) for r in sorted((r for r in recs if r.specialist in bulk and ch(r) not in named),
                                       key=lambda r: -r.score)[:20]}
    out = [r for r in recs if r.specialist not in bulk or ch(r) is None or ch(r) in named or id(r) in keep_bulk]
    return out
