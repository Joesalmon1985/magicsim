"""Everything we may do in a position, as whole Actions: with payment, what is given up, and what will be asked later."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import combinations

from ..cards import NO_CARD, find
from ..cards import vocabulary as v
from ..cards.card import Card, Cost
from ..cards.vocabulary import SELF, YOU
from .mana import outside
from .move import worth_in_grave
from .pay import payments
from .rules import ability_cost, castable, holds, matches, spell_cost, usable, ways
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
            if t.card.is_land and (w.only is None or t.card.name in w.only):
                yield from (Action(Kind.LAND, t.ref, picks=p) for p in entering(state, t, w))
    for t in (*state.hand, *state.me.command, *state.me.graveyard):
        if w.only is None or t.card.name in w.only:
            for way in ways(state, t):
                yield from casts(state, t, way, w)
    for t in (*state.me.battlefield, *state.hand):
        if w.only is None or t.card.name in w.only:
            for a in t.card.abilities:
                if not a.is_mana and usable(state, t, a):
                    yield from _activations(state, t, a, w)
    for t, a, s in outside(state):
        for given in _given(state, t, a.extra, w):
            for made in dict.fromkeys(m[0] for m in s.makes):
                yield Action(Kind.MANA, t.ref, a.key, payment=given, picks=(Pick("colour", word=made),))


def casts(state: State, t: Thing, way: v.Way | None, w: Wishes = NO_WISHES, *, x: int | None = None) -> Iterator[Action]:
    """The casts of one card in one way."""
    base = t.card.cost
    for n in ([x] if x is not None else _xs(state, t) if base and base.xs else [0]):
        cost = spell_cost(state, t, way, n)
        if cost is None:
            continue
        extra = (*t.card.extra, *(way.extra if way else ()))
        for given in _given(state, t, extra, w):
            for p in payments(state, cost, spell=t.card, exclude=_ids(given), reserve=w.reserve, limit=w.payments):
                action = Action(Kind.CAST, t.ref, way.key if way else "", x=n, payment=_joined(p, given))
                for mode, targets in _aims(state, t):
                    for picks in _picks(state, t, action, w):
                        yield replace(action, mode=mode, targets=targets, picks=picks)


def _activations(state: State, t: Thing, a: v.Ability, w: Wishes) -> Iterator[Action]:
    own = frozenset({t.id}) if any(isinstance(c, v.TapSelf) for c in a.extra) else frozenset()
    for given in _given(state, t, a.extra, w):
        for p in payments(state, ability_cost(state, t, a), ability_of=t.card, exclude=_ids(given) | own, reserve=w.reserve,
                          limit=w.payments):
            for targets in _targets(state, t, a.effects):
                for picks in _searches(state, t, a.effects, 0, w, frozenset()):
                    yield Action(Kind.ACTIVATE, t.ref, a.key, targets=targets, payment=_joined(p, given), picks=picks)


def _xs(state: State, t: Thing) -> list[int]:
    """X up to what the mana allows. What pays for more pays for less, so the most is found by halving."""
    def payable(n: int) -> bool:
        cost = spell_cost(state, t, None, n)
        return cost is not None and bool(payments(state, cost, spell=t.card, limit=1))
    if not payable(0):
        return []
    least, most = 0, MOST_X
    while least < most:
        n = (least + most + 1) // 2
        least, most = (n, most) if payable(n) else (least, n - 1)
    return list(range(least, -1, -1))


def _ids(p: Payment) -> frozenset[str]:
    return frozenset(r.id for r in (*p.sacrificed, *p.tapped, *p.returned))


def _joined(p: Payment, given: Payment) -> Payment:
    return Payment(p.steps, p.life + given.life, (*p.sacrificed, *given.sacrificed), given.discarded, given.exiled, given.returned,
                   (*p.tapped, *given.tapped), p.phyrexian)


# ---- what is given up --------------------------------------------------------------------------------------------
def _given(state: State, t: Thing, extra: tuple[v.CostPart, ...], w: Wishes) -> list[Payment]:
    """The ways to pay costs that are not mana. An empty list: they cannot be paid."""
    found = [Payment()]
    for c in extra:
        found = [_plus(p, more) for p in found for more in _part(state, t, c, p, w)]
    return found


def _plus(a: Payment, b: Payment) -> Payment:
    return Payment((), a.life + b.life, a.sacrificed + b.sacrificed, a.discarded + b.discarded, a.exiled + b.exiled,
                   a.returned + b.returned, a.tapped + b.tapped)


def _part(state: State, t: Thing, c: v.CostPart, so_far: Payment, w: Wishes) -> list[Payment]:
    if isinstance(c, v.TapSelf):
        return [] if t.tapped or t.sick and t.card.is_creature else [Payment()]
    if isinstance(c, v.PayLife) and isinstance(c.n, int):
        return [Payment(life=c.n)] if state.me.life > c.n + so_far.life else []
    if isinstance(c, v.RemoveCounters) and isinstance(c.count, int):
        return [Payment()] if t.counter(c.kind) >= c.count else []
    if isinstance(c, v.Sacrifice):
        if c.what == SELF:
            return [Payment(sacrificed=(t.ref,))]
        return [Payment(sacrificed=refs) for refs in _chosen(state, t, c.what, state.me.battlefield, c.count, w)]
    if isinstance(c, v.DiscardCost):
        if c.what == "hand":
            return [Payment(discarded=tuple(h.ref for h in state.hand if h.id != t.id))]
        if c.what == SELF:
            return [Payment(discarded=(t.ref,))]
        return [Payment(discarded=refs) for refs in _chosen(state, t, c.what, state.hand, c.count, w)]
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


def _chosen(state: State, asker: Thing, what: object, zone: tuple[Thing, ...], count: object,
            w: Wishes) -> list[tuple[Ref, ...]]:
    """Which cards to give up: the least worth first, a few alternatives."""
    n = count if isinstance(count, int) else 1
    fit = sorted((t for t in zone if t.id != asker.id and matches(what, t.card, thing=t, asker=asker.card)),       # type: ignore[arg-type]
                 key=lambda t: (t.card.name in w.keep, worth(state, t), t.id))
    return [tuple(t.ref for t in group) for group in list(combinations(fit[:n + VICTIMS - 1], n))[:VICTIMS]]


def _from_grave(state: State, t: Thing, c: v.ExileCost, w: Wishes) -> list[Payment]:
    """Escape: lands first, then cards we have not seen (when it is time we shall choose among them), then the least worth."""
    n = c.count if isinstance(c.count, int) else 1
    known = sorted((g for g in state.me.graveyard if g.id != t.id), key=lambda g: (g.card.name in w.keep, worth_in_grave(g.card), g.id))
    refs = (tuple(g.ref for g in known if worth_in_grave(g.card) == 0.0) + (UNKNOWN,) * state.milled
            + tuple(g.ref for g in known if worth_in_grave(g.card) > 0.0))
    return [Payment(exiled=refs[:n])] if len(refs) >= n else []


# ---- modes, targets and later prompts ----------------------------------------------------------------------------
def _aims(state: State, t: Thing) -> Iterator[tuple[tuple[int, ...], tuple[Ref, ...]]]:
    if not t.card.modes:
        yield from (((), targets) for targets in _targets(state, t, t.card.cast))
        return
    if t.card.choose_all_if is not None and holds(state, t.card.choose_all_if, me=t):     # type: ignore[arg-type]
        every = tuple(range(len(t.card.modes)))
        yield from ((every, targets) for targets in _targets(state, t, tuple(e for m in t.card.modes for e in m)))
        return
    for k, effects in enumerate(t.card.modes):
        yield from (((k,), targets) for targets in _targets(state, t, effects))


def _targets(state: State, t: Thing, effects: tuple[v.Effect, ...]) -> list[tuple[Ref, ...]]:
    """One target for each effect that needs one. An empty list: no legal target, so no play."""
    found: list[tuple[Ref, ...]] = [()]
    for e in effects:
        options = _options(state, t, e)
        if options is not None:
            found = [(*f, o) for f in found for o in options]
    return found


def _options(state: State, t: Thing, e: v.Effect) -> list[Ref] | None:
    """None: the effect has no target."""
    if isinstance(e, (v.Counter, v.NewTargets)) or isinstance(e, v.ExileObject) and e.zone == v.STACK:
        return [Ref(i.id, i.card.name) for i in state.stack if not i.mine and i.is_spell and matches(e.what, i.card)]
    if isinstance(e, (v.Bounce, v.Destroy, v.ExileObject)) and not e.each:
        sides = [(s, v.OPPONENT) for s in state.others] + [(state.me, YOU)]
        return [b.ref for s, whose in sides for b in s.battlefield if matches(e.what, b.card, thing=b, whose=whose, asker=t.card)]
    if isinstance(e, v.Return) and e.zone == v.GRAVEYARD and e.count == 1:
        return [g.ref for g in state.me.graveyard if g.id != t.id and matches(e.what, g.card, thing=g, asker=t.card)]
    if isinstance(e, v.Untap) and not e.each and e.what.name != SELF:
        return None                                                      # up to so many: chosen by the plan, not required
    if isinstance(e, v.Mill) and e.who == "target":
        return [Ref(state.me.id, state.me.name), *(Ref(o.id, o.name) for o in state.others)]
    if isinstance(e, v.Damage) and e.to == "any target":
        return [Ref(o.id, o.name) for o in state.others]
    if isinstance(e, v.AddMana) and isinstance(e.times, v.Count) and e.times.whose == "target":
        return [Ref(o.id, o.name) for o in sorted(state.others, key=lambda o: -o.hand_size)[:1]]
    return None


def _picks(state: State, t: Thing, action: Action, w: Wishes) -> list[tuple[Pick, ...]]:
    if t.card.is_permanent:
        return entering(state, t, w, given=action.payment)
    was = frozenset({action.ability})
    effects = tuple(x for e in t.card.cast for x in (
        (e.then if holds(state, e.condition, me=t, was=was) else e.otherwise) if isinstance(e, v.If) else (e,)))
    if any(isinstance(e, v.ExileUntilNamed) for e in effects):
        return [(Pick("name", word=NO_CARD),)]
    return _searches(state, t, effects, action.x, w, was)


def _searches(state: State, t: Thing, effects: tuple[v.Effect, ...], x: int, w: Wishes, was: frozenset[str]) -> list[tuple[Pick, ...]]:
    for e in effects:
        if isinstance(e, v.Search):
            fit = [n for n in sorted(w.wants & state.unseen) if matches(e.what, find(n), x=x, asker=t.card)]
            out = []
            for n in fit:
                pick = Pick("search", (Ref("lib:" + n, n),))
                free = e.cast_free is not None and (e.cast_if is None or holds(state, e.cast_if, was=was)) and matches(e.cast_free, find(n))
                enters = entering(state, Thing("lib:" + n, find(n)), w) if e.to == v.BATTLEFIELD else [()]
                out += [(pick, *(() if not free or find(n).is_land else (Pick("cast it", word="yes"),)), *more) for more in enters]
            return out
    return [()]


def entering(state: State, t: Thing, w: Wishes, given: Payment = Payment()) -> list[tuple[Pick, ...]]:
    """The choices a permanent asks for when it enters."""
    out: list[tuple[Pick, ...]] = [()]
    gone = {r.id for r in (*given.discarded, *given.exiled)}
    hand = tuple(h for h in state.hand if h.id != t.id and h.id not in gone)
    for e in t.card.enters:
        if isinstance(e, v.EntersTapped) and isinstance(e.unless, v.PayLife):
            out = [(*p, Pick("enter paying", word=w)) for w in ("yes", "no") for p in out]
        elif isinstance(e, v.EntersOnlyIf) and isinstance(e.cost, v.DiscardCost):
            fit = [h for h in hand if matches(e.cost.what, h.card)]                          # type: ignore[arg-type]
            if not fit:
                return []
            out = [(*p, Pick("enter paying", (h.ref,), "yes")) for h in fit[:VICTIMS] for p in out]
        elif isinstance(e, v.Imprint):
            fit = sorted((h for h in hand if matches(e.what, h.card) and h.card.colours),
                         key=lambda h: (h.card.name in w.wants | w.keep, -len(h.card.colours), h.card.value))
            out = [(*p, Pick("imprint", (h.ref,), "yes")) for h in fit[:VICTIMS] for p in out]
    return out


__all__ = ["NO_WISHES", "Refused", "Wishes", "actions", "casts", "entering", "worth"]
