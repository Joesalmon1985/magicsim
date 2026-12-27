"""A spell that wins by what it does with the board of its caster on this very turn, where no combo line names it: haste for an army that an ability in play
doubles, and a new hand for everybody beside a permanent that deals damage for each card the others draw.

The clock counts an army's attack for the turn after it is made, and a wheel as seven cards for its caster. Both are right without the other half.
"""

from __future__ import annotations

import re
from typing import Any

from . import clock, tonight
from .lines import clean
from .resolve import read_spell

HASTE = re.compile(r"(?:^|\| |, )creatures you control (?:have|gain) haste")
PINGS = re.compile(r"whenever an opponent draws a card[^|]*?deals? (\d+) damage to any target(\. then amass \w+ (\d+))?")
SEVEN = 7


def _text(rules: Any) -> str:
    return " | ".join(clean(tuple(str(r) for r in rules or ())))


def kills(view: Any, opp: Any, seat: clock.Seat, raw: dict[str, Any], name: str, catalogue: Any) -> str:
    """Why the spell ``name`` wins for its caster ``opp`` in the combat of this turn, or takes all of our life; "" where it does neither."""
    card = (catalogue.get(name) if catalogue is not None else None) or {}
    text, before_combat = _text(card.get("rules")), "PRECOMBAT" in str(view.step or "").upper()
    if HASTE.search(text) and before_combat and not any(HASTE.search(_text((catalogue.get(p.name) or {}).get("rules"))) for p in seat.pieces):
        army = clock._army(seat, tonight.mana_left(seat, tonight.tonight_of(opp, seat, raw)), catalogue)
        if army is not None and army[0] <= 1.0:
            return f"{army[1]}, and with {name} it attacks this turn"
    if read_spell(tuple(str(r) for r in card.get("rules") or ()), False).refill:
        others = 1 + sum(bool(getattr(o, "alive", True)) for o in view.opponents if o.name != opp.name)
        for p in opp.battlefield:
            m = PINGS.search(_text((catalogue.get(p.name) or {}).get("rules")))
            if m is None:
                continue
            cards = SEVEN * others
            grown = cards * int(m.group(3) or 0)
            army = max((int(q.power or 0) + grown for q in opp.battlefield if "Army" in q.name and not q.tapped and not q.summoning_sick), default=0) if grown and before_combat else 0
            if cards * int(m.group(1)) + army >= int(view.me.life or 0):
                return f"{name} beside {p.name}: {cards} cards drawn are {cards * int(m.group(1))} damage" + (f" and an army of {army}" if army else "")
    return ""


__all__ = ["kills"]
