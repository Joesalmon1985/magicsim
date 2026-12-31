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
    BLOCK = "block"
    HOLD = "hold"


@dataclass(frozen=True)
class Features:
    """Numbers only: all that strategy sees of a plan."""
    gain: float = 0.0                  # value of the position after it, less the value now; with what an answer saves
    wins: float = 0.0                  # chance of a win this turn, if nobody answers
    answers: float = 0.0               # answers we can still pay for
    risk: float = 0.0                  # chance that somebody stops it
    known: float = 0.0                 # 1: an opponent is known to hold an answer to it, and can pay for it
    spent: float = 0.0                 # cards of ours used up, each once: what is lost if it fails
    life: float = 1.0                  # life afterwards, as a part of 40
    cards: float = 0.0                 # cards gained or lost; not weighed yet, as the four below
    mana: float = 0.0                  # mana next turn, less what it is now
    danger: float = 0.0                # threat of what stands on the stack against us
    round: float = 0.0
    saves_game: float = 0.0            # 1: it stops what would win for an opponent, or a deadly attack
    exposed: float = 0.0               # 1: after this attack the creatures we see can kill us before our next turn
    answers_used: float = 0.0          # answers cast, unless the plan wins
    idle: float = 0.0                  # mana of creatures that attack instead of making it
    wins_next: float = 0.0             # chance of a win next turn with what we then hold for certain, if nobody does anything

    stake: float = 1.0                 # the part of the gain that goes if the answer we know of is used where it hurts most: it stops one spell
    lost: float = 0.0                  # chance that we lose by what we owe the game (``value.debt``): no win comes before it falls due

    def terms(self) -> dict[str, float]:
        """What the weights of [plan] multiply. Products stand here as features of their own, so the worth stays a plain sum."""
        unknown = self.risk * (1.0 - self.known)
        return {"gain": self.gain, "wins": self.wins, "wins_next": self.wins_next, "answers": self.answers,
                "risk_gain": unknown * self.gain, "risk_wins": unknown * self.wins, "risk_spent": unknown * self.spent,
                "known_gain": self.known * self.stake * self.gain, "known_wins": self.known * self.wins, "known_spent": self.known * self.spent,
                "life_short": max(0.0, 0.12 - self.life), "exposed": self.exposed, "answers_used": self.answers_used, "idle": self.idle, "lost": self.lost}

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
    later: tuple[tuple[Action, ...], ...] = ()         # what our next turns would bring, as far as it is known now: to be read, not followed
