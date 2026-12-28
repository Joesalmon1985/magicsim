"""A plan: whole actions towards one aim, the position they lead to, and numbers for strategy."""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from enum import Enum

from ..model.state import Action, State


class Aim(Enum):
    WIN = "win"
    DRAW = "draw"
    DEVELOP = "develop"
    PROTECT = "protect"
    ANSWER = "answer"
    REMOVE = "remove"
    ATTACK = "attack"
    HOLD = "hold"


@dataclass(frozen=True)
class Features:
    """Numbers only: all that strategy sees of a plan."""
    wins: float = 0.0                  # chance of a win this turn, if nobody answers
    cards: float = 0.0                 # cards gained or lost
    gain: float = 0.0                  # value of the position after it, less the value now
    mana: float = 0.0                  # mana next turn, less what it is now
    life: float = 0.0                  # life afterwards, as a part of 40
    answers: float = 0.0               # answers we can still pay for
    risk: float = 0.0                  # chance that somebody stops it
    known_answer: float = 0.0          # 1: an opponent is known to hold one that stops it, and can pay for it
    spent: float = 0.0                 # cards used up: what is lost if it fails
    danger: float = 0.0                # how close the opponents are to a win
    round: float = 0.0

    def vector(self) -> tuple[float, ...]:
        return tuple(float(getattr(self, f.name)) for f in fields(self))


@dataclass(frozen=True)
class Plan:
    aim: Aim
    name: str                                          # for people and records
    steps: tuple[Action, ...]
    after: State
    certain: bool = False                              # every step is known to the model
    chance: float = 0.0
    beaten_by: tuple[str, ...] = ()                    # kinds of answer that stop it
    keep: frozenset[str] = field(default=frozenset())  # names later steps need: never given up on the way
    features: Features = Features()
