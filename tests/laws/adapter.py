"""What a pilot must offer to be judged: a position in, the chosen answer and (if it has one) its plan out.

An adapter is a class with ``ask(case) -> Reply``. It gets the case's seat, the earlier prompts with the answers that were
sent then, and the prompt to answer. It must not be given the expected outcome. ``follow(case, memory) -> memory`` lets it
take note of a recorded prompt without answering it; the memory given stays as it is."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class Step:
    """One step of a plan, by ids. Empty fields are simply not known."""
    kind: str = ""                               # land cast activate mana pass attack
    source: str = ""
    pays: tuple[str, ...] = ()                   # sources tapped or given up for mana
    targets: tuple[str, ...] = ()
    picks: tuple[str, ...] = ()                  # what is searched for, given up, named, chosen
    x: int | None = None


@dataclass
class Case:
    id: str
    seat: dict[str, Any]                         # name, seat, commander, decklist, identity, opponents, goldfish
    row: dict[str, Any]                          # the prompt, as recorded, without the recorded answer
    before: list[dict[str, Any]] = field(default_factory=list)      # earlier prompts, each with "decision": what was sent
    memory: Any = None                           # what the adapter's ``follow`` made of all that this seat saw before those


@dataclass
class Reply:
    params: dict[str, Any]                       # as the bridge takes it: choice, mana_plan, amount, attackers ...
    plan: tuple[Step, ...] = ()                  # the steps from here on, the chosen one first; empty if the pilot has none
    aim: str = ""                                # what the chosen plan is for, in the pilot's own word
    fault: str = ""                              # the pilot failed on the prompt
    win: str | None = None                       # the steps of a win of this turn that the pilot holds for certain; "": it has none; None: not known

    @property
    def choice(self) -> str:
        return str(self.params.get("choice", ""))


class Adapter(Protocol):
    name: str

    def ask(self, case: Case) -> Reply: ...

    def follow(self, case: Case, memory: Any) -> Any: ...
