"""Sisay: she finds legends. Emiel blinks Derevi, who untaps what makes the mana; Mount Doom then burns the table."""

from .recipe import Deck, ENGINE, Recipe

SISAY, EMIEL, DEREVI, DOOM = "Sisay, Weatherlight Captain", "Emiel the Blessed", "Derevi, Empyrial Tactician", "Mount Doom"
IORETH, MARVIN, SELVALA = "Ioreth of the Healing House", "Marvin, Murderous Mimic", "Selvala, Heart of the Wilds"
SOURCES = ("Gaea's Cradle", "Bloom Tender", SELVALA)
HASTE = ("Samut, Hazoret's Champion", "Tyvar, Jubilant Brawler", "Shang-Chi, Master of Kung Fu")

DECK = Deck(
    name="Sisay",
    commanders=frozenset({SISAY}),
    recipes=(
        Recipe("Sisay, to search with", ENGINE, ((SISAY,),), weight=0.4),
        Recipe("Derevi untaps the source", ENGINE, ((SISAY,), SOURCES, (DEREVI,), (EMIEL,)), also=(DOOM,)),
        Recipe("Emiel brings the source back", ENGINE, ((SISAY,), HASTE, (SELVALA, "Bloom Tender"), (EMIEL,)), also=(DOOM,), weight=0.9),
        Recipe("Ioreth and Marvin", ENGINE, ((SISAY,), ("Relic of Legends", SELVALA), (IORETH,), (MARVIN,)), also=(DOOM,), weight=0.8),
    ),
    keep_lands=(1, 4), keep_mana=3)
