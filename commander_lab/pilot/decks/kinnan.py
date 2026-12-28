"""Kinnan: a big artifact and its commander make endless mana; the commander digs with it."""

from .recipe import Deck, Do, ENGINE, Recipe

MONOLITH, KINNAN, OUTLET, FINDER = "Basalt Monolith", "Kinnan, Bonder Prodigy", "Stonework Packbeast", "Chord of Calling"

DECK = Deck(
    name="Kinnan",
    commanders=frozenset({KINNAN}),
    recipes=(
        Recipe("endless mana of any colour", ENGINE, ((KINNAN,), (MONOLITH,), (OUTLET,)),
               loop=(Do("use", MONOLITH, key="untap"),), loop_needs=(KINNAN, MONOLITH), until="mana"),
    ),
    worth={MONOLITH: 4.0, OUTLET: 2.5, FINDER: 2.0},
    keep_lands=(1, 5), keep_mana=3)
