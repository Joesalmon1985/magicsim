"""A fixed card ranking for choices an opponent's spell asks a passive seat to make among that opponent's cards.

Intuition ("target opponent chooses one; put that card into your hand and the rest into your graveyard") and Gifts
Ungiven ("target opponent chooses two of those cards; put the chosen cards into your graveyard") let the opponent
decide. A sensible opponent hands over the card that helps the caster least and bins the ones that help most. The
ranking is deliberately simple and public: the combo pieces in `data/cedh/lines.toml`, then tutors, draw engines, fast
mana, free interaction, other spells and lands. Ties go by name, so the choice never depends on listing order.
"""

from __future__ import annotations

import tomllib
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..decisions import DecisionRequest

_LINES = Path(__file__).resolve().parents[2] / "data" / "cedh" / "lines.toml"

FINISHERS = {
    "Thassa's Oracle", "Demonic Consultation", "Tainted Pact", "Underworld Breach", "Lion's Eye Diamond",
    "Brain Freeze", "Grinding Station", "Flash Photography", "Mnemonic Betrayal", "Finale of Devastation",
    "Basalt Monolith", "Kinnan, Bonder Prodigy",
}
TUTORS = {
    "Demonic Tutor", "Vampiric Tutor", "Imperial Seal", "Mystical Tutor", "Enlightened Tutor", "Worldly Tutor",
    "Gamble", "Diabolic Intent", "Beseech the Mirror", "Intuition", "Gifts Ungiven", "Green Sun's Zenith",
    "Natural Order", "Survival of the Fittest", "Culling the Weak", "Personal Tutor", "Merchant Scroll",
    "Wishclaw Talisman", "Eldritch Evolution", "Chord of Calling", "Crop Rotation", "Tainted Pact",
}
ENGINES = {
    "Necropotence", "Ad Nauseam", "Wheel of Fortune", "Final Fortune", "Rhystic Study", "Mystic Remora",
    "Sevinne's Reclamation", "Smothering Tithe", "Esper Sentinel", "Timetwister", "Windfall", "Faerie Mastermind",
}
FAST_MANA = {
    "Mana Vault", "Sol Ring", "Mana Crypt", "Lotus Petal", "Chrome Mox", "Mox Diamond", "Mox Opal", "Mox Amber",
    "Dark Ritual", "Cabal Ritual", "Rite of Flame", "Simian Spirit Guide", "Grim Monolith", "Jeweled Lotus",
    "Rain of Filth", "Ancient Tomb", "City of Traitors", "Gemstone Caverns",
}
FREE_INTERACTION = {
    "Force of Will", "Force of Negation", "Fierce Guardianship", "Pact of Negation", "Deflecting Swat",
    "Mental Misstep", "Mindbreak Trap", "Snapback", "Misdirection", "Commandeer", "Flusterstorm", "Swan Song",
    "Red Elemental Blast", "Silence", "Grand Abolisher",
}


@lru_cache(maxsize=1)
def line_pieces() -> frozenset[str]:
    with _LINES.open("rb") as f:
        data = tomllib.load(f)
    # pieces of lines that win by themselves; engine lines name ordinary mana rocks (Sol Ring, Mana Vault)
    return frozenset(p for line in data.get("lines", []) if line.get("outcome") == "win" for p in line.get("pieces", []))


def card_rank(name: str) -> int:
    """Higher is more valuable to the card's owner."""
    if name in FINISHERS or name in line_pieces():
        return 100
    if name in TUTORS:
        return 80
    if name in ENGINES:
        return 60
    if name in FAST_MANA:
        return 40
    if name in FREE_INTERACTION:
        return 30
    return 10


def _own_ids(obs: dict[str, Any]) -> set[str]:
    ids: set[str] = set()
    for p in obs.get("board") or []:
        if not p.get("is_you"):
            continue
        for zone in ("hand", "battlefield", "graveyard", "exile", "library"):
            for c in p.get(zone) or []:
                if isinstance(c, dict) and c.get("id"):
                    ids.add(str(c["id"]))
    return ids


def adversarial_pick(req: DecisionRequest) -> tuple[str, str] | None:
    """(choice id, reason) when this seat must pick among an opponent's revealed cards; otherwise None."""
    legal = req.legal
    choices = [c for c in legal.choices if isinstance(c, dict)]
    if not choices or any(c.get("target_type") != "card" or not c.get("id") for c in choices):
        return None
    own = _own_ids(req.observation or {})
    if any(str(c["id"]) in own for c in choices):
        return None
    msg = (req.message or "").lower()
    if "discard" in msg and "graveyard" not in msg:
        return None                      # a discard prompt is about our own cards; never seen for an opponent's
    to_graveyard = any(w in msg for w in ("graveyard", "exile"))
    ranked = sorted(choices, key=lambda c: (card_rank(str(c.get("name"))), str(c.get("name"))))
    pick = ranked[-1] if to_graveyard else ranked[0]
    where = "graveyard" if to_graveyard else "the caster's hand"
    return str(pick["id"]), f"adversarial choice for {where}: {pick.get('name')} (rank {card_rank(str(pick.get('name')))})"
