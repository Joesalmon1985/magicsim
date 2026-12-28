"""Everything we may do in a position, as whole Actions: with payment, what is given up, and what will be asked later."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from itertools import product

from ..cards import find
from ..cards import vocabulary as v
from ..cards.card import Cost, cost_of
from ..cards.vocabulary import SELF
from .choices import Asker, asked_by, choices, entering, given_up, set_off
from .mana import outside
from .move import worth_in_grave
from .pay import payments
from .rules import ability_cost, all_abilities, holds, matches, rested, spell_cost, usable, ways
from .state import Action, Kind, PASS, Payment, Pick, Ref, State, Thing, UNKNOWN, replace

VICTIMS = 2                                           # different cards tried for one cost


Refused = frozenset[Action | Ref]                     # by the engine: an action as it was sent, or all plays of a card

MOST_X = 20


@dataclass(frozen=True)
class Wishes:
    """What the asker is after. It never makes an action legal or illegal; it names which of very many are listed."""
    wants: frozenset[str] = frozenset()               # names a search may take: every card of the library would be too many
    keep: frozenset[str] = frozenset()                # names not to be given up if anything else can be
    reserve: tuple[Cost, ...] = ()                    # costs that should stay payable
    payments: int = 3                                 # different payments tried for one play
    only: frozenset[str] | None = None                # look at these cards only
    avoid: Refused = frozenset()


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
    if state.main_phase and not state.stack and state.lands_played < 1 + sum(
            s.n for s, who in state.statics if isinstance(s, v.MoreLandDrops) and who == state.me.name):
        for t in state.hand:
            if (t.card.is_land or t.card.back) and (w.only is None or t.card.name in w.only):
                yield from lands(state, t, w)
    for t in (*state.hand, *state.me.command, *state.me.graveyard):
        if w.only is None or t.card.name in w.only:
            for way in ways(state, t):
                yield from casts(state, t, way, w)
    for t in (*state.me.battlefield, *state.hand, *state.me.command):
        if w.only is None or t.card.name in w.only:
            for a in all_abilities(state, t):
                if not a.is_mana and usable(state, t, a):
                    yield from _activations(state, t, a, w)
    for t, a, s in outside(state):
        for given in _given(state, t, a.extra, w):
            for more in _by_costs(state, t, given, w):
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


def _asker(t: Thing, w: Wishes, given: Payment = Payment(), x: int = 0, was: frozenset[str] = frozenset()) -> Asker:
    gone = frozenset(r.id for r in (*given.discarded, *given.exiled, *given.sacrificed, *given.returned))
    return Asker(t, x, was, gone=gone, wants=w.wants, keep=w.keep)


def _by_costs(state: State, t: Thing, given: Payment, w: Wishes) -> list[tuple[Pick, ...]]:
    """What is asked because of what we give up for the play."""
    lost = [h for r in given.discarded if (h := state.thing(r.id)) is not None]
    return set_off(state, v.DISCARDED, lost, _asker(t, w, given)) if lost else [()]


def casts(state: State, t: Thing, way: v.Way | None, w: Wishes = NO_WISHES, *, x: int | None = None) -> Iterator[Action]:
    """The casts of one card in one way."""
    base = t.card.cost
    for n in ([x] if x is not None else _xs(state, t) if base and base.xs else [0]):
        cost = spell_cost(state, t, way, n)
        if cost is None:
            continue
        extra = way.extra if way is not None and way.instead else (*t.card.extra, *(way.extra if way else ()))
        for given in _given(state, t, extra, w):
            asked = None
            if any(isinstance(c, v.PayLife) and c.n == "X" for c in extra):
                n = given.life
            for p in payments(state, cost, spell=t.card, exclude=_busy(state, given), reserve=w.reserve, limit=w.payments):
                action = Action(Kind.CAST, t.ref, way.key if way else "", x=n, payment=_joined(p, given))
                asked = _asked(state, t, way, given, n, w) if asked is None else asked
                for mode, targets, picks in asked:
                    yield replace(action, mode=mode, targets=targets, picks=picks)


def _asked(state: State, t: Thing, way: v.Way | None, given: Payment, x: int, w: Wishes) -> list[tuple]:
    """Mode, targets and picks of a cast, and of what it sets off."""
    was = frozenset({way.key}) if way else frozenset()
    if state.zone_of(t.id) == "graveyard":
        was |= {"cast from a graveyard"}
    a = _asker(t, w, given, x, was)
    then = way.then if way else ()
    card = t.card
    if card.is_permanent:
        aura = choices(state, (*then, *card.cast), a)
        found = [((), targets, (*o, *p, *q)) for targets, o in aura for p in entering(state, t, a) for q in set_off(state, v.ENTERS, [t], a)]
    elif card.modes:
        every = card.choose_all_if is not None and holds(state, card.choose_all_if, me=t)     # type: ignore[arg-type]
        chosen = [tuple(range(len(card.modes)))] if every else [(k,) for k in range(len(card.modes))]
        found = [(m, *c) for m in chosen for c in choices(state, tuple(e for k in m for e in card.modes[k]), a)]
    else:
        found = [((), *c) for c in choices(state, (*then, *card.cast), a)]
    if way is not None and isinstance(way.condition, v.Was):
        ours = {b.id for b in state.me.battlefield}
        found = [f for f in found if way.condition.word == "a target is ours" and any(r.id in ours for r in f[1])]
    others = _joint(set_off(state, v.SPELL_CAST, [t], a), _by_costs(state, t, given, w), _own_casts(state, t, a))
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
            for p in payments(state, ability_cost(state, t, a, x), ability_of=t.card, exclude=_busy(state, given) | own, reserve=w.reserve,
                              limit=w.payments):
                if asked is None:
                    more = _by_costs(state, t, given, w)
                    asked = [(targets, (*picks, *q)) for targets, picks in choices(state, a.effects, _asker(t, w, given, x)) for q in more]
                for targets, picks in asked:
                    yield Action(Kind.ACTIVATE, t.ref, a.key, x=x, targets=targets, payment=_joined(p, given), picks=picks)


def _ability_xs(state: State, t: Thing, a: v.Ability, own: frozenset[str]) -> list[int]:
    """X of an ability, from its mana or from the counters it takes; the most first."""
    counted = next((c for c in a.extra if isinstance(c, v.RemoveCounters) and c.count == "X"), None)
    if counted is not None:
        return list(range(t.counter(counted.kind), -1, -1))
    if not cost_of(a.cost).xs:
        return [0]
    return _most(lambda n: bool(payments(state, ability_cost(state, t, a, n), ability_of=t.card, exclude=own, limit=1)))


def _xs(state: State, t: Thing) -> list[int]:
    """X up to what the mana allows. What pays for more pays for less, so the most is found by halving."""
    def payable(n: int) -> bool:
        cost = spell_cost(state, t, None, n)
        return cost is not None and bool(payments(state, cost, spell=t.card, limit=1))
    return _most(payable)


def _most(payable: Callable[[int], bool]) -> list[int]:
    if not payable(0):
        return []
    least, most = 0, MOST_X
    while least < most:
        n = (least + most + 1) // 2
        least, most = (n, most) if payable(n) else (least, n - 1)
    return list(range(least, -1, -1))


def _busy(state: State, given: Payment) -> frozenset[str]:
    """What cannot make mana for this play too. A land is tapped for mana first and returned or sacrificed after that; what gives
    itself up for its mana cannot be given up twice."""
    gone = [t for r in (*given.sacrificed, *given.returned) if (t := state.thing(r.id)) is not None]
    return frozenset(r.id for r in given.tapped) | {
        t.id for t in gone if any(isinstance(c, (v.Sacrifice, v.ReturnCost)) for a in t.card.mana_abilities for c in a.extra)}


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
    if isinstance(c, v.TapSelf):
        return [] if t.tapped or not rested(state, t) else [Payment()]
    if isinstance(c, v.AddCounters):
        return [Payment()]
    if isinstance(c, v.PayLife) and c.n == "X":
        return [Payment(life=n) for n in _life_worth(state) if state.me.life > n + so_far.life]
    if isinstance(c, v.PayLife) and isinstance(c.n, int):
        return [Payment(life=c.n)] if state.me.life > c.n + so_far.life else []
    if isinstance(c, v.RemoveCounters):
        return [Payment()] if t.counter(c.kind) >= (x if c.count == "X" else c.count) else []     # type: ignore[operator]
    if isinstance(c, v.Sacrifice):
        if c.what == SELF:
            return [Payment(sacrificed=(t.ref,))]
        return [Payment(sacrificed=refs) for refs in _chosen(state, t, c.what, state.me.battlefield, c.count, w, v.SACRIFICED)]
    if isinstance(c, v.DiscardCost):
        if c.what == "hand":
            return [Payment(discarded=tuple(h.ref for h in state.hand if h.id != t.id))]
        if c.what == SELF:
            return [Payment(discarded=(t.ref,))]
        return [Payment(discarded=refs) for refs in _chosen(state, t, c.what, state.hand, c.count, w, v.DISCARDED)]
    if isinstance(c, v.ExileCost):
        if c.what == SELF:
            return [Payment(exiled=(t.ref,))]
        if c.zone == "graveyard":
            return _from_grave(state, t, c, w)
        return [Payment(exiled=refs) for refs in _chosen(state, t, c.what, state.hand, c.count, w)]
    if isinstance(c, v.ReturnCost):
        return [Payment(returned=refs) for refs in _chosen(state, t, c.what, state.me.battlefield, c.count, w)]
    if isinstance(c, v.TapOther):
        free = tuple(b for b in state.me.battlefield if not b.tapped)
        return [Payment(tapped=refs) for refs in _chosen(state, t, c.what, free, c.count, w)]
    return []


def _life_worth(state: State) -> list[int]:
    """X life for -X/-X: only where it kills one more creature."""
    return sorted({n for s in state.others for b in s.battlefield if b.card.is_creature
                   if (n := b.toughness if b.toughness is not None else b.card.toughness or 0) > 0})


def _chosen(state: State, asker: Thing, what: object, zone: tuple[Thing, ...], count: object,
            w: Wishes, when: str = "") -> list[tuple[Ref, ...]]:
    """Which cards to give up: the least worth first, a few alternatives, and what sets something off (``when``)."""
    n = count if isinstance(count, int) else 1
    fit = sorted((t for t in zone if t.id != asker.id and matches(what, t.card, thing=t, asker=asker.card)),       # type: ignore[arg-type]
                 key=lambda t: (t.card.name in w.keep, worth(state, t), t.id))
    return [tuple(t.ref for t in group) for group in given_up(state, fit, n, when)] if len(fit) >= n else []


def _from_grave(state: State, t: Thing, c: v.ExileCost, w: Wishes) -> list[Payment]:
    """Escape: lands first, then cards we have not seen (when it is time we shall choose among them), then the least worth."""
    n = c.count if isinstance(c.count, int) else 1
    known = sorted((g for g in state.me.graveyard if g.id != t.id), key=lambda g: (g.card.name in w.keep, worth_in_grave(g.card), g.id))
    refs = (tuple(g.ref for g in known if worth_in_grave(g.card) == 0.0) + (UNKNOWN,) * state.milled
            + tuple(g.ref for g in known if worth_in_grave(g.card) > 0.0))
    return [Payment(exiled=refs[:n])] if len(refs) >= n else []


__all__ = ["NO_WISHES", "Refused", "Wishes", "actions", "casts", "worth"]
