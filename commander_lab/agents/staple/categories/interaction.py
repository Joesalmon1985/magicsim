"""Interaction advisers: counterspells, free interaction, targeted removal, board wipes, protection, stax.

Owner: Agent D (reference adviser by the lead: Counterspell, with Force of Will's pitch selection).

Division of labour with CCA-001: its ``stack`` specialist decides WHETHER to counter the top opposing object
(+25 + danger) and picks the cheapest applicable counter. The staple counter advisers add what that rule lacks:
(1) a *state-dependent* importance of the opposing object, from the threat grading (a Thassa's Oracle cast into a
60-card library with no Consultation visible is not a win attempt; one cast after Consultation exiled the library
is), so we neither waste a Force on a harmless Game Changer nor hold it against a real win; (2) the choice of the
expendable card for alternative costs, never a piece of a live combination; (3) holding them otherwise.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..framework import Advice, CardAdviser, Registry
from ..threat import opponent_win_imminent, threat_for
from .common import blue_cards_in_hand, key, line_pieces_wanted, name_of, stack_top, top_is_opponents

if TYPE_CHECKING:  # pragma: no cover
    from ..state import StapleState


def stack_importance(s: "StapleState") -> tuple[float, str]:
    """0-10 importance of the top opposing stack object from the threat grading, falling back to CCA-001's
    public-knowledge danger (so both specialists share a scale)."""
    top = stack_top(s)
    if not top or not top_is_opponents(s):
        return 0.0, ""
    nm = name_of(top)
    t = threat_for(s, nm, str(top.get("controller") or top.get("owner") or "")) or threat_for(s, nm)
    if t is not None:
        return t.danger, f"{nm}: {t.level} ({t.reason})"
    try:
        from ...competitive.specialists import danger_of
        return float(danger_of(nm, s.ctx, is_ability=bool(top.get("ability_text")))), f"{nm}: public danger"
    except Exception:  # noqa: BLE001
        return 3.0, nm


class Counterspell(CardAdviser):
    """params: pitch (alternative cost exiles a blue card), free_condition, scope."""

    id = "counterspell"
    category = "counterspell"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        if not top_is_opponents(s):
            return [self.advise(choice, -15.0, "interaction held for a dangerous stack object",
                                retain=["no opposing spell to answer"], timing="hold")]
        imp, why = stack_importance(s)
        win = opponent_win_imminent(s)
        if win is not None and stack_top(s) and name_of(stack_top(s)) == win.card:
            return [self.advise(choice, 30.0, f"stop an imminent win: {win.reason}", band="victory",
                                target=win.card, features={"importance": imp}, timing="in_response")]
        thr = s.p("scs_counter_risk_tolerance", 6.0)
        if imp >= thr:
            return [self.advise(choice, 4.0 + (imp - thr), f"answer {why}", target=name_of(stack_top(s)),
                                features={"importance": imp}, timing="in_response")]
        cost_card = 3.0 if self.p("pitch") else 0.0
        return [self.advise(choice, -(4.0 + cost_card), f"not worth it: {why or 'low importance'}",
                            avoid=["the opposing object is not currently dangerous"],
                            retain=["keep it for a win attempt or a key engine"], features={"importance": imp},
                            timing="hold")]

    def target(self, s: "StapleState", choices: list[dict[str, Any]], message: str) -> list[Advice]:
        low = message.lower()
        if not self.p("pitch") or "exile" not in low or "blue" not in low:
            return []
        wanted = line_pieces_wanted(s)
        blue = set(blue_cards_in_hand(s, exclude=self.card))

        def cost(c: dict[str, Any]) -> tuple[int, int, str]:
            n = name_of(c)
            e = s.ctx.catalogue.get(n) or {}
            essential = 2 if n in wanted else 0
            interaction = 1 if "counter" in " ".join(e.get("rules") or []).lower() else 0
            return (essential, interaction + int(e.get("mana_value") or 0) // 3, n)
        # the engine already restricts the prompt to legal blue cards; prefer ones our catalogue reads as blue
        options = sorted((c for c in choices if name_of(c)), key=lambda c: name_of(c) not in blue)
        if not options:
            return []
        ranked = sorted(options, key=cost)
        out = [self.advise(ranked[0], 8.0, f"pitch {name_of(ranked[0])}: the most expendable blue card",
                           target=name_of(ranked[0]), timing="now")]
        for c in ranked[1:]:
            if name_of(c) in wanted:
                out.append(self.advise(c, -12.0, f"never pitch {name_of(c)}: a live combination piece",
                                       avoid=["combination piece"]))
        return out

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return float(self.p("mulligan", 0.8))


def register(reg: Registry) -> None:
    reg.add(Counterspell("Force of Will", pitch=True, scope="any", mulligan=1.2), kind="bespoke",
            summary="Free counter: stop wins and engines, protect ours; pitch the most expendable blue card")
