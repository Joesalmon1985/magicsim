"""What was offered, what was chosen, what came of it: as data. The sentence for people is made from it and never read."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Offer:
    aim: str
    name: str
    steps: tuple[str, ...]
    certain: bool
    worth: float
    features: tuple[float, ...]


@dataclass(frozen=True)
class Record:
    kind: str = ""                                     # plan, step, answer, unplanned
    plan: str = ""
    aim: str = ""
    action: str = ""
    step: int = 0
    steps: int = 0
    topic: str = ""
    broken: tuple[str, ...] = ()                       # why the plan before this one ended
    chosen: int = 0
    offers: tuple[Offer, ...] = ()

    def sentence(self) -> str:
        words = [f"{self.plan} ({self.step} of {self.steps}): {self.action}" if self.plan else self.action or self.kind]
        if self.topic:
            words.append(f"asked for {self.topic}")
        if self.broken:
            words.append("new plan, since " + "; ".join(self.broken))
        return ". ".join(words)
