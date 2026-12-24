"""What an opponent has shown: the spells this seat saw on the stack, kept for the length of one game.

A search of the caster's choice leaves a card in the hand that is worth more than an unknown one, until a card it could have found
is cast; a commander cast before costs more the next time. Only what the seat itself was shown counts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .resolve import Search, read_spell

FRESH = 1                        # rounds: later on the card is taken for one that did not fit


@dataclass(frozen=True)
class Shown:
    held: tuple[Search, ...] = ()                                # searches whose card is still in the hand
    casts: dict[str, int] = field(default_factory=dict)          # how often each spell was cast


@dataclass
class Cast:
    turn: int
    owner: str
    name: str
    answered: bool = False
    during: str = ""             # whose turn it was: the engine's number is the same for all four players' turns


class Ledger:
    """The opposing spells of this game in the order they were seen."""

    def __init__(self) -> None:
        self.casts: dict[str, Cast] = {}
        self.stack: frozenset[str] = frozenset()

    def note(self, view: Any, answered: Any) -> None:
        """``answered(i, stack)``: whether an answer stands against the spell."""
        stack, here = list(view.stack or []), set()
        for i, it in enumerate(stack):
            who = it.get("controller") or it.get("owner")
            if it.get("ability_text") or not it.get("name") or who in (None, view.me.name):
                continue
            key = str(it.get("id") or f"{who}:{it['name']}:{view.turn}")
            here.add(key)
            c = self.casts.setdefault(key, Cast(int(view.turn or 0), str(who), str(it["name"]), during=str(getattr(view, "active_player", ""))))
            c.answered = bool(answered(i, stack))
        self.stack = frozenset(here)

    def cast_now(self, view: Any) -> int:
        """The opposing spells of the turn under way that this seat saw: at least so many were cast."""
        return sum(1 for c in self.casts.values() if c.turn == int(view.turn or 0) and c.during == str(view.active_player))

    def key(self) -> tuple:
        return len(self.casts), self.stack, sum(c.answered for c in self.casts.values())

    def shown(self, turn: int, catalogue: Any) -> dict[str, Shown]:
        out: dict[str, Shown] = {}
        done = [c for k, c in self.casts.items() if k not in self.stack]
        for who in {c.owner for c in done}:
            mine, held, casts = [c for c in done if c.owner == who], [], {}
            for i, c in enumerate(mine):
                casts[c.name] = casts.get(c.name, 0) + 1
                card = (catalogue.get(c.name) if catalogue is not None else None) or {}
                if c.answered or turn - c.turn > FRESH or not {"Instant", "Sorcery"} & set(card.get("types") or []):
                    continue
                later = [catalogue.get(x.name) for x in mine[i + 1:]]
                held += [w for w, free in read_spell(tuple(str(r) for r in card.get("rules") or ()), False).found
                         if not free and not any(w.finds(x) for x in later)]
            out[who] = Shown(tuple(held), casts)
        return out
