"""What a deck knows about itself, as data: how it wins, what it wants to draw into, which cards matter."""

from __future__ import annotations

from dataclasses import dataclass

WIN, DRAW, ENGINE = "win", "draw", "engine"


@dataclass(frozen=True)
class Do:
    """One play of a loop or a finish, in words of the model. Colours, targets and what a trigger is aimed at are found by what the
    play leaves; name them only where that says too little."""
    how: str                                          # "cast", "tap" (float its mana), "use" (the ability ``key``)
    card: str | tuple[str, ...] = ()                  # one name, or any of these; empty, to tap: whatever makes mana
    colour: str = ""                                  # the mana it should make
    key: str = ""
    at: str | tuple[str, ...] = ""                    # the name of what it is aimed at, "me": ourselves; any of these: what a trigger that this sets off returns
    itself: bool = False                              # paid with its own mana, as long as it is untapped
    wakes: str = ""                                   # this one stands untapped afterwards
    finds: tuple[str, ...] = ()                       # it searches for one of these

    @property
    def cards(self) -> tuple[str, ...]:
        return (self.card,) if isinstance(self.card, str) else self.card

    @property
    def aims(self) -> tuple[str, ...]:
        return (self.at,) if isinstance(self.at, str) else self.at


@dataclass(frozen=True)
class Recipe:
    """``pieces``: one of each group must resolve, in this order. ``loop`` is repeated until ``finish`` can be done; the finish of an
    engine is repeated in its turn until the game is won, with the mana of the loop."""
    name: str
    aim: str
    pieces: tuple[tuple[str, ...], ...]
    loop: tuple[Do, ...] = ()
    finish: tuple[Do, ...] = ()
    loop_needs: tuple[str | tuple[str, ...], ...] = ()          # each, or one of each group, in play before the loop starts; empty: the first piece
    until: str = ""                                   # "empty library", or "mana": as much as the rest of the recipe may cost
    also: tuple[str, ...] = ()                        # cards it uses that may lie in any zone, the library included
    weight: float = 1.0                               # how good it is among recipes of the same aim


@dataclass(frozen=True)
class Together:
    """One card of each group, all in play or used at once, do more than each alone."""
    name: str
    groups: tuple[frozenset[str], ...]
    weight: float = 1.0

    def part(self, here: frozenset[str]) -> float:
        """How far on it is: 0 with one piece or none, 1 with all."""
        return max(0, sum(bool(g & here) for g in self.groups) - 1) / (len(self.groups) - 1)


@dataclass(frozen=True)
class Deck:
    name: str
    commanders: frozenset[str]
    recipes: tuple[Recipe, ...]
    together: tuple[Together, ...] = ()                          # of a deck without recipes of its own
    loops: tuple[frozenset[str], ...] = ()                       # cards that the model has turned into an endless loop, without a recipe for it
    bare: frozenset[frozenset[str]] = frozenset()                # of these the ones that leave nothing: they end a game only beside an outlet
    piles: tuple[Recipe, ...] = ()                               # what brings the cards of a loop from the library as it dies, beside what gives it up
    outlets: frozenset[str] = frozenset()                        # its cards that turn such a loop into a win
    style: str = "even"                                          # its row of factors in weights.toml
    not_wanted: frozenset[str] = frozenset()                     # never worth casting for itself: it is there for its colours
    never_cast: frozenset[str] = frozenset()                     # not for anything else it brings either: no search is offered it
    keep_lands: tuple[int, int] = (1, 4)                         # of an opening hand
    keep_mana: int = 3                                           # sources of mana, lands included

    def on(self, here: frozenset[str]) -> float:
        """How far on the furthest of its combinations is with these cards, times its weight."""
        return max((c.weight * c.part(here) for c in self.together), default=0.0)

    def weight_of(self, name: str) -> float:
        """Of the best recipe this card is a piece of. One that is only used at the end wherever it lies counts for half: it brings the plan no
        nearer, but without it there is none (Mount Doom, discarded, left Sisay with endless mana and nothing to do with it)."""
        return max((r.weight if any(name in g for g in r.pieces) else 0.5 * r.weight * (name in r.also) for r in self.recipes), default=0.0)


NO_DECK = Deck("unknown", frozenset(), ())
