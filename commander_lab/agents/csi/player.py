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
import os
import re
import time
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from ...decisions import Decision, DecisionRequest
from ...players.base import SeatInfo
from ..competitive.player import BULK, SOURCE, CompetitivePlayer, _prune_bulk
from ..competitive.combo import pool
from ..competitive.mana import _taps as mana_taps, parse_cost
from ..competitive.specialists import CedhState
from ..generalist.core import AgentConfig, Context, Recommendation, choice_key, classify_request
from ..generalist.player import _pattern
from ..generalist.view import build_view
from . import colour_pay, elsewhere, held_mana, marked, own_draws, pace, refused as not_taken, one_top, silenced, tax_ways, top_card, turbo, vault
from . import coordinator
from . import bound, intent, parts, plan as plans
from . import choice as choices
from .cardfacts import hushes
from .choice import OWN as CHOICE_SEED
from .arbiter import arbitrate_levels, decided_level
from . import blocks, calls, copies, plan_point, plan_point_v2, posture, textswap
from .context import StrategicContext, build_context
from .controller import Controller, add_record
from .knowledge import knowledge
from .planner import Params, Valuer
from .resources import own_haste, token_cards
from .payment import same_payment
from .specialist import CsiSpecialist, _acts_for_choice, _note_payment, _ours_item, _resolving_source, payment_prompt, note_cast_try
from .handcost import ours_only
from .interact import Interaction
from .strategy import choose as choose_strategy
from .decks import new_deck_of
from .turnplan import TurnPlan, answer_stays, committable, land_ahead, library_goes, make_plan, optional_cost, still_wins, next_action, plan_development, prompt_pick, uncounterable
from .state import build_state, fingerprint
from .model import HAND_GUIDES, POOL, SACRIFICE, card_cost, card_types, parse, pay, pile_in, petal_loop, resolve_stack
from . import validate, win_order

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG = ROOT / "configs" / "agents" / "csi-001.toml"
VERSION = "CSI-001"
LOOP_LIGHT_REFRESH = 60     # Kinnan loop steps between full strategic contexts (_csi_context)
SIGNIFICANT = ("priority", "target", "choose_choice", "mulligan", "pile")



def _casts(choice: dict) -> bool:
    """The choice casts a spell. The engine lists a cast that is not from the hand as an ability: harmonize and flashback (tr-r15
    ia-seen-06: Nature's Rhythm, harmonized, was Deafening Silence's one noncreature spell, and mana floated for a second one),
    'Cast <name> with Escape' from under Underworld Breach, and 'Cast <name>' for a commander."""
    return choice.get("action") == "cast" or choice.get("action") == "activate" and any(
        re.match(r"(cast|harmonize|flashback)\b", str(t), re.I) for t in choice.get("playable_abilities") or [])


def _draws(catalogue, name: str) -> bool:
    """Whether resolving the card makes us draw (its rules text says 'draw')."""
    entry = (catalogue.get(name) if catalogue else None) or {}
    return any("draw" in str(r).lower() for r in entry.get("rules") or [])

FORCED_HANDS = "COMMANDER_LAB_FORCED_HANDS"


def forced_mulligan(player: str, hand: list[str]) -> str | None:
    """scripts/mull_try.py's answer for this opening hand, or None: a lab trial that plays a recorded deal again with one
    keep reversed. The file is a list of {player, hand (sorted names), answer}. Unset in every other run."""
    rows = json.loads(Path(os.environ[FORCED_HANDS]).read_text(encoding="utf-8"))
    return next((r["answer"] for r in rows if r["player"] == player and r["hand"] == sorted(hand)), None)


class _Card(dict):
    """A graveyard card that also answers to ``.name``: one adviser of the frozen reference reads it so and lost its whole
    say on every prompt with Underworld Breach about (competitive/specialists.oracle_finishes_before_draw)."""
    __slots__ = ()

    @property
    def name(self) -> str:
        return str(self.get("name") or "")


def _pays_with_pain(plan: str, taps: dict) -> bool:
    """The plan uses a source's painful mana ability where that source has a painless one too."""
    for entry in plan.split(","):
        sid, _, idx = entry.partition(":")
        opts = taps.get(sid) or []
        t = next((t for t in opts if str(t.index) == idx), None)
        if t is not None and t.pain and any(not o.pain for o in opts):
            return True
    return False


# what adds to the mana a source makes: Kinnan, Badgermole Cub, Wild Growth; Nyxbloom Ancient
ADDS_MANA = re.compile(r"whenever (?:you tap an? (?!\{this\})|enchanted \w+ is tapped)[^.]*for mana,[^.]*\badds? |if you tap a \w+ for mana, it produces", re.I)
TRIPLES = re.compile(r"if you tap a permanent for mana, it produces three times", re.I)
PAID_TAP = re.compile(r"^\{[^}T]+\}(?:\{[^}T]+\})*, \{T\}: Add ", re.I)          # a tap for mana that costs mana (Selvala, the Signets)
ABILITY_COST = re.compile(r"^((?:\{[^}]+\}(?:, )?)+): ")

FREE_CAST = re.compile(r"cast spell without paying its mana cost \((.+)\)\?", re.I)


class CsiPlayer(CompetitivePlayer):
    kind = "csi"

    def __init__(self, config: AgentConfig | None = None, catalogue=None, config_path: str | Path | None = None,
                 disabled: set[str] | None = None):
        cfg = config or AgentConfig.load(config_path or DEFAULT_CONFIG)
        super().__init__(config=cfg, catalogue=catalogue, disabled=disabled)
        self._override_params()
        self.csi_params = Params.from_config(self._param)
        self.csi = CsiSpecialist(self._param)
        self.csi.interact = Interaction(self)
        self.posture = posture.Keeper(self)       # how we mean to play: neutral unless weighted or set (posture.py)
        self.points = plan_point_v2.PointsV2() if plan_point.wanted() else None
        self.specialists = list(self.specialists) + [self.csi]
        from .goldfish import install_goldfish_staple
        install_goldfish_staple(self)             # M3: the goldfish configs' staple specialist (interaction off)
        from .metrics import wrap_planners
        wrap_planners()                           # M0 planning-call counters (metrics.py; no behaviour change)

    def _override_params(self) -> None:
        """COMMANDER_LAB_PARAMS ("csi_skips=0,csi_end_step=0"): agent parameters for an A/B run on one build."""
        for part in (os.environ.get("COMMANDER_LAB_PARAMS") or "").split(","):
            key, _, value = part.partition("=")
            if key.strip() and value.strip():
                self.config.params[key.strip()] = float(value)

    def _param(self, key: str, default: float) -> float:
        return float(self.config.params.get(key, default))

    def on_game_start(self, info: SeatInfo) -> None:
        super().on_game_start(info)
        self.deck = new_deck_of(self.commander_names) or self.deck     # the frozen layer reads any Rograkh as RogThras
        self.csi.deck_cards, self.csi.commander_names = self.deck_cards, self.commander_names    # its own list
        self.csi_top: list[str] = []
        self.csi_last: StrategicContext | None = None
        self.csi_valuer: Valuer | None = None
        self.csi_valuer_turn = -1
        self.csi_valuing = ""                     # the posture its values rest on (posture.valuing)
        self.posture.start()
        self.memory.__dict__[CHOICE_SEED] = info.choice_seed
        self.memory.__dict__[choices.SEAT] = info.seat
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
        self.controller = Controller()            # which part acts: winning, developing, interacting (controller.py)
        self.csi_stats["controller"] = self.controller.stats

    def describe(self) -> dict[str, Any]:
        d = super().describe()
        d.update({"kind": self.kind, "csi": VERSION})
        return d

    # -- the shared strategic context ------------------------------------------------------------------------
    def _csi_context(self, ctx: Context) -> StrategicContext | None:
        # the floating mana is part of the state (a context cached across a change of pool saw none floating)
        fp = fingerprint(ctx, ",".join(self.csi_top) + "|" + ",".join(f"{k}{v}" for k, v in sorted(pool(ctx).items()))
                         + posture.valuing(self.memory))
        if self.csi_last is not None and self.csi_last.fingerprint == fp:
            self.csi_stats["cached"] += 1
            return self.csi_last
        if self.csi_last is not None and self.csi_last.state.kit and turbo.revealing(ctx):
            # Ad Nauseam's thirty questions read the state alone (turbo.reveal): no context is built for each
            import dataclasses
            s = build_state(ctx, self.deck_cards, self.commander_names, tuple(self.csi_top), pool(ctx))
            return dataclasses.replace(self.csi_last, state=s, full=False)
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
        if self.csi_valuer is None or self.csi_valuer_turn != ctx.view.turn or self.csi_valuing != posture.valuing(self.memory):
            # a full evaluation at the start of every turn (and the first decision after a mulligan)
            self.csi_valuer, self.csi_valuing = Valuer(self.catalogue, posture.params(self.memory, self.csi_params)), posture.valuing(self.memory)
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
        if "order to put on the top" in (ctx.req.message or "").lower():        # the last one named, or left over, is drawn next
            named = [str(c.get("name")) for c in ctx.choices]
            pick = next((str(c.get("name")) for c in ctx.choices if choice_key(c) == str(action.get("choice", ""))), None)
            if pick:
                under = self.csi_top if self.memory.__dict__.get("csi_ordering") == (ctx.view.turn, len(named) + 1) else []
                self.memory.__dict__["csi_ordering"] = (ctx.view.turn, len(named))
                named.remove(pick)
                self.csi_top = (named if len(named) == 1 else []) + [pick] + under
            return
        src = _resolving_source(ctx)
        k = knowledge(src) if src else None
        kind = k.params.get("kind") if k is not None and k.fx in ("tutor", "fetch") else one_top.puts(ctx, src) if k is None and src else None
        if kind is None and (k is None or k.fx not in ("tutor", "fetch")):
            return
        chosen = str(action.get("choice", ""))
        name = next((str(c.get("name")) for c in ctx.choices if choice_key(c) == chosen), None)
        if not name:
            return
        if kind == "top":
            self.csi_top = [name]                     # the search shuffled the rest; the target is on top
            self.memory.__dict__[one_top.PUT] = (name, getattr(ctx.view.me, "library_size", None))
        else:
            self.csi_top = []                         # any other search shuffles the library
            self.memory.__dict__.pop(one_top.PUT, None)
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

    @property
    def wants_shown_hands(self) -> bool:
        """The seat reads the public log for the cards that searches showed (public_log.py); without opponents to answer there is no use for it."""
        return not self.goldfish

    # -- server-side skips (I-047, skips.py) ---------------------------------------------------------------------
    def on_prompt(self, req: DecisionRequest) -> None:
        """Every prompt the seat receives, the ones the deterministic layer answers included."""
        from .skips import note_prompt
        from .specialist import note_plays
        self.m0.stats["callbacks"] = self.m0.stats.get("callbacks", 0) + 1
        note_prompt(self.memory, req)
        note_plays(self.memory, req)
        silenced.note(self.memory, req, self.catalogue)
        marked.note(self.memory, req)
        elsewhere.note(self.memory, req, self.deck_cards or ())
        top_card.note(self.memory, req)
        held_mana.note(self.memory, req, self.catalogue)
        if not self.goldfish:
            self.csi.interact.count_casts(req)

    def on_engine(self, *, convoke: bool = False) -> None:
        """What this engine build can do beyond the common ground (seat.py asks once a game)."""
        self.memory.__dict__["csi_convoke"] = convoke

    def skip_for(self, req: DecisionRequest):
        """The skip that carries this decided pass (skips.choose), or None: a plain pass."""
        if not self._param("csi_skips", 1.0):
            return None
        from .skips import choose
        plan = self.turn_plan
        return choose(req, memory=self.memory, goldfish=self.goldfish,
                      plan_live=plan is not None and plan.turn == req.turn,
                      end_step=bool(self._param("csi_end_step", 1.0)), offer=bool(self._param("csi_skip_offer", 1.0)))

    def on_skip(self, req: DecisionRequest, skip) -> None:
        st = self.m0.stats.setdefault("skips", {"total": 0, "by_rule": {}, "by_mode": {}, "run_objects": 0})
        st["total"] += 1
        st["by_rule"][skip.rule] = st["by_rule"].get(skip.rule, 0) + 1
        st["by_mode"][skip.mode] = st["by_mode"].get(skip.mode, 0) + 1
        st["run_objects"] += skip.run

    def _loop_wait(self, ctx: Context) -> tuple[Recommendation | None, str]:
        """I-047, the planning gate: our committed loop is waiting for its own step. The loop's executor led our last
        priority decision of this turn and only its own objects are on the stack (goldfish: also Finale of Devastation
        resolved, the walk to combat): its answer is a pass whatever the strategic context says (level 1), so that
        context, its win searches and the other specialists are not built for it. The executor itself decides, on the
        same card-model state; when it does not say pass, the decision takes the full path."""
        lead = self.memory.__dict__.get("csi_loop_lead")
        view = ctx.view
        if not lead or lead[0] != view.turn or not view.my_turn or not self.model_enabled or self.turn_plan is not None \
                or not self._param("csi_loop_wait", 1.0):
            return None, ""
        from .specialist import _ours_item
        ours = bool(view.stack) and all(_ours_item(ctx, it) for it in view.stack)
        finale = self.goldfish and lead[1] == "kinnan" and \
            bool((self.memory.__dict__.get("csi_kinnan") or {}).get("finale_cast"))
        if not ours and not finale:
            return None, ""
        step = {"kinnan": self.csi._kinnan_step, "station": self.csi._station_step, "mill": self.csi._mill_step}[lead[1]]
        recs = [r for r in step(ctx, self._plan_state(ctx)) if r.score > 0]
        if len(recs) != 1 or recs[0].action.get("choice") != "no":
            return None, ""
        self.m0.stats["loop_waits"] = self.m0.stats.get("loop_waits", 0) + 1
        return recs[0], "loop wait: no strategic planning"

    def _remember(self, ctx: Context, action: dict[str, Any]) -> None:
        super()._remember(ctx, action)
        colour_pay.sent(ctx, action)
        colour_pay.named_type(ctx, action)

    def decide(self, req: DecisionRequest) -> Decision:
        t0 = time.perf_counter()
        req = ours_only(req)
        view = textswap.as_read(build_view(req, self.catalogue), self.catalogue)
        view.stack = list(reversed(view.stack or []))
        me = next((pl for pl in (req.observation or {}).get("board") or [] if pl.get("is_you")), None)
        view.me.graveyard = [_Card(c) if isinstance(c, dict) else c for c in view.me.graveyard or []]
        view.my_exile = [c for c in ((me or {}).get("exile") or []) if isinstance(c, dict)]  # type: ignore[attr-defined]
        kind = classify_request(req)
        if kind == "mulligan" and os.environ.get(FORCED_HANDS):
            forced = forced_mulligan(req.player_name, [h.name for h in view.hand])
            if forced is not None:
                return Decision(params={"choice": forced}, source=SOURCE, latency_ms=(time.perf_counter() - t0) * 1000,
                                rationale=f"mulligan trial: answer '{forced}' set by {FORCED_HANDS}")
        copies.put_right(view, req, self.catalogue)
        copies.arrivals(self.memory, view, req)
        own_haste(view)
        token_cards(view)
        ctx = Context(req=req, view=view, kind=kind, catalogue=self.catalogue, valuer=self.valuer,
                      profile=posture.profile(self.memory, self.profile, self.config), config=self.config, memory=self.memory, seat_name=req.player_name)
        ctx.csi_deck = (self.deck_cards, self.commander_names)  # type: ignore[attr-defined]
        ctx.csi_interact = self.csi.interact  # type: ignore[attr-defined]
        try:
            ctx.cedh = self._cedh_state(view, pool(ctx))  # type: ignore[attr-defined]
            if ctx.cedh is not None:
                ctx.cedh.zones.library_assumed -= elsewhere.away(ctx)
                from .win_search import command_zone
                ctx.cedh.zones.command &= command_zone(ctx, self.commander_names)       # read_zones takes every commander not in play to be there
        except Exception as e:  # noqa: BLE001
            ctx.cedh = None  # type: ignore[attr-defined]
            self.memory.unsupported[f"cedh_state_error:{type(e).__name__}"] += 1
        m0 = getattr(self, "m0", None)
        if m0 is not None:
            m0.begin(self.memory.unsupported, self.csi_stats["turn_plans"], self.turn_plan is not None)
        csi = None
        if kind == "priority":
            self.memory.__dict__.pop("csi_defend", None)   # set afresh by the plan monitor for this decision only
        coordinator.begin(ctx, self.turn_plan)        # M4: the live (objective, step), nothing handled yet
        self._own_turn_counts(view)
        view.hushed = silenced.held(self.memory, view)      # type: ignore[attr-defined]
        self._count_free_cast(ctx)
        self._count_commanders(ctx)                   # before a committed win or set-up answers and nothing else is asked
        self._intent(intent.sweep, ctx)
        meant = self._intent(intent.recall, ctx)      # what the object that asks was cast for
        pace.note(ctx)
        early = kind == "priority" and self._intent(self.posture.before_a_win, ctx)
        won = self._committed_win(ctx, kind, m0, t0)
        if won is not None:
            return won
        unlisted = bool(getattr(self, "_unlisted_at", None)) and self._unlisted_at == self._position(req)
        self._unlisted_at = None
        if kind == "priority" and self._empty_win(req) and not self._petal_waits(req) and not unlisted:
            return Decision(params={"choice": "no"}, source=SOURCE, latency_ms=(time.perf_counter() - t0) * 1000,
                            rationale="pass: engine lists no playable spells, lands or abilities, and no win is on the board")
        plan_rec, plan_event = self._plan_execute(ctx, kind)
        if kind == "priority" and plan_rec is None and not plan_event:
            plan_rec, plan_event = self._loop_wait(ctx)
        if kind == "priority" and plan_rec is None and "csi_defend" not in self.memory.__dict__:
            self.csi.interact.loop_defence(ctx)
        if self.csi_valuer is not None:
            self.csi_valuer.start_decision()
            if self.csi_valuer.holding:
                self.csi_valuer.holding, self.csi_last = False, None
        point = plan_rec is None and (self._intent(self.posture.look, ctx, self.points is not None) or early)
        free_cast = kind == "ask" and ("without paying" in (req.message or "") or
                                       (req.message or "").lower().startswith(("bargain", "discard land", "reveal the top card", "put ",
                                                                               "pay {4} to untap mana vault", vault.QUESTION)))
        # an opposing tax prompt ('Pay {2} to prevent this effect?'): what the card model plans is asked too (tax_ways.py)
        free_cast = free_cast or (kind == "ask" and (req.message or "").lower().startswith("pay {"))
        if plan_rec is None and self.model_enabled and (kind in SIGNIFICANT or free_cast) and kind != "mulligan" \
                and len(ctx.choices) <= BULK:
            try:
                csi = self._csi_context(ctx)
            except Exception as e:  # noqa: BLE001 - the reference layer still plays if CSI breaks
                self.csi_stats["errors"] += 1
                self.memory.unsupported[f"csi_error:{type(e).__name__}:{str(e)[:60]}"] += 1
        csi = (csi and self._intent(self._paced, ctx, csi)) or csi
        ctx.csi = csi  # type: ignore[attr-defined]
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
                and csi.base.win_now.won and self.turn_plans_enabled and not (csi.base.win_now.acts and self.csi.loop_first(ctx, csi.state)):
            # a planning point with a verified win this turn: commit to it as the turn plan. A loop under way that still wins goes on
            # (specialist.loop_first), unless the win found needs nothing more of us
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
        blocks.only_blockers(ctx)
        silent = self.csi.interact.replaces()
        for sp in ([] if plan_rec is not None else [x for x in self.specialists if x.id not in silent]):
            if bulk and sp.id in ("sequencing", "csi") and kind not in ("attackers", "attack_target"):
                if sp.id == "csi":  # a card name among 33,000: looked up, not ranked
                    recs.extend(sp.name_card(ctx))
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
            from .goldfish import goldfish_channel_vetoes
            recs = recs + goldfish_channel_vetoes(self, ctx, recs, kind)
        if plan_rec is None:
            from . import ability_named, asked_by, convoke, last_turn, own_pieces, pact, searching, waiting
            from .combat import empty_library
            from .card_use import card_use_vetoes       # Rain of Filth, channel lands (card_use.py); Pact, evoke (interact)
            wrong = {id(r) for r in self.csi.interact.misread(ctx, recs) + ability_named.misread(self, ctx, recs) + asked_by.misread(ctx, recs) + convoke.misread(ctx, recs)
                     + coordinator.void_reserves(self, ctx, recs) + pact.misread(ctx, recs) + tax_ways.unheld(ctx, recs) + searching.misread(ctx, recs)
                     + last_turn.misread(ctx, recs)}
            recs = ([r for r in recs if id(r) not in wrong] if wrong else recs) + convoke.answer(ctx)
            recs = recs + card_use_vetoes(self, ctx, recs, kind)
            recs = recs + asked_by.no_harm(self, ctx, recs, kind)     # an optional target of harm is none of ours
            recs = recs + empty_library(self.csi, ctx)          # no deck draws itself out (combat.py)
            recs = recs + own_pieces.guard(self, ctx, kind)     # no card of a win of ours that is near pays for something smaller
            recs = recs + tax_ways.held_back(self, ctx)
            if pace.still(ctx) is not None:                      # a win waits for its shield, or for the others to be low
                kept = self._intent(pace.guard, self, ctx) or []
                recs = pace.silent(recs, kept) + kept
            recs = recs + waiting.guard(self, ctx, kind)        # mana waits for the card our own draw or search on the stack brings
            recs = recs + self.csi.interact.hold_back(ctx, recs, kind) + own_draws.before_draw(self, ctx, csi) + self.csi.interact.shield_found(ctx, csi, recs)
        recs = not_taken.left_out(ctx, recs)
        weights = dict(self.config.weights)
        for k, v in self.profile.weights.items():
            weights[k] = weights.get(k, 1.0) * v
        refused: list[dict[str, str]] = []
        if plan_rec is None:                                # an action without a purpose, or one that can do nothing, is not sent
            try:
                recs, refused = validate.settle(self, ctx, recs, weights, req.legal)
            except Exception as e:  # noqa: BLE001 - without the check the arbiter's action stands
                self.memory.unsupported[f"validate_error:{type(e).__name__}"] += 1
        if meant is not None and plan_rec is None:
            recs = recs + (self._intent(intent.answers, self, ctx, recs) or [])
            recs = recs + (self._intent(bound.hold, self, ctx, meant, recs, weights, req.legal) or [])
            recs = recs + (self._intent(bound.own, self, ctx, meant, recs, weights, req.legal) or [])
        if kind == "priority" and plan_rec is None and parts.on(plans.OWNER):
            recs = self._intent(self._turn_owner, ctx, recs, weights) or recs
        if plan_rec is None:
            called = self._intent(calls.settle, self, ctx, recs, weights, req.legal) or recs      # the seat's strategy, where a policy asks for it
            if called is not recs:
                recs, more = self._intent(validate.again, self, ctx, called, weights, req.legal) or (called, [])
                refused = refused + more
        verdict, choice = self.controller.choose(ctx, recs, weights, req.legal, held=plan_rec is not None)
        choices.not_played(ctx, recs, str(verdict.action.get("choice")))        # the record names what was played
        if kind == "priority" and csi is not None and plan_rec is None and self.turn_plan is None and self.turn_plans_enabled:
            plan_event = "; ".join(x for x in (plan_event, self._plan_found(ctx, csi, verdict.action)) if x)
        if choice is not None:
            clock = self.csi.interact.read_clock(ctx)       # beside the decision: nothing reads it yet
            if clock:
                choice["clock"] = clock
        if verdict.fallback or kind == "unknown":
            self.memory.unsupported[f"{req.action_type}:{kind}:{_pattern(req.message)}"] += 1
        try:
            coordinator.finish(ctx, verdict, plan_rec)  # M4: prompts of a live step by handler; unexpected_prompt
        except Exception as e:  # noqa: BLE001 - instrumentation never changes the decision
            self.memory.unsupported[f"coordinator_error:{type(e).__name__}"] += 1
        if self.goldfish and m0 is not None:
            from .goldfish import audit as goldfish_audit
            m0.goldfish_stats()
            try:
                for what, detail in goldfish_audit(self, ctx, recs, verdict, plan_rec):
                    m0.goldfish_breach(what, detail, view.turn)      # M3: the last-line assertion (target all 0)
            except Exception as e:  # noqa: BLE001
                self.memory.unsupported[f"goldfish_audit_error:{type(e).__name__}"] += 1
        self._remember(ctx, verdict.action)
        not_taken.note(ctx, verdict.action)
        if kind == "target":
            from .optional_pay import note_pick
            note_pick(ctx, verdict.action)              # the card Transmute Artifact fetches (its {X} prompt)
        if kind == "priority":
            lead = next((k for k, words in (("kinnan", "Kinnan loop"), ("station", "Station loop"), ("mill", "mill loop"))
                         if verdict.lead == "csi" and words in str(verdict.reason)[:40]), None)
            self.memory.__dict__["csi_loop_lead"] = (view.turn, lead) if lead else None
            self.csi.interact.note_answer(ctx, verdict)
            made = self._intent(intent.note_verdict, ctx, verdict, self)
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
            if ch is not None and _casts(ch):
                # every spell of ours cast this turn: a floor for storm (rogthras.py: Chatterstorm's copies)
                self._count_cast(ctx, str(ch.get("name")))
                ctx.csi_cast_counted = 1  # type: ignore[attr-defined]   (it is not yet cast where it is paid: unpayable.casts_now)
        elif kind == "ask" and verdict.action.get("choice") == "yes" and (free := FREE_CAST.match(ctx.req.message or "")):
            self.memory.__dict__["csi_free_cast"] = (view.turn, view.active_player, free[1])
        self._record(ctx, verdict)
        self.memory.specialist_counts[verdict.lead] += 1
        level = decided_level(verdict)
        self.csi_stats["levels"][str(level)] = self.csi_stats["levels"].get(str(level), 0) + 1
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
        if refused:
            details["refused"] = refused                    # validate.py: what was not sent, and why
        heard = self._intent(intent.heard, ctx, verdict, meant) or []
        if heard or kind == "priority" and made is not None:
            details["intent"] = heard + ([dict(made.record(), made=True)] if kind == "priority" and made is not None else [])
        cush = self.memory.__dict__.pop("cushion_record", None)
        if cush:
            # the mana cushion (csi/cushion.py): target, amounts reached, why it stopped
            details["cushion"] = cush
        dig = self.memory.__dict__.pop("kinnan_dig_record", None)
        if dig:
            # Kinnan's draw-the-deck dig (specialist._kinnan_dig): draws, library left, why it stopped
            details["kinnan_dig"] = dig
        ul = self.memory.__dict__.pop("untap_loop_record", None)
        if ul:
            # M2: the untap_loop offer an executor read this decision, the finisher's requirement and the verdict
            details["untap_loop"] = ul
        if getattr(ctx, "csi_win_event", None):
            details["committed_win"] = {"event": ctx.csi_win_event}  # type: ignore[attr-defined]
        if plan_event or self.turn_plan is not None:
            details["turn_plan"] = dict(self.turn_plan.record() if self.turn_plan else {}, event=plan_event)
        if held := self._intent(plans.note, self):
            details["plan_record"] = held
        if getattr(ctx, "csi_worth_planner", None):
            details["card_worth"] = ctx.csi_worth_planner.note()  # type: ignore[attr-defined]   (card_worth.py: its draws, and whether the bound cut them)
        if getattr(ctx, "csi_owner", None):
            details["turn_owner"] = ctx.csi_owner  # type: ignore[attr-defined]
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
        if not self.posture.now.neutral:
            details["posture"] = self.posture.now.record()
        if (paced := self._intent(pace.record, ctx)) is not None:
            details["pace"] = paced
        if (taxes := tax_ways.record(ctx)) is not None:
            details["taxes"] = taxes
        if asked := choices.said(self.memory):
            details["choices"] = asked                          # the strategy calls of this decision (choice.py); none under baseline
        if point and self.points is not None:
            self._intent(self.points.take, self, ctx, recs, weights, verdict, plan_rec is not None)
        source = "fallback" if verdict.fallback else SOURCE
        if kind == "priority" and st is not None:
            mp = self._mana_plan(ctx, st, verdict.action)
            if getattr(ctx, "csi_paid", None) is not None:
                details["pay"] = ctx.csi_paid.record()              # what this payment keeps and gives up (ledger.py)
            if mp:
                from . import sisay_dev
                from .payment import name_filters
                mp = name_filters(view, mp)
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
            if not mp:
                from . import convoke
                helped = convoke.cast_plan(ctx, verdict.action, counted=True)
                if helped:
                    verdict.action = {k: v for k, v in dict(verdict.action, mana_plan=helped[0]).items() if k != "auto_tap"}
                    details["mana_plan"], details["convoke"] = helped
            else:
                self.memory.__dict__.pop("csi_convoke_x", None)     # another payment: its X is not ours
            if "Rograkh, Son of Rohgahh" in (self.commander_names or ()):
                # RogThras X tutors (F-079): an explicit payment and the X it pays, so the engine cannot roll back
                from .rogthras import guard_x_cast
                gx = guard_x_cast(ctx, verdict.action)
                if gx:
                    verdict.action = {k: v for k, v in dict(verdict.action, mana_plan=gx[0]).items() if k != "auto_tap"}
                    details["mana_plan"] = gx[0]
                    details["rog_lines"] = dict(details.get("rog_lines") or {}, x_cast=gx[1])
        if kind == "priority":
            again = self._retry_payment(ctx, verdict.action)
            if again is not None:
                verdict.action = again
                details["mana_plan"] = again.get("mana_plan") or "retry: auto"
            self._clear_old_plan(verdict)
            note_cast_try(ctx, verdict.action)          # specialist._rollback_guard reads it at the next decision
            coordinator.win_answer_sent(self.memory, verdict.action)
        validate.note_sent(ctx, verdict.action)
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
        plan_json = add_record(plan_json[:24000], choice)
        return Decision(params=verdict.action, source=source, rationale=f"{tag}{verdict.lead}: {verdict.reason}"[:600],
                        latency_ms=(time.perf_counter() - t0) * 1000,
                        plan=plan_json)

    # -- the committed win (coordinator.win_step, win_search.py, win_exec.py) --------------------------------------------
    @property
    def win_exec_on(self) -> bool:
        """The executor runs for a deck whose list holds an engine and a finisher it knows (csi_win_exec turns it off)."""
        if getattr(self, "_win_exec", None) is None:
            from .win_search import deck_can
            self._win_exec = bool(self._param("csi_win_exec", 1.0)) and (deck_can(self.deck_cards, self.catalogue) or coordinator.enters_deck(self))
        return self._win_exec

    def _executes(self, req: DecisionRequest) -> bool:
        """The executor runs at this prompt: by the decklist, or by what we control now, borrowed permanents included (tr-r14
        ia-fresh-04: RogThras held another player's Kinnan and Basalt Monolith beside its own Thrasios, and no search was asked).
        A win begun this turn is seen through although its engine has left."""
        if self.win_exec_on:
            return True
        if not self._param("csi_win_exec", 1.0) or self.catalogue is None:
            return False
        plan = self.memory.__dict__.get(coordinator.WIN)
        if plan is not None and plan.turn == req.turn:
            return True
        from .win_search import board_can
        me = next((p for p in (req.observation or {}).get("board") or [] if p.get("is_you")), None) or {}
        return board_can([str(c.get("name")) for c in me.get("battlefield") or []], self.deck_cards, self.catalogue)

    def wants_empty(self, req: DecisionRequest) -> bool:
        """Whether priority with nothing listed is ours all the same (seat.py passes it otherwise)."""
        return self._empty_win(req) or self._unlisted(req)

    @staticmethod
    def _position(req: DecisionRequest) -> tuple:
        me = next((p for p in (req.observation or {}).get("board") or [] if p.get("is_you")), None) or {}
        return (req.turn, tuple(sorted((str(c.get("id")), bool(c.get("tapped"))) for c in me.get("battlefield") or [])),
                tuple(sorted(str(c.get("id")) for c in me.get("hand") or [])), tuple(sorted((me.get("mana_pool") or {}).items())))

    def _unlisted(self, req: DecisionRequest) -> bool:
        """Our main phase, an empty stack and nothing listed, but something of ours is payable once a source is tapped beside a
        permanent that adds to it: the engine lists a spell only when it finds the mana, and it does not count what Kinnan adds
        (tr-r10f seen-10: Spellseeker's {U}{U} for Snap, and the turn was passed with the win in hand), nor what a tap makes that costs
        mana itself (tr-v9 ia-fresh-13 s1 row 185: Selvala's {G}, {T}, and Sisay's search of a win under way). A position is asked once."""
        if req.action_type != "GAME_SELECT" or req.legal.choices or req.legal.combat_phase is not None or \
                req.active_player != req.player_name or "MAIN" not in str(req.step or "").upper():
            return False
        me = next((p for p in (req.observation or {}).get("board") or [] if p.get("is_you")), None) or {}
        text = [str(r) for c in me.get("battlefield") or [] for r in c.get("rules") or []]
        if not any(ADDS_MANA.search(r) or PAID_TAP.match(r) for r in text):
            return False
        key = self._position(req)
        asked = self.memory.__dict__.setdefault("csi_unlisted", {})
        if asked.get("turn") != req.turn:
            asked.clear()
            asked["turn"], asked["keys"] = req.turn, set()
        if key in asked["keys"]:
            return False
        view = textswap.as_read(build_view(req, self.catalogue), self.catalogue)
        if not view.my_turn or not view.is_main_phase or view.stack:
            return False
        from . import resources
        copies.put_right(view, req, self.catalogue)
        own_haste(view)
        token_cards(view)
        ctx = SimpleNamespace(view=view, catalogue=self.catalogue, req=req, cedh=None)
        full = [s for s in resources.read(ctx) if s.units]
        thrice = any(TRIPLES.search(r) for r in text)
        plain = []
        for s in full:
            if s.cost.total:
                continue
            units = s.units[:len(s.units) - s.plus] if s.plus else s.units
            plain.append(replace(s, extra=False, plus=0, units=units[:max(1, len(units) // 3)] if thrice else units))
        have = resources.floating(ctx)
        for cost, how in self._own_costs(me, view):
            try:
                if resources.pay(cost, full, have, **how) is not None and resources.pay(cost, plain, have, **how) is None:
                    asked["keys"].add(key)
                    self._unlisted_at = key
                    return True
            except (KeyError, ValueError):
                continue                    # a cost the payer does not read
        return False

    def _own_costs(self, me: dict[str, Any], view: Any) -> list[tuple[str, dict[str, Any]]]:
        """(mana cost, how the payer is asked) of the cards in hand, the commanders not in play and our permanents' abilities."""
        out: list[tuple[str, dict[str, Any]]] = []
        def spell(name, cost):
            legend = "Legendary" in ((self.catalogue.get(name) or {}).get("supertypes") or [])
            if cost:
                out.append((cost, {"legendary": legend}))
        for c in me.get("hand") or []:
            spell(str(c.get("name")), str(c.get("mana_cost") or ""))
        out_there = {p.name for p in view.me.battlefield} | {str(c.get("name")) for z in ("graveyard", "exile") for c in me.get(z) or []}
        for name in sorted(set(self.commander_names or []) - out_there):
            spell(name, str((self.catalogue.get(name) or {}).get("mana_cost") or ""))
        for p in view.me.battlefield:
            for r in p.rules or []:
                m = ABILITY_COST.match(str(r))
                if m and not (p.tapped and "{T}" in m.group(1)) and not str(r)[m.end():].strip().lower().startswith("add "):
                    mana = m.group(1).replace("{T}", "").replace(",", "").replace(" ", "")
                    if mana:
                        out.append((mana, {"creature_ability": p.is_creature, "exclude": (str(p.id),)}))
        return list({(c, str(sorted(h.items()))): (c, h) for c, h in out}.values())

    def _empty_win(self, req: DecisionRequest) -> bool:
        """Priority with nothing listed is ours all the same when the board may win by floating mana first: the engine lists
        an ability only when it finds the mana for it, and misses what Kinnan or a further untap adds (Gleaming Splendor
        beside two Treasures). Asked of a deck with a blink engine, its outlet in play or its win under way."""
        if req.action_type != "GAME_SELECT" or req.legal.choices or req.legal.combat_phase is not None:
            return False
        if self._petal_waits(req):
            return True
        if not self._executes(req):
            return False
        if coordinator.enters_deck(self):
            from .enters_exec import wants
            return wants(self, req)
        if self.memory.__dict__.get(coordinator.WIN) is not None and req.active_player == req.player_name:
            return True                     # a committed plan of any deck: its next step may float what the engine does not count
        from . import win_loops
        if not win_loops.deck_can(self.deck_cards, self.catalogue):
            return False
        if self.memory.__dict__.get(coordinator.WIN) is not None:
            return True
        me = next((p for p in (req.observation or {}).get("board") or [] if p.get("is_you")), None) or {}
        return any("outlet" in win_loops.roles(self.catalogue.get(str(c.get("name")))) for c in me.get("battlefield") or [])

    def _petal_waits(self, req: DecisionRequest) -> bool:
        """The Lotus Petal loop runs this turn and an untapped Petal is in play: its mana is the next step, and a mana source is
        never listed (bench bp03)."""
        mem = self.memory.__dict__.get("csi_petal") or {}
        if not mem or mem.get("turn") != req.turn:
            return False
        me = next((p for p in (req.observation or {}).get("board") or [] if p.get("is_you")), None) or {}
        return any(c.get("name") == "Lotus Petal" and not c.get("tapped") for c in me.get("battlefield") or [])

    def _committed_win(self, ctx: Context, kind: str, m0: Any, t0: float) -> Decision | None:
        """A verified win this turn holds every decision it raises: no adviser, plan or strategic context is consulted.
        None when none is committed, or the decision is not the plan's (an opponent acts, an unknown prompt)."""
        ctx.csi_executor = self._executes(ctx.req)  # type: ignore[attr-defined]
        if not ctx.csi_executor or ctx.req.action_type == "GAME_PLAY_MANA":
            return None
        try:
            action, why, record = coordinator.win_step(self, ctx, kind)
            if action is not None and kind == "target" and "committed set-up" in why:
                action, why = coordinator.free_target(self, ctx, action, why)
        except Exception as e:  # noqa: BLE001 - the ordinary pilot still plays if the executor breaks
            self.memory.unsupported[f"win_exec_error:{type(e).__name__}:{str(e)[:80]}"] += 1
            self.memory.__dict__[coordinator.WIN] = None
            return None
        if action is None:
            if why:
                ctx.csi_win_event = why  # type: ignore[attr-defined]
            return None
        if "committed set-up" in why and self._win_goes_on(ctx, kind):
            self.memory.__dict__[coordinator.WIN] = None
            ctx.csi_win_event = f"no set-up: {self.turn_plan.objective} still wins this turn"  # type: ignore[attr-defined]
            return None
        if kind == "priority" and parts.on(plans.RANK) and (record or {}).get("rank") == plans.SETUP:
            answer = self._intent(self._answer_first, ctx, action, why)
            if answer:
                ctx.csi_win_event = coordinator.give_way(ctx, coordinator.win_plan(self.memory), answer)  # type: ignore[attr-defined]
                return None
        if self.turn_plan is not None:
            self.turn_plan = None                       # one plan holds the turn
        if kind == "priority":
            self.memory.__dict__["csi_loop_lead"] = None
            if action.get("mana_plan") or action.get("auto_tap"):
                self.memory.__dict__["csi_plan_held"] = bool(action.get("mana_plan"))
            self._intent(intent.note, ctx, action, why, "csi", 1)
            ch = next((c for c in ctx.choices if choice_key(c) == str(action.get("choice"))), None)
            if ch is not None and _casts(ch):
                self._count_cast(ctx, str(ch.get("name")))
                ctx.csi_cast_counted = 1  # type: ignore[attr-defined]   (it is not yet cast where it is paid: unpayable.casts_now)
            if ch is not None and ch.get("action") == "cast":
                wc = self.memory.__dict__.get("csi_win_casts")
                if not wc or wc[0] != ctx.view.turn:
                    wc = self.memory.__dict__["csi_win_casts"] = (ctx.view.turn, set())
                wc[1].add(str(ch.get("name")))
        self._remember(ctx, action)
        if self.points is not None:
            self._intent(self.points.began, self, ctx, action, why)
        self.csi_stats["win_exec"] = self.memory.__dict__.get("csi_win_stats") or {}
        self.csi_stats["win_exec_prompts"] = self.memory.__dict__.get("csi_win_prompts") or {}
        self.csi_stats["levels"]["1"] = self.csi_stats["levels"].get("1", 0) + 1
        details = {"kind": kind, "lead": "csi", "level": 1, "committed_win": record}
        if held := self._intent(plans.note, self):
            details["plan_record"] = held
        if asked := choices.said(self.memory):
            details["choices"] = asked
        if m0 is not None:
            rec = m0.end(mem=self.memory.__dict__, unsupported=self.memory.unsupported,
                         turn_plans=self.csi_stats["turn_plans"], turn=ctx.view.turn, my_turn=ctx.view.my_turn, kind=kind,
                         message=ctx.req.message or "", model_win=True, life=ctx.view.me.life,
                         library=ctx.view.me.library_size)
            if rec:
                details["m0"] = rec
        from . import convoke
        if convoke.named(action.get("mana_plan")):
            action = dict(action, mana_plan=convoke.fed(ctx, str(action["mana_plan"])))
        return Decision(params=action, source=SOURCE, rationale=(("[set-up] " if "committed set-up" in why else "[win] ") + why)[:600],
                        latency_ms=(time.perf_counter() - t0) * 1000,
                        plan=add_record(json.dumps(details, separators=(",", ":"), default=str)[:24000],
                                        self.controller.committed(action, why)))

    def _answer_first(self, ctx: Context, action: dict[str, Any], why: str) -> str:
        """The set-up has ``action`` for this priority decision. The reason to answer first, where the interaction part has something at level 1 or 2
        for it (an opponent's win, the protection of our game) that its own vetoes leave standing; "" otherwise. The answer itself is chosen by the
        ordinary decision, which weighs all there is."""
        if self.goldfish or ctx.view.stack:
            return ""
        mem = ctx.memory.__dict__
        notes = {k: mem[k] for k in intent.NOTES if k in mem}
        ctx.csi, ctx.csi_model_enabled, ctx.csi_reserved = None, self.model_enabled, set()
        ctx.csi_valuer = self.csi_valuer
        ctx.csi_strategy = choose_strategy(ctx.view, ctx.kind, None, ctx.choices, self.catalogue, self.strategy_weights())
        part = self.csi.interact
        step = self.csi.rec(action, 1000.0, why, csi_level=3)
        recs = [step] + part.protect_win(ctx) + part.stop_win(ctx)
        recs += part.hold_back(ctx, recs, ctx.kind)
        best = arbitrate_levels(recs, {}, ctx.req.legal)
        first = best.contributions[0] if best.contributions else {}
        chosen = str(best.action.get("choice"))
        if decided_level(best) <= plans.YIELDS_TO and (first.get("features") or {}).get("part") == "interact" \
                and any(str(choice_key(c)) == chosen for c in ctx.choices):
            return str(first.get("reason") or "")
        for k in intent.NOTES:                     # nothing is answered: what the question left behind is no intent
            if k in notes:
                mem[k] = notes[k]
            else:
                mem.pop(k, None)
        return ""

    def _turn_owner(self, ctx: Context, recs: list[Recommendation], weights: dict[str, float]) -> list[Recommendation] | None:
        """Our main phase would be passed with a cast left, after a plan has ended or without one: passing is compared with what is offered,
        without the reasons that keep nothing. A card with no instant speed of its own answers nothing from the hand, so "held for a dangerous
        spell" is no reason to keep it there (F-245, tr-r22 ia-fresh-05 Kinnan row 122: Spellskite stayed in hand from turn 2 on, beside mana
        nothing else used). The vetoes, the other holds and the taxes stand. The deck's own planner was asked again before this
        (coordinator.win_step). None: nothing changes."""
        v = ctx.view
        if not v.my_turn or not v.is_main_phase or v.stack:
            return None
        casts = {str(choice_key(c)): str(c.get("name")) for c in ctx.choices if c.get("action") == "cast"}
        before = arbitrate_levels(recs, weights, ctx.req.legal)
        if not casts or before.action.get("choice") != "no" or decided_level(before) < 6:
            return None
        waits = {k for k, n in casts.items() if plans.only_our_main(n, self.catalogue)}
        idle = [r for r in recs if r.score < 0 and str(r.action.get("choice")) in waits and (r.features or {}).get("adviser") in plans.ANSWERS]
        out = [r for r in recs if not any(r is x for x in idle)]
        after = arbitrate_levels(out, weights, ctx.req.legal) if idle else before
        chose = casts.get(str(after.action.get("choice")))
        end = coordinator.ended_in(self.memory, v.turn)
        ctx.csi_owner = {"after": f"{end['plan']} {end['kind']}: {end['reason']}"[:160] if end else "no plan", "chose": chose or "pass",  # type: ignore[attr-defined]
                         "of": sorted(set(casts.values()))[:8], "no hold": sorted({casts[str(r.action.get("choice"))] for r in idle}),
                         "value": round(after.total, 2), "pass": round(before.total, 2)}
        return out if chose else None

    def _win_goes_on(self, ctx: Context, kind: str) -> bool:
        """The win under way can still be carried out: every step left, paid from what the ones before it leave. Only when it cannot is
        it given up for a set-up (F-003)."""
        plan = self.turn_plan
        return plan is not None and kind == "priority" and plan.turn == ctx.view.turn and plan.kind == "victory" and plan.idx < len(plan.steps) \
            and still_wins(plan, self._plan_state(ctx), self.catalogue)

    def _intent(self, ask: Any, *args: Any) -> Any:
        """intent.py's part of a decision. Without it the decision stands."""
        try:
            return ask(*args)
        except Exception as e:  # noqa: BLE001 - the record never costs a decision
            self.memory.unsupported[f"intent_error:{ask.__name__}:{type(e).__name__}"] += 1
            return None

    @staticmethod
    def _retry_payment(ctx: Context, action: dict[str, Any]) -> dict[str, Any] | None:
        """A cast the engine undid goes out with the other payment specialist._rollback_guard found for it."""
        ch = next((c for c in ctx.choices if choice_key(c) == str(action.get("choice"))), None)
        retry, self_cat = ctx.memory.__dict__.get("csi_retry_pay") or {}, ctx.catalogue
        if ch is None or ch.get("action") != "cast" or str(ch.get("name")) not in retry:
            return None
        plan, last = retry[str(ch.get("name"))]
        cost = str(((self_cat.get(str(ch.get("name"))) if self_cat is not None else None) or {}).get("mana_cost") or "")
        if not same_payment(action.get("mana_plan"), last) or ("{X}" in cost and action.get("mana_plan")):
            return None                                 # its own guard already pays it another way
        out = {k: v for k, v in action.items() if k not in ("mana_plan", "auto_tap")}
        return dict(out, mana_plan=plan) if plan else dict(out, auto_tap=True)

    def _clear_old_plan(self, verdict: Any) -> None:
        """An action without a payment, sent while the bridge may still hold an earlier mana plan (it drops one only when it
        is used up, replaced or cleared by auto_tap), clears it: the bridge answers the next ability prompt from an old plan
        (null-casts.md G1: Lion's Eye Diamond and Necropotence cancelled over Intuition's plan)."""
        held = self.memory.__dict__.get("csi_plan_held")
        a = verdict.action
        if a.get("mana_plan"):
            held = True
        elif a.get("auto_tap"):
            held = False
        elif held and str(a.get("choice")) != "no" and self._param("csi_clear_plan", 1.0):
            verdict.action = dict(a, auto_tap=True)
            held = False
        self.memory.__dict__["csi_plan_held"] = held

    def _count_commanders(self, ctx: Context) -> None:
        """Commander tax, at every decision whoever answers it (specialist.count_plays, sisay_dev for Sisay): each reads the same
        prompt twice without counting twice."""
        from .sisay_dev import SISAY, _sisay_plays
        from .specialist import count_plays
        count_plays(ctx)
        if SISAY in self.commander_names:
            _sisay_plays(ctx)

    def _own_turn_counts(self, view: Any) -> None:
        """The casts counted end with the turn they were made in: the engine's turn number is the same for all four players' turns,
        and a spell cast in one of them was storm, and Deafening Silence's one noncreature spell, in the others (tr-r15 ia-seen-06)."""
        mem = self.memory.__dict__
        made = mem.get("csi_casts_in")
        if made and view.active_player and made != (view.turn, view.active_player):
            for k in ("csi_casts", "csi_noncreature", "csi_casts_in"):
                mem.pop(k, None)

    def _count_free_cast(self, ctx: Context) -> None:
        """A spell that another spell let us cast for nothing (Beseech the Mirror's bargain) was not chosen at priority: counted once,
        at the first decision that sees it cast, on the stack or past it. One the engine did not cast is in our hand."""
        mem, v = self.memory.__dict__, ctx.view
        turn, active, name = mem.get("csi_free_cast") or (None, None, "")
        if turn is None:
            return
        cards = [*(v.me.graveyard or []), *(getattr(v, "my_exile", None) or [])]
        seen = {str(it.get("name")) for it in v.stack or [] if (it.get("controller") or it.get("owner")) == v.me.name and not it.get("ability_text")}
        seen |= {p.name for p in v.me.battlefield} | {str(c.get("name")) for c in cards if isinstance(c, dict)}
        cast = (turn, active) == (v.turn, v.active_player) and name in seen and not any(h.name == name for h in v.hand)
        if cast:
            self._count_cast(ctx, name)
        if cast or ctx.kind == "priority" or (turn, active) != (v.turn, v.active_player):
            del mem["csi_free_cast"]                    # (a prompt of the cast itself may come before the spell is on the stack)

    def _count_cast(self, ctx: Context, name: str) -> None:
        """Our casts this turn: storm's floor (csi_casts) and Deafening Silence's noncreature count (csi_noncreature)."""
        from .model import card_types
        mem, turn = self.memory.__dict__, ctx.view.turn
        mem["csi_casts_in"] = (turn, ctx.view.active_player)
        ca = mem.get("csi_casts") or (None, 0)
        mem["csi_casts"] = (turn, (ca[1] if ca[0] == turn else 0) + 1)
        ts = card_types(name, self.catalogue)
        if "Creature" not in ts and "Land" not in ts:
            nc = mem.get("csi_noncreature") or (None, 0)
            mem["csi_noncreature"] = (turn, (nc[1] if nc[0] == turn else 0) + 1)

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
        from . import coordinator
        coordinator.abandon(self.memory, "turn_plan", reason, step=str(getattr(self.turn_plan, "objective", "") or ""),
                            turn=getattr(self.turn_plan, "turn", None))
        self.turn_plan = None
        return f"abandoned: {reason}"

    def _paced(self, ctx: Context, csi: StrategicContext) -> StrategicContext:
        """The seat's pace over the win the card model found this turn (pace.py): the same context where it goes, and where it is held one
        that plans as if there were none this turn, so that what it needs next turn is worth keeping."""
        how = pace.of(ctx)
        if not how:
            return csi
        V = self.csi_valuer
        least = choices.LEAST_CHANCE if how == "fast" else None
        if V.least != least:
            V.least = least
            csi = self._read_again(ctx)
        w, s = csi.base.win_now, csi.state
        if not w.won:
            return csi
        if ctx.kind == "priority" and not pace.waits(ctx):
            lead = self.memory.__dict__.get("csi_loop_lead")
            if lead and lead[0] == ctx.view.turn or self.turn_plan is not None or any(_ours_item(ctx, it) for it in ctx.view.stack or []):
                return csi                              # under way
            shield = None
            if how != "fast":
                V.start_decision(whole=False)
                shield = self.csi.interact.shield_first(ctx, csi, tuple(w.acts))
            first = shield[0][0].card if shield is not None and not str(shield[1].won).startswith("protection first") else ""

            def beside(cost: str) -> bool:
                left = pay(s, parse(cost))
                r = V.win(left) if left is not None else None
                return r is not None and bool(r.won) and r.risk <= w.risk + .05
            cards = {x for a in w.acts for x in (a.card, str(a.target or ""), *map(str, a.extra or ())) if x} | (pace.BREACH if "breach" in str(w.won) else frozenset())
            if not pace.holds(ctx, cards, chance=1.0 - w.risk, beside=beside, covered=first):
                return csi
        elif not pace.waits(ctx) and (ctx.kind == "priority" or pace.held(ctx) is None):
            return csi
        V.holding = True                                # until the next decision, which reads the position afresh (decide)
        return self._read_again(ctx)

    def _read_again(self, ctx: Context) -> StrategicContext:
        self.csi_last = None
        return self._csi_context(ctx)

    def _plan_start(self, ctx: Context, csi: StrategicContext) -> tuple[Recommendation | None, str]:
        res = csi.base.win_now
        lead = self.memory.__dict__.get("csi_loop_lead")
        if tax_ways.waits(ctx):
            return None, ""
        if res.risk > 0 and (lead and lead[0] == ctx.view.turn or not committable(csi.state, tuple(res.acts), res.risk, self.catalogue)):
            # a win that rests on a random outcome (Ad Nauseam's dig, Gamble's discard) is not committed to: each
            # step after the reveal is planned afresh, and no such plan replaces a loop under way (csi-dev40h g10: an
            # Ad Nauseam plan would have replaced the Breach loop)
            return None, ""
        acts = tuple(res.acts)
        self.win_mode_note = ""
        if not self.goldfish:       # the search that found the win may have spent it all: what goes before the win is searched for afresh (F-049)
            self.csi_valuer.start_decision(whole=False)
        shielded = self.csi.interact.shield_first(ctx, csi, acts)
        if shielded is not None and pace.of(ctx) == "fast" and str(shielded[1].won).startswith("protection first"):
            shielded = None             # a shield now and the win next turn is a win that waits
        if shielded is not None:
            acts, res = shielded
        elif (guard := self.csi.interact.guard_commander(ctx, csi, acts)) is not None:
            acts, res, csi.state = guard
        elif (behind := turbo.tax_first(self, ctx, csi, res)) is not None:
            acts, res = behind
        if not self.goldfish and committable(csi.state, acts, res.risk, self.catalogue):
            lean = win_order.partner_kept(csi.state, acts, res.risk, self.catalogue)
            lean = win_order.leaner(csi.state, lean, res.risk, self.catalogue)
            acts = answer_stays(csi.state, land_ahead(csi.state, lean, res.risk, self.catalogue), res.risk, self.catalogue)
        plan = make_plan(csi.state, acts, self.catalogue, ctx.view.turn,
                         f"verified win ({res.won})" + (f" {self.win_mode_note}" if self.win_mode_note else ""))
        if plan is None:
            return None, ""
        s0, end = plan.steps[0].before, plan.steps[-1].after               # its rituals and rocks counted
        spells = [(a.card, "Creature" in card_types(a.card, self.catalogue), 0) for a in acts if a.kind in ("cast", "commander", "escape", "flashback")]
        if not tax_ways.begins(self, ctx, spells, 0, max(0, s0.mana_total - end.mana_total)):
            return None, tax_ways.WAITS
        self.turn_plan = plan
        self.csi_stats["turn_plans"]["made"] += 1
        plan.log.append(f"T{ctx.view.turn} planned {plan.objective}: " + " ; ".join(plan.labels()))
        rec, event = self._plan_execute(ctx, "priority")
        return rec, (f"planned {plan.objective}; " + event) if event else f"planned {plan.objective}"

    def _plan_found(self, ctx: Context, csi: StrategicContext, action: dict[str, Any]) -> str:
        """The play chosen is the first step of a win that only the look behind it found (the search of the position itself ran out
        first): committed when the whole line, this play first, wins from the present state with the mana that is there."""
        a, res = (getattr(ctx, "csi_found", None) or {}).get(str(action.get("choice")), (None, None))
        way, draw = (getattr(ctx, "csi_draw_line", None) or {}).get(str(action.get("choice")), ((), ""))
        if a is None and way and not tax_ways.waits(ctx) and (plan := make_plan(csi.state, way, self.catalogue, ctx.view.turn, f"mana for {draw}", "development")) is not None:
            self.turn_plan = plan                           # each step is worth its mana only with the ones after it (paid_draw.py)
            return f"planned {plan.objective}; {self._plan_execute(ctx, 'priority')[1]}"
        if a is None or ctx.view.stack or tax_ways.waits(ctx) or not committable(csi.state, (a, *res.acts), res.risk, self.catalogue):
            return ""
        acts = (a, *res.acts)
        if (guard := self.csi.interact.guard_commander(ctx, csi, acts)) is not None and guard[0][0] == a:
            acts, res, csi.state = guard
        else:
            self.memory.__dict__.pop("csi_guard", None)     # the play is chosen already: another first step comes too late
        plan = make_plan(csi.state, acts, self.catalogue, ctx.view.turn, f"verified win ({res.won})")
        if plan is None:
            return ""
        self.turn_plan = plan
        self.csi_stats["turn_plans"]["made"] += 1
        plan.log.append(f"T{ctx.view.turn} planned {plan.objective}: " + " ; ".join(plan.labels()))
        _rec, event = self._plan_execute(ctx, "priority")
        return f"planned {plan.objective}; {event}"

    def _win_tax(self, ctx: Context, plan: TurnPlan | None) -> Recommendation | None:
        """An optional payment (an opponent's tax, an offer of ours) on the turn of a verified win: declined when the win, planned
        or found again once our spells on the stack resolve, needs that mana (tr-r16 ia-fresh-02 row 259: Esper Sentinel's {1}
        was paid with the last land, and Wishclaw Talisman's {1}, the next step, was not)."""
        v = ctx.view
        top = (v.stack or [{}])[-1]
        cost = optional_cost(ctx.req.message or "", top, v.me.name) if v.my_turn and v.is_main_phase and self.csi_valuer is not None else ""
        taxed = bool(cost) and tax_ways.asked(ctx) is not None
        if not cost or taxed and self.goldfish:
            return None
        live = plan if plan is not None and plan.turn == v.turn and plan.kind == "victory" else None
        self.csi_valuer.start_decision()            # this question comes before the decision's own reset: the last one's search is spent
        names = [str(it.get("name")) for it in v.stack if (it.get("controller") or it.get("owner")) == v.me.name and not it.get("ability_text")]
        # what a spell of ours on the stack was cast for (tr-r22 ia-seen-09 row 252 and ia-seen-16 row 135: Sevinne's Reclamation for Underworld
        # Breach and Tainted Pact for the Oracle resolved without their cards, so no win was seen and the tax took its last mana)
        targets = {k: x[1] for k, x in (self.memory.__dict__.get("csi_pending") or {}).items() if x[0] == v.turn}

        def wins(x: Any) -> bool:
            x = replace(resolve_stack(x, names, self.catalogue, targets, frozenset()), sorcery=True)
            return live is not None and still_wins(live, x, self.catalogue) or bool(self.csi_valuer.win(x).won)
        s = self._plan_state(ctx)
        after = replace(resolve_stack(s, names, self.catalogue, targets, frozenset()), sorcery=True)
        if after.breach and petal_loop(after) and v.me.library_size:
            # every spell of the loop asks again, and each of its rounds makes one mana (F-004, tr-r21 ia-fresh-02 rows 301 to 338: the
            # Petal's blue went to Rhystic Study four times, until the graveyard was empty)
            return self.csi.rec({"choice": "no"}, 1000.0, f"tax: {top.get('name')}'s {cost} is not paid, each spell of the Petal loop would ask again",
                                csi_level=1)
        # with a win under way the payment has to leave it whole; where the model cannot replay the rest from here (our answers and theirs
        # still on the stack), the mana stays (tr-r22 ia-fresh-13 rows 132 to 155: four taxes, and Underworld Breach was never cast)
        stays = tax_ways.survives(s, parse(cost), wins)
        if not stays and (live is not None or wins(s)):
            return self.csi.rec({"choice": "no"}, 1000.0, f"tax: {top.get('name')}'s {cost} is not paid, the verified win needs that mana",
                                csi_level=1)
        if not taxed or not stays or tax_ways.stance(ctx) == "keep":
            return None                             # an offer of our own; no win under way; or kept back, as was decided where it began
        return self.csi.rec({"choice": "yes"}, 1000.0, f"tax: pay {top.get('name')}'s {cost}: the win stands whichever sources pay it", csi_level=1)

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
        if kind == "ask" and (tax := self._win_tax(ctx, plan)) is not None:
            return tax, "a tax the win cannot spare"
        if plan is None:
            return None, ""
        if plan.turn != ctx.view.turn:
            self.turn_plan = None
            return None, ""
        if library_goes(plan):
            self.memory.__dict__["csi_stack_win"] = (ctx.view.turn, "oracle (library exiled)", library_goes(plan))
        tp = self.csi_stats["turn_plans"]
        if ctx.req.action_type == "GAME_PLAY_MANA":
            # paying a step's cost from the pool is not a priority decision: a pass cancels the cast (csi-dev40n g04:
            # 'Pay {2} Gifts Ungiven' with white and black floating was answered with the plan's 'waiting' pass)
            return None, ""
        if kind == "priority":
            from . import given_source
            if (tap := given_source.leaving(self.csi, ctx)) is not None:
                return tap, "a land of ours is tapped before it goes"
            if plan.bare:
                why = f"{plan.bare} was answered"
                if not ctx.view.stack:
                    plan.log.append(why)
                    return None, self._plan_abandon(f"{why}: the win is asked again without it")
                return self.csi.rec({"choice": "no"}, 1000.0, f"{plan.objective}: {why}, the mana for the rest of the win stays", csi_level=1), why
            s = self._plan_state(ctx)
            opp_perms = frozenset(p.name for o in ctx.view.opponents for p in o.battlefield)
            mv = next_action(plan, s, ctx.choices, list(ctx.view.stack or []), ctx.view.me.name, self.catalogue,
                             _acts_for_choice, opp_perms,
                             frozenset([ctx.view.me.name] + [o.name for o in ctx.view.opponents]))
            if mv.kind == "defend":
                # an opposing spell aimed at the plan's spell: the plan is kept while an answer can be cast now, and
                # the protect executioner (strategy.our_win_under_counter, interact/protect.py) casts it; the
                # plan resumes when our spell resolves. Goldfish mode never defends (its opponents cast nothing:
                # the plan is abandoned as before, and the goldfish veto on counters is untouched)
                names = self.csi.interact.castable_answers(ctx, mv.threat or {}, plan.kind == "victory")
                if not names and plan.kind == "victory" and plan.idx < len(plan.steps) and hushes((self.catalogue.get(mv.guarded) or {}).get("rules") or ()):
                    # only the shield is lost, nothing the win is made of: what a flash creature would take now pays for it when the stack is empty
                    # (F-003, tr-r23 ia-seen-16 Blue Farm row 107: Fierce Guardianship at Silence, and Orcish Bowmasters took the win's lands)
                    plan.bare = mv.guarded
                    plan.log.append(f"{mv.reason}: the win waits")
                    return self.csi.rec({"choice": "no"}, 1000.0, f"{plan.objective}: {mv.guarded} is answered, the mana for the rest of the win stays",
                                        csi_level=1), plan.bare
                if not names:
                    plan.log.append(mv.fallback)
                    return None, self._plan_abandon(mv.fallback)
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
            if a.kind in ("cast", "escape", "flashback", "activate"):
                _note_payment(ctx, key, s, a)          # the step's own payment, from the model's allocation
            if a.kind == "cast" and uncounterable(s, a.card, self.catalogue):
                ctx.memory.__dict__["csi_uncounterable"] = (ctx.view.turn, a.card)
            pend = ctx.memory.__dict__.setdefault("csi_pending", {})
            pend.pop(a.card, None)                     # this step's target, not one an earlier look at the turn wanted
            if a.target:
                pend[a.card] = (ctx.view.turn, a.target, tuple(a.extra))
                if (pile := pile_in(a)) is not None:   # and the pile Beseech the Mirror casts for nothing
                    pend[pile.card] = (ctx.view.turn, "pile", tuple(pile.extra))
            plan.issued = a
            plan.issued_gy = len(s.graveyard)
            plan.picking = a if a.target else None
            plan.idx += 1
            tp["steps"] += 1
            why = f"{plan.objective}: plan {mv.reason} {a.label()}"
            plan.log.append(why)
            return self.csi.rec({"choice": key}, 1000.0, why, csi_level=1), f"{mv.reason}: {a.label()}"
        return coordinator.plan_prompt(self, ctx, kind, plan, tp)

    def _mana_plan_for(self, ctx: Context, st: CedhState, action: dict[str, Any]) -> str | None:
        """The plan below, repaired for an activated ability (csi/payment.py: never the permanent being activated,
        never spell-only mana, Agatha's Soul Cauldron's any-colour payment)."""
        from . import convoke
        from .payment import repair
        if convoke.named(action.get("mana_plan")):
            return convoke.fed(ctx, str(action["mana_plan"]))        # taps first, then the creatures: its order is its meaning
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
        explicit = _explicit(ctx, cost, str(c.get("name") or ""))
        if not explicit:
            return None
        taps = mana_taps(ctx.view, st.mana)
        from ..competitive.mana import auto_tap_outcome
        if auto_tap_outcome(ctx.view, st.mana, cost_p) is None:
            return _tap_order(explicit, taps)        # the auto-tap would fail (see _autotap_rescue)
        return _tap_order(explicit, taps) if _pays_with_pain(explicit, taps) else None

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
        from .cardfacts import COMBAT_ANSWERS, COUNTERS
        answer = str(c.get("name") or "") in COUNTERS or str(c.get("name") or "") in COMBAT_ANSWERS
        # an answer always goes with an explicit plan: the auto-tap simulation judged the Force of Will above payable
        # (it used Mox Diamond and Loki's Scepter); the engine's auto-pay did not
        payable = auto_tap_outcome(ctx.view, st.mana, cost_p) is not None
        taps = mana_taps(ctx.view, st.mana)
        if payable and not answer and not any(t.pain for opts in taps.values() for t in opts):
            return None
        explicit = _explicit(ctx, cost, str(c.get("name") or ""))
        if not explicit:
            return None
        # the simulation asks which of a source's abilities to use; the engine's auto-pay takes the painless one, and the cast
        # is undone (tr-r11 fresh-01: Starting Town made {C} for Shang-Chi's {G}, ten casts cancelled in one game)
        return _tap_order(explicit, taps) if answer or not payable or _pays_with_pain(explicit, taps) else None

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
        from . import resources
        srcs = resources.read(ctx)
        if resources.plan_pays(plan, srcs, cost) is not False:
            return plan
        from .model import card_cost, pay as model_pay
        trace: list = []
        if model_pay(self._plan_state(ctx), card_cost(name, self.catalogue), trace=trace) is None or not trace:
            return plan
        alt = self._trace_plan(ctx, st, trace)
        if alt and resources.plan_pays(alt, srcs, cost):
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
        if not trace and turbo.kit_of(self.commander_names):
            trace = turbo.cast_trace(self, ctx, action)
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
            if name == turbo.TOWER_BODY:
                tower = turbo.tower_tap(free)
                if tower is None:
                    return None
                free = [p for p in free if p.name != turbo.TOWER]
                out.append(tower)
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


def _explicit(ctx: Context, cost: str, name: str) -> str | None:
    """The shared payer's explicit plan for a cast (csi/resources.py, M1): legendary-only mana (Sisay's, Delighted
    Halfling's) only for a legendary spell, Chrome Mox by its imprint, Gemstone Caverns without a luck counter {C},
    spirit guides in hand last."""
    from . import resources
    e = (ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}
    # the card cast is not one of its own sources (a spirit guide cast as a creature)
    return resources.explicit_plan(ctx, cost, exclude=[name], legendary="Legendary" in (e.get("supertypes") or []))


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

