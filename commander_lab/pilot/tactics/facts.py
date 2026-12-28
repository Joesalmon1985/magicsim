"""What a card is good for, derived from its description. There is no other list."""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache

from ..cards import find
from ..cards import vocabulary as v
from ..cards.card import Card
from ..model.rules import matches
from ..weights import WEIGHTS, total


AGAIN = 4                                             # times something that happens again and again happens while it matters


def words(effects: tuple[v.Effect, ...]) -> Iterator[v.Effect]:
    """All effects, those inside conditions too."""
    for e in effects:
        yield e
        if isinstance(e, v.If):
            yield from words((*e.then, *e.otherwise))
        elif isinstance(e, v.May):
            yield from words(e.effects)


@lru_cache(maxsize=None)
def spell_words(card: Card) -> tuple[v.Effect, ...]:
    return tuple(words((*card.cast, *(e for m in card.modes for e in m))))


@lru_cache(maxsize=None)
def makes(card: Card) -> int:
    """Mana one use of it makes at most: a ritual resolving, a rock tapped."""
    best = 0
    for e in (*spell_words(card), *(e for a in card.abilities if a.is_mana for e in words(a.effects))):
        if isinstance(e, v.AddMana):
            n = len(e.mana) or (e.any if isinstance(e.any, int) else 3)
            best = max(best, n * (e.times if isinstance(e.times, int) else 5))
        elif isinstance(e, v.MakeToken) and e.who == v.YOU and find(e.token).mana_abilities:
            best = max(best, e.count if isinstance(e.count, int) else 1)
        elif isinstance(e, v.Grant) and isinstance(e.gives, v.Ability) and e.gives.is_mana:
            best = max(best, 3)
        elif isinstance(e, v.Untap) and e.each:
            best = max(best, 3)
    return best


@lru_cache(maxsize=None)
def searches(card: Card) -> tuple[v.Search, ...]:
    """What it can look for: when cast, or by an ability."""
    return tuple(e for e in (*spell_words(card), *(e for a in card.abilities for e in words(a.effects))) if isinstance(e, v.Search))


def finds(card: Card, name: str) -> bool:
    return any(matches(s.what, find(name), x=99, asker=card) for s in searches(card))


@lru_cache(maxsize=None)
def answers(card: Card) -> tuple[v.Counter | v.ExileObject | v.NewTargets, ...]:
    """The ways it stops a spell. New targets for itself or its own copies stop nothing."""
    return tuple(e for e in spell_words(card) if isinstance(e, v.Counter) or isinstance(e, v.NewTargets) and isinstance(e.what, v.Filter)
                 or isinstance(e, v.ExileObject) and e.zone == v.STACK)


@lru_cache(maxsize=None)
def draws(card: Card) -> float:
    """Cards it brings, roughly."""
    n = 0.0
    for e in (*spell_words(card), *(e for t in card.triggers for e in words(t.effects)), *(e for a in card.abilities for e in words(a.effects))):
        if isinstance(e, v.Draw) and e.who == v.YOU:
            n += e.n if isinstance(e.n, int) else 2
        elif isinstance(e, (v.DrawForLife, v.ExileThenHand)):
            n += 10
        elif isinstance(e, v.NewHands):
            n += 4
    return n


@lru_cache(maxsize=None)
def draws_while_here(card: Card) -> float:
    """Cards a permanent goes on to bring: what happens again and again brings several, what it did as it entered nothing more."""
    n = 0.0
    often = [(t.effects, AGAIN) for t in card.triggers if t.when != v.ENTERS]
    often += [(a.effects, 1 if any(isinstance(c, v.Sacrifice) and c.what == v.SELF for c in a.extra) else AGAIN)
              for a in card.abilities if a.zone == v.BATTLEFIELD]
    for effects, times in often:
        for e in words(effects):
            if isinstance(e, v.Draw) and e.who == v.YOU:
                n += times * (e.n if isinstance(e.n, int) else 2)
            elif isinstance(e, (v.DrawForLife, v.ExileThenHand)):
                n += 10
    return n


@lru_cache(maxsize=None)
def colours(card: Card) -> frozenset[str]:
    """Colours its own mana abilities can make."""
    return frozenset(m for a in card.abilities if a.is_mana for e in words(a.effects) if isinstance(e, v.AddMana)
                     for m in (e.mana or ("WUBRG" if e.any else "")))


@lru_cache(maxsize=None)
def fodder(card: Card) -> bool:
    """Something cheap to sacrifice."""
    return card.is_creature and card.value <= 1


@lru_cache(maxsize=None)
def wins(card: Card) -> bool:
    return any(isinstance(e, v.WinGame) for e in (*spell_words(card), *(e for t in card.triggers for e in words(t.effects))))


@lru_cache(maxsize=None)
def ends_game(card: Card) -> bool:
    """Its owner wins if it resolves, or empties their library, which is done for nothing else."""
    return wins(card) or any(isinstance(e, (v.ExileUntilNamed, v.ExileUntilRepeat)) for e in spell_words(card))


@lru_cache(maxsize=None)
def threat(card: Card) -> float:
    """How much we would like an opponent's spell not to resolve, from 0 to 10."""
    w = WEIGHTS.threat
    if wins(card):
        return 10.0
    least = max(w["empties_library"] * ends_game(card), w["opens_graveyard"] * any(isinstance(s, v.CastFromGraveyard) for s in card.static))
    return max(least, min(w["most"], total({"draws": draws(card), "searches": bool(searches(card) and not card.is_land),
                                            "static": bool(card.static), "mana_value": card.value}, w)))
