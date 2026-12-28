"""A seat whose opening hand is that of a recorded game of the same deal: the mulligan questions, and which cards go to the bottom, are
answered as they were there; everything else is the pilot's own. For comparisons of play that shall not be comparisons of mulligans.

It belongs to the runner of the games (``opening`` of a seat in the configuration), not to a pilot. The pilot is asked too, so that it sees
every prompt; its answer is replaced. A record that does not fit the game is an error, never a guess."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ..decisions import Decision, DecisionRequest, validate
from ..players.base import Player, SeatInfo

ASKED = re.compile(r"^Mulligan |to put on the bottom of your library")


class RecordedOpening(Player):
    def __init__(self, inner: Player, record: Path) -> None:
        self.inner, self.kind = inner, inner.kind
        self.answers = opening_of(record)

    def __getattr__(self, name: str) -> Any:                 # wants_empty, strict_link and whatever else a pilot has
        if name == "inner":
            raise AttributeError(name)
        return getattr(self.inner, name)

    def on_game_start(self, info: SeatInfo) -> None:
        super().on_game_start(info)
        self.inner.on_game_start(info)

    def decide(self, req: DecisionRequest) -> Decision:
        decision = self.inner.decide(req)
        if not ASKED.search(req.message or ""):
            return decision
        if not self.answers:
            raise ValueError(f"the recorded opening is over, but the game asks: {req.message}")
        message, word = self.answers.pop(0)
        if message != req.message:
            raise ValueError(f"the recorded opening asks {message!r}, the game asks {req.message!r}")
        key = word if word in ("yes", "no") else next((str(c["id"]) for c in req.legal.choices if c.get("name") == word), None)
        params = {"choice": key}
        fault = "no such card" if key is None else validate(params, req.legal)
        if fault is not None:
            raise ValueError(f"{word!r} is no answer to {req.message!r}: {fault}")
        decision.params, decision.source, decision.rationale = params, "opening", "as in the recorded game"
        return decision

    def on_rejected(self, req: DecisionRequest, decision: Decision, reason: str) -> None:
        self.inner.on_rejected(req, decision, reason)

    def on_game_end(self, result: dict[str, Any]) -> None:
        self.inner.on_game_end(result)

    def describe(self) -> dict[str, Any]:
        return {**self.inner.describe(), "opening": "recorded"}


def opening_of(record: Path) -> list[tuple[str, str]]:
    """The questions of the opening and their answers, a card by its name. ``record``: the decisions of one seat."""
    out = []
    with open(record, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if (r.get("turn") or 0) > 1:
                break
            if ASKED.search(r["message"] or ""):
                choice = str(r["decision"]["choice"])
                out.append((r["message"], choice if choice in ("yes", "no") else next(c["name"] for c in r["legal"]["choices"] if str(c.get("id")) == choice)))
    return out
