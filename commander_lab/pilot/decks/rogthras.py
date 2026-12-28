"""Rograkh and Thrasios: many creatures and Gaea's Cradle, endless mana or Squirrels; Thrasios draws with the mana."""

from .recipe import DRAW, Deck, Do, ENGINE, Recipe

GIRL, EARTHCRAFT, FOREST, CRADLE = "The Unbeatable Squirrel Girl", "Earthcraft", "Forest", "Gaea's Cradle"
WITNESS, SNAP, OBORO, TALON = "Eternal Witness", "Snap", "Oboro Breezecaller", "Talon Gates of Madara"
MANA_OF_CREATURES = ("Enduring Vitality", "Cryptolith Rite")
AT_ONCE = ("Shang-Chi, Master of Kung Fu", "Samut, Hazoret's Champion")          # what came this turn may tap this turn

DECK = Deck(
    name="RogThras",
    commanders=frozenset({"Rograkh, Son of Rohgahh", "Thrasios, Triton Hero"}),
    recipes=(
        Recipe("Oboro, Talon Gates, Cradle", ENGINE, ((TALON,), (CRADLE,), (OBORO,)),
               loop=(Do("tap", CRADLE), Do("use", OBORO, key="untap", at=CRADLE), Do("use", TALON, key="put")), loop_needs=(CRADLE, OBORO, TALON), until="mana", weight=0.8),
        Recipe("Witness, Snap, Cradle", ENGINE, ((CRADLE,), (SNAP,), (WITNESS,)),
               loop=(Do("tap", CRADLE), Do("cast", SNAP, at=WITNESS, wakes=CRADLE), Do("cast", WITNESS)), loop_needs=(CRADLE, WITNESS), until="mana", weight=0.8),
        Recipe("Squirrels and Earthcraft", ENGINE, ((EARTHCRAFT,), (FOREST,), (GIRL,)),
               loop=(*(Do("tap", FOREST), Do("use", EARTHCRAFT, key="untap", at=FOREST)) * 4, Do("use", GIRL, key="squirrels")),
               loop_needs=(GIRL, EARTHCRAFT, FOREST), until="mana", weight=0.7),
        Recipe("Squirrels that tap for mana", ENGINE, (MANA_OF_CREATURES, AT_ONCE, (GIRL,)),
               loop=(Do("use", GIRL, key="squirrels"),), loop_needs=(GIRL,), until="mana"),
        Recipe("cards from what the others do", DRAW, (("Rhystic Study", "Mystic Remora"),), weight=0.4),
    ),
    keep_lands=(1, 5), keep_mana=3)
