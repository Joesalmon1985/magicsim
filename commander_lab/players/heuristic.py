"""A small rule-based player: a cheap, deterministic, non-LLM baseline.

It is deliberately simple. Its job is filler seats, smoke tests and training data
that carries no usage restrictions, not strong play.
"""

from __future__ import annotations

import re
import time

from ..decisions import AMOUNT, BOOLEAN, MULTI_AMOUNT, PILE, Decision, DecisionRequest, fallback_decision
from .base import Player

_PIP = re.compile(r"\{([^}]+)\}")


def mana_value(cost: str | None) -> int:
    if not cost:
        return 0
    total = 0
    for pip in _PIP.findall(cost):
        total += int(pip) if pip.isdigit() else (0 if pip == "X" else 1)
    return total


class HeuristicPlayer(Player):
    kind = "heuristic"

    def decide(self, req: DecisionRequest) -> Decision:
        t0 = time.perf_counter()
        params, why = self._choose(req)
        return Decision(params=params, source="heuristic", rationale=why, latency_ms=(time.perf_counter() - t0) * 1000)

    def _choose(self, req: DecisionRequest) -> tuple[dict, str]:
        legal = req.legal
        rt = legal.response_type
        if rt == BOOLEAN:
            if req.is_mulligan:
                hand = req.observation.get("your_hand") or []
                lands = sum(1 for c in hand if c.get("is_land"))
                if hand and (lands < 2 or lands > 5):
                    return {"choice": "yes"}, f"mulligan: {lands} lands"
                return {"choice": "no"}, f"keep: {lands} lands"
            return {"choice": "yes"}, "accept optional effects by default"
        if rt in (AMOUNT, MULTI_AMOUNT, PILE):
            if rt == AMOUNT and legal.max is not None:
                lo = legal.min or 0
                mana = req.observation.get("untapped_lands")
                cap = int(mana) if isinstance(mana, (int, float)) else lo
                return {"amount": max(lo, min(legal.max, cap))}, "largest amount the untapped lands could pay"
            return fallback_decision(legal), "default"
        if legal.combat_phase == "declare_attackers":
            keys = [str(c.get("id", c.get("index"))) for c in legal.choices]
            if keys:
                return {"attackers": "all"}, "attack with everything available"
            return {"choice": "no"}, "no attackers"
        if legal.combat_phase == "declare_blockers":
            return {"choice": "no"}, "no blocks"
        choices = legal.choices
        if choices:
            lands = [c for c in choices if c.get("action") == "land"]
            if lands:
                return {"choice": _key(lands[0])}, "play a land first"
            casts = [c for c in choices if c.get("action") in ("cast", "commander")]
            if casts:
                best = max(casts, key=lambda c: mana_value(c.get("mana_cost")))
                return {"choice": _key(best)}, "cast the most expensive castable spell"
            if not legal.can_pass:
                return {"choice": _key(choices[0])}, "required choice: first option"
            if legal.required is not None:  # targeting / selection prompt
                return {"choice": _key(choices[0])}, "first target"
            return {"choice": "no"}, "skip activated abilities"
        return fallback_decision(legal), "nothing to do"


def _key(choice: dict) -> str:
    return str(choice.get("id", choice.get("index")))
