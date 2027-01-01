"""What a recipe costs at least, against all mana we could ever make this turn. Where even that is not enough no search is needed.

Every doubt is decided for "it may be enough": a wrong yes costs a search, a wrong no a win."""

from __future__ import annotations

from functools import lru_cache

from ..cards import find
from ..cards import vocabulary as v
from ..cards.card import Card, cost_of
from ..cards.words_more import CheaperByCounters
from ..model.legal import plays
from ..model.mana import outside
from ..model.state import Kind, State, Thing
from . import facts
from .search import colours_at_hand, mana_at_hand

MANY = 3                                              # cards that a spell brings: among them may be anything
ANY = frozenset("WUBRG")
LAND_MAKES = 3                                        # a land that finds another, or whose mana we cannot tell
FOR_NOTHING = frozenset({"convoke", "delve", "improvise", "affinity"})


def enough(state: State, groups: tuple[tuple[str, ...], ...], useful: frozenset[str]) -> bool:
    """Could the pieces still to be cast be paid for, with every source used and every spell that makes mana cast? Or a card after which
    there is no telling: that one must be paid for first, without its own help."""
    if any(i.mine for i in state.stack) or any(_changes_all(t.card) for t in state.me.battlefield):
        return True
    gone = {t.card.name for z in (state.me.battlefield, state.me.graveyard) for t in z}
    here = [t for z in (state.hand, state.me.command) for t in z if t.card.name in useful]
    held, pieces = {t.card.name for t in here}, {n for g in groups for n in g}
    seekers = [t.card for t in (*here, *state.me.battlefield)]
    there, colours = _most(state, here)

    def price(n: str) -> int:
        if n in held:
            return _least(find(n))
        return min((_least(c) + (0 if facts.casts_found(c, n) else _least(find(n))) for c in seekers if facts.finds(c, n) or facts.digs(c)), default=_least(find(n)))
    if any(price(n) <= there for n in held | pieces if _changes_all(find(n)) or n not in pieces and facts.draws(find(n)) >= MANY):
        return True
    to_pay = [g for g in groups if not gone & set(g)]
    if sum(min(map(price, g)) for g in to_pay) > there:
        return False
    pips = [next(iter(p)) for g in to_pay if len(g) == 1 and not (g[0] not in held and any(facts.casts_found(c, g[0]) for c in seekers)) and (cost := find(g[0]).cost) is not None and not _otherwise(find(g[0])) for p in cost.pips if len(p) == 1]
    return all(pips.count(c) <= colours[c] for c in set(pips) if c in colours)


def _most(state: State, here: list[Thing]) -> tuple[int, dict[str, int]]:
    """Mana there can be this turn at most, and of each colour."""
    total, colours = mana_at_hand(state), dict(colours_at_hand(state))
    more = [(max(0, _made(t.card) - _least(t.card)), _made(t.card), _colours(t.card)) for t in here if not t.card.is_land]
    once = {t.id: (max(map(len, s.makes)), frozenset("".join(s.makes))) for t, _, s in outside(state)}
    once |= {t.id: (LAND_MAKES, ANY) for t in state.me.battlefield if facts.finds_in_play(t.card)}
    more += [(n, n, of) for n, of in once.values()]
    if any(k is Kind.LAND for t in here for k, _ in plays(state, t)):
        more.append((LAND_MAKES, LAND_MAKES, ANY))
    for gain, made, of in more:
        total += gain
        for c in of & colours.keys():
            colours[c] += made
    return total, colours


@lru_cache(maxsize=None)
def _otherwise(card: Card) -> bool:
    return bool(card.ways) or bool(card.keywords & FOR_NOTHING)


@lru_cache(maxsize=None)
def _least(card: Card) -> int:
    """The least mana it can be had for; from play it costs its cheapest ability, which we do not look at."""
    if card.cost is None or card.keywords & FOR_NOTHING:
        return 0
    costs = [card.cost, *(cost_of(w.cost) for w in card.ways if w.cost is not None)]
    return min(sum("P" not in p for p in c.pips) + c.generic for c in costs)


def _mana(card: Card) -> tuple[v.AddMana, ...]:
    return tuple(e for e in (*facts.spell_words(card), *(e for a in card.abilities for e in facts.words(a.effects))) if isinstance(e, v.AddMana))


@lru_cache(maxsize=None)
def _made(card: Card) -> int:
    return max(facts.makes(card), sum(max(len(e.mana), e.any if isinstance(e.any, int) else 5) * (e.times if isinstance(e.times, int) else 5) for e in _mana(card)))


@lru_cache(maxsize=None)
def _colours(card: Card) -> frozenset[str]:
    tokens = any(isinstance(e, (v.MakeToken, v.Grant)) for e in facts.spell_words(card))
    return frozenset("WUBRG" if tokens or any(e.any for e in _mana(card)) else "".join(e.mana for e in _mana(card)))


@lru_cache(maxsize=None)
def _changes_all(card: Card) -> bool:
    """With it there is no telling: it untaps others, makes more of what is made, makes spells cheaper, plays cards again, or puts them into play."""
    if any(isinstance(s, (v.MoreMana, v.CastFromGraveyard, CheaperByCounters)) or isinstance(s, v.Tax) and not (isinstance(s.n, int) and s.n > 0) for s in card.static):
        return True
    words = [*facts.spell_words(card), *(e for t in card.triggers for e in facts.words(t.effects)), *(e for a in card.abilities for e in facts.words(a.effects))]
    if any(isinstance(e, v.Untap) and e.what.name != v.SELF for e in words):
        return True
    if any(isinstance(e, (v.PutFromHand, v.MakeToken)) and (isinstance(e, v.PutFromHand) or e.copy_of) or isinstance(e, v.Return) and e.to == v.BATTLEFIELD for e in words):
        return True                                                  # a piece comes into play without being cast
    return any(isinstance(e, v.AddMana) for t in card.triggers for e in facts.words(t.effects))


__all__ = ["enough"]
