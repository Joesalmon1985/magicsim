"""What a position is worth to us: one number, in cards. Used at the leaves of the search and to choose between plays.

Simple on purpose. Later it may be learned; nothing else in tactics may hold weights of its own.
"""

from __future__ import annotations

from dataclasses import replace

from ..cards import vocabulary as v
from ..decks.recipe import Deck, ENGINE
from ..model.mana import sources
from ..model.state import State, Thing
from . import facts

WON = 1000.0
ENGINE_WORTH = 12.0                                   # of a recipe that brings endless mana, once it stands


def value(state: State, deck: Deck) -> float:
    if state.won:
        return WON
    if state.lost:
        return -WON
    me = state.me
    total = 0.03 * min(me.life, 40) - 0.35 * max(0, 9 - me.life)
    total += sum(in_hand(t, deck) for t in state.hand)
    total += sum(on_board(t) for t in me.battlefield)
    total += 1.0 * state.fresh + 0.3 * len(state.pool) * bool(state.fresh)          # mana that floats has use only for new cards
    here = {t.card.name for t in me.battlefield}
    total += sum(ENGINE_WORTH * r.weight for r in deck.recipes if r.aim == ENGINE and all(here & set(g) for g in r.pieces))
    total += 0.15 * min(len(me.graveyard), 10)
    return total


def in_hand(t: Thing, deck: Deck) -> float:
    if t.card.name in deck.worth:
        return deck.worth[t.card.name]
    c = t.card
    if c.is_land:
        return 0.7
    return 1.0 + 0.8 * bool(facts.searches(c)) + 0.5 * bool(facts.answers(c)) + 0.1 * min(facts.draws(c), 5)


def _stays_tapped(t: Thing) -> bool:
    return any(isinstance(s, v.StaysTapped) for s in t.card.static)


def on_board(t: Thing) -> float:
    c = t.card
    mana = facts.makes(c) if c.mana_abilities else 0
    if c.is_land:
        return 1.0 + 0.4 * mana
    if t.token and mana:
        return 0.8
    stays = 0.7 if _stays_tapped(t) and t.tapped else 1.0
    engine = 0.45 * min(facts.draws(c), 10)
    body = 0.15 * (c.power or 0) + 0.2 if c.is_creature else 0.0
    static = 1.2 if any(isinstance(s, (v.Forbid, v.Tax, v.TakesSearches, v.MoreMana)) for s in c.static) else 0.0
    one_use = 0.8 if any(a.is_mana and any(isinstance(x, v.Sacrifice) for x in a.extra) for a in c.abilities) else 0.0
    return (one_use or 1.5 * mana * stays) + engine + body + static


def mana_next_turn(state: State) -> int:
    """Mana our lasting sources make once untapped."""
    fresh = replace(state, pool="", me=replace(state.me, battlefield=tuple(
        replace(t, sick=False, tapped=t.tapped and _stays_tapped(t))
        for t in state.me.battlefield)))
    best: dict[str, int] = {}
    for s in sources(fresh):
        best[s.ref.id] = max(best.get(s.ref.id, 0), len(s.makes[0]) - s.cost.value)
    return sum(best.values())
