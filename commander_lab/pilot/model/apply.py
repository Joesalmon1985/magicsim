"""``apply(state, action)``: the position after one of our actions. It trusts the action to be one ``actions`` offers."""

from __future__ import annotations

from dataclasses import replace

from ..cards import vocabulary as v
from ..cards.vocabulary import YOU
from .effects import Scene, cast_happens, enter, resolve, stop, trigger
from .mana import abilities_of
from .move import changed, leave, move, paid, put, steps_of
from .rules import countered_if_free
from .state import Action, Item, Kind, State, Tap, Thing


def apply(state: State, action: Action) -> State:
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
    before = state.me.battlefield
    state, things = leave(state, {thing.id})
    state = enter(replace(state, lands_played=state.lands_played + 1), things[0], action)
    for t in before:
        if any(trig.when == v.LAND_PLAYED and trig.who == YOU and any(isinstance(e, v.MakeSacrifice) for e in trig.effects)
               for trig in t.card.triggers):
            state = move(state, (t.ref,), "graveyard")                     # its trigger only waits
    return state


def _cast(state: State, thing: Thing, action: Action) -> State:
    zone = state.zone_of(thing.id)
    state, _ = leave(state, {thing.id})                                    # on the stack before costs are paid
    state = paid(state, action.payment)
    if zone == "command":
        casts = dict(state.commander_casts)
        casts[thing.card.name] = casts.get(thing.card.name, 0) + 1
        state = replace(state, commander_casts=tuple(sorted(casts.items())))
    state = cast_happens(state, Item(thing.id, thing.card, True, state.me.name, action=action, targets=action.targets,
                                     thing=thing, free=not steps_of(action.payment), zone=zone))
    return _tapped(state, action)


def _tapped(state: State, action: Action) -> State:
    """What triggers on tapping goes on the stack once the play is paid."""
    for s in steps_of(action.payment):
        if isinstance(s, Tap) and (t := state.thing(s.source.id)) is not None:
            for trig in t.card.triggers:
                if trig.when == v.TAPPED:
                    state = trigger(state, t, trig)
    return state


def _activate(state: State, thing: Thing, action: Action) -> State:
    ability = next(a for a in (*thing.card.abilities, *abilities_of(state, thing)) if a.key == action.ability)
    state = paid(state, action.payment)
    if any(isinstance(c, v.TapSelf) for c in ability.extra):
        state = changed(state, thing.id, tapped=True)
    for c in ability.extra:
        if isinstance(c, v.RemoveCounters) and isinstance(c.count, int):
            state = changed(state, thing.id, counters=tuple((k, n - c.count * (k == c.kind)) for k, n in thing.counters))
    item = Item(f"ability:{thing.id}:{len(state.stack)}", thing.card, True, state.me.name, ability.effects, False, action,
                action.targets, source=thing.id, thing=thing)
    if ability.is_mana:
        return resolve(state, ability.effects, Scene(item))
    return _tapped(replace(state, stack=(item, *state.stack)), action)


def resolve_top(state: State) -> State:
    """The top of the stack resolves, nobody answering."""
    item, state = state.stack[0], replace(state, stack=state.stack[1:])
    if not item.mine:
        return stop(state, f"{item.card.name} of an opponent resolves")
    if countered_if_free(state, item):
        return _to_grave(state, item)
    if not item.is_spell:
        if item.action is None and any(isinstance(e, v.Unsaid) for e in item.effects):
            return stop(state, f"an ability of {item.card.name} we cannot read")
        return resolve(state, item.effects, Scene(item, _was(item)))
    if item.card.is_permanent:
        return enter(state, item.thing or Thing(item.id, item.card), item.action)
    effects = item.card.cast
    if item.card.modes:
        chosen = item.action.mode if item.action else ()
        if not chosen:
            return stop(state, "no mode chosen")
        effects = tuple(e for k in chosen for e in item.card.modes[k])
    state = resolve(state, effects, Scene(item, _was(item), _aim(state, item)))
    return state if item.is_copy else _to_grave(state, item)


def _aim(state: State, item: Item) -> Thing | None:
    ids = {t.id for t in item.targets}
    return next((t for s in (state.me, *state.others) for t in (*s.battlefield, *s.graveyard) if t.id in ids), None)


def _was(item: Item) -> frozenset[str]:
    return frozenset({"cast", item.action.ability} if item.action and item.action.ability else {"cast"})


def _to_grave(state: State, item: Item) -> State:
    if item.thing is None:                                                 # read from the prompt: only its name is known
        item = replace(item, thing=Thing(item.id, item.card))
    flashed = item.action is not None and item.action.ability == "flashback"
    return put(state, (item.thing,), "exile" if flashed else "graveyard")       # type: ignore[arg-type]


def settle(state: State) -> State:
    """Let everything on the stack resolve."""
    while state.stack and not state.over:
        state = resolve_top(state)
    return state
