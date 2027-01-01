"""The decks, found by their commanders; for any other list, what the recipes of all decks can do with its cards."""

from collections.abc import Iterable
from dataclasses import replace

from ..cards import find
from . import bluefarm, hashaton, kinnan, made, rogsi, rogthras, sisay
from . import outlets, together
from .recipe import DRAW, Deck, Do, ENGINE, NO_DECK, Recipe, Together, WIN

DECKS = (rogsi.DECK, kinnan.DECK, hashaton.DECK, sisay.DECK, rogthras.DECK, bluefarm.DECK)


def deck_of(commanders: tuple[str, ...]) -> Deck:
    return next((d for d in DECKS if d.commanders == frozenset(commanders)), NO_DECK)


def deck_from(commanders: tuple[str, ...], names: Iterable[str], lands: int = 0) -> Deck:
    """The deck described for these commanders, else one put together: every recipe of the others whose cards are in this list, each group
    narrowed to those that are. ``lands``: how many it has; a deck with many keeps slower hands."""
    if (known := deck_of(commanders)) is not NO_DECK:
        return known
    own = frozenset(names) | frozenset(commanders)
    found: dict[tuple[str, tuple[tuple[str, ...], ...]], Recipe] = {}
    for r in (r for d in DECKS for r in d.recipes):
        if (fit := _narrowed(r, own)) is not None:
            found.setdefault((fit.aim, fit.pieces), fit)
    loops, ends = made.loops_of(own), outlets.of_list(own)
    bare = tuple(t for t in made.loops_of(own, bare=True) if any(outlets.by_itself(find(n)) for n in ends - frozenset().union(*t.groups)))
    sets = [tuple(frozenset().union(*t.groups) for t in ts) for ts in (loops, bare)]
    free = tuple(sorted(n for n in own if outlets.gives_up(find(n))))
    piles = tuple(Recipe(f"what {n} brings", ENGINE, (free, (n,))) for n in sorted(own) if free and (loops or bare) and outlets.piled(find(n)))
    return Deck("put together", frozenset(commanders), (*found.values(), *made.of_list(own, found.values())), (*together.of_list(own), *(t for t in loops if len(t.groups) > 1), *(Together(r.name, tuple(map(frozenset, r.pieces)), made.ENDS) for r in piles), *made.ending(loops, ends), *made.ending(bare, frozenset(n for n in ends if outlets.by_itself(find(n))))),
                loops=(*sets[0], *sets[1]), bare=frozenset(sets[1]), piles=piles, outlets=ends if loops or bare else frozenset(), keep_lands=(2, 5) if lands >= 32 else (1, 5))


def _narrowed(r: Recipe, own: frozenset[str]) -> Recipe | None:
    pieces = tuple(tuple(n for n in group if n in own) for group in r.pieces)
    needs = [group if isinstance(group, tuple) else (group,) for group in r.loop_needs]
    done = [do.cards for do in (*r.loop, *r.finish) if do.cards]
    if not all(pieces) or not set(r.also) <= own or not all(own & set(group) for group in (*needs, *done)):
        return None
    return replace(r, pieces=pieces)


__all__ = ["DECKS", "DRAW", "Deck", "Do", "ENGINE", "NO_DECK", "Recipe", "WIN", "deck_from", "deck_of"]
