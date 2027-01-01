"""``apply(state, action)``: the position after one of our actions. It trusts the action to be one ``actions`` offers."""

from __future__ import annotations

from ..budget import tick
from ..cards import find
from ..cards import vocabulary as v
from ..cards.card import parts_of
from ..cards.text import exiles_itself
from .effects import Scene, resolve
from .chance import all_goes, spared
from .enter import cast_happens, enter, happened, life_paid, stop, tapped, was_of
from .events import buried, died, left_graveyard
from .making import grow
from .move import changed, hand_gone, leave, move, paid, put, steps_of, taps, worth_in_grave
from .rules import MINUS, PLUS, all_abilities, countered_if_free, escapes, leave_used, matches, still_in, toughness
from .state import Action, Item, Kind, LIB, PASS, Payment, State, Thing, UNKNOWN, UNNAMED, replace


def apply(state: State, action: Action) -> State:
    """The position after it, with whoever has lost by then out of the game. Kept with the position: several searches start from the same one."""
    known = state.memo.setdefault("after", {})
    if action not in known:
        tick(1)
        after = _applied(state, action)
        known[action] = _judged(after if action.kind is Kind.PASS else left_graveyard(state, after, action))
    return known[action]


def _one_of_each(state: State) -> State:
    """Two legends of one name: one goes to the graveyard, a token or a tapped one first."""
    seen: dict[str, Thing] = {}
    for t in state.me.battlefield:
        if "Legendary" in t.card.supers:
            other = seen.setdefault(t.card.name, t)
            if other is not t:
                return _one_of_each(buried(state, (max((t, other), key=lambda x: (x.token, x.tapped)).ref,), None))
    return state


def _nothing_left(state: State) -> State:
    """A creature that lives by its counters dies without them: cast for X = 0, or with the last one taken off. Only of those do we know it
    for certain: a size that is counted ("*") is printed as nothing too."""
    small = [t for t in state.me.battlefield if t.card.is_creature and not t.card.toughness and any(isinstance(e, v.EntersWith) and e.kind == PLUS for e in t.card.enters)
             and (t.toughness if t.toughness is not None else t.counter(PLUS)) <= 0]
    grown = [s.what for s, who in state.statics if isinstance(s, v.Boost) and isinstance(s.toughness, int) and s.toughness > 0 and isinstance(s.what, v.Filter)] if small else []
    refs = tuple(t.ref for t in small if not any(matches(w, t.card, thing=t) for w in grown))
    return buried(state, refs, None) if refs else state


def _judged(state: State) -> State:
    """Who has no life left, or had to draw from an empty library, has lost, whatever did it; with no opponent left we have won."""
    state = _one_of_each(_nothing_left(state))
    if state.won or state.lost or state.stopped and state.stopped is not UNNAMED or (left := still_in(state)) == state.others:
        return state
    if not left:
        return replace(state, won=True)
    here = {state.me.name, *(o.name for o in left)}
    return replace(state, others=left, stack=tuple(i for i in state.stack if i.mine or not i.owner or i.owner in here))


def _applied(state: State, action: Action) -> State:
    if action.kind is Kind.PASS:
        return resolve_top(state) if state.stack else stop(state, "the turn goes on")
    thing = state.thing(action.source.id) if action.source else None
    if thing is None:
        return stop(state, f"{action.source.name if action.source else 'nothing'} is not there")
    if action.kind is Kind.LAND:
        return _land(state, thing, action)
    if action.kind is Kind.CAST:
        return _cast(state, thing, action)
    if action.kind in (Kind.ACTIVATE, Kind.MANA):
        return _activate(state, thing, action)
    return stop(state, f"no model of {action.kind.value}")


def _land(state: State, thing: Thing, action: Action) -> State:
    if state.zone_of(thing.id) == "graveyard":
        state = leave_used(state, thing.card, land=True)
    state, things = leave(state, {thing.id})
    land = replace(things[0], card=find(thing.card.back)) if action.ability == "back" else things[0]
    state = enter(replace(state, lands_played=state.lands_played + 1), land, action)
    return happened(state, v.LAND_PLAYED, (land,), action)


def _cast(state: State, thing: Thing, action: Action) -> State:
    zone, before = state.zone_of(thing.id), state
    if zone == "graveyard":
        state = leave_used(state, thing.card)
    if any(thing.id in lot.ids for lot in state.lots) and parts_of(action.ability) <= {price.key for price in thing.card.optional}:
        state = _wherever_it_lies(state, thing)
    if zone == "graveyard":                                                # a leave to cast that card once is used up
        state = replace(state, grants=tuple(g for g in state.grants if not (isinstance(g.gives, v.CastFromGraveyard) and g.gives.per_turn == 1
                                                                            and not g.gives.exiled_after and g.gives.what.name == thing.card.name)))
    state, _ = leave(state, {thing.id})                                    # on the stack before costs are paid
    state = _paid(state, action, _extra(thing, action))
    if zone == "command":
        casts = dict(state.commander_casts)
        casts[thing.card.name] = casts.get(thing.card.name, 0) + 1
        state = replace(state, commander_casts=tuple(sorted(casts.items())))
    state = cast_happens(state, Item(thing.id, thing.card, True, state.me.name, action=action, targets=action.targets,
                                     thing=thing, free=not steps_of(action.payment), zone=zone))
    return _by_costs(state, action, before, _extra(thing, action))


def _wherever_it_lies(state: State, thing: Thing) -> State:
    """It may have been given up at random. If it can be cast from the graveyard as well, that is no matter: we count what the dearer
    way costs, the others that leave the graveyard with it."""
    n = escapes(state, thing.card)
    others = [*(t.ref for t in sorted(state.me.graveyard, key=lambda t: (worth_in_grave(t.card), t.card.name, t.id))),
              *(UNKNOWN,) * (state.milled - 1)]                                                       # one of those without a name is itself
    return state if n is None or len(others) < n else spared(paid(state, Payment(exiled=tuple(others[:n]))), thing.id)


def _paid(state: State, action: Action, extra: tuple[v.CostPart, ...]) -> State:
    return paid(all_goes(state) if state.lots and _gives_hand(extra) else state, action.payment)


def _gives_hand(extra: tuple[v.CostPart, ...]) -> bool:
    return any(isinstance(c, v.DiscardCost) and c.what == "hand" for c in extra)


def _extra(thing: Thing, action: Action) -> tuple[v.CostPart, ...]:
    way = thing.card.way(action.ability)
    return way.extra if way is not None and way.instead else (*thing.card.extra, *(way.extra if way else ()))


def _by_costs(state: State, action: Action, before: State, extra: tuple[v.CostPart, ...]) -> State:
    """What was tapped or given up to pay sets off triggers, once the play is paid."""
    p = action.payment
    if before.drawn and _gives_hand(extra):
        state = hand_gone(state)
    state = tapped(state, [t for s in steps_of(p) if taps(before, s) and (t := state.thing(s.source.id)) is not None], action)
    state = life_paid(state, p.life)
    if p.discarded:
        state = happened(state, v.DISCARDED, [t for r in p.discarded if (t := before.thing(r.id)) is not None], action)
    if p.sacrificed:
        lost = [t for r in p.sacrificed if (t := before.thing(r.id)) is not None]
        state = died(happened(state, v.SACRIFICED, lost, action), lost, action)
    return state


def _activate(state: State, thing: Thing, action: Action) -> State:
    before = state
    ability = next((a for a in all_abilities(state, thing) if a.key == action.ability), None)
    if ability is None:
        return stop(state, f"{thing.card.name} has no such ability")
    state = _paid(state, action, ability.extra)
    if any(isinstance(c, v.TapSelf) for c in ability.extra) and state.thing(thing.id) is not None:
        state = tapped(changed(state, thing.id, tapped=True), (thing,), action)
    if ability.per_turn:
        state = replace(state, used=(*state.used, thing.id))
    for c in ability.extra:
        if isinstance(c, (v.RemoveCounters, v.AddCounters)):
            n = (action.x if c.count == "X" else c.count) * (-1 if isinstance(c, v.RemoveCounters) else 1)      # type: ignore[operator]
            left = dict(thing.counters).get(c.kind, 0) + n
            state = grow(state, thing, c.kind, n, cost=True)
            if v.PLANESWALKER in thing.card.types and left <= 0 or c.kind in (PLUS, MINUS) and thing.card.is_creature and toughness(state.thing(thing.id) or thing) <= 0:
                state = move(state, (thing.ref,), "graveyard")
    item = Item(f"ability:{thing.id}:{len(state.stack)}", thing.card, True, state.me.name, ability.effects, False, action,
                action.targets, source=thing.id, thing=thing)
    if ability.is_mana:
        return _named_all(_by_costs(resolve(state, ability.effects, Scene(item)), action, before, ability.extra), before)
    return _by_costs(replace(state, stack=(item, *state.stack)), action, before, ability.extra)


def resolve_top(state: State) -> State:
    """The top of the stack resolves, nobody answering."""
    go_on = replace(state, stopped="") if state.stopped is UNNAMED else state      # what was set off meanwhile still happens
    return _named_all(_judged(left_graveyard(go_on, _resolve_top(go_on), go_on.stack[0].action)), state)


def _named_all(after: State, before: State) -> State:
    """What was drawn without a name ends the plan, but only once the whole effect is done. With the last card of the library all of
    them have a name: nothing else is left that they could be."""
    if after.drawn and not after.lots and after.me.library_size == 0 and after.stopped in ("", UNNAMED) and not after.stack and after.drawn == len(after.unseen):
        return replace(after, drawn=0, stopped="", unseen=frozenset(), top=(),
                       hand=(*after.hand, *(Thing(LIB + n, find(n)) for n in sorted(after.unseen))))
    return stop(after, UNNAMED) if (after.drawn > before.drawn or before.stopped is UNNAMED) and not after.over and not after.stopped else after


def _resolve_top(state: State) -> State:
    item, state = state.stack[0], replace(state, stack=state.stack[1:])
    if not item.mine:
        return stop(state, f"{item.card.name} of an opponent resolves")
    if countered_if_free(state, item):
        return _to_grave(state, item)
    if not item.is_spell:
        if item.action is None and any(isinstance(e, v.Unsaid) and not e.trifle for e in item.effects):
            return stop(state, f"an ability of {item.card.name} we cannot read")
        return resolve(state, _named(state, item), Scene(item, was_of(state, item), _aim(state, item)))
    if item.card.is_permanent:
        state = enter(state, item.thing or Thing(item.id, item.card), item.action, was=was_of(state, item))
        way = item.card.way(item.way)
        what = (*item.card.cast, *(e for e in (way.then if way else ()) if isinstance(e, v.Attach)))      # an Aura, or bestowed
        return resolve(state, what, Scene(replace(item, thing=state.thing(item.id)))) if what and not state.over else state
    effects = item.card.cast
    if item.card.modes:
        chosen = item.action.mode if item.action else ()
        if not chosen:
            return stop(state, "no mode chosen")
        effects = tuple(e for k in chosen for e in item.card.modes[k])
    way = item.card.way(item.way) if not item.is_copy else None
    state = resolve(state, (*way.then, *effects) if way else effects, Scene(item, was_of(state, item), _aim(state, item)))
    return state if item.is_copy else _to_grave(state, item, done=True)


def _aim(state: State, item: Item) -> Thing | None:
    """The first thing it was aimed at."""
    everywhere = {t.id: t for s in (state.me, *state.others) for t in (*s.battlefield, *s.graveyard)} if item.targets else {}
    return next((everywhere[r.id] for r in item.targets if r.id in everywhere), None)


def _named(state: State, item: Item) -> tuple[v.Effect, ...]:
    """The effects of an ability; of one that is not the card's own, only the action says which it is."""
    if item.effects or item.action is None or item.thing is None or item.action.kind is not Kind.ACTIVATE:
        return item.effects
    return next((a.effects for a in all_abilities(state, item.thing) if a.key == item.action.ability), ())


def paid_later(state: State, a: Action) -> list[tuple[State, Payment]]:
    """What is paid while this play and all it sets off resolve, each with the position it is paid in. The bridge takes it with the play:
    asked "pay {2}{U}?" it would tap what comes first, and not what the rest of the plan can spare."""
    out: list[tuple[State, Payment]] = []
    now = apply(state, a) if a.picks else state                            # without an answer of ours nothing is paid
    while now.stack and now.stack[0].mine and now.stack[0].action == a and not now.over:
        after = apply(now, PASS)
        out += [(now, p) for p in after.prices[len(now.prices):]]
        now = after
    return out


def _to_grave(state: State, item: Item, done: bool = False) -> State:
    """``done``: it resolved, and what it says of itself holds."""
    if item.thing is None:                                                 # read from the prompt: only its name is known
        item = replace(item, thing=Thing(item.id, item.card))
    flashed = bool(parts_of(item.way) & {"flashback", "harmonize"})
    if done and not flashed and any(isinstance(e, v.ShuffleItself) for e in item.card.cast):
        return replace(state, top=(), unseen=state.unseen | {item.card.name}, me=replace(state.me, library_size=state.me.library_size + 1))
    return put(state, (item.thing,), "exile" if flashed or done and exiles_itself(item.card.name) else "graveyard")       # type: ignore[arg-type]


def settle(state: State) -> State:
    """Let everything on the stack resolve."""
    while state.stack and not state.over:
        state = resolve_top(state)
    return state
