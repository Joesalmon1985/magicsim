"""Kinnan: a big artifact and its commander make endless mana; the commander digs with it."""

from .recipe import Deck, Do, ENGINE, Recipe

MONOLITH, KINNAN, OUTLET = "Basalt Monolith", "Kinnan, Bonder Prodigy", "Stonework Packbeast"
GRIM, NYXBLOOM = "Grim Monolith", "Nyxbloom Ancient"
HORROR = "Hullbreaker Horror"
RICH = ("Sol Ring", GRIM, "Mana Vault", MONOLITH)
CHEAP = ("Arcane Signet", "Mox Opal", "Mox Amber", "Fellwar Stone", "Simic Signet", "Talisman of Curiosity")          # not the Moxen that eat a card each time
ROCKS = RICH + CHEAP

DECK = Deck(
    name="Kinnan",
    commanders=frozenset({KINNAN}),
    recipes=(
        Recipe("endless mana", ENGINE, ((KINNAN,), (MONOLITH,)),
               loop=(Do("use", MONOLITH, key="untap", itself=True),), loop_needs=(KINNAN, MONOLITH), until="mana"),
        Recipe("endless mana of any colour", ENGINE, ((KINNAN,), (MONOLITH,), (OUTLET,)),
               loop=(Do("use", MONOLITH, key="untap", itself=True),), loop_needs=(KINNAN, MONOLITH), until="mana", weight=0.5),
        Recipe("three times the mana, Grim Monolith", ENGINE, ((GRIM,), (NYXBLOOM,)),
               loop=(Do("use", GRIM, key="untap", itself=True),), loop_needs=(NYXBLOOM, GRIM), until="mana", weight=0.8),
        Recipe("three times the mana, Basalt Monolith", ENGINE, ((MONOLITH,), (NYXBLOOM,)),
               loop=(Do("use", MONOLITH, key="untap", itself=True),), loop_needs=(NYXBLOOM, MONOLITH), until="mana", weight=0.8),
        Recipe("two artifacts that return each other", ENGINE, ((HORROR,), RICH, CHEAP),
               loop=(Do("cast", ROCKS, at=ROCKS), Do("tap", ROCKS)) * 2, loop_needs=(HORROR,), until="mana", weight=0.7),
    ),
    keep_lands=(1, 5), keep_mana=3)
