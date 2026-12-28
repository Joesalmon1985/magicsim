"""What a deck knows about itself, as data: how it wins, what it wants to draw into, which cards matter."""

from __future__ import annotations

from dataclasses import dataclass

WIN, DRAW, ENGINE = "win", "draw", "engine"


@dataclass(frozen=True)
class Do:
    """One turn of a loop, in words of the model: cast a card (from wherever it may be cast), or use its mana ability."""
    how: str                                          # "cast", "tap" (float its mana), "use" (the ability ``key``)
    card: str
    colour: str = ""                                  # the mana it should make
    key: str = ""
    at: str = ""                                      # "me": aim it at ourselves
    itself: bool = False                              # paid with its own mana, as long as it is untapped


@dataclass(frozen=True)
class Recipe:
    """``pieces``: one of each group must resolve, in this order. ``loop`` is repeated until ``finish`` can be done."""
    name: str
    aim: str
    pieces: tuple[tuple[str, ...], ...]
    loop: tuple[Do, ...] = ()
    finish: tuple[Do, ...] = ()
    loop_needs: tuple[str, ...] = ()                  # on the battlefield before the loop can start; empty: the first piece
    until: str = ""                                   # "empty library", or "mana": as much as the rest of the recipe may cost
    also: tuple[str, ...] = ()                        # cards it uses that may lie in any zone, the library included
    weight: float = 1.0                               # how good it is among recipes of the same aim


@dataclass(frozen=True)
class Deck:
    name: str
    commanders: frozenset[str]
    recipes: tuple[Recipe, ...]
    style: str = "even"                                          # its row of factors in weights.toml
    not_wanted: frozenset[str] = frozenset()                     # never worth casting for itself: it is there for its colours
    keep_lands: tuple[int, int] = (1, 4)                         # of an opening hand
    keep_mana: int = 3                                           # sources of mana, lands included

    def weight_of(self, name: str) -> float:
        """Of the best recipe this card is a piece of."""
        return max((r.weight for r in self.recipes for g in r.pieces if name in g), default=0.0)


NO_DECK = Deck("unknown", frozenset(), ())
