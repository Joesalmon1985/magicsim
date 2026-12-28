"""What an opponent is about to do, read in the light of the combinations that everybody who plays the format knows: the recipes of all
decks, whoever holds the cards. Only what lies open counts: play, stack, command zone, cards shown on their way to a hand, and the
graveyard where something plays out of it. No deck list of a player is asked, no hand and no library."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from ..cards import find
from ..cards import vocabulary as v
from ..cards.card import Card
from ..decks import DECKS, ENGINE, WIN
from ..model.rules import Unreadable, holds, matches
from ..model.state import Item, Side, State, Thing, replace
from ..weights import WEIGHTS
from . import facts, risk

WINS = 10.0                                           # the threat of what wins, as in ``facts.threat``


@dataclass(frozen=True)
class Role:
    """What one card does in one combination: the other groups of which one card each is needed."""
    aim: str
    weight: float
    others: tuple[frozenset[str], ...]

    def missing(self, shown: frozenset[str]) -> tuple[frozenset[str], ...]:
        return tuple(g for g in self.others if not g & shown)


@lru_cache(maxsize=None)
def roles(name: str) -> tuple[Role, ...]:
    out = []
    for r in dict.fromkeys(r for d in DECKS for r in d.recipes if r.aim in (WIN, ENGINE)):
        groups = [frozenset(g) for g in r.pieces] + ([frozenset(r.also)] if r.also and len(r.pieces) == 1 else [])
        out += [Role(r.aim, r.weight, tuple(o for j, o in enumerate(groups) if j != k)) for k, g in enumerate(r.pieces) if name in g and len(groups) > 1]
    return tuple(out)


def shown(state: State, who: Side, item: Item) -> frozenset[str]:
    """The cards this player can use at once, besides the one that is on its way."""
    cards = [*(t.card for t in who.battlefield), *who.known_hand, *(i.card for i in state.stack if i.owner == who.name and i.id != item.id)]
    if any(_uses_graveyard(c) for c in (item.card, *cards)):
        cards += [t.card for t in who.graveyard]
    return frozenset(c.name for c in cards)


@lru_cache(maxsize=None)
def _uses_graveyard(card: Card) -> bool:
    return repeats(card) or any(isinstance(e, v.Return) and e.zone == v.GRAVEYARD and e.to == v.BATTLEFIELD for e in facts.spell_words(card))


@lru_cache(maxsize=None)
def repeats(card: Card) -> bool:
    """With it a card that was stopped can be cast again."""
    return any(isinstance(s, v.CastFromGraveyard) for s in card.static)


def owner_of(state: State, item: Item) -> Side | None:
    return next((o for o in state.others if o.name == item.owner), None)


def in_force(state: State, effects: tuple[v.Effect, ...]) -> tuple[v.Effect, ...]:
    """The effects that will happen as the position is for ``state.me``; where that cannot be told, all that may."""
    out: list[v.Effect] = []
    for e in effects:
        if isinstance(e, v.If):
            try:
                out += in_force(state, e.then if holds(state, e.condition) else e.otherwise)
            except Unreadable:
                out += in_force(state, (*e.then, *e.otherwise))
        else:
            out.append(e)
    return tuple(out)


def wins_itself(state: State, who: Side, item: Item) -> bool:
    """By its own words, as the position is now."""
    theirs, card = risk.as_them(state, who), item.card
    if not item.is_spell:
        return any(isinstance(e, v.WinGame) for e in in_force(theirs, item.effects))
    if not facts.wins(card):
        return False
    if card.is_permanent:
        theirs = replace(theirs, me=replace(who, battlefield=(*who.battlefield, Thing("stack", card))))
    return any(isinstance(e, v.WinGame) for e in in_force(theirs, (*card.cast, *(e for t in card.triggers if t.when == v.ENTERS for e in t.effects))))


def alike(state: State, item: Item) -> int:
    """How many of the same there are on the stack, with this one: of ten copies nine are left when one is stopped."""
    return sum(i.card.name == item.card.name and i.owner == item.owner and i.is_spell == item.is_spell for i in state.stack)


def _takes(state: State, item: Item) -> dict[str, int]:
    """The cards of our library and the life it takes from us, as far as numbers are named."""
    out = {"library": 0, "life": 0}
    ours = any(t.name == state.me.name for t in item.targets)
    for e in facts.spell_words(item.card) if item.is_spell else tuple(facts.words(item.effects)):
        if isinstance(e, (v.Mill, v.Damage, v.LoseLife)) and isinstance(e.n, int):
            at = e.to if isinstance(e, v.Damage) else e.who
            if ours if at in ("target", "any target") else at in ("each opponent", v.OPPONENTS, v.EACH):
                out["library" if isinstance(e, v.Mill) else "life"] += e.n
    return out


def last_needed(state: State, item: Item) -> bool:
    """What lies on the stack against us, copies included, takes our whole library or all our life, and without this one it does not."""
    one = _takes(state, item)
    if not any(one.values()):
        return False
    every = [_takes(state, i) for i in state.stack if not i.mine]
    left = {"library": state.me.library_size, "life": state.me.life}
    return any(n and sum(x[k] for x in every) >= left[k] > sum(x[k] for x in every) - n for k, n in one.items())


def wins_now(state: State, item: Item) -> bool:
    """If an opponent's object resolves, they win with what lies open: by its own words, with an empty library, or as the piece that
    closes a combination, or as the last one that is needed to end the game for us. If the piece lets them play out of the graveyard,
    one other may still be out of sight."""
    who = owner_of(state, item)
    if who is not None and last_needed(state, item):
        return True
    if who is None or alike(state, item) > 1:
        return False
    if wins_itself(state, who, item):
        return True
    if not item.is_spell:
        return False
    if facts.ends_game(item.card) and not facts.wins(item.card):
        return True                                                  # nobody gives up a library for anything else
    here = shown(state, who, item)
    return any(len(r.missing(here)) <= (repeats(item.card) and len(r.others) > 1) and any(g & here for g in r.others) for r in roles(item.card.name))


def of(state: State, item: Item) -> float:
    """How much we would like it not to resolve, from 0 to 10."""
    if wins_now(state, item):
        return WINS
    who = owner_of(state, item)
    if not item.is_spell:
        return facts.threat_of(in_force(risk.as_them(state, who), item.effects) if who else item.effects)
    here = shown(state, who, item) | {t.card.name for t in who.command} if who else frozenset()
    near = max((r.weight * sum(bool(g & here) for g in r.others) / len(r.others) for r in roles(item.card.name)), default=0.0)
    return max(facts.threat(item.card), WEIGHTS.threat["most"] * min(1.0, near)) / max(1, alike(state, item))


def can_wait(state: State, item: Item, answer: Card) -> bool:
    """The same answer will stop the card that must still come, and both are lost to them then: whoever has emptied the library cannot
    lose the Oracle, whose trigger is worth nothing without it. Not if what was stopped may be cast again."""
    who = owner_of(state, item)
    if who is None or not item.is_spell or wins_itself(state, who, item) or last_needed(state, item):
        return False
    here = shown(state, who, item)
    if repeats(item.card) or any(repeats(find(n)) for n in here):
        return False
    left = [r.missing(here) for r in roles(item.card.name) if r.aim == WIN]
    least = min(map(len, left), default=0)
    return least > 0 and all(any(all(risk.stops(answer, find(n)) and not sheltered(state, who, find(n)) for n in g) for g in m) for m in left if len(m) == least)


def uncounterable(state: State, who: Side, card: Card) -> bool:
    """This spell of theirs cannot be countered."""
    return "uncounterable" in card.keywords or any(
        isinstance(s, v.NoCounter) and whose == who.name and (not isinstance(s.what, v.Filter) or matches(s.what, card)) for s, whose in state.statics)


def sheltered(state: State, who: Side, card: Card) -> bool:
    """The same, or it may become so: a land that pays for creatures of one type only makes them safe."""
    return uncounterable(state, who, card) or card.is_creature and any(isinstance(e, v.AddMana) and isinstance(e.only, v.Filter) and v.CHOSEN in e.only.subtypes
                                    for t in who.battlefield for a in t.card.abilities for e in a.effects)


__all__ = ["alike", "can_wait", "in_force", "last_needed", "of", "owner_of", "shown", "uncounterable", "wins_itself", "wins_now"]
