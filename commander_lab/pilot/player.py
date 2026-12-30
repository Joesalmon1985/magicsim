"""The new pilot as a player of the lab."""

from __future__ import annotations

import re
import time
from typing import Any

from ..decisions import Decision, DecisionRequest, validate
from ..players.base import Player, SeatInfo
from .execute.pilot import Pilot
from .wire.answers import NO
from .wire.stops import Stop


_LINE = re.compile(r"^\d+ | \(commander\)$")


class PilotPlayer(Player):
    kind = "competitive"
    strict_link = True                                  # numbered answers, never bent by the bridge

    def __init__(self, name: str = "pilot-v11") -> None:
        self.name = name
        self.pilot: Pilot | None = None

    def on_game_start(self, info: SeatInfo) -> None:
        super().on_game_start(info)
        names = [_LINE.sub("", line) for line in info.decklist]                    # "1 Sol Ring", "1 Sisay (commander)"
        commanders = [c.strip() for c in info.commander.split(" + ")] if info.commander else []
        self.pilot = Pilot(info.name, names, commanders, info.choice_seed)

    def wants_empty(self, req: DecisionRequest) -> bool:
        """Every prompt comes to the pilot, also one with a single answer: it follows the game by them."""
        return True

    def decide(self, req: DecisionRequest) -> Decision:
        assert self.pilot is not None
        begun = time.perf_counter()
        params = self.pilot.answer(req)
        record = self.pilot.record
        why = record.sentence()
        fault = validate(params, req.legal)
        if fault is not None:
            params, why = _legal(req), f"{why}. Not sent: {fault}"
            self.pilot.counts.unplanned["refused before sending"] += 1
        return Decision(params=params, source=f"agent:{self.name}", rationale=why, plan=record.data(),
                        latency_ms=1000 * (time.perf_counter() - begun))

    def skip_for(self, req: DecisionRequest) -> Stop | None:
        return self.pilot.stop(bool(req.legal.choices)) if self.pilot is not None else None

    def on_skip(self, req: DecisionRequest, skip: Stop) -> None:
        if self.pilot is not None:
            self.pilot.counts.stops[skip.rule] += 1

    def revise(self, req: DecisionRequest, decision: Decision, reason: str) -> Decision | None:
        """The engine refused a play: we think once more, without it. The last resort passes, and in our own turn that ends the phase."""
        return self.decide(req) if self.pilot is not None and req.message.startswith("Play") else None

    def on_rejected(self, req: DecisionRequest, decision: Decision, reason: str) -> None:
        if self.pilot is not None:
            self.pilot.rejected()

    def describe(self) -> dict[str, Any]:
        return {"kind": self.kind, "agent": self.name}


def _legal(req: DecisionRequest) -> dict[str, Any]:
    """Some answer the engine takes."""
    legal = req.legal
    if validate(NO, legal) is None:
        return dict(NO)
    for c in legal.choices:
        answer = {"choice": str(c["id"] if c.get("id") is not None else c.get("index"))}
        if validate(answer, legal) is None:
            return answer
    if legal.response_type == "amount":
        return {"amount": int(legal.min or 0)}
    if legal.response_type == "multi_amount":
        return {"amounts": [int(legal.total_min or 0)] + [0] * (len(legal.items) - 1)}
    return {"pile": 1} if legal.response_type == "pile" else {"choice": "yes"}
