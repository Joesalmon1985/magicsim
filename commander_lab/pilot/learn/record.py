"""What was offered, what was chosen, what came of it: as data. The sentence for people is made from it and never read."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Offer:
    aim: str
    name: str
    steps: tuple[str, ...]
    certain: bool
    worth: float
    features: tuple[float, ...]


@dataclass(frozen=True)
class Seen:
    """What became of our last step, held against what the model foresaw."""
    word: str                                          # "as foreseen", "differs", "beyond" (the model had stopped there), "by chance"
    step: str
    cause: str = ""
    what: tuple[str, ...] = ()


@dataclass(frozen=True)
class Record:
    kind: str = ""                                     # plan, step, answer, weighed (nobody planned it), unplanned
    plan: str = ""
    aim: str = ""
    action: str = ""
    step: int = 0
    steps: int = 0
    topic: str = ""
    broken: tuple[str, ...] = ()                       # why the plan before this one ended
    chosen: int = 0
    offers: tuple[Offer, ...] = ()
    seen: Seen | None = None
    later: tuple[str, ...] = ()                        # the turns after this one, as the plan foresees them (tactics/horizon.py)
    cut: tuple[str, ...] = ()                          # recipes for which the search found nothing and ended at its limit: not the same as nothing there
    counted: bool = False                              # an unplanned prompt that a plan should have foreseen
    lost: str = ""                                     # an answer the plan held for this question that did not reach it: a fault
    blocked: str = ""                                  # refused, or did something else than foreseen: not tried again this turn
    work: int = 0                                      # units of thinking it took (budget.py), and whether it had to stop before its end
    out_of_time: bool = False
    unknown: tuple[str, ...] = ()                      # a warning: cards of our deck for which we have no description under that name

    def data(self) -> str:
        """For the game's record, without what is empty."""
        return json.dumps({k: v for k, v in asdict(self).items() if v}, ensure_ascii=False)

    def sentence(self) -> str:
        words = [f"{self.plan} ({self.step} of {self.steps}): {self.action}" if self.plan else self.action or self.kind]
        if self.topic:
            words.append(f"asked for {self.topic}")
        if self.broken:
            words.append("new plan, since " + "; ".join(self.broken))
        if self.unknown:
            words.append("WARNING, no such card in our table: " + "; ".join(self.unknown))
        return ". ".join(words)
