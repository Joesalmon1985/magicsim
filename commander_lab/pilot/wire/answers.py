"""Answers in the engine's words, and what it shows afterwards about an action it took back."""

from __future__ import annotations

from typing import Any

POOL = {"W": "WHITE", "U": "BLUE", "B": "BLACK", "R": "RED", "G": "GREEN", "C": "COLORLESS"}
COLOUR_NAMES = {"W": "White", "U": "Blue", "B": "Black", "R": "Red", "G": "Green", "C": "Colorless"}

Answer = dict[str, Any]
NO: Answer = {"choice": "no"}
YES: Answer = {"choice": "yes"}


def choose(key: str) -> Answer:
    return {"choice": key}


def play(key: str, entries: tuple[str, ...] = (), exact: bool = True) -> Answer:
    """A play with the payment to carry out. ``exact``: the bridge may not fill in sources of its own."""
    if not entries:
        return {"choice": key}
    return {"choice": key, "mana_plan": ",".join(entries), **({"auto_tap": False} if exact else {})}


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


def undone(req: Any) -> str:
    """The id of a play the bridge took back just before this prompt, or ""."""
    told = req.observation.get("cancelled")
    return str(told.get("id") or "") if isinstance(told, dict) else ""
