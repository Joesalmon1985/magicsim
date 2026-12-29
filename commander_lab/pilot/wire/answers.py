"""Answers in the engine's words, and what it shows afterwards about an action it took back."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

POOL = {"W": "WHITE", "U": "BLUE", "B": "BLACK", "R": "RED", "G": "GREEN", "C": "COLORLESS"}
# As a plan: the bridge keeps it for the next payment it is asked for, where it would tap a permanent before it looks at the pool.
WHAT_FLOATS = tuple(POOL[c] for c in "CWUBRG")
COLOUR_NAMES = {"W": "White", "U": "Blue", "B": "Black", "R": "Red", "G": "Green", "C": "Colorless"}

Answer = dict[str, Any]
NO: Answer = {"choice": "no"}
YES: Answer = {"choice": "yes"}


def choose(key: str) -> Answer:
    return {"choice": key}


def play(key: str, entries: tuple[str, ...] = (), exact: bool = True, ability: str = "") -> Answer:
    """A play with the payment to carry out. ``exact``: the bridge may not fill in sources of its own. ``ability``: the words of
    the one that is meant, where a permanent has several; else the bridge takes the first."""
    out: Answer = {"choice": key, **({"text": ability} if ability else {})}
    return {**out, "mana_plan": ",".join(entries), **({"auto_tap": False} if exact else {})} if entries else out


def block(pairs: list[tuple[str, str]]) -> Answer:
    """All at once: the engine asks for blockers a single time."""
    return {"blockers": ",".join(f"{b}:{a}" for b, a in pairs)}


def float_mana(key: str) -> Answer:
    return {"choice": "mana:" + key}


def amount(n: int) -> Answer:
    return {"amount": n}


def amounts(ns: list[int]) -> Answer:
    return {"amounts": ns}


def spell_out(text: str) -> Answer:
    return {"text": text}


def tap(key: str, ability: int | None) -> str:
    return key if ability is None else f"{key}:{ability}"


def convoke(key: str, pays: str) -> str:
    return f"convoke:{key}:{pays}"


@dataclass(frozen=True)
class Outcome:
    """What became of a play of ours."""
    id: str
    state: str                          # accepted, on_stack, resolved, undone, refused, countered, fizzled, left_stack
    why: str = ""

    @property
    def undone(self) -> bool:
        return self.state in ("undone", "refused")

    @property
    def failed(self) -> bool:
        """It was cast, and it left the stack without its effect."""
        return self.state in ("countered", "fizzled", "left_stack")


def numbered(req: Any) -> bool:
    """A bridge that numbers its prompts also gives receipts and keeps exact payments apart."""
    return req.prompt is not None


def outcomes(req: Any) -> tuple[Outcome, ...]:
    """From the receipts; a record made before there were any tells only of the play taken back last."""
    if numbered(req) or req.receipts:
        return tuple(Outcome(str(r.get("id") or ""), str(r.get("state")), str(r.get("reason") or r.get("by") or "")) for r in req.receipts)
    told = req.observation.get("cancelled")
    return (Outcome(str(told.get("id") or ""), "undone", str(told.get("reason") or "")),) if isinstance(told, dict) else ()
