"""What the others may do about a plan, from public knowledge: open mana, cards in hand, cards we know they hold."""

from __future__ import annotations

from functools import lru_cache

from ..cards import vocabulary as v
from ..cards.card import Card
from ..model.rules import matches, spell_cost
from ..model.state import Action, Side, State, Thing, replace
from ..weights import WEIGHTS
from . import facts, shield


def open_mana(side: Side) -> int:
    return sum(1 for t in side.battlefield if not t.tapped and (t.card.is_land or t.card.mana_abilities)
               and not (t.sick and t.card.is_creature))


@lru_cache(maxsize=None)
def stops(answer: Card, spell: Card, aimed: int = 0) -> bool:
    """``aimed``: the targets the spell has. New ones do nothing to a spell without any, unless whoever chooses them takes the spell too."""
    return any(_fits(e, spell, aimed) for e in facts.answers(answer))


def _fits(e: v.Counter | v.ExileObject | v.NewTargets, spell: Card, aimed: int) -> bool:
    if isinstance(e, v.NewTargets) and not aimed and not e.control:
        return False
    return any(not f.ability and (not f.single_target or aimed == 1) and matches(f, spell) for f in e.what.either or (e.what,))


def known_answers(state: State, spell: Card, aimed: int = 0) -> tuple[Card, ...]:
    """Cards we saw go to an opponent's hand that stop this spell and can be paid for."""
    return tuple(c for o in state.others for c in o.known_hand
                 if stops(c, spell, aimed) and not _shut(state, o, c, spell) and _payable(state, o, c))


def _shut(state: State, o: Side, answer: Card, spell: Card) -> bool:
    """They may not cast it, or it only counters what cannot be countered."""
    return shield.barred(state, o, answer, open_mana(o)) or \
        shield.uncounterable(state, state.me, spell) and all(isinstance(e, v.Counter) for e in facts.answers(answer))


def _payable(state: State, side: Side, answer: Card) -> bool:
    theirs = as_them(state, side)
    thing = Thing("known", answer)
    costs = [c for w in (None, *answer.ways) if (c := spell_cost(theirs, thing, w, 0)) is not None]
    return any(c.value <= open_mana(side) and (w is None or side.hand_size >= 2 or c.value) for c, w in zip(costs, (None, *answer.ways)))


def as_them(state: State, side: Side) -> State:
    return replace(state, me=side, others=tuple(o for o in state.others if o.name != side.name) + (state.me,), hand=(), pool="")


def takes_part(state: State, o: Side) -> float:
    """From 1 down: a player who has shown fewer cards than there were rounds plays less, and answers less. Whoever has done
    nothing at all fades out of the reckoning, so a table without opposition needs no word for it."""
    shown = len(o.battlefield) + len(o.graveyard) + len(o.exile)
    return min(1.0, (1 + shown) / max(1, state.round))


A_WIN, A_THREAT = 6.0, 3.0                             # facts.threat: what ends the game or nearly; what they notice


@lru_cache(maxsize=None)
def used_on(spell: Card) -> float:
    """How often somebody who could stop this spell does. Not one creature in ninety is countered: whoever fears for each as for a win develops too late."""
    rates, threat = WEIGHTS.rates, facts.threat(spell)
    if threat >= A_WIN:
        return rates["used_on_a_win"]
    if facts.makes(spell):
        return rates["used_on_the_rest"]
    if threat >= A_THREAT or facts.draws(spell) and not spell.is_creature:
        return rates["used_on_cards"]
    return rates["used_on_a_search"] if facts.searches(spell) else rates["used_on_the_rest"]


def of_plan(state: State, steps: tuple[Action, ...]) -> tuple[float, tuple[str, ...], bool]:
    """The chance that somebody stops it, the kinds of answer that do, and whether we know of one that is worth its use. A spell that only brings mana costs
    that mana when it is stopped, and a shield draws the answer: they count only where there is nothing else to stop."""
    cast = list(shield.spells(state, steps))
    if not cast:
        return 0.0, (), False
    spells = [c for c in cast if not facts.makes(c[1]) and not shield.is_one(c[1])] or cast
    known = any(used_on(s) > WEIGHTS.rates["used_on_the_rest"] and known_answers(there, s, n) for _, s, n, there in spells)
    safe, rates = 1.0, WEIGHTS.rates
    for o in state.others:
        if all(shield.uncounterable(there, there.me, s) or shield.silent(there, o, open_mana(o)) for _, s, _, there in spells):
            continue
        unknown = max(0, o.hand_size - len(o.known_hand))
        chance = rates["free_answer"] + (rates["paid_answer"] if open_mana(o) else 0.0)
        safe *= (1.0 - chance * takes_part(state, o)) ** unknown
    passes = 1.0
    for s in {s.name: s for _, s, _, _ in spells}.values():
        passes *= 1.0 - used_on(s)
    return (1.0 if known else (1.0 - safe) * (1.0 - passes)), ("counterspell",), known


def exposed(state: State, steps: tuple[Action, ...]) -> tuple[int, ...]:
    """The steps that cast a spell which an answer we know of stops."""
    return tuple(k for k, s, n, there in shield.spells(state, steps) if known_answers(there, s, n))


__all__ = ["as_them", "exposed", "known_answers", "of_plan", "open_mana", "stops", "used_on"]
