"""One shape for every tactic a part of the pilot can offer, and the comparison that is competence, not strategy (brief v10, sections 4 and 5;
docs/cedh/architecture/TACTICS-AND-STRATEGY.md).

A ``Tactic`` says what it is for, what it needs, does, costs and leaves, and how sure each number is. It is built from what the pilot saw; a number nobody
worked out is None, never a guess: nor is a list (mana, uses, keeps), where () says "none" and None "not worked out". ``frontier`` drops a tactic only where another one with the same objective and aim is no worse in anything that both
know and better in something. Tactics with different objectives are never compared here: that choice is strategy, and belongs to one place (choice.py).

In play it serves the record alone (plan_point_v2.py)."""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

SCHEMA = "commander-lab/tactic/v1"
OBJECTIVES = ("win", "set-up", "mana", "draw", "find", "recover", "remove", "protect", "hold", "develop")
NOISE = 0.02                # an estimate better by no more than this is no better


@dataclass(frozen=True)
class Figure:
    """A number and whether it is known (counted from open cards) or estimated (it rests on cards or players we cannot see)."""
    value: float
    known: bool = False

    def record(self) -> dict[str, Any]:
        return {"value": round(self.value, 3), "known": self.known}


@dataclass(frozen=True)
class Tactic:
    objective: str                              # one of OBJECTIVES
    aim: str = ""                               # the line, card or permanent it is about; "" where any will do (a win is a win)
    steps: tuple[str, ...] = ()                 # as they are carried out, in order; the first is what is played now
    needs: tuple[str, ...] = ()                 # cards and conditions it stands on
    mana: tuple[tuple[str, int], ...] | None = ()       # what it spends, by colour symbol, "C" for generic
    uses: tuple[str, ...] | None = ()           # cards that leave the hand or board for it
    keeps: tuple[str, ...] | None = ()          # answers in hand still payable after it
    life: int | None = None                     # life it pays
    chance: Figure | None = None                # that it reaches its objective, answers of the opponents left out
    exposure: Figure | None = None              # that an opponent stops it
    next_win: Figure | None = None              # that we win by our next turn once it is done
    turns: Figure | None = None                 # our turns until the objective, 0: this one
    worth: Figure | None = None                 # what reaching it brings, in ``unit``
    price: Figure | None = None                 # what the cards it uses would still have done for us, in ``unit``
    unit: str = ""                              # "turns" (interact/clock.py), "plan" (planner.py), "support" (the advisers' scores); never compared across
    replan: tuple[str, ...] = ()                # what would have to change for the choice to be made again
    by: str = ""                                # the part of the pilot that offers it
    action: tuple[tuple[str, Any], ...] = ()    # the engine action of the first step

    def __post_init__(self) -> None:
        if self.objective not in OBJECTIVES:
            raise ValueError(f"no such objective: {self.objective}")
        for name in ("chance", "exposure", "next_win"):
            f = getattr(self, name)
            if f is not None and not 0 <= f.value <= 1:
                raise ValueError(f"{name} is a probability, not {f.value}")

    def record(self) -> dict[str, Any]:
        out: dict[str, Any] = {"objective": self.objective}
        for name in ("aim", "steps", "needs", "uses", "keeps", "replan", "by"):
            v = getattr(self, name)
            if v:
                out[name] = list(v) if isinstance(v, tuple) else v
        if self.mana:
            out["mana"] = dict(self.mana)
        out |= {name: None for name in ("mana", "uses", "keeps") if getattr(self, name) is None}
        if self.worth is not None or self.price is not None:
            out["unit"] = self.unit
            out |= {name: f.record() for name in ("worth", "price") if (f := getattr(self, name)) is not None}
        if self.life is not None:
            out["life"] = self.life
        for name in ("chance", "exposure", "turns"):
            f = getattr(self, name)
            out[name] = None if f is None else f.record()
        if self.next_win is not None:
            out["next_win"] = self.next_win.record()
        return out


def _less(a: Figure | None, b: Figure | None) -> float | None:
    """-1: a is lower, 1: higher, 0: the same; -.5: lower by no more than the noise of an estimate, which is no advantage. None: one of the two is not
    known. A hair worse still counts as worse: were it called alike, three tactics could each beat the next in a ring, and none would be left."""
    if a is None and b is None:
        return 0
    if a is None or b is None:
        return None
    gap = a.value - b.value
    return 0 if not gap else 1 if gap > 0 else -1 if a.known and b.known or -gap > NOISE else -.5


def _within(a: Iterable[Any] | None, b: Iterable[Any] | None) -> int | None:
    """-1: a is a smaller part of b, 0: the same, 1: b is a smaller part of a; None: neither, or a list nobody worked out. Two such lists are not alike:
    what each spends may be anything."""
    if a is None or b is None:
        return None
    x, y = Counter(a), Counter(b)
    return 0 if x == y else -1 if x <= y else 1 if y <= x else None


def _known(n: int | None) -> Figure | None:
    return None if n is None else Figure(n, True)


def _mana(t: Tactic) -> list[str] | None:
    return None if t.mana is None else [colour for colour, n in t.mana for _ in range(n)]


def _weighed(a: Tactic, b: Tactic) -> tuple[float | None, float | None]:
    """The signs of worth and price; figures in two units say nothing about each other."""
    if a.unit != b.unit and any(f is not None for f in (a.worth, a.price, b.worth, b.price)):
        return None, None
    return _less(b.worth, a.worth), _less(a.price, b.price)


def better(a: Tactic, b: Tactic) -> bool:
    """``a`` reaches what ``b`` is for, at least as well in everything, and better in something. An unknown number on one side alone decides nothing."""
    if a.objective != b.objective or a.aim != b.aim:
        return False
    signs = (_less(b.chance, a.chance), _less(a.exposure, b.exposure), _less(a.turns, b.turns), _less(b.next_win, a.next_win), _less(_known(a.life), _known(b.life)),
             _within(_mana(a), _mana(b)), _within(a.uses, b.uses), _within(b.keeps, a.keeps), *_weighed(a, b))
    return all(s is not None and s <= 0 for s in signs) and any(s == -1 for s in signs)


def frontier(tactics: Iterable[Tactic]) -> tuple[list[Tactic], list[tuple[Tactic, Tactic]]]:
    """(what is left to choose from, in the order given; what was dropped, each with the one that beats it)."""
    every = list(dict.fromkeys(tactics))
    left, dropped = [], []
    for t in every:
        by = next((o for o in every if better(o, t)), None)
        left.append(t) if by is None else dropped.append((t, by))
    return left, dropped
