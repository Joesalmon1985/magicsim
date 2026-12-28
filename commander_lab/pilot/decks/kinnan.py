"""Kinnan: a big artifact and its commander make endless mana; the commander digs with it."""

from .recipe import Deck, Do, ENGINE, Recipe

MONOLITH, KINNAN, OUTLET = "Basalt Monolith", "Kinnan, Bonder Prodigy", "Stonework Packbeast"

DECK = Deck(
    name="Kinnan",
    commanders=frozenset({KINNAN}),
    recipes=(
        Recipe("endless mana", ENGINE, ((KINNAN,), (MONOLITH,)),
               loop=(Do("use", MONOLITH, key="untap", itself=True),), loop_needs=(KINNAN, MONOLITH), until="mana"),
        Recipe("endless mana of any colour", ENGINE, ((KINNAN,), (MONOLITH,), (OUTLET,)),
               loop=(Do("use", MONOLITH, key="untap", itself=True),), loop_needs=(KINNAN, MONOLITH), until="mana", weight=0.5),
    ),
    keep_lands=(1, 5), keep_mana=3)
