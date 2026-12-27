"""The one place where the pilot chooses between ways that are all sound (brief v10, sections 5, 6 and 8; docs/cedh/architecture/TACTICS-AND-STRATEGY.md,
STRATEGIC-RULES.md). A caller asks a question by name, with the options that are left once what cannot work and what is beaten are gone.

Three policies, one a run (``COMMANDER_LAB_CHOICE``):
  baseline   the rule of today, which the caller names. Answered before any other option is worked out: a second search would spend the budgets
             and caches of the first, and change rows that have nothing to do with the question
  explore    every option as likely as the others, drawn from the seed of the game (owner, 27 Dec 2026: the same deal, the same calls); the same question in
             the same position gives the same answer, so nothing is rolled again
  posture    the option the attributes lean to (posture.py; later a network); level, and at a neutral posture, the baseline

An answer is held until the position it was given in changes in what the caller says matters. Nothing in play asks this module yet."""
from __future__ import annotations

import hashlib
import os
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from .posture import DIMENSIONS

VARIABLE, SEED = "COMMANDER_LAB_CHOICE", "COMMANDER_LAB_CHOICE_SEED"
POLICIES = ("baseline", "explore", "posture")
MEM = "csi_choice"
OWN = "csi_choice_seed"     # in the seat's memory: `seed_of` the game, given at its start. No pilot reads it but to draw, no record holds it
LEAST_CHANCE = .25          # owner, 26 Dec 2026: a win attempt below this is no option for the coin, unless waiting does not better it
QUESTIONS = {               # STRATEGIC-RULES.md; taxes are outside exploration by the owner's word
    "pace": ("fast", "shielded", "patient"),       # drawn once a game: how this seat goes about its win, so that its single calls agree
    "win": ("now", "shield", "wait"), "set_up": ("now", "hold", "develop"), "open_mana": ("play", "answer"), "answer": ("spend", "keep"),
    "removal": ("now", "their_turn", "keep"), "reserve": ("own_win", "anybody"), "build": ("mana", "cards", "commander", "body"),
    "find": ("piece", "engine", "mana", "answer"), "line": ("stay", "switch", "rush"), "life": ("now", "later"),
    "attack": ("attack", "home", "part"), "new_hand": ("wheel", "keep")}


@dataclass(frozen=True)
class Option:
    name: str
    leans: Mapping[str, float] = field(default_factory=dict)     # attribute -> how far this option goes its way, -1 to 1
    tactic: Any = None                                           # tactics.Tactic, for the record


@dataclass(frozen=True)
class Answer:
    question: str
    name: str
    policy: str
    chance: float               # with which the policy gives this answer; 1 where it always does
    offered: tuple[str, ...]    # () under baseline: the others were not worked out
    held: bool = False

    def record(self) -> dict[str, Any]:
        return {"question": self.question, "chosen": self.name, "policy": self.policy, "chance": round(self.chance, 4), "offered": list(self.offered)} \
            | ({"held": True} if self.held else {})


def policy() -> str:
    p = os.environ.get(VARIABLE, "") or "baseline"
    if p not in POLICIES:
        raise ValueError(f"{VARIABLE}={p}: one of {', '.join(POLICIES)}")
    return p


def worth_a_coin(chance: float, later: float | None) -> bool:
    """Whether a win attempt may be left to the coin: one in four, or no better later. ``later``: the chance if we wait; None where nobody worked it out."""
    return chance >= LEAST_CHANCE or later is not None and 0 < chance and later <= chance


def ask(memory: Any, question: str, today: str, options: Callable[[], Sequence[Option]], *, seat: int, turn: int, matters: object = "",
        posture: Mapping[str, float] | None = None) -> Answer:
    """The answer to ``question``. ``today``: what the rule in force says. ``options``: works out the sound options; not called under baseline or while an
    answer is held. ``matters``: what of the position the answer rests on; asked again within a turn only when that has changed."""
    if today not in QUESTIONS[question]:
        raise ValueError(f"{today} is no answer to {question}")
    how = policy()
    if how == "baseline":
        return Answer(question, today, how, 1.0, ())
    held = memory.__dict__.setdefault(MEM, {})
    key = (turn, repr(matters))
    if held.get(question, (None,))[0] == key:
        a = held[question][1]
        return Answer(a.question, a.name, a.policy, a.chance, a.offered, True)
    found = {o.name: o for o in options()}
    if wrong := [n for n in found if n not in QUESTIONS[question]]:
        raise ValueError(f"{wrong} is no answer to {question}")
    names = tuple(n for n in QUESTIONS[question] if n in found)              # in one order, whatever the caller's
    if len(names) < 2:
        a = Answer(question, names[0] if names else today, how, 1.0, names)
    elif how == "explore":
        a = Answer(question, names[_draw(len(names), memory.__dict__.get(OWN, ""), seat, question, key)], how, 1 / len(names), names)
    else:
        a = Answer(question, _leaning(found, names, today, posture or {}), how, 1.0, names)
    held[question] = (key, a)
    return a


def seed_of(game_seed: object) -> str:
    """A game's own seed for draws. A digest, so that nothing of the deal can be read from it."""
    return hashlib.sha256(f"choice|{game_seed}".encode()).hexdigest()[:16]


def _draw(n: int, *what: object) -> int:
    said = "|".join(map(str, (os.environ.get(SEED, "0"), *what)))
    return int.from_bytes(hashlib.sha256(said.encode()).digest()[:8], "big") % n


def _leaning(found: Mapping[str, Option], names: Sequence[str], today: str, posture: Mapping[str, float]) -> str:
    for o in found.values():
        if strange := set(o.leans) - set(DIMENSIONS):
            raise ValueError(f"no such attribute: {', '.join(sorted(strange))}")
    pull = {n: sum(float(posture.get(d, 0.0)) * w for d, w in found[n].leans.items()) for n in names}
    best = max(pull.values())
    top = [n for n in names if pull[n] >= best - 1e-9]
    return today if today in top else top[0]
