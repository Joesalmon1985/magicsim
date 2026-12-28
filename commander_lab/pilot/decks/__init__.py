"""The decks, found by their commanders."""

from . import hashaton, kinnan, rogsi, sisay
from .recipe import DRAW, Deck, Do, ENGINE, NO_DECK, Recipe, WIN

DECKS = (rogsi.DECK, kinnan.DECK, hashaton.DECK, sisay.DECK)


def deck_of(commanders: tuple[str, ...]) -> Deck:
    return next((d for d in DECKS if d.commanders == frozenset(commanders)), NO_DECK)


__all__ = ["DECKS", "DRAW", "Deck", "Do", "ENGINE", "NO_DECK", "Recipe", "WIN", "deck_of"]
