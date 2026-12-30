"""How far a pass reaches. XMage passes some windows for us unless we ask for them: the end of the turn before ours is one."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Stop:
    """A pass that goes on until this moment, or until one of the things ``watched`` changes: then we are asked before."""
    mode: str
    watched: str
    rule: str
    run: int = 0

    def params(self) -> dict[str, Any]:
        return {"mode": self.mode, "guard": self.watched}

    def reason(self) -> str:
        return f"{self.rule}: {self.mode} until {self.watched} changes"


END = Stop("end_of_turn", "own,board,life,stack,ask", "the end of the turn before ours")
AGAIN = Stop("stack_resolved", "own,top,stack,board,life,ask", "the same end step again")


__all__ = ["AGAIN", "END", "Stop"]
