"""The decks the CSI layer knows, by their commanders.

The frozen reference pilot names the four cedh-pod-v1 decks (competitive/plans.deck_of), and reads any Rograkh as RogThras.
The two decks of the six-deck brief (docs/briefs/six-deck-training-v7.md) are told apart here, outside the frozen layer."""
from __future__ import annotations

from typing import Iterable

ROGSI, HASHATON = "rogsi", "hashaton"
SILAS = "Silas Renn, Seeker Adept"
HASHATON_CARD = "Hashaton, Scarab's Fist"

# key -> (seat name, decklist)
DECKS = {
    "bluefarm": ("BlueFarm", "decks/benchmark/cedh-pod-v1/bluefarm.txt"),
    "kinnan": ("Kinnan", "decks/benchmark/cedh-pod-v1/kinnan.txt"),
    "rogthras": ("RogThras", "decks/benchmark/cedh-pod-v1/rogthras.txt"),
    "sisay": ("Sisay", "decks/benchmark/cedh-pod-v1/sisay.txt"),
    ROGSI: ("RogSi", "decks/benchmark/cedh-six-v1/rogsi.txt"),
    HASHATON: ("Hashaton", "decks/benchmark/cedh-six-v1/hashaton.txt"),
}
# commanders that are there for their colours alone. Owner's ruling of 26 Dec 2026: RogSi is a turbo deck, and with Silas Renn on the stack it is played
# wrong (docs/cedh/training/PRIMERS.md, P-52): no plan counts on him, and no adviser casts him, whatever else is in hand
COLOURS_ALONE = frozenset({SILAS})
NEW_DECKS = (ROGSI, HASHATON)      # no calibrated keep-plan table yet


def new_deck_of(commanders: Iterable[str]) -> str:
    """'rogsi' or 'hashaton' by the commanders, else '' (the four older decks keep the names they had)."""
    have = set(commanders or ())
    if SILAS in have:
        return ROGSI
    if HASHATON_CARD in have:
        return HASHATON
    return ""
