"""GeneralistPlayer: the Player-interface entry point of the Generalist Combat Agent.

One implementation pilots every deck; deck profiles only change preferences and supply
synergy data. No LLM, network, neural network or random choice is used: the same
request always yields the same decision.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from ...catalogue import Catalogue, fold
from ...decisions import Decision, DecisionRequest
from ...players.base import Player, SeatInfo
from .arbiter import arbitrate
from .core import AgentConfig, Context, Memory, Profile, Recommendation, classify_request, load_profile
from .specialists import ALL_SPECIALISTS, Specialist, is_commander_cast
from .valuation import Valuer
from .view import build_view

SOURCE = "generalist"


class GeneralistPlayer(Player):
    kind = "generalist"

    def __init__(self, config: AgentConfig | None = None, catalogue: Catalogue | None = None,
                 specialists: list[Specialist] | None = None, config_path: str | Path | None = None):
        self.config = config or AgentConfig.load(config_path)
        if catalogue is None:
            catalogue = Catalogue.load(self.config.catalogue_path) if self.config.catalogue_path and \
                Path(self.config.catalogue_path).exists() else Catalogue()
        self.catalogue = catalogue
        self.specialists = specialists or ALL_SPECIALISTS
        self.memory = Memory()
        self.profile = Profile()
        self.valuer = Valuer(dict(self.config.params))
        self.info: SeatInfo | None = None

    # -- Player interface -----------------------------------------------------------------------
    def on_game_start(self, info: SeatInfo) -> None:
        self.info = info
        self.memory = Memory()
        self.profile = load_profile(info.commander, info.decklist, self.catalogue, self.config.profiles_dir)
        params = dict(self.config.params)
        params.update(self.profile.params)
        self.valuer = Valuer(params, my_tribes=list(self.profile.tribes))

    def describe(self) -> dict[str, Any]:
        return {"kind": self.kind, "agent": self.config.name, "catalogue": self.catalogue.name,
                "catalogue_version": self.catalogue.version, "profile": self.profile.commander or None,
                "tribes": self.profile.tribes, "llm": False}

    def decide(self, req: DecisionRequest) -> Decision:
        t0 = time.perf_counter()
        view = build_view(req, self.catalogue)
        kind = classify_request(req)
        ctx = Context(req=req, view=view, kind=kind, catalogue=self.catalogue, valuer=self.valuer, profile=self.profile,
                      config=self.config, memory=self.memory, seat_name=req.player_name)
        if kind == "attackers":
            self._sync_declared(req)
        recs: list[Recommendation] = []
        for sp in self.specialists:
            try:
                recs.extend(sp.recommend(ctx))
            except Exception as e:  # noqa: BLE001 - one broken specialist must not lose the game
                self.memory.unsupported[f"specialist_error:{sp.id}:{type(e).__name__}"] += 1
        weights = dict(self.config.weights)
        for k, v in self.profile.weights.items():
            weights[k] = weights.get(k, 1.0) * v
        verdict = arbitrate(recs, weights, req.legal)
        if verdict.fallback or kind == "unknown" or any(r.features.get("unsupported") for r in recs if r.key == _key(verdict.action)):
            self.memory.unsupported[f"{req.action_type}:{kind}:{_pattern(req.message)}"] += 1
        self._remember(ctx, verdict.action)
        self.memory.specialist_counts[verdict.lead] += 1
        source = "fallback" if verdict.fallback else SOURCE
        details = {"kind": kind, "lead": verdict.lead, "total": verdict.total,
                   "contributions": verdict.contributions[:6], "rejected": verdict.rejected[:3],
                   "candidates": len({r.key for r in recs})}
        return Decision(params=verdict.action, source=source, rationale=f"{verdict.lead}: {verdict.reason}"[:600],
                        latency_ms=(time.perf_counter() - t0) * 1000, plan=_compact(details))

    def on_rejected(self, req: DecisionRequest, decision: Decision, reason: str) -> None:
        self.memory.unsupported[f"engine_rejected:{classify_request(req)}"] += 1

    def revise(self, req: DecisionRequest, decision: Decision, reason: str) -> Decision | None:
        """One correction after an engine rejection. For blocks, drop the refused pairs (the engine names
        them) and keep the rest; the refused blockers are remembered for this turn."""
        import re as _re
        blk = decision.params.get("blockers") if isinstance(decision.params, dict) else None
        if not blk:
            return None
        bad_b = set(_re.findall(r"(p\d+): not a valid blocker", reason))
        bad_pairs = set(_re.findall(r"(p\d+): attacker (p\d+) is not a valid block target", reason))
        self.memory.bad_blockers.setdefault(req.turn or 0, set()).update(bad_b)
        keep = []
        for pair in str(blk).split(","):
            b, _, a = pair.partition(":")
            if b in bad_b or (b, a) in bad_pairs:
                continue
            keep.append(pair)
        params = {"blockers": ",".join(keep)} if keep else {"choice": "no"}
        return Decision(params=params, source=SOURCE, rationale=f"revised after engine rejection: kept {len(keep)} pair(s)",
                        latency_ms=0.0, plan=decision.plan)

    def on_game_end(self, result: dict[str, Any]) -> None:
        self.last_result = dict(result)

    def game_stats(self) -> dict[str, Any]:
        return {"agent": self.describe(), "unsupported": dict(self.memory.unsupported),
                "lead_specialists": dict(self.memory.specialist_counts),
                "commander_casts": self.memory.commander_casts, "attack_turns": sorted(self.memory.attack_turns),
                "turns_seen": sorted(self.memory.my_turns)}

    # -- internals -------------------------------------------------------------------------------
    def _sync_declared(self, req: DecisionRequest) -> None:
        plan = self.memory.attack_plan
        if not plan or plan.get("turn") != req.turn:
            return
        already = [str(a.get("id")) for a in (req.observation.get("already_attacking") or []) if isinstance(a, dict)]
        declared = plan.setdefault("declared", [])
        for a in already:
            if a not in declared:
                declared.append(a)

    def _remember(self, ctx: Context, action: dict[str, Any]) -> None:
        mem = self.memory
        choice = str(action.get("choice", ""))
        if ctx.kind == "priority" and choice not in ("", "no", "yes"):
            c = next((c for c in ctx.choices if str(c.get("id", c.get("index"))) == choice), None)
            if c is not None:
                mem.last_choice_name = c.get("name")
                mem.cast_attempts[(ctx.view.turn, choice, c.get("name"))] += 1
                if c.get("action") == "activate":
                    texts = " ".join(str(a) for a in (c.get("playable_abilities") or [])).lower()
                    mem.activations[(ctx.view.turn, choice, texts[:60])] += 1
                if is_commander_cast(ctx, c):
                    mem.commander_casts += 1


def _key(action: dict[str, Any]) -> str:
    import json
    return json.dumps(action, sort_keys=True)


def _pattern(msg: str) -> str:
    import re
    return re.sub(r"\d+", "N", (msg or ""))[:60]


def _compact(details: dict[str, Any]) -> str:
    import json
    return json.dumps(details, separators=(",", ":"), default=str)[:4000]
