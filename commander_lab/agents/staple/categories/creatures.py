"""Creature-based resource engines that fit no other module (owner: lead).

Ragavan, Nimble Pilferer: a one-drop that converts combat damage into a Treasure and an exiled card we may cast.
Its value is front-loaded (turn one with an open attack lane, or dashed for {1}{R} for immediate haste); later it is
a 2/1 that dies to any blocker. In cEDH it is a fast-mana creature that also disrupts the top of a library.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..framework import Advice, CardAdviser, Registry, Threat

if TYPE_CHECKING:  # pragma: no cover
    from ..state import StapleState


def open_attack_lanes(s: "StapleState", power: int = 2) -> int:
    """Opponents with no untapped creature able to block a small attacker profitably (public board only)."""
    n = 0
    for o in s.view.opponents:
        if not o.alive:
            continue
        blockers = [p for p in o.battlefield if p.is_creature and not p.tapped and p.toughness >= 1]
        if not blockers or all(p.power < 1 and p.toughness > power for p in blockers):
            n += 1
    return n


class Ragavan(CardAdviser):
    id = "ragavan"
    category = "creature_engine"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        lanes = open_attack_lanes(s)
        dash = "dash" in str(choice.get("playable_abilities") or "").lower() or "dash" in str(choice).lower()
        if s.early and lanes:
            return [self.advise(choice, 7.0 if s.my_turn_number <= 1 else 5.0,
                                f"early one-drop with {lanes} open lane(s): Treasure plus a stolen card per hit",
                                features={"lanes": lanes, "dash": dash}, timing="main_phase")]
        if lanes and s.my_turn and s.main_phase and s.view.precombat:
            return [self.advise(choice, 3.0, "an open lane this turn (dash gives haste for an immediate hit)",
                                features={"lanes": lanes, "dash": dash}, timing="main_phase")]
        return [self.advise(choice, 0.5, "no open lane: a 2/1 that trades with any blocker", timing="hold",
                            retain=["better as a dash attacker when a lane opens"], features={"lanes": lanes})]

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return 1.0

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone != "opp_battlefield":
            return None
        mine_blockers = [p for p in s.view.me.battlefield if p.is_creature and not p.tapped]
        lvl = "useful" if not mine_blockers else "powerful"
        return Threat(self.card, controller, lvl, 3.5, "treasure and card theft on each hit", restricts=("attack",))


def register(reg: Registry) -> None:
    reg.add(Ragavan("Ragavan, Nimble Pilferer"), kind="bespoke",
            summary="Turn-one attacker that ramps and steals: cast early with an open lane, dash later; block it")
