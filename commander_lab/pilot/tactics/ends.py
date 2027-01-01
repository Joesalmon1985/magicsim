"""Which ways to win a deck still has: each needs its cards in reach, from what is held to what may still be drawn."""

from __future__ import annotations

from functools import lru_cache
from math import prod

from ..cards import find
from ..cards import vocabulary as v
from ..cards.card import Card
from ..decks.recipe import Deck, ENGINE, Recipe, WIN
from ..model.rules import matches
from ..model.rules import power as size
from ..model.state import State
from . import combat, facts

BURIED = 0.4                                          # a way with a card in the graveyard that something else must fetch first
NEXT = 3.0                                            # each further way counts so many times less than the one before it
SLACK = 2                                             # an army that needs more than one turn meets new creatures and is not always there: twice as long as it looks
SEEN = 12                                             # turns we count on needing when nothing we have shows how the game ends


class _One:
    """A deck as a key by itself: to hash its contents takes long, and it is asked for very often."""
    def __init__(self, deck: Deck) -> None:
        self.deck = deck

    def __hash__(self) -> int:
        return id(self.deck)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _One) and other.deck is self.deck


def ways_left(state: State, deck: Deck) -> float:
    """The best way that is open counts most, the fifth next to nothing. A deck without a known way has none to lose."""
    if state.won or not deck.recipes:
        return 0.0
    me = state.me
    near = frozenset(t.card.name for zone in (state.hand, me.battlefield, me.command) for t in zone) | {i.card.name for i in state.stack if i.mine and i.is_spell}
    lost = frozenset(t.card.name for t in me.graveyard)
    known = _telling(state.unseen) | frozenset(n for n in near | lost if _tells(n))
    tells = _pieces(_One(deck)) | known
    return _count(_One(deck), (state.unseen | near) & tells, lost & tells)


def runs_out(state: State) -> float:
    """The part of the turns we still need for which the library has no card left: at the draw we cannot make we lose. Nothing to
    fear for who wins with an empty library and has the card for it, in hand, in play or among those still to be drawn."""
    left, each = cards_left(state), _each_turn(state)
    if state.won or left >= SEEN * each:
        return 0.0
    if any(_wins_empty(n) for n in (*(t.card.name for z in (state.hand, state.me.battlefield, state.me.command) for t in z), *state.unseen)):
        return 0.0 if state.active in ("", state.me.name) else max(0, each - left) / each                 # the draw of our turn comes before the card can be cast
    turns = _turns_needed(state)
    need = each * (1 if turns == 1 else min(SEEN, SLACK * turns))
    return (max(0, need - left) / need) ** 2                                      # the first that is missing is far away, the last is the game


def cards_left(state: State) -> int:
    """The library once our own abilities that wait on the stack have resolved: what they make us draw is as good as drawn, though the
    model may have stopped before it."""
    return state.me.library_size - sum(e.n for i in state.stack if i.mine and not i.is_spell for e in facts.words(i.effects)
                                       if isinstance(e, v.Draw) and e.who == v.YOU and not e.may and isinstance(e.n, int))


def _each_turn(state: State) -> int:
    """Cards that leave our library every turn whether we like it or not: the draw, and what our own permanents make us draw then."""
    mine = [t.card for t in state.me.battlefield]
    return 1 + sum(e.n for c in mine for t in c.triggers if t.when in (v.UPKEEP, v.DRAW_STEP) and t.who == v.YOU and not t.may
                   for e in t.effects if isinstance(e, v.Draw) and e.who == v.YOU and isinstance(e.n, int))


def _turns_needed(state: State) -> int:
    """Our own turns until our creatures have attacked everybody to death, as they stand now and with what stands against them."""
    army = sorted((size(state, t) for t in state.me.battlefield if t.card.is_creature and "defender" not in t.card.keywords), reverse=True)
    due = 0
    for turn in range(1, SEEN):
        due += sum(p for p in army[sum(b.card.is_creature for o in state.others for b in o.battlefield if o.life > 0):] if p > 0)
        if due >= sum(max(0, o.life) for o in state.others):
            return turn
    return SEEN


@lru_cache(maxsize=65536)
def _count(one: _One, here: frozenset[str], lost: frozenset[str]) -> float:
    recipes = one.deck.recipes
    helpers = [find(n) for n in here if _brings_back(n)]

    def reach(names: tuple[str, ...], anywhere: bool = False) -> float:
        """How near one of these is."""
        if any(n in here for n in names) or anywhere and any(n in lost for n in names):
            return 1.0
        return BURIED * any(n in lost and (_from_grave(n) or any(_fetches(h, n) for h in helpers if h.name != n)) for n in names)

    def open_(r: Recipe) -> float:
        """Each card that must be fetched first makes it less likely."""
        return prod((*(reach(g) for g in r.pieces), *(reach(d.cards) for d in r.finish if d.cards and not set(d.cards) & set(r.also)),
                    *(reach((n,), anywhere=True) for n in r.also)))
    found = [open_(r) for r in recipes if r.aim == WIN or r.finish]
    engine = max((open_(r) for r in recipes if r.aim == ENGINE and not r.finish), default=0.0)
    found += [engine * reach((n,)) for n in here | lost if _grows(n)] if engine else []
    return sum(o / NEXT ** k for k, o in enumerate(sorted(found, reverse=True)))


@lru_cache(maxsize=None)
def _pieces(one: _One) -> frozenset[str]:
    return frozenset(n for r in one.deck.recipes for n in (*(n for g in r.pieces for n in g), *(n for d in r.finish for n in d.cards), *r.also))


@lru_cache(maxsize=4096)
def _telling(names: frozenset[str]) -> frozenset[str]:
    return frozenset(filter(_tells, names))


def _tells(name: str) -> bool:
    return _grows(name) or _brings_back(name)


@lru_cache(maxsize=None)
def _grows(name: str) -> bool:
    return combat.grows(find(name))


@lru_cache(maxsize=None)
def _wins_empty(name: str) -> bool:
    return facts.wins(find(name))


@lru_cache(maxsize=None)
def _from_grave(name: str) -> bool:
    return any(w.zone == v.GRAVEYARD for w in find(name).ways)


@lru_cache(maxsize=None)
def _takes(card: Card) -> tuple[v.Filter, ...]:
    """What this card gets, or lets us use, out of our graveyard."""
    said = (*facts.spell_words(card), *(e for t in card.triggers for e in facts.words(t.effects)), *(e for a in card.abilities for e in facts.words(a.effects)))
    gives = (*card.static, *(e.gives for e in said if isinstance(e, v.Grant)))
    return (*(e.what for e in said if isinstance(e, v.Return) and e.zone == v.GRAVEYARD), *(s.what for s in gives if isinstance(s, v.CastFromGraveyard)),
            *(e.what for e in said if isinstance(e, v.Search) and v.GRAVEYARD in e.zones))


@lru_cache(maxsize=None)
def _brings_back(name: str) -> bool:
    return bool(_takes(find(name)))


@lru_cache(maxsize=None)
def _fetches(helper: Card, name: str) -> bool:
    return any(matches(w, find(name), x=99, asker=helper) for w in _takes(helper) if w.name not in (v.IT, v.SELF))


__all__ = ["cards_left", "runs_out", "ways_left"]
