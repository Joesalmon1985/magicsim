"""Sisay: she finds legends. Emiel blinks Derevi, who untaps what makes the mana; Mount Doom then burns the table."""

from .recipe import Deck, Do, ENGINE, Recipe

SISAY, EMIEL, DEREVI, DOOM = "Sisay, Weatherlight Captain", "Emiel the Blessed", "Derevi, Empyrial Tactician", "Mount Doom"
IORETH, MARVIN, SELVALA = "Ioreth of the Healing House", "Marvin, Murderous Mimic", "Selvala, Heart of the Wilds"
KINNAN, VAULT = "Kinnan, Bonder Prodigy", "Mana Vault"         # one mana more for the Vault pays for more than the blink
SOURCES = ("Gaea's Cradle", "Bloom Tender", SELVALA)
HASTE = ("Samut, Hazoret's Champion", "Tyvar, Jubilant Brawler", "Shang-Chi, Master of Kung Fu")

MANA, BLINK = Do("tap"), Do("use", EMIEL, key="blink")
BURN = (Do("use", DOOM, key="ping"), Do("use", EMIEL, key="blink", at=DEREVI, wakes=DOOM))
LEGENDS = "untap legends"

DECK = Deck(
    name="Sisay",
    commanders=frozenset({SISAY}),
    recipes=(
        Recipe("Sisay, to search with", ENGINE, ((SISAY,),), weight=0.4),
        Recipe("Derevi untaps the source", ENGINE, ((SISAY,), SOURCES, (DEREVI,), (EMIEL,)),
               loop=(MANA, BLINK), loop_needs=(SOURCES, DEREVI, EMIEL), until="mana", finish=BURN, also=(DOOM,)),
        Recipe("Derevi untaps the Vault", ENGINE, ((SISAY,), (KINNAN,), (VAULT,), (DEREVI,), (EMIEL,)),
               loop=(MANA, BLINK), loop_needs=(KINNAN, VAULT, DEREVI, EMIEL), until="mana", finish=BURN, also=(DOOM,), weight=0.8),
        Recipe("Emiel brings the source back", ENGINE, ((SISAY,), HASTE, (SELVALA, "Bloom Tender"), (EMIEL,)),
               loop=(MANA, BLINK), loop_needs=(HASTE, (SELVALA, "Bloom Tender"), EMIEL), until="mana", finish=BURN, also=(DOOM, DEREVI), weight=0.9),
        Recipe("Ioreth and Marvin", ENGINE, ((SISAY,), ("Relic of Legends", SELVALA), (IORETH,), (MARVIN,)),
               loop=(MANA, Do("use", MARVIN, key=f"{LEGENDS} of {IORETH}"), MANA, Do("use", IORETH, key=LEGENDS)),
               loop_needs=(("Relic of Legends", SELVALA), IORETH, MARVIN), until="mana",
               finish=BURN, also=(DOOM, EMIEL, DEREVI), weight=0.8),
    ),
    keep_lands=(1, 4), keep_mana=3)
