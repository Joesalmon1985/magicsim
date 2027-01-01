"""Everything we may do in a position, as whole Actions: with payment, what is given up, and what will be asked later."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, fields, is_dataclass
from functools import lru_cache
from itertools import islice, product
from typing import Any

from ..cards import find
from ..cards import vocabulary as v
from ..cards.card import Card, Cost, cost_of, parts_of
from ..cards.from_grave import GivesEncore
from ..cards.vocabulary import SELF
from ..limits import limit
from .enter import with_counters
from .choices import VICTIMS, Asker, asked_by, choices, death_set_off, entering, given_up, set_off
from .legal import busy, given_from, many, mode_sets, plays, ready
from .mana import outside
from .move import worth_in_grave
from .pay import payments
from .rules import ability_cost, forbidden, holds, matches, spell_cost
from .state import Action, Kind, PASS, Payment, Pick, Ref, State, Thing, UNKNOWN, replace



Refused = frozenset[Action | Ref]                     # by the engine: an action as it was sent, or all plays of a card

MOST_X = 20


@dataclass(frozen=True)
class Wishes:
    """What the asker is after. It never makes an action legal or illegal; it names which of very many are listed."""
    wants: frozenset[str] = frozenset()               # names a search may take: every card of the library would be too many
    keep: frozenset[str] = frozenset()                # names not to be given up if anything else can be
    reserve: tuple[Cost, ...] = ()                    # costs that should stay payable
    payments: int = 3                                 # different payments tried for one play
    victims: int = VICTIMS                            # different cards tried for what is given up
    dig: frozenset[str] = frozenset()                 # names worth all of the library above them: what a win still lacks
    only: frozenset[str] | None = None                # look at these cards only
    avoid: Refused = frozenset()
    spare: frozenset[str] = frozenset()               # ids of what is not tapped for mana: it has to attack
    foes: frozenset[str] = frozenset()                # whoever was against us when we began: some may be dead by now


NO_WISHES = Wishes()


def worth(state: State, t: Thing) -> float:
    """What we lose with this card, for giving something up: what is used up or replaceable goes first."""
    if t.commander:
        return 0.5 + 0.7 * dict(state.commander_casts).get(t.card.name, 0) + t.card.value
    if t.token:
        return 0.3
    dead = 0.6 if t.tapped and t.card.mana_abilities else 0.0
    return 1.0 + 0.4 * t.card.value + 1.5 * bool(t.card.static) + 1.0 * bool(t.card.mana_abilities) - dead


def actions(state: State, w: Wishes = NO_WISHES) -> Iterator[Action]:
    """All legal actions worth telling apart."""
    return (a for a in _all(state, w) if a not in w.avoid and a.source not in w.avoid) if w.avoid else _all(state, w)


def _all(state: State, w: Wishes) -> Iterator[Action]:
    if state.over:
        return
    if state.stack:
        yield PASS
    def may(kind: Kind, *zones: tuple[Thing, ...]) -> Iterator[tuple[Thing, Any]]:
        return ((t, how) for zone in zones for t in zone if (w.only is None or t.card.name in w.only) and t.ref not in w.avoid
                for k, how in plays(state, t) if k is kind)
    for t, _ in may(Kind.LAND, state.hand, state.lent_cards, state.me.graveyard):
        yield from lands(state, t, w)
    for t, way in may(Kind.CAST, state.hand, state.me.command, state.me.graveyard, state.lent_cards):
        yield from casts(state, t, way, w)
    for t, a in may(Kind.ACTIVATE, state.me.battlefield, state.hand, state.me.command, state.me.graveyard):
        yield from _activations(state, t, a, w)
    for t, a, s in outside(state):
        for given in _given(state, t, a.extra, w):
            for more in by_costs(state, t, given, w):
                for made in dict.fromkeys(m[0] for m in s.makes):
                    yield Action(Kind.MANA, t.ref, a.key, payment=given, picks=(Pick("colour", word=made), *more))


def lands(state: State, t: Thing, w: Wishes) -> Iterator[Action]:
    """A land, or the land side of a card."""
    if t.card.is_land:
        yield from (Action(Kind.LAND, t.ref, picks=p) for p in _enters(state, t, w))
    elif t.card.back and find(t.card.back).is_land:
        other = replace(t, card=find(t.card.back))
        yield from (Action(Kind.LAND, t.ref, "back", picks=p) for p in _enters(state, other, w))


def _enters(state: State, t: Thing, w: Wishes) -> Iterator[tuple[Pick, ...]]:
    a = _asker(t, w)
    others = _joint(set_off(state, v.ENTERS, [t], a), set_off(state, v.LAND_PLAYED, [t], a) if t.card.is_land else [()])
    return ((*p, *q) for p in entering(state, t, a) for q in others)


def _joint(*parts: list[tuple[Pick, ...]]) -> list[tuple[Pick, ...]]:
    return [tuple(p for ps in one for p in ps) for one in product(*parts)]


def _asker(t: Thing, w: Wishes, given: Payment = Payment(), x: int = 0, was: frozenset[str] = frozenset(), leaves: bool = True) -> Asker:
    """``leaves``: the card itself has left our hand when anything is asked; one whose ability is used has not."""
    gone = frozenset(r.id for r in (*given.discarded, *given.exiled, *given.sacrificed, *given.returned, *((t.ref,) if leaves else ())))
    return Asker(t, x, was, gone=gone, wants=w.wants, keep=w.keep, dig=w.dig, victims=w.victims)


def _paid_counters(t: Thing, a: v.Ability) -> Thing:
    """As it is once the counters are on it that the cost puts there: what it then looks for may count them."""
    for c in a.extra:
        if isinstance(c, v.AddCounters) and c.kind != "loyalty" and isinstance(c.count, int):
            t = replace(t, counters=with_counters(t.counters, c.kind, c.count))
    return t


def by_costs(state: State, t: Thing, given: Payment, w: Wishes) -> list[tuple[Pick, ...]]:
    """What is asked because of what we give up for the play."""
    lost = [h for r in given.discarded if (h := state.thing(r.id)) is not None]
    dead = [h for r in given.sacrificed if (h := state.thing(r.id)) is not None]
    if not lost and not dead:
        return [()]
    a = _asker(t, w, given, leaves=state.zone_of(t.id) != "battlefield")
    return _joint(_joint(set_off(state, v.DISCARDED, lost, a) if lost else [()], set_off(state, v.SACRIFICED, dead, a) if dead else [()]), death_set_off(state, dead, a))


def casts(state: State, t: Thing, way: v.Way | None, w: Wishes = NO_WISHES, *, x: int | None = None) -> Iterator[Action]:
    """The casts of one card in one way."""
    base = t.card.cost
    ns = [x] if x is not None else _xs(state, t) if base and base.xs else [0]
    least, seen = len(ns) > 1 and x_only_limits(t.card), set[tuple]()                    # then what a smaller X reaches needs no larger one
    for n in reversed(ns) if least else ns:
        cost = spell_cost(state, t, way, n)
        if cost is None or n and forbidden(state, v.CAST, t.card, x=n):
            continue
        extra = way.extra if way is not None and way.instead else (*t.card.extra, *(way.extra if way else ()))
        for given in _given(state, t, extra, w):
            asked = None
            if any(isinstance(c, v.PayLife) and c.n == "X" for c in extra):
                n = given.life
            for p in payments(state, cost, spell=t.card, exclude=busy(state, given) | w.spare, reserve=w.reserve, limit=w.payments):
                action = Action(Kind.CAST, t.ref, way.key if way else "", x=n, payment=_joined(p, given))
                if asked is None:
                    asked = _asked(state, t, way, given, n, w)
                    if least:
                        asked = [a for a in asked if (given, a) not in seen]
                        seen |= {(given, a) for a in asked}
                for mode, targets, picks in asked:
                    if not set(targets) & set(p.sacrificed):                      # what pays for it is gone when it resolves
                        yield replace(action, mode=mode, targets=targets, picks=picks)


@lru_cache(maxsize=None)
def x_only_limits(card: Card) -> bool:
    """X does nothing but say how dear a chosen card may be ("with mana value X or less")."""
    def elsewhere(part: object) -> bool:
        if isinstance(part, (tuple, list)):
            return any(map(elsewhere, part))
        if isinstance(part, v.Value) and part.what == "X" or part == "X":
            return True
        return is_dataclass(part) and any(elsewhere(getattr(part, f.name)) for f in fields(part) if f.name != "max_value")
    return card.known and not any(elsewhere(getattr(card, f.name)) for f in fields(card) if f.name not in ("name", "cost"))


def _asked(state: State, t: Thing, way: v.Way | None, given: Payment, x: int, w: Wishes) -> list[tuple]:
    """Mode, targets and picks of a cast, and of what it sets off."""
    was = parts_of(way.key) if way else frozenset()
    if state.zone_of(t.id) == "graveyard":
        was |= {"cast from a graveyard"}
    a = _asker(t, w, given, x, was)
    then = way.then if way else ()
    card = t.card
    if card.is_permanent:
        aura = choices(state, (*then, *card.cast), a)
        found = [((), targets, (*o, *p, *q)) for targets, o in aura for p in entering(state, t, a) for q in set_off(state, v.ENTERS, [t], a)]
    elif card.modes:
        found = [(m, *c) for m in mode_sets(state, t) for c in choices(state, tuple(e for k in m for e in card.modes[k]), a)]
    else:
        found = [((), *c) for c in choices(state, (*then, *card.cast), a)]
    if way is not None and isinstance(way.condition, v.Was):
        ours = {b.id for b in state.me.battlefield}
        found = [f for f in found if way.condition.word == "a target is ours" and any(r.id in ours for r in f[1])]
    others = _joint(set_off(state, v.SPELL_CAST, [t], a), by_costs(state, t, given, w), _own_casts(state, t, a))
    return [(m, targets, (*picks, *more)) for m, targets, picks in found for more in others]


def _own_casts(state: State, t: Thing, a: Asker) -> list[tuple[Pick, ...]]:
    """"When you cast this spell": what the card itself asks then."""
    parts = [asked_by(state, trig, t, t, a) for trig in t.card.triggers
             if trig.when == v.SPELL_CAST and trig.what == SELF and holds(state, trig.condition, me=t, was=a.was)]
    return _joint(*parts) if parts else [()]


def _activations(state: State, t: Thing, a: v.Ability, w: Wishes) -> Iterator[Action]:
    own = frozenset({t.id}) if any(isinstance(c, v.TapSelf) for c in a.extra) else frozenset()
    for x in _ability_xs(state, t, a, own):
        for given in _given(state, t, a.extra, w, x):
            asked = None
            for p in payments(state, ability_cost(state, t, a, x), ability_of=t.card, exclude=busy(state, given) | own | w.spare, reserve=w.reserve,
                              limit=w.payments):
                if asked is None:
                    more = by_costs(state, t, given, w)
                    asked = [(targets, (*picks, *q)) for targets, picks in choices(state, a.effects, _asker(_paid_counters(t, a), w, given, x, leaves=False)) for q in more]
                for targets, picks in asked:
                    if set(targets) & set(p.sacrificed):
                        continue
                    yield Action(Kind.ACTIVATE, t.ref, a.key, x=x, targets=targets, payment=_joined(p, given), picks=picks)


def _ability_xs(state: State, t: Thing, a: v.Ability, own: frozenset[str]) -> list[int]:
    """X of an ability, from its mana or from the counters it takes; the most first."""
    counted = next((c for c in a.extra if isinstance(c, v.RemoveCounters) and c.count == "X"), None)
    if counted is not None:
        return list(range(t.counter(counted.kind), -1, -1))
    if not cost_of(a.cost).xs:
        return [0]
    return _most(lambda n: bool(payments(state, ability_cost(state, t, a, n), ability_of=t.card, exclude=own, limit=1, best=False)))


def _xs(state: State, t: Thing) -> list[int]:
    """X up to what the mana allows. What pays for more pays for less, so the most is found by halving."""
    def payable(n: int) -> bool:
        cost = spell_cost(state, t, None, n)
        return cost is not None and bool(payments(state, cost, spell=t.card, limit=1, best=False))
    return _most(payable)


def _most(payable: Callable[[int], bool]) -> list[int]:
    if not payable(0):
        return []
    least, most = MOST_X if payable(MOST_X) else 0, MOST_X
    while least < most:
        n = (least + most + 1) // 2
        least, most = (n, most) if payable(n) else (least, n - 1)
    return list(range(least, -1, -1))


def _joined(p: Payment, given: Payment) -> Payment:
    return Payment(p.steps, p.life + given.life, (*p.sacrificed, *given.sacrificed), given.discarded, given.exiled, given.returned,
                   (*p.tapped, *given.tapped), p.phyrexian)


# ---- what is given up --------------------------------------------------------------------------------------------
def _given(state: State, t: Thing, extra: tuple[v.CostPart, ...], w: Wishes, x: int = 0) -> list[Payment]:
    """The ways to pay costs that are not mana. An empty list: they cannot be paid."""
    found = [Payment()]
    for c in extra:
        found = [_plus(p, more) for p in found for more in _part(state, t, c, p, w, x)]
    return found


def _plus(a: Payment, b: Payment) -> Payment:
    return Payment((), a.life + b.life, a.sacrificed + b.sacrificed, a.discarded + b.discarded, a.exiled + b.exiled,
                   a.returned + b.returned, a.tapped + b.tapped)


def _part(state: State, t: Thing, c: v.CostPart, so_far: Payment, w: Wishes, x: int = 0) -> list[Payment]:
    if isinstance(c, (v.TapSelf, v.AddCounters, v.RemoveCounters)):
        return [Payment()] if ready(state, t, c, x) else []
    if isinstance(c, v.PayLife) and c.n == "X":
        return [Payment(life=n) for n in _life_worth(state) if state.me.life > n + so_far.life]
    if isinstance(c, v.PayLife) and isinstance(c.n, int):
        bound = limit(t.card.name)
        return [Payment(life=c.n)] if state.me.life - c.n - so_far.life >= bound.life_left and state.held + state.fresh < bound.hand else []
    if isinstance(c, v.Sacrifice):
        if c.what == SELF:
            return [Payment(sacrificed=(t.ref,))]
        return [Payment(sacrificed=refs) for refs in _chosen(state, t, c, w, v.SACRIFICED)]
    if isinstance(c, v.DiscardCost):
        if c.what == "hand":
            return [Payment(discarded=tuple(h.ref for h in state.hand if h.id != t.id))]
        if c.what == SELF:
            return [Payment(discarded=(t.ref,))]
        return [Payment(discarded=refs) for refs in _chosen(state, t, c, w, v.DISCARDED)]
    if isinstance(c, v.ExileCost):
        if c.what == SELF:
            return [Payment(exiled=(t.ref,))]
        if c.zone == "graveyard":
            return _from_grave(state, t, c, w)
        return [Payment(exiled=refs) for refs in _chosen(state, t, c, w)]
    if isinstance(c, v.ReturnCost):
        return [Payment(returned=refs) for refs in _chosen(state, t, c, w, back=True)]
    if isinstance(c, v.TapOther):
        return [Payment(tapped=refs) for refs in _chosen(state, t, c, w)]
    return []


def _life_worth(state: State) -> list[int]:
    """X life for -X/-X: only where it kills one more creature."""
    return sorted({n for s in state.others for b in s.battlefield if b.card.is_creature
                   if (n := b.toughness if b.toughness is not None else b.card.toughness or 0) > 0})


def _chosen(state: State, asker: Thing, c: v.CostPart, w: Wishes, when: str = "", back: bool = False) -> list[tuple[Ref, ...]]:
    """Which cards to give up: the least worth first, a few alternatives, and what sets something off (``when``). ``back``: they go to our
    hand, where one with an ability for there is not lost at all."""
    n = c.count if isinstance(c.count, int) else 1                                                 # type: ignore[union-attr]
    fit = sorted(given_from(state, asker, c),
                 key=lambda t: (back and not any(a.zone == v.HAND for a in t.card.abilities), t.card.name in w.keep, worth(state, t), t.card.name, t.id))
    return [tuple(t.ref for t in group) for group in given_up(state, fit, n, when, w.victims)] if len(fit) >= n else []


def _from_grave(state: State, t: Thing, c: v.ExileCost, w: Wishes) -> list[Payment]:
    """Escape: lands first, then cards we have not seen (when it is time we shall choose among them), then the least worth."""
    n = many(state, c)
    if aims := [e.what for a in t.card.abilities if c in a.extra for e in a.effects if isinstance(e, GivesEncore)]:
        return _sparing(state, aims[0], n, w)
    orders = state.memo.setdefault("grave", {})                                 # the same for whichever card escapes, but for itself
    if w.keep not in orders:
        known = sorted(state.me.graveyard, key=lambda g: (g.card.name in w.keep, worth_in_grave(g.card), g.card.name, g.id))
        orders[w.keep] = (*(g.ref for g in known if worth_in_grave(g.card) == 0.0), *(UNKNOWN,) * state.milled,
                          *(g.ref for g in known if worth_in_grave(g.card) > 0.0))
    refs = tuple(islice((r for r in orders[w.keep] if r.id != t.id), n))
    return [Payment(exiled=refs)] if len(refs) >= n else []


def _sparing(state: State, what: v.Filter, n: int, w: Wishes) -> list[Payment]:
    """For an ability that is meant for one of these very cards: whichever it is, the others pay, and of those the ones it could least be meant for."""
    order = sorted(state.me.graveyard, key=lambda g: (matches(what, g.card, thing=g), g.card.value if matches(what, g.card, thing=g) else worth_in_grave(g.card), g.card.name, g.id))
    meant = [g for g in reversed(order) if matches(what, g.card, thing=g)][:w.victims]
    ways = (tuple(islice((*(g.ref for g in order if g is not m), *(UNKNOWN,) * state.milled), n)) for m in meant)
    return [Payment(exiled=refs) for refs in dict.fromkeys(ways) if len(refs) >= n]


__all__ = ["NO_WISHES", "Refused", "Wishes", "actions", "by_costs", "casts", "worth"]
