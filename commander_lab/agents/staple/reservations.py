"""Reservations (brief section 8): reasons NOT to play a playable card, or not to spend a resource.

A reservation names what is held (a card, an amount of mana, a protection spell, graveyard cards), why, whether
it is *hard* (a strategic constraint: -60, out-votes card-level value) or *soft* (a preference: -15), the
prerequisite that keeps it valid, and when it expires. The book is re-validated at every decision: a reservation
whose prerequisite no longer holds is released and the release is recorded with its reason, so a card is never
retained indefinitely for a combination that is no longer viable.

Overrides: an immediate winning sequence of our own, or the need to stop an opponent's imminent win, suspends
every reservation for that decision (``suspend``), because both rank above reservations in the precedence order.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable

from .framework import HARD_RESERVATION, SOFT_RESERVATION

if TYPE_CHECKING:  # pragma: no cover
    from .state import StapleState

KINDS = ("card", "mana", "protection", "graveyard", "temporary_mana")


@dataclass
class Reservation:
    id: str                              # stable id, e.g. "card:Thassa's Oracle:oracle_consultation"
    kind: str                            # card | mana | protection | graveyard | temporary_mana
    what: list[str]                      # card names held (or [] for a pure mana reservation)
    reason: str
    owner: str                           # the adviser (card) that created it
    hard: bool = False
    mana: str = ""                       # mana cost string kept available (mana reservations)
    combo: str = ""                      # combination identifier it serves
    created_turn: int = 0
    expires_turn: int | None = None      # released at the start of this turn number (None: only by prerequisite)
    prerequisite: str = ""               # human-readable statement of what keeps it valid
    check: Callable[["StapleState"], bool] | None = field(default=None, repr=False, compare=False)

    @property
    def penalty(self) -> float:
        return HARD_RESERVATION if self.hard else SOFT_RESERVATION

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "kind": self.kind, "what": self.what, "reason": self.reason, "hard": self.hard,
                "mana": self.mana, "combo": self.combo, "created": self.created_turn, "expires": self.expires_turn,
                "prerequisite": self.prerequisite, "owner": self.owner}


@dataclass
class ReservationBook:
    active: dict[str, Reservation] = field(default_factory=dict)
    released: list[dict[str, Any]] = field(default_factory=list)      # bounded history: {id, turn, reason}
    suspended_for: str = ""                                           # this decision only
    stats: dict[str, int] = field(default_factory=lambda: {"created": 0, "released": 0, "honoured": 0,
                                                           "overridden": 0})

    def put(self, r: Reservation) -> None:
        if r.id not in self.active:
            self.stats["created"] += 1
        self.active[r.id] = r

    def release(self, rid: str, turn: int, reason: str) -> None:
        r = self.active.pop(rid, None)
        if r is not None:
            self.stats["released"] += 1
            self.released.append({"id": rid, "turn": turn, "reason": reason})
            if len(self.released) > 60:
                del self.released[:20]

    def validate(self, s: "StapleState") -> None:
        """Drop expired reservations and those whose prerequisite failed (with the reason recorded)."""
        self.suspended_for = ""
        for rid, r in list(self.active.items()):
            if r.expires_turn is not None and s.turn >= r.expires_turn:
                self.release(rid, s.turn, "expired")
                continue
            if r.kind in ("card", "protection") and r.what and not any(
                    s.in_hand(n) or s.controls(n) or n in s.graveyard_names for n in r.what):
                self.release(rid, s.turn, "card no longer available")
                continue
            if r.check is not None:
                try:
                    ok = bool(r.check(s))
                except Exception:  # noqa: BLE001 - a broken prerequisite releases rather than holds forever
                    ok = False
                if not ok:
                    self.release(rid, s.turn, f"prerequisite failed: {r.prerequisite or 'combination no longer viable'}")

    def suspend(self, reason: str) -> None:
        if self.active and not self.suspended_for:
            self.stats["overridden"] += 1
        self.suspended_for = reason

    def holding(self, name: str) -> list[Reservation]:
        if self.suspended_for:
            return []
        return [r for r in self.active.values() if name in r.what and r.kind in ("card", "protection", "graveyard")]

    def mana_reserved(self) -> list[Reservation]:
        if self.suspended_for:
            return []
        return [r for r in self.active.values() if r.kind == "mana" and r.mana]

    def snapshot(self) -> list[dict[str, Any]]:
        return [r.to_dict() for r in self.active.values()]


def book_of(memory: Any) -> ReservationBook:
    """The per-game book lives on the agent's Memory (reset with it at game start)."""
    b = memory.__dict__.get("scs_book")
    if b is None:
        b = ReservationBook()
        memory.__dict__["scs_book"] = b
    return b
