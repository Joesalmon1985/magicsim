"""Common strategic valuation of permanents and cards.

Mana value is the base approximation, adjusted for power, evasion, commander status,
mana and card generation, tribal synergy, combat threat, protection, abilities,
tokens and counters, and immediate lethal potential.  All adjustments are read from
the agent parameters so they can be tuned.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .view import GameView, HandCard, Perm

DEFAULTS = {
    "v_power": 0.5,
    "v_toughness": 0.15,
    "v_evasion": 1.5,
    "v_commander": 4.0,
    "v_mana": 1.5,
    "v_card_engine": 2.0,
    "v_tribal_payoff": 2.0,
    "v_tribe_member": 0.5,
    "v_protection": 1.0,
    "v_trigger": 0.8,
    "v_activated": 0.5,
    "v_token_discount": 0.6,
    "v_counter": 0.5,
    "v_lethal": 6.0,
    "v_anthem": 2.0,
    "v_deathtouch": 1.0,
    "v_lifelink": 0.5,
    "v_double_strike": 2.0,
}


@dataclass
class Valuer:
    params: dict[str, float] = field(default_factory=dict)
    my_tribes: list[str] = field(default_factory=list)

    def p(self, k: str) -> float:
        return float(self.params.get(k, DEFAULTS.get(k, 0.0)))

    def permanent(self, perm: Perm, view: GameView | None = None) -> float:
        """Strategic value of a permanent on the battlefield (higher = more important)."""
        card = perm.card or {}
        classes = set(card.get("classes", []))
        if perm.is_land and not perm.is_creature:
            base = 0.8 + (0.6 if "color_fixing" in classes else 0) + (1.5 if "activated_ability" in classes else 0)
            return base
        mv = perm.mana_value
        if perm.is_token:
            mv = (perm.power + perm.toughness) / 2.0 * self.p("v_token_discount") + 0.5
        v = float(mv)
        if perm.is_creature:
            v += self.p("v_power") * perm.power + self.p("v_toughness") * perm.toughness
            if perm.keywords & {"flying", "menace", "trample", "can't be blocked", "shadow"}:
                v += self.p("v_evasion") * (1 + perm.power / 6.0)
            if perm.has("deathtouch"):
                v += self.p("v_deathtouch")
            if perm.has("lifelink"):
                v += self.p("v_lifelink")
            if perm.has("double strike"):
                v += self.p("v_double_strike") + perm.power * 0.3
        if perm.is_commander:
            v += self.p("v_commander")
        if "mana_production" in classes and not perm.is_land:
            v += self.p("v_mana")
        if "card_draw" in classes:
            v += self.p("v_card_engine")
        elif "card_selection" in classes:
            v += self.p("v_card_engine") * 0.5
        if "tribal_payoff" in classes:
            v += self.p("v_tribal_payoff")
        if "anthem" in classes:
            v += self.p("v_anthem")
        if self.my_tribes and perm.subtypes & set(self.my_tribes):
            v += self.p("v_tribe_member")
        if perm.keywords & {"indestructible", "hexproof", "shroud", "protection", "ward"}:
            v += self.p("v_protection")
        v += self.p("v_trigger") * len(classes & {"attack_trigger", "combat_damage_trigger", "death_trigger", "etb_trigger"})
        if "activated_ability" in classes:
            v += self.p("v_activated")
        v += self.p("v_counter") * sum(n for k, n in perm.counters.items() if k.startswith("+1"))
        v += float(card.get("value_bonus", 0) or 0)
        if view is not None and perm.is_creature and perm.controller != view.me.name:
            # an opposing creature that could kill us soon is worth more to remove
            dmg = perm.power * (2 if perm.has("double strike") else 1)
            if dmg > 0 and view.me.life <= dmg * 2:
                v += self.p("v_lethal")
            cd = perm.commander_damage.get(view.me.name, 0)
            if perm.is_commander and cd + dmg >= 21:
                v += self.p("v_lethal")
        return round(v, 3)

    def card(self, hc: HandCard) -> float:
        """Value of a card in hand (used for discards, mulligans and casting order)."""
        c = hc.card or {}
        classes = set(c.get("classes", []))
        if hc.is_land:
            return 1.0
        v = float(hc.mana_value) * 0.6 + 1.0
        if hc.power is not None:
            v += 0.3 * hc.power
        for cls, w in (("targeted_removal", 2.0), ("mass_removal", 2.5), ("card_draw", 1.5), ("ramp", 1.5),
                       ("finisher", 2.0), ("tribal_payoff", 1.5), ("anthem", 1.5), ("protection", 1.0)):
            if cls in classes:
                v += w
        v += float(c.get("value_bonus", 0) or 0)
        return round(v, 3)

    def board(self, perms: list[Perm], view: GameView | None = None, creatures_only: bool = False) -> float:
        return round(sum(self.permanent(p, view) for p in perms if p.is_creature or not creatures_only), 3)


def summarise(perm: Perm, valuer: Valuer, view: GameView | None = None) -> dict[str, Any]:
    return {"id": perm.id, "name": perm.name, "value": valuer.permanent(perm, view), "power": perm.power,
            "toughness": perm.toughness}
