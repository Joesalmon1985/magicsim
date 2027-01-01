"""The named features of a position. Their weighted sum is its value; the weights stand in ``weights.toml`` alone."""

from __future__ import annotations

from collections import Counter as Bag
from functools import lru_cache
from math import prod

from ..cards import find
from ..cards import vocabulary as v
from ..cards.card import Card
from ..decks.recipe import Deck, ENGINE
from ..model.mana import outputs
from ..model.rules import all_abilities, forbidden, holds, power
from ..model.state import LETHAL, Side, State, Thing, replace
from ..weights import WEIGHTS, total
from . import facts
from .ends import runs_out, ways_left
from .search import mana_at_hand

SOME_MANA = 2                                         # tokens for mana that count in full
SOME_POWER = 2                                        # what an Equipment that counts something gives
LOCKS = (v.Forbid, v.Tax, v.TakesSearches, v.MoreMana)


HAND_LIMIT = 7
MOST_CLOCK = 2.0                                      # they kill us twice over: more is no worse
MOST_HAND = 10                                        # of an opponent: what is too many is played from before it is given up
MOST_POWER = 60                                       # of one opponent
MANA = ("board_land_mana", "board_land_mana_to_come", "board_mana", "board_mana_to_come")
MOST_MANA = 5                                         # of one source: more is seldom all spent


def measure(state: State, deck: Deck, *, ends: bool = True) -> dict[str, float]:
    """``ends``: as at the end of the turn, when all but seven cards of the hand are given up. False while we still draw."""
    me = state.me
    life = life_to_come(state)
    lasts = life_that_lasts(state)
    out: Bag = Bag(life=min(lasts, 40), life_short_of_9=max(0, 9 - lasts),
                   mana_for_fresh_cards=_for_fresh(state))
    here = {(t.again or t.card).name for t in me.battlefield if not t.until}
    out["engine_stands"] = max((r.weight for r in deck.recipes if r.aim == ENGINE and all(here & set(g) for g in r.pieces)), default=0.0)     # to have two is not twice as good
    if deck.together:
        near = frozenset(here) | {t.card.name for z in (state.hand, me.command) for t in z}
        out["pieces_together"] = deck.on(near)
        out["pieces_in_play"] = deck.on(frozenset(here))
    made = frozenset(c for t in me.battlefield for c in facts.colours(t.card))
    coming = made | {c for t in state.hand if t.card.is_land for c in facts.colours(t.card)}
    held = [in_hand(t, deck, made, coming) if usable(t.card, life) else {"hand_card": not t.commander} for t in state.hand]
    if state.lots:                                                    # one that may be gone counts by the chance that it is here
        held = [{k: n * prod(lot.stays(t.id) for lot in state.lots) for k, n in f.items()} for t, f in zip(state.hand, held)]
    seen = len(held)
    if ends and seen > HAND_LIMIT:
        held = sorted(held, key=lambda f: -total(f, WEIGHTS.position))[:HAND_LIMIT]
    out["fresh_cards"] = _kept(seen, state.fresh) if ends else state.fresh
    out["graveyard"] = min(len(me.graveyard) + state.milled + len(state.hand) - len(held), 10)       # what is given up lies there too
    for f in held:
        out.update(f)
    if out["hand_searches"]:                                          # a search waits for the mana that casts what it finds; who has that has nothing to wait for
        sources = sum(bool(t.card.mana_abilities) and not t.token for t in me.battlefield)
        out["hand_searches"] *= max(0.0, min(1.0, (WEIGHTS.rates["mana_to_spare"] - sources) / (WEIGHTS.rates["mana_to_spare"] - 4)))
    pain = facts.AGAIN * sum(_sting(t.card) for t in me.battlefield)
    share = max(0.0, min(1.0, (lasts - 1) / pain)) if pain else 1.0              # of the mana that hurts, as much as our life can pay for
    for t, n_of in _alike(me.battlefield):
        f = on_board(t, deck, life, state)
        if n_of > 1:
            f = {k: n * n_of for k, n in f.items()}
        part = (0.0 if _toll(t.card) >= life else 1.0) if _fetches(t.card) else share if _sting(t.card) else 1.0
        out.update({k: n * part if k in MANA else n for k, n in f.items()} if part < 1.0 else f)
    if (n := out["board_token_mana"]) > SOME_MANA:                                                   # the tenth Treasure is worth less than the first: they are for spending
        out.update(board_token_mana=SOME_MANA - n, board_token_mana_more=n - SOME_MANA)
    if any(isinstance(s, v.TakesSearches) and who != me.name for s, who in state.statics):
        out["board_finds"] = 0                                                                       # what it looks for now would be theirs; a card in hand can wait
    # the next land we play brings its mana as it brings its colours: which of two comes first is told by what we can do before that
    here, most = max(((_makes(state, t), _most(t)) for t in state.hand if t.card.is_land), default=(0, 0))
    out["board_land_mana"] += WEIGHTS.rates["land_in_hand"] * here
    out["board_land_mana_to_come"] += WEIGHTS.rates["land_in_hand"] * max(0, most - here)
    if state.top:                                                     # the card we draw next, whatever brought it there
        out["top_card"] = total(in_hand(Thing("top", find(state.top[0])), deck, made, coming), WEIGHTS.position)
    out["theirs"] = sum(map(_theirs, state.others))
    chiefs = [power(state, t) / max(1, n) for o in state.others for t in o.battlefield if t.dealt and (n := t.still_needs(me.name)) is not None and n < LETHAL]
    out["their_clock"] = min(MOST_CLOCK, max([sum(_arms(state, o) for o in state.others if o.life > 0) / max(1, lasts), *chiefs]))
    out["their_gift"] = sum(facts.finds_while_here(t.card) for o in state.others for t in o.battlefield if facts.passes_on(t.card))
    out["their_hand"] = sum(min(o.hand_size, MOST_HAND) for o in state.others if o.life > 0)
    out["their_life"] = sum(max(0, min(o.life, 40)) for o in state.others)
    out["their_hold"] = sum(max(0, min(o.life, 40)) * (max(0.0, _theirs(o)) + min(o.hand_size, MOST_HAND)) for o in state.others)      # life is worth what it keeps in the game
    out["an_opponent"] = sum(o.life > 0 for o in state.others)
    out["ways_to_win"] = ways_left(state, deck)
    out["another_turn"] = sum(not lose for lose in state.turns)
    out["runs_out"] = runs_out(state)
    return dict(out)


def _alike(things: tuple[Thing, ...]) -> list[tuple[Thing, int]]:
    """Tokens that differ in nothing but their id are looked at once, with their number."""
    kinds: dict[object, int] = {}
    out: list[tuple[Thing, int]] = []
    for t in things:
        kind = (t.card.name, t.tapped, t.sick, t.counters, t.power, t.toughness, t.attached, t.given, t.holds, t.of_type, t.imprint, t.until) if t.token else t.id
        if kind in kinds and out[kinds[kind]][0].card is t.card:
            out[kinds[kind]] = (t, out[kinds[kind]][1] + 1)
        else:
            kinds[kind] = len(out)
            out.append((t, 1))
    return out


def _for_fresh(state: State) -> float:
    """Mana for cards we cannot name yet: in our main phase floating and untapped alike, or tapping for nothing would look like a gain."""
    if not state.fresh:
        return 0.0
    return (mana_at_hand(state) if state.main_phase else len(state.pool)) * min(1.0, state.fresh)


def _theirs(o: Side) -> float:
    """What an opponent has in play, weighed as ours would be. It changes seldom while we think."""
    if "board" not in o.memo:
        o.memo["board"] = sum(total(_board(t), WEIGHTS.position) for t in o.battlefield)
    return o.memo["board"]


def _arms(state: State, o: Side) -> int:
    """The power of their creatures: what may come at us in a round, whoever it is sent at in the end."""
    if "arms" not in o.memo:
        o.memo["arms"] = min(MOST_POWER, sum(max(0, power(state, t)) for t in o.battlefield if t.card.is_creature and "defender" not in t.card.keywords))
    return o.memo["arms"]


def life_to_come(state: State) -> int:
    """What is left in our next main phase if nobody else does anything."""
    if "to come" not in state.memo:
        state.memo["to come"] = state.me.life - sum(facts.hurts(t) for t in state.me.battlefield if not facts.goes(t))
    return state.memo["to come"]


def life_that_lasts(state: State) -> int:
    """What we can still spend: life now, less what our own permanents take while it matters. The turn that kills us is not reached
    here (``life_to_come``), so one point stays as long as we live."""
    first = life_to_come(state)
    return max(min(first, 1), first - (facts.AGAIN - 1) * (state.me.life - first))


def doomed(state: State) -> bool:
    """Our own permanents kill us the turn after next, and nothing we have can stop them: what lies tapped can still be untapped."""
    return life_to_come(state) <= sum(facts.hurts(t) for t in state.me.battlefield if not stays_tapped(t))


@lru_cache(maxsize=None)
def _sting(card: Card) -> int:
    """Life that one use of it for mana costs, the cheapest way."""
    later = sum(e.n for t in card.triggers if t.when == v.TAPPED and t.what == v.SELF for e in t.effects if isinstance(e, v.Damage) and isinstance(e.n, int))
    return min((sum(c.n for c in a.extra if isinstance(c, v.PayLife) and isinstance(c.n, int)) + _taken(a.effects) + later for a in card.mana_abilities), default=0)


@lru_cache(maxsize=None)
def _toll(card: Card) -> int:
    """Life that is gone once it is played for what it is there for."""
    given_up = [a for a in card.abilities if not a.is_mana] if _fetches(card) else ()
    return _taken(card.cast) + min((sum(c.n for c in a.extra if isinstance(c, v.PayLife) and isinstance(c.n, int)) for a in given_up), default=0)


def usable(card: Card, life: int) -> bool:
    """What it is there for can be paid with this life."""
    return _toll(card) < life and not facts.too_dear(card, life)


def pace(state: State) -> float:
    """What the opponents have in play for each turn they had, one card a turn being full: how much of what waits for their plays will come.
    Half of it at least: who has done nothing yet may still begin."""
    turns = len(state.others) * max(0, state.round - 1)
    return min(1.0, max(0.5, (1 + sum(not t.token for o in state.others for t in o.battlefield)) / (1 + turns)))


def _taken(effects: tuple) -> int:
    return sum(e.n for e in effects if isinstance(e, (v.Damage, v.LoseLife)) and isinstance(e.n, int) and getattr(e, "to", getattr(e, "who", "")) == v.YOU)


def _kept(held: int, fresh: float) -> float:
    """What cards we cannot name yet are worth when seven stay: up to seven each is a card more, after that the k-th card seen
    is among the best seven with a chance of seven in k."""
    whole = int(fresh)
    return sum(min(1.0, HAND_LIMIT / (held + k)) for k in range(1, whole + 1)) + (fresh - whole) * min(1.0, HAND_LIMIT / (held + whole + 1))


def in_hand(t: Thing, deck: Deck, made: frozenset[str] | None = None, coming: frozenset[str] = frozenset()) -> dict[str, float]:
    """``made``: the colours our permanents make. What is special about a card counts once they can pay its colours, and a part
    of it if a land in hand will (``coming``); until then it is one card like another. Our commander is no card here, as in play: it comes back."""
    c = t.card
    part = 1.0
    if made is not None and c.cost is not None and not c.ways:
        missing = [p for p in c.cost.pips if not p & made and "P" not in p]
        if any(not p & coming for p in missing):
            return {"hand_card": not t.commander}
        part = WEIGHTS.rates["land_in_hand"] if missing else 1.0
    piece = {"hand_piece": deck.weight_of(c.name)}
    if c.is_land:
        return {"hand_land": 1, "hand_land_use": any(a.zone == v.HAND for a in c.abilities) and not facts.answers_from_hand(c),
                "hand_land_answers": facts.answers_from_hand(c), **piece}
    return {"hand_card": not t.commander, "hand_searches": part * (bool(deck.recipes and facts.searches(c)) and not facts.finds_only_basics(c)), "hand_answers": part * bool(facts.answers(c)), "hand_removes": part * facts.removes(c),
            "hand_draws": part * min(facts.draws(c), 5), "hand_piece": part * piece["hand_piece"]}


def stays_tapped(t: Thing) -> bool:
    return any(isinstance(s, v.StaysTapped) for s in t.card.static)


def makes_here(state: State, t: Thing) -> int:
    """The mana one use of it makes with what is there now, tapped or not: a land that counts creatures makes none without them."""
    made = (len(m) for a in t.card.mana_abilities if holds(state, a.condition, me=t) for e in a.effects if isinstance(e, v.AddMana) for m in outputs(state, t, e))
    return min(max(made, default=0), MOST_MANA)


@lru_cache(maxsize=None)
def _fetches(card: Card) -> bool:
    """A land that is given up for a land."""
    return card.is_land and bool(facts.searches(card)) and not facts.finds_while_here(card)


def _makes(state: State, t: Thing) -> int:
    """A land that is given up for another will make at least one."""
    return makes_here(state, t) if facts.varies(t.card) else _most(t)


def _most(t: Thing) -> int:
    return facts.makes(t.card) or int(_fetches(t.card))


def _lent(state: State | None, t: Thing) -> int:
    """1 if something else gives it an ability that makes mana, and it has none of its own."""
    return int(state is not None and not t.card.mana_abilities and any(a.is_mana for a in all_abilities(state, t))
               and not forbidden(state, v.ACTIVATE, t.card, mana_ability=True))


def on_board(t: Thing, deck: Deck, life: int = 40, state: State | None = None) -> dict[str, float]:
    """``state``: the position it stands in, to count what it makes there and not what its text allows at most."""
    t = replace(t, card=t.again, again=None) if t.again is not None else t
    if t.card.name in deck.not_wanted or t.until:
        return {}
    return {**_board(t, life, state), "board_piece": 0 if _locked(state, t.card) or t.token or not t.card.is_land and used_by_playing(t.card) else deck.weight_of(t.card.name)}


def _locked(state: State | None, card: Card) -> bool:
    """A lock in play shuts its mana abilities, so that played it does nothing for us: in hand it can wait."""
    return state is not None and bool(card.mana_abilities) and not card.is_land and forbidden(state, v.ACTIVATE, card, mana_ability=True)


@lru_cache(maxsize=None)
def used_by_playing(card: Card) -> bool:
    """What it is there for happens as it is cast or enters, or it is gone before our next turn: it keeps that worth in hand only."""
    return bool(card.cast) or any(t.when == v.ENTERS and t.what == v.SELF for t in card.triggers) or facts.leaves_by_itself(card)


def _treasures(card: Card, state: State | None) -> float:
    n, theirs = facts.treasures_while_here(card)
    return n - (theirs * (1.0 - pace(state)) if state is not None else 0.0)


def _worn(t: Thing, state: State) -> dict[str, float]:
    """An Equipment or an Aura of ours on a creature of ours: what it gives counts only there. More on one that hits hard anyway."""
    on = next((b for b in state.me.battlefield if b.id == t.attached and b.card.is_creature), None)
    if on is None:
        return {}
    gives = sum(s.power if isinstance(s.power, int) else SOME_POWER for s in t.card.static if isinstance(s, v.Boost) and s.what == "attached")
    return {"board_worn": 1, "board_worn_power": min(gives, 6), "board_bearer": min(on.card.power or 0, 5),
            "board_worn_triggers": sum(trig.what == "attached" for trig in t.card.triggers)}


def _board(t: Thing, life: int = 40, state: State | None = None) -> dict[str, float]:
    c = t.card
    if c.is_land and _fetches(c):
        return {"board_land": 1, "board_land_mana": WEIGHTS.rates["land_in_hand"]}
    mana = facts.makes(c) if c.mana_abilities and (t.imprint or not facts.needs_imprint(c)) else 0
    locked = mana > 0 and _locked(state, c)
    if locked:
        mana = 0
    here = _makes(state, t) if state is not None and mana else mana
    to_come = max(0, mana - here)
    if c.is_land:
        return {"board_land": 1, "board_land_mana": here, "board_land_mana_to_come": to_come}
    lent = _lent(state, t)
    if t.token and (mana or lent):
        return {"board_token_mana": 1}
    stays = 1.0 / (1 + t.counter(kind)) if (kind := facts.dearer(c)) else 1.0                 # the turns we shall still pay for it grow fewer
    others = (1.0 - pace(state)) * facts.draws_from_others(c) if state is not None else 0.0
    out: dict[str, float] = {"board_card": stays * (not (locked or t.token or t.commander or facts.leaves_by_itself(c))),
                             "board_draws": stays * min(facts.draws_while_here(c, life) - others, 10), "board_finds": facts.finds_while_here(c),
                             "board_treasures": stays * _treasures(c, state), "board_paid": min(c.value, 4) * (not (t.token or t.commander or locked or used_by_playing(c))),
                             "board_static": any(isinstance(s, LOCKS) for s in c.static)}
    if t.commander:
        out["board_commander"] = min(c.value, 4)
    if c.is_creature:
        out.update(board_body=1, board_power=c.power or 0)
    if any(a.is_mana and any(isinstance(x, v.Sacrifice) for x in a.extra) for a in c.abilities):
        out["board_one_use_mana"] = bool(mana)
    else:
        out["board_mana_spent" if t.tapped and stays_tapped(t) else "board_mana"] = here + lent
        out["board_mana_to_come"] = to_come
    if t.attached and state is not None:
        out.update(_worn(t, state))
    return out


__all__ = ["doomed", "in_hand", "life_to_come", "makes_here", "measure", "on_board", "stays_tapped", "usable", "used_by_playing"]
