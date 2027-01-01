"""What may be done now. ``plays`` says it of each card, and ``actions`` makes whole Actions of nothing else; ``refused`` asks the same
functions about an Action that somebody proposes, wherever it comes from."""

from __future__ import annotations

from collections import Counter as Bag
from collections.abc import Iterator
from itertools import combinations

from ..cards import find
from ..cards import vocabulary as v
from ..cards.card import cost_of, parts_of, unread
from ..cards.from_grave import OPPONENTS_IN
from ..cards.vocabulary import SELF
from .choices import Asker, targets_of
from .mana import source, special
from .pay import pays
from .rules import ability_cost, all_abilities, amount, forbidden, holds, leave_left, matches, rested, spell_cost, usable, ways
from .state import Action, Kind, Payment, Ref, State, Thing, UNKNOWN

Play = tuple[Kind, "v.Way | v.Ability | None"]
Given = dict[str, Bag[Ref]]                           # what a payment gives up, by its field


# ---- timing, zones, locks ----------------------------------------------------------------------------------------
def plays(state: State, t: Thing) -> tuple[Play, ...]:
    """All that timing, zone and locks let us do with this card, whether or not it can be paid."""
    known = state.memo.setdefault("plays", {})
    if t.id not in known:
        known[t.id] = tuple(_plays(state, t))
    return known[t.id]


def _plays(state: State, t: Thing) -> Iterator[Play]:
    zone = state.zone_of(t.id)
    lent = zone == "exile" and t.id in state.lent
    from_grave = zone == "graveyard" and any(isinstance(s, v.LandsFromGraveyard) and who == state.me.name and matches(getattr(s, "what", v.ANY), t.card)
                                             and leave_left(state, s, t.card) is not None for s, who in state.statics)
    if (zone == "hand" or lent or from_grave) and (t.card.is_land or t.card.back and find(t.card.back).is_land) and _land_drop(state):
        yield Kind.LAND, None
    if zone in ("hand", "command", "graveyard") or lent:
        for w in ways(state, t):
            yield Kind.CAST, w
    if zone in ("battlefield", "hand", "command") or zone == "graveyard" and not t.card.known:
        for a in all_abilities(state, t):
            if a.is_mana and not special(a) or not usable(state, t, a):
                continue                                             # plain mana is made inside a payment only
            yield Kind.MANA if a.is_mana else Kind.ACTIVATE, a


def _land_drop(state: State) -> bool:
    return state.main_phase and not state.stack and state.lands_played < 1 + sum(
        s.n for s, who in state.statics if isinstance(s, v.MoreLandDrops) and who == state.me.name)


# ---- costs that are not mana -------------------------------------------------------------------------------------
def ready(state: State, t: Thing, c: v.CostPart, x: int = 0) -> bool:
    """The costs that leave no choice: its own tapping, counters."""
    if isinstance(c, v.TapSelf):
        return not t.tapped and rested(state, t)
    if isinstance(c, v.RemoveCounters):
        return t.counter(c.kind) >= (x if c.count == "X" else c.count)                                    # type: ignore[operator]
    return True


def given_from(state: State, t: Thing, c: v.CostPart) -> tuple[Thing, ...]:
    """The cards among which this cost of ``t`` is chosen."""
    if isinstance(c, v.ExileCost) and c.zone == "graveyard":
        return tuple(g for g in state.me.graveyard if g.id != t.id)
    itself = isinstance(c, v.TapOther) and c.count > 1 and not any(c in a.extra and v.TapSelf() in a.extra for a in t.card.abilities)
    if isinstance(c, v.TapOther):                                            # "tap three untapped Elves you control": it may be one of them
        zone = tuple(b for b in state.me.battlefield if not b.tapped)
    else:
        zone = state.me.battlefield if isinstance(c, (v.Sacrifice, v.ReturnCost)) else state.hand
    return tuple(b for b in zone if (itself or b.id != t.id) and matches(c.what, b.card, thing=b, asker=t.card))       # type: ignore[union-attr, arg-type]


def busy(state: State, given: Payment) -> frozenset[str]:
    """What cannot make mana for this play too. A land is tapped for mana first and returned or sacrificed after that; what gives
    itself up for its mana cannot be given up twice."""
    gone = [t for r in (*given.sacrificed, *given.returned) if (t := state.thing(r.id)) is not None]
    return frozenset(r.id for r in given.tapped) | {
        t.id for t in gone if any(isinstance(c, (v.Sacrifice, v.ReturnCost)) for a in t.card.mana_abilities for c in a.extra)}


FIELDS = {v.Sacrifice: "sacrificed", v.DiscardCost: "discarded", v.ExileCost: "exiled", v.ReturnCost: "returned", v.TapOther: "tapped"}


def _after_costs(state: State, t: Thing, extra: tuple[v.CostPart, ...], p: Payment, x: int) -> tuple[str, Given, frozenset[str]]:
    """Which of these costs is not met; else what the payment gives up besides, and the permanents that are used for these costs."""
    left: Given = {f: Bag(getattr(p.price, f)) for f in FIELDS.values()}
    given: dict[str, tuple[Ref, ...]] = {f: () for f in left}
    for c in extra:
        if isinstance(c, v.UntapSelf) or not ready(state, t, c, x):                                       # untapping itself is not described yet
            return type(c).__name__, left, frozenset()
        if (field := FIELDS.get(type(c))) is None:
            continue
        need = _taken(state, t, c, left[field])
        if need is None or need - left[field]:
            return type(c).__name__, left, frozenset()
        left[field] = left[field] - need
        given[field] += tuple(need)
    return "", left, busy(state, Payment(**given)) | {t.id for c in extra if isinstance(c, v.TapSelf)}          # type: ignore[arg-type]


def many(state: State, c: v.CostPart) -> int:
    """How many of them it takes."""
    n = c.count                                                                                            # type: ignore[union-attr]
    return n if isinstance(n, int) else amount(state, n) if isinstance(n, v.Value) and n.what == OPPONENTS_IN else 1


def _taken(state: State, t: Thing, c: v.CostPart, offered: Bag[Ref]) -> Bag[Ref] | None:
    """What of this meets the cost; None: too little."""
    if c.what == SELF:                                                                                     # type: ignore[union-attr]
        return Bag((t.ref,))
    if c.what == "hand":                                                                                   # type: ignore[union-attr]
        return Bag(h.ref for h in state.hand if h.id != t.id)
    n = many(state, c)
    fit = Bag(b.ref for b in given_from(state, t, c))
    if isinstance(c, v.ExileCost) and c.zone == "graveyard":
        fit[UNKNOWN] = state.milled
    some = list((offered & fit).elements())[:n]
    return Bag(some) if len(some) == n else None


# ---- targets -----------------------------------------------------------------------------------------------------
def _inside(effects: tuple[v.Effect, ...]) -> Iterator[v.Effect]:
    for e in effects:
        yield e
        if isinstance(e, v.If):
            yield from _inside((*e.then, *e.otherwise))
        elif isinstance(e, v.May):
            yield from _inside(e.effects)
        elif isinstance(e, v.Choose):
            yield from _inside(tuple(x for m in e.modes for x in m))


def _well_aimed(state: State, effects: tuple[v.Effect, ...], a: Asker, targets: tuple[Ref, ...]) -> bool:
    """Each target is one that some effect may take, there are no more than all of them take, and one where it is needed."""
    fit: set[str] = set()
    most = 0
    for e in _inside(effects):
        if (sets := targets_of(state, e, a)) is None:
            continue
        fit |= {r.id for s in sets for r in s}
        most += max(map(len, sets), default=0)
        if () not in sets and not targets and any(e is x for x in effects):
            return False
    return len(targets) <= most and {r.id for r in targets} <= fit


# ---- the whole play ----------------------------------------------------------------------------------------------
def refused(state: State, action: Action) -> str:
    """Why this may not be done now; "" if it may."""
    if action.kind is Kind.PASS:
        return ""
    t = state.thing(action.source.id) if action.source else None
    if t is None:
        return "it is not there"
    if action.kind is Kind.LAND:
        side = find(t.card.back) if action.ability == "back" and t.card.back else t.card
        return "" if side.is_land and (Kind.LAND, None) in plays(state, t) else "no land may be played"
    if action.kind is Kind.MANA:                                      # any source may be tapped at priority, though few plans need it
        made = next((a for a in all_abilities(state, t) if a.is_mana and a.key == action.ability and usable(state, t, a)), None)
        return _ability_refused(state, t, action, made) if made is not None else "it is not allowed now"
    how = next((h for kind, h in plays(state, t) if kind is action.kind and (h.key if h is not None else "") == action.ability), t)
    if isinstance(how, Thing):
        return "it is not allowed now"
    return _cast_refused(state, t, action, how) if action.kind is Kind.CAST else _ability_refused(state, t, action, how)   # type: ignore[arg-type]


def mode_sets(state: State, t: Thing) -> list[tuple[int, ...]]:
    """What may be chosen of a card with modes, in the printed order: "one", "two", "one or more", and all if its condition holds. A mode
    we cannot read is never chosen; all of them are taken if all may be and all are read."""
    card, n = t.card, len(t.card.modes)
    readable = [k for k in range(n) if not unread(card.modes[k])]
    every = card.choose_all_if is not None and holds(state, card.choose_all_if, me=t)                     # type: ignore[arg-type]
    if every and len(readable) == n:
        return [tuple(range(n))]
    return [ks for size in range(n if every else card.choose, card.choose_least - 1, -1) for ks in combinations(readable, size)]


def _cast_refused(state: State, t: Thing, action: Action, way: v.Way | None) -> str:
    card = t.card
    extra = way.extra if way is not None and way.instead else (*card.extra, *(way.extra if way else ()))
    if card.modes:
        if action.mode not in mode_sets(state, t):
            return "its modes"
    effects = (*(way.then if way else ()), *card.cast, *(e for k in action.mode for e in card.modes[k]))
    if way is not None and isinstance(way.condition, v.Was) and not {r.id for r in action.targets} & {b.id for b in state.me.battlefield}:
        return "no target is ours"
    cost = spell_cost(state, t, way, action.x if card.cost is not None and card.cost.xs else 0)
    if cost is None:
        return "it has no cost"
    if action.x and forbidden(state, v.CAST, card, x=action.x):
        return "too dear with this X for a lock in play"
    was = (parts_of(way.key) if way else frozenset()) | ({"cast from a graveyard"} if state.zone_of(t.id) == "graveyard" else frozenset())
    wrong, rest, used = _costs(state, t, extra, action)
    if wrong or not pays(state, cost, rest, spell=card, exclude=used):
        return wrong or "the payment"
    return "" if _well_aimed(state, effects, _asker(t, action, was), action.targets) else "the targets"


def _ability_refused(state: State, t: Thing, action: Action, a: v.Ability) -> str:
    wrong, rest, used = _costs(state, t, a.extra, action)
    if wrong:
        return wrong
    if action.kind is Kind.MANA:
        made = source(state, t, a, 0, False)
        colour = action.pick("colour")
        if made is None or made.only is not None or made.only_spells or made.only_abilities:
            return "its mana is for one use only"                     # what floats does not remember for what
        if colour is None or not any(colour.word in (m, m[0]) for m in made.makes):
            return "it cannot make this"
        return "" if pays(state, cost_of(a.cost), rest, ability_of=t.card, exclude=used | {t.id}) else "the payment"
    if not pays(state, ability_cost(state, t, a, action.x), rest, ability_of=t.card, exclude=used):
        return "the payment"
    return "" if _well_aimed(state, a.effects, _asker(t, action), action.targets) else "the targets"


def _asker(t: Thing, action: Action, was: frozenset[str] = frozenset()) -> Asker:
    p = action.payment
    return Asker(t, action.x, was, gone=frozenset(r.id for r in (*p.discarded, *p.exiled, *p.sacrificed, *p.returned)))


def _costs(state: State, t: Thing, extra: tuple[v.CostPart, ...], action: Action) -> tuple[str, Payment, frozenset[str]]:
    """What is wrong with the costs that are not mana, and what of the payment is left for the mana."""
    p = action.payment
    wrong, left, used = _after_costs(state, t, extra, p, action.x)
    life = sum(action.x if c.n == "X" else c.n for c in extra if isinstance(c, v.PayLife))                 # type: ignore[misc]
    if wrong or any(left.values()) or p.life < life or p.life and p.life >= state.me.life:
        return wrong or "what is given up", p, used
    return "", Payment(p.steps, p.life - life, tuple((Bag(p.sacrificed) - Bag(p.price.sacrificed)).elements()),
                       tapped=tuple((Bag(p.tapped) - Bag(p.price.tapped)).elements()), phyrexian=p.phyrexian), used


__all__ = ["busy", "given_from", "plays", "ready", "refused"]
