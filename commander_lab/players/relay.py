"""A seat two pilots share: one opens the game, the other takes over as this seat's own turn ``at`` begins (the swap test,
docs/architecture-review/SWAP.md). A tool for comparisons, no pilot.

The second pilot is there from the start and is shown every prompt, but is not asked: it notes what it would note of a prompt and
sends nothing. So it knows the table and the cards it saw, and holds no plan the game did not follow. From the takeover on the first
one is neither asked nor told anything."""

from __future__ import annotations

from typing import Any

from ..decisions import Decision, DecisionRequest
from .base import Player, SeatInfo


def watch(player: Player, req: DecisionRequest) -> None:
    """What a pilot notes of a prompt it does not answer."""
    if (note := getattr(player, "on_prompt", None)) is not None:
        note(req)
    pilot = getattr(player, "pilot", None)
    if pilot is not None and hasattr(pilot, "memory"):           # the pilot built anew keeps its notes there and has no hook of its own
        pilot.memory.see(req)


class RelayPlayer(Player):
    def __init__(self, first: Player, second: Player, at: int) -> None:
        self.first, self.second, self.at = first, second, at
        self.now = first
        self.kind = "competitive"
        self.turns, self.last = 0, None                          # own turns begun, and the table turn of the last
        self.taken: dict[str, Any] | None = None

    def on_game_start(self, info: SeatInfo) -> None:
        super().on_game_start(info)
        for p in (self.first, self.second):
            p.on_game_start(info)

    def on_engine(self, **can: Any) -> None:
        for p in (self.first, self.second):
            if (told := getattr(p, "on_engine", None)) is not None:
                told(**can)

    # what the seat controller asks for once and for all: whatever either needs
    @property
    def strict_link(self) -> bool:
        return any(getattr(p, "strict_link", False) for p in (self.first, self.second))

    @property
    def wants_shown_hands(self) -> bool:
        return any(getattr(p, "wants_shown_hands", False) for p in (self.first, self.second))

    @property
    def strict_now(self) -> bool:
        """Whether the pilot that plays now sends its answers strictly."""
        return bool(getattr(self.now, "strict_link", False))

    def on_prompt(self, req: DecisionRequest) -> None:
        if req.active_player == self.info.name and req.turn != self.last:
            self.turns, self.last = self.turns + 1, req.turn
        if self.taken is None and self.turns >= self.at:
            self.now, self.taken = self.second, {"own_turn": self.turns, "turn": req.turn, "seq": req.seq}
        if self.taken is None:
            watch(self.second, req)
        if (note := getattr(self.now, "on_prompt", None)) is not None:
            note(req)

    def wants_empty(self, req: DecisionRequest) -> bool:
        wants = getattr(self.now, "wants_empty", None)
        return bool(wants is not None and wants(req))

    def decide(self, req: DecisionRequest) -> Decision:
        return self.now.decide(req)

    def skip_for(self, req: DecisionRequest) -> Any:
        choose = getattr(self.now, "skip_for", None)
        return choose(req) if choose is not None else None

    def on_skip(self, req: DecisionRequest, skip: Any) -> None:
        if (told := getattr(self.now, "on_skip", None)) is not None:
            told(req, skip)

    def on_rejected(self, req: DecisionRequest, decision: Decision, reason: str) -> None:
        self.now.on_rejected(req, decision, reason)

    def revise(self, req: DecisionRequest, decision: Decision, reason: str) -> Decision | None:
        again = getattr(self.now, "revise", None)
        return again(req, decision, reason) if again is not None else None

    def on_game_end(self, result: dict[str, Any]) -> None:
        for p in (self.first, self.second):
            p.on_game_end(result)

    def game_stats(self) -> dict[str, Any]:
        stats = getattr(self.now, "game_stats", None)
        return {**(stats() if stats is not None else {}), "relay": self.taken}

    def describe(self) -> dict[str, Any]:
        return {**self.second.describe(), "relay": {"first": self.first.describe(), "at": self.at}}


__all__ = ["RelayPlayer", "watch"]
