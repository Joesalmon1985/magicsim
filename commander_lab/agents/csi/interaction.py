"""Shared interaction rules for every CSI pilot: stop a visible opposing combination (brief LEL-001, pod game 2).

An opposing spell on the stack that completes a known line (``data/cedh/lines.toml``, every deck) with the other
pieces already on its controller's battlefield is answered before anything else: stopping an opposing win outranks
keeping a combo piece in hand (CSI precedence level 2). In pod game 2 (16 Dec, Kinnan's turn 6) Blue Farm passed on
Force of Negation with Kinnan, Bonder Prodigy in play and Basalt Monolith on the stack, because the staple layer held
Force for our own line and graded Basalt only once it was in play.
"""

from __future__ import annotations

import tomllib
from functools import lru_cache
from pathlib import Path
from typing import Any

_LINES = Path(__file__).resolve().parents[3] / "data" / "cedh" / "lines.toml"

# counter: which spells it can target (by card type; "any" = every spell; "mv1" = mana value 1; "blue" = blue spell)
COUNTERS: dict[str, tuple[str, ...]] = {
    "Force of Will": ("any",), "Pact of Negation": ("any",), "Mindbreak Trap": ("any",),
    "Force of Negation": ("noncreature",), "Fierce Guardianship": ("noncreature",),
    "Swan Song": ("Instant", "Sorcery", "Enchantment"), "Flusterstorm": ("Instant", "Sorcery"),
    "Dispel": ("Instant",), "Mental Misstep": ("mv1",), "Red Elemental Blast": ("blue",),
    "An Offer You Can't Refuse": ("noncreature",), "Mana Drain": ("any",), "Counterspell": ("any",),
}


@lru_cache(maxsize=1)
def combo_lines() -> tuple[tuple[str, tuple[str, ...], str], ...]:
    with _LINES.open("rb") as f:
        data = tomllib.load(f)
    out = []
    for line in data.get("lines", []):
        if line.get("outcome") in ("win", "engine"):
            out.append((str(line["id"]), tuple(line.get("pieces", [])), str(line.get("outcome"))))
    return tuple(out)


def completes_combo(spell: str, battlefield: set[str]) -> str | None:
    """The id of a line this spell completes with the other pieces already on its controller's battlefield."""
    for lid, pieces, _ in combo_lines():
        if spell in pieces and len(pieces) >= 2 and all(p in battlefield for p in pieces if p != spell):
            return lid
    return None


def can_counter(counter: str, spell: str, catalogue: Any) -> bool:
    kinds = COUNTERS.get(counter)
    if not kinds:
        return False
    card = catalogue.get(spell) if catalogue is not None else None
    types = set((card or {}).get("types") or [])
    for k in kinds:
        if k == "any":
            return True
        if k == "noncreature" and "Creature" not in types:
            return True
        if k == "mv1" and int((card or {}).get("mana_value") or 0) == 1:
            return True
        if k == "blue" and "U" in ((card or {}).get("color_identity") or []):
            return True
        if k in types:
            return True
    return False


def opposing_combo_on_stack(view: Any) -> tuple[str, str, str] | None:
    """(spell name, controller, line id) for the topmost opposing spell on the stack that completes a line."""
    me = view.me.name
    for it in view.stack or []:
        owner = str(it.get("owner") or "")
        if not owner or owner == me or it.get("ability_text"):
            continue
        name = str(it.get("name") or "")
        opp = next((o for o in view.opponents if o.name == owner), None)
        if opp is None:
            continue
        lid = completes_combo(name, {p.name for p in opp.battlefield})
        if lid:
            return name, owner, lid
    return None
