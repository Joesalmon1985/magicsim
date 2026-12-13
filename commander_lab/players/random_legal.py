"""Uniformly random legal player, for tests, filler seats and data diversity."""

from __future__ import annotations

import random
import time

from ..decisions import AMOUNT, BOOLEAN, MULTI_AMOUNT, PILE, Decision, DecisionRequest
from .base import Player


class RandomLegalPlayer(Player):
    kind = "random"

    def __init__(self, seed: int | None = None, pass_bias: float = 0.3):
        self.rng = random.Random(seed)
        self.seed = seed
        self.pass_bias = pass_bias

    def describe(self):
        return {"kind": self.kind, "seed": self.seed, "pass_bias": self.pass_bias}

    def decide(self, req: DecisionRequest) -> Decision:
        t0 = time.perf_counter()
        params = self._choose(req)
        return Decision(params=params, source="random", latency_ms=(time.perf_counter() - t0) * 1000)

    def _choose(self, req: DecisionRequest) -> dict:
        legal = req.legal
        rng = self.rng
        rt = legal.response_type
        if rt == BOOLEAN:
            if req.is_mulligan:
                return {"choice": "no"}  # never mulligan randomly: keeps random games playable
            return {"choice": rng.choice(["yes", "no"])}
        if rt == AMOUNT:
            lo = legal.min if legal.min is not None else 0
            hi = legal.max if legal.max is not None else lo
            hi = min(hi, lo + 10)  # X costs offer up to 2^31; stay in a playable range
            return {"amount": rng.randint(lo, max(lo, hi))}
        if rt == MULTI_AMOUNT:
            n = max(1, len(legal.items))
            total = legal.total_min or 0
            if legal.total_max is not None and legal.total_max > total:
                total = rng.randint(total, legal.total_max)
            amts = [0] * n
            for _ in range(total):
                amts[rng.randrange(n)] += 1
            return {"amounts": amts}
        if rt == PILE:
            return {"pile": rng.choice([1, 2])}
        keys = [str(c.get("id", c.get("index"))) for c in legal.choices if c.get("id", c.get("index")) is not None]
        if legal.combat_phase:
            if not keys or rng.random() < 0.5:
                return {"choice": "no"}
            picked = [k for k in keys if rng.random() < 0.5] or [rng.choice(keys)]
            if legal.combat_phase == "declare_attackers":
                return {"attackers": ",".join(picked)}
            return {"choice": "no"}  # random blocks would need attacker pairing; decline
        if legal.can_pass and (not keys or rng.random() < self.pass_bias):
            return {"choice": "no"}
        if keys:
            return {"choice": rng.choice(keys)}
        return {"choice": "no"}
