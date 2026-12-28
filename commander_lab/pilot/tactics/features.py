"""The named features of a position. Their weighted sum is its value; the weights stand in ``weights.toml`` alone."""

from __future__ import annotations

from collections import Counter as Bag

from ..cards import vocabulary as v
from ..decks.recipe import Deck, ENGINE
from ..model.mana import outputs
from ..model.rules import holds
from ..model.state import Side, State, Thing
from ..weights import WEIGHTS, total
from . import facts

LOCKS = (v.Forbid, v.Tax, v.TakesSearches, v.MoreMana)


HAND_LIMIT = 7
MOST_MANA = 5                                         # of one source: more is seldom all spent


def measure(state: State, deck: Deck, *, ends: bool = True) -> dict[str, float]:
    """``ends``: as at the end of the turn, when all but seven cards of the hand are given up. False while we still draw."""
    me = state.me
    life = life_to_come(state)
    out: Bag = Bag(life=min(life, 40), life_short_of_9=max(0, 9 - life),
                   mana_for_fresh_cards=len(state.pool) * min(1.0, state.fresh))
    here = {t.card.name for t in me.battlefield}
    out["engine_stands"] = sum(r.weight for r in deck.recipes if r.aim == ENGINE and all(here & set(g) for g in r.pieces))
    made = frozenset(c for t in me.battlefield for c in facts.colours(t.card))
    held = [in_hand(t, deck, made) for t in state.hand]
    if ends and len(held) > HAND_LIMIT:
        held = sorted(held, key=lambda f: -total(f, WEIGHTS.position))[:HAND_LIMIT]
    out["fresh_cards"] = _kept(len(held), state.fresh) if ends else state.fresh
    out["graveyard"] = min(len(me.graveyard) + state.milled + len(state.hand) - len(held), 10)       # what is given up lies there too
    for f in held:
        out.update(f)
    for t in me.battlefield:
        out.update(on_board(t, deck, life, state))
    out["theirs"] = sum(map(_theirs, state.others))
    out["their_life"] = sum(max(0, min(o.life, 40)) for o in state.others)
    out["an_opponent"] = sum(o.life > 0 for o in state.others)
    return dict(out)


def _theirs(o: Side) -> float:
    """What an opponent has in play, weighed as ours would be. It changes seldom while we think."""
    if "board" not in o.memo:
        o.memo["board"] = sum(total(_board(t), WEIGHTS.position) for t in o.battlefield)
    return o.memo["board"]


def life_to_come(state: State) -> int:
    """What is left in our next main phase if nobody else does anything."""
    return state.me.life - sum(facts.hurts(t.card, t.tapped) for t in state.me.battlefield)


def _kept(held: int, fresh: float) -> float:
    """What cards we cannot name yet are worth when seven stay: up to seven each is a card more, after that the k-th card seen
    is among the best seven with a chance of seven in k."""
    whole = int(fresh)
    return sum(min(1.0, HAND_LIMIT / (held + k)) for k in range(1, whole + 1)) + (fresh - whole) * min(1.0, HAND_LIMIT / (held + whole + 1))


def in_hand(t: Thing, deck: Deck, made: frozenset[str] | None = None) -> dict[str, float]:
    """``made``: the colours our permanents make. What is special about a card counts once they can pay its colours; until then
    it is one card like another."""
    c = t.card
    if made is not None and c.cost is not None and not c.ways and any(not p & made and "P" not in p for p in c.cost.pips):
        return {"hand_card": 1}
    piece = {"hand_piece": deck.weight_of(c.name)}
    if c.is_land:
        return {"hand_land": 1, "hand_land_use": any(a.zone == v.HAND for a in c.abilities) and not facts.answers_from_hand(c),
                "hand_land_answers": facts.answers_from_hand(c), **piece}
    return {"hand_card": 1, "hand_searches": bool(facts.searches(c)), "hand_answers": bool(facts.answers(c)),
            "hand_draws": min(facts.draws(c), 5), **piece}


def stays_tapped(t: Thing) -> bool:
    return any(isinstance(s, v.StaysTapped) for s in t.card.static)


def makes_here(state: State, t: Thing) -> int:
    """The mana one use of it makes with what is there now, tapped or not: a land that counts creatures makes none without them."""
    made = (len(m) for a in t.card.mana_abilities if holds(state, a.condition, me=t) for e in a.effects if isinstance(e, v.AddMana) for m in outputs(state, t, e))
    return min(max(made, default=0), MOST_MANA)


def on_board(t: Thing, deck: Deck, life: int = 40, state: State | None = None) -> dict[str, float]:
    """``state``: the position it stands in, to count what it makes there and not what its text allows at most."""
    return {} if t.card.name in deck.not_wanted else _board(t, life, state)


def _board(t: Thing, life: int = 40, state: State | None = None) -> dict[str, float]:
    c = t.card
    mana = facts.makes(c) if c.mana_abilities and (t.imprint or not facts.needs_imprint(c)) else 0
    here = makes_here(state, t) if state is not None and mana and facts.varies(c) else mana
    to_come = max(0, mana - here)
    if c.is_land:
        return {"board_land": 1, "board_land_mana": here, "board_land_mana_to_come": to_come}
    if t.token and mana:
        return {"board_token_mana": 1}
    out: dict[str, float] = {"board_draws": min(facts.draws_while_here(c, life), 10), "board_static": any(isinstance(s, LOCKS) for s in c.static)}
    if c.is_creature:
        out.update(board_body=1, board_power=c.power or 0)
    if any(a.is_mana and any(isinstance(x, v.Sacrifice) for x in a.extra) for a in c.abilities):
        out["board_one_use_mana"] = 1
    else:
        out["board_mana_spent" if t.tapped and stays_tapped(t) else "board_mana"] = here
        out["board_mana_to_come"] = to_come
    return out


__all__ = ["in_hand", "life_to_come", "makes_here", "measure", "on_board", "stays_tapped"]
