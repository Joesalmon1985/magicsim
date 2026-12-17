"""Inert goldfish opponent: keeps its hand, never casts, attacks, blocks or responds.

Used for isolated deck-competency tests (brief, experiment A): the competitive pilot plays against three seats
that do nothing, so its own sequencing, tutoring and combination execution can be measured. Every answer is the
most passive legal one; required choices take the first listed option. No randomness.

One exception keeps goldfish tutors honest (brief LEL-001, step 0): when an opponent's spell makes this seat choose
among that opponent's revealed cards (Intuition: "target opponent chooses one" for the caster's hand; Gifts Ungiven:
"target opponent chooses two" for the graveyard), the seat chooses adversarially by a fixed card ranking
(`commander_lab/players/adversary.py`): the least valuable card goes to the caster's hand, the most valuable to the
graveyard. Taking the first listed card handed the caster the alphabetically first card every time.
"""

from __future__ import annotations

import time

from ..decisions import AMOUNT, BOOLEAN, MULTI_AMOUNT, PILE, Decision, DecisionRequest, fallback_decision
from .adversary import adversarial_pick
from .base import Player


class InertPlayer(Player):
    kind = "inert"

    def describe(self):
        return {"kind": self.kind, "llm": False}

    def decide(self, req: DecisionRequest) -> Decision:
        t0 = time.perf_counter()
        legal = req.legal
        pick = adversarial_pick(req)
        if pick is not None:
            choice, why = pick
            return Decision(params={"choice": choice}, source="inert", rationale=f"inert goldfish seat: {why}",
                            latency_ms=(time.perf_counter() - t0) * 1000)
        if legal.response_type == BOOLEAN:
            params = {"choice": "no"}
        elif legal.response_type in (AMOUNT, MULTI_AMOUNT, PILE):
            params = fallback_decision(legal)
        elif legal.can_pass:
            params = {"choice": "no"}
        else:
            params = fallback_decision(legal)
        return Decision(params=params, source="inert", rationale="inert goldfish seat",
                        latency_ms=(time.perf_counter() - t0) * 1000)
