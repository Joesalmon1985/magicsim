"""The common player interface.

Every automated seat that plays through a bridge implements Player. Native XMage AI
seats (server-side) and the human seat (Swing client) are configured as seat types
but do not run through this interface; see ARCHITECTURE.md.

A NeuralNetworkPlayer implements the same three methods: it receives the same
seat-visible DecisionRequest (observation + structured legal spec) and returns a
structured Decision.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from ..decisions import Decision, DecisionRequest


@dataclass
class SeatInfo:
    """What a seat legitimately knows before the game: its own deck and public info."""

    game_id: str
    seat: int
    name: str
    commander: str
    decklist: list[str]
    opponents: list[dict[str, Any]] = field(default_factory=list)  # [{name, commander}] - public
    deck_name: str = ""
    choice_seed: str = ""      # what draws between sound options rest on (csi/choice.py); says nothing about the deal


class Player(ABC):
    kind: str = "abstract"

    def on_game_start(self, info: SeatInfo) -> None:  # noqa: B027 - optional hook
        self.info = info

    @abstractmethod
    def decide(self, req: DecisionRequest) -> Decision:
        """Return a structured decision for this seat-visible request."""

    def on_rejected(self, req: DecisionRequest, decision: Decision, reason: str) -> None:  # noqa: B027
        """Called when a decision failed validation or the engine rejected it."""

    def on_game_end(self, result: dict[str, Any]) -> None:  # noqa: B027
        pass

    def describe(self) -> dict[str, Any]:
        return {"kind": self.kind}
