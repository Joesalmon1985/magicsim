"""Combination advisers: combo pieces, finishers, graveyard recursion, copy, blink and untap effects.

Owner: Agent E (reference adviser by the lead: ThassasOracle).

CCA-001's win planner executes catalogued lines (+150/+160 per step); these advisers never compete with it.
They add what a generic pilot lacks: recognising that a playable piece is worth more held (a reservation with a
prerequisite and an expiry), releasing that hold when the combination is no longer viable, the justified
alternative uses of a piece, and recognising the same pieces on an opponent's side from public facts only.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..framework import Advice, CardAdviser, Registry, Threat
from ..reservations import Reservation
from .common import deck_combos

if TYPE_CHECKING:  # pragma: no cover
    from ..state import StapleState


def devotion_to_blue(perms: list[Any]) -> int:
    n = 0
    for p in perms:
        cost = str((p.card or {}).get("mana_cost") or "")
        n += cost.count("{U}") + cost.count("{U/")
    return n


class ThassasOracle(CardAdviser):
    id = "thassas_oracle"
    category = "combo_finisher"
    PARTNERS = ("Demonic Consultation", "Tainted Pact")

    def _partners_available(self, s: "StapleState") -> list[str]:
        return [p for p in self.PARTNERS if s.in_hand(p)]

    def _deck_partners(self, s: "StapleState") -> list[str]:
        return [p for p in self.PARTNERS if p in set(s.deck_cards)]

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        dev = devotion_to_blue(s.view.me.battlefield) + 2       # Oracle itself contributes {U}{U}
        lib = s.library_size
        if lib <= dev:
            return [self.advise(choice, 120.0, f"wins now: library {lib} <= devotion {dev}", band="victory",
                                features={"library": lib, "devotion": dev}, timing="now")]
        partners = self._partners_available(s)
        if partners:
            # the win planner casts Oracle as a line step (+150) and answers its trigger with the partner;
            # SCS only states that casting Oracle WITHOUT that plan wastes the win
            return [self.advise(choice, -20.0, f"cast only as the line with {partners[0]} (planner sequences it)",
                                band="reservation", combos=["oracle_consultation" if "Consultation" in partners[0]
                                                            else "oracle_pact"],
                                retain=["required for an active winning plan"], timing="hold")]
        live = [p for p in self._deck_partners(s) if p in s.library_assumed]
        if live:
            return [self.advise(choice, -60.0, f"held: {', '.join(live)} still in the library; casting it now "
                                               f"spends our win", band="reservation", combos=["oracle_consultation"],
                                retain=[f"{live[0]} can still be drawn or tutored"], timing="hold")]
        # no partner left anywhere: Oracle is a 1/3 blocker with scry; justified only late as card selection
        if not s.early and s.stack_empty and s.my_turn:
            return [self.advise(choice, 1.0, "no partner left in the deck; a body and card selection",
                                features={"partners": "gone"}, timing="main_phase")]
        return [self.advise(choice, -5.0, "no reason to cast it yet", timing="hold")]

    def reserve(self, s: "StapleState") -> list[Reservation]:
        name = self.card

        def still_viable(st: "StapleState") -> bool:
            return st.in_hand(name) and any(p in st.library_assumed or st.in_hand(p) for p in self.PARTNERS)
        if not s.in_hand(name) or not self._deck_partners(s) or not still_viable(s):
            return []
        return [Reservation(id=f"card:{name}:oracle_partner", kind="card", what=[name], hard=True,
                            reason="Thassa's Oracle is the win with Consultation or Tainted Pact", owner=name,
                            combo="oracle_consultation", created_turn=s.turn,
                            prerequisite="a partner (Consultation or Tainted Pact) is in hand or in the library",
                            check=still_viable)]

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        opp = s.view.opponent(controller)
        if opp is None:
            return None
        dev = devotion_to_blue(opp.battlefield) + (0 if zone == "opp_battlefield" else 2)
        lib = opp.library_size
        if zone == "opp_stack":
            if lib <= dev:
                return Threat(self.card, controller, "remove_now", 10.0,
                              f"wins on resolution: library {lib} <= devotion {dev}")
            return Threat(self.card, controller, "imminent", 8.0,
                          f"a win if they follow with Consultation/Pact in response (library {lib})")
        return Threat(self.card, controller, "powerful", 3.0, "win piece outside a line")

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return 1.5 if self._partners_available(s) else 0.3


def register(reg: Registry) -> None:
    reg.add(ThassasOracle("Thassa's Oracle"), kind="bespoke",
            summary="Win with Consultation/Pact; reserved while a partner is live; never cast as a mere creature early")
