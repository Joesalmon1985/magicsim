"""Mana advisers: permanent acceleration, temporary (burst) mana, mana lands, multipliers, cost reducers, dorks.

Owner: Agent B (reference advisers by the lead: PermanentRock, BurstRock, Ritual).

Strategy in brief
* Permanent acceleration (Sol Ring, Arcane Signet, moxen): deploy as early as possible; it raises every later
  turn's mana. An opening hand with one is worth more. Never sacrifice it to a cost without need. When an
  opposing Collector Ouphe / Null Rod / Stony Silence is out, artifact mana is dead: stop valuing it.
* Temporary acceleration (Dark Ritual, Lotus Petal, Mana Vault's untap economy, Simian Spirit Guide): mana that
  expires is only worth making for a specific follow-up. Identify that follow-up first (a win step, an engine, a
  tutor), otherwise hold the card. Reserve it when an active combination plan needs it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..framework import Advice, CardAdviser, Registry, Threat
from .common import follow_ups, key, line_pieces_wanted, my_artifact_mana_sources

if TYPE_CHECKING:  # pragma: no cover
    from ..state import StapleState

# Opposing permanents that switch off artifact mana abilities (the card is still on the battlefield).
ARTIFACT_MANA_OFF = {"Collector Ouphe", "Null Rod", "Stony Silence", "Karn, the Great Creator", "Damping Sphere"}


def artifact_mana_disabled(s: "StapleState") -> list[str]:
    """Opposing (or our own) permanents that stop artifact mana abilities. Damping Sphere only taxes, ignored."""
    stoppers = ARTIFACT_MANA_OFF - {"Damping Sphere"}
    found = []
    for o in s.view.opponents:
        if o.alive:
            found += [p.name for p in o.battlefield if p.name in stoppers]
    found += [p.name for p in s.view.me.battlefield if p.name in stoppers]
    return found


class PermanentRock(CardAdviser):
    """Permanent mana acceleration (rocks, moxen, signets). params: net (mana gained per turn), cost, mox."""

    id = "permanent_rock"
    category = "permanent_mana"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        off = artifact_mana_disabled(s)
        if off:
            return [self.advise(choice, -3.0, f"artifact mana is switched off by {', '.join(off)}; a dead card now",
                                features={"disabled_by": off}, avoid=[f"{off[0]} stops artifact mana"], timing="hold")]
        net = float(self.p("net", 1))
        score = s.p("scs_rock_early", 8.0) if s.early else s.p("scs_rock_late", 3.0)
        score += 1.0 * (net - 1)
        enables = follow_ups(s, int(net) - int(self.p("cost_mv", 1)), exclude=self.card) if s.my_turn else []
        if enables:
            score += 1.5
        return [self.advise(choice, score, f"permanent acceleration (+{net:g} mana every turn); deploy early",
                            features={"early": s.early, "net": net, "enables": enables[:3]},
                            requires={"mana": self.p("cost", "")}, timing="main_phase")]

    def mulligan(self, s: "StapleState", hand: list[str]) -> float:
        return float(self.p("mulligan", 1.5))

    def threat(self, s: "StapleState", controller: str, zone: str) -> Threat | None:
        if zone == "opp_battlefield" and float(self.p("net", 1)) >= 2:
            return Threat(self.card, controller, "powerful", 3.0, "strong mana acceleration")
        return None


class BurstRock(PermanentRock):
    """A rock whose mana is front-loaded and costs something later (Mana Vault: does not untap, 1 damage a turn
    while tapped; Grim Monolith: {4} to untap). Distinguishes the permanent deployment (cheap, fine early) from
    tapping it (only for a meaningful action this turn)."""

    id = "burst_rock"
    category = "temporary_mana"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        out = super().cast(s, choice)
        if out and out[0].score > 0:
            out[0].explanation += "; its burst is used only for a planned action"
        return out

    def activate(self, s: "StapleState", choice: dict[str, Any], texts: str) -> list[Advice]:
        if "add" not in texts:
            return []
        burst = int(self.p("burst", 3))
        targets = follow_ups(s, burst, exclude=self.card)
        if s.line_ready() is not None or targets:
            return [self.advise(choice, 4.0, f"tap for {burst}: enables {', '.join(targets[:3]) or 'the ready line'}",
                                features={"enables": targets[:3]}, timing="now")]
        return [self.advise(choice, -6.0, "tapping it now would waste mana (no follow-up needs it)",
                            avoid=["mana would expire unused", "it does not untap normally"], timing="hold")]

    def ask(self, s: "StapleState", message: str) -> list[Advice]:
        low = message.lower()
        if "untap" not in low:
            return []
        # Mana Vault: untap for {4} at upkeep only if we can spare it and will use the 3 mana this turn
        spare = s.mana_total >= 4 + int(self.p("untap_spare", 1))
        yes, no = {"choice": "yes"}, {"choice": "no"}
        if spare:
            return [self.advise(yes, 3.0, "untap: spare mana now, burst available later this turn", timing="now")]
        return [self.advise(no, 3.0, "keep the mana for this turn; untapping costs too much now", timing="hold")]


class Ritual(CardAdviser):
    """Temporary mana from a spell (Dark Ritual, Cabal Ritual, Rite of Flame). params: produces, colors, cost."""

    id = "ritual"
    category = "temporary_mana"

    def cast(self, s: "StapleState", choice: dict[str, Any]) -> list[Advice]:
        net = int(self.p("produces", 3)) - int(self.p("cost_mv", 1))
        colors = str(self.p("colors", "B"))
        wanted = line_pieces_wanted(s)
        if s.line_ready() is not None:
            # the win planner sequences rituals inside a ready line; SCS only removes its own hold
            return [self.advise(choice, 2.0, "a line is ready; mana for its steps", band="card", timing="now")]
        enabled = follow_ups(s, net, exclude=self.card, colors=colors)
        if not enabled:
            retain = ["no follow-up becomes affordable; the mana would empty unused"]
            if self.card in wanted:
                retain.append("reserved for an active combination plan")
            return [self.advise(choice, -8.0, "no profitable follow-up this turn; hold", retain=retain,
                                features={"net": net}, timing="hold")]
        best = _rank_follow_up(s, enabled, wanted)
        score = 3.0 + (4.0 if best in wanted else 0.0) + (2.0 if s.early else 0.0)
        return [self.advise(choice, score, f"+{net} {colors} enables {best}", features={"enables": enabled[:4]},
                            target=best, timing="main_phase" if s.stack_empty else "in_response",
                            requires={"mana": self.p("cost", "{B}")})]


def _rank_follow_up(s: "StapleState", names: list[str], wanted: set[str]) -> str:
    from ...competitive.roles import role_of
    order = {"thassas_oracle": 0, "combo_piece": 1, "tutor": 2, "draw_engine": 3, "necropotence": 3, "stax": 4}

    def rank(n: str) -> tuple[int, int, str]:
        a = role_of(n, s.ctx.catalogue).adviser
        return (0 if n in wanted else 1, order.get(a, 9), n)
    return sorted(names, key=rank)[0]


def register(reg: Registry) -> None:
    reg.add(PermanentRock("Sol Ring", net=2, cost="{1}", cost_mv=1, mulligan=2.5), kind="parameterised",
            summary="Best permanent acceleration: deploy turn one; dead under Collector Ouphe/Null Rod")
    reg.add(BurstRock("Mana Vault", net=3, cost="{1}", cost_mv=1, burst=3, mulligan=2.0), kind="bespoke",
            summary="Front-loaded mana: deploy early, tap only for a meaningful action, untap with spare mana")
    reg.add(Ritual("Dark Ritual", produces=3, cost_mv=1, colors="B", cost="{B}"), kind="parameterised",
            summary="Temporary mana: only with an identified follow-up (combo piece, tutor, engine)")
