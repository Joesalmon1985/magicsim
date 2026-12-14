"""Card-advantage advisers: recurring and immediate draw, life-for-cards engines, tutors.

Owner: Agent C (reference adviser by the lead: RhysticStudy, a recurring tax engine).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..framework import Advice, CardAdviser, Registry, Threat

if TYPE_CHECKING:  # pragma: no cover
    from ..state import StapleState


class TaxDrawEngine(CardAdviser):
    """Rhystic Study / Mystic Remora style: an opponent's spell draws us a card unless they pay. params: tax."""

    id = "tax_draw_engine"
    category = "recurring_card_advantage"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        opp_casters = sum(1 for o in s.view.opponents if o.alive and o.hand_size > 0)
        score = (s.p("scs_draw_engine_early", 7.0) if s.early else s.p("scs_draw_engine_late", 3.0))
        score += 0.5 * opp_casters - 1.0
        return [self.advise(choice, score, f"recurring card advantage from {opp_casters} opponents; deploy early",
                            features={"opponents_with_cards": opp_casters}, timing="main_phase")]

    def ask(self, s: "StapleState", message: str) -> list[Advice]:
        low = message.lower()
        if "draw" in low:      # our trigger: drawing is free unless Bowmasters punishes it
            bow = [o for o in s.view.opponents if o.alive and any(p.name == "Orcish Bowmasters" for p in o.battlefield)]
            if bow and s.life <= s.p("scs_bowmasters_life_floor", 8):
                return [self.advise({"choice": "no"}, 3.0, "decline: Orcish Bowmasters pings us at low life")]
            return [self.advise({"choice": "yes"}, 4.0, "accept the free card", timing="now")]
        return []

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return float(self.p("mulligan", 1.5))

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone != "opp_battlefield":
            return None
        casting = s.opp_hand_cards()
        lvl = "useful" if casting >= 6 else "powerful"
        return Threat(self.card, controller, lvl, 5.0, "draws its controller a card per untaxed spell",
                      restricts=("cast",))


def register(reg: Registry) -> None:
    reg.add(TaxDrawEngine("Rhystic Study", tax=1, mulligan=1.8), kind="parameterised",
            summary="Recurring draw engine: deploy early, accept draws, recognise and pay its tax when it matters")
