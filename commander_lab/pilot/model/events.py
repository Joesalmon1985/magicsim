"""What sets off triggers besides entering, casting, tapping and discarding: dying and life totals.

Only cards the reader made (``known`` false) watch these: the hand-described ones say what they do in their own way."""

from __future__ import annotations

from collections.abc import Iterable

from ..cards import vocabulary as v
from .enter import NOTHING, trigger
from .move import exiled_instead, move
from .rules import holds, matches, sees_death
from .state import Action, Ref, State, Thing, replace


def buried(state: State, refs: tuple[Ref, ...], action: Action | None) -> State:
    """These go to the graveyard; what of them was on our battlefield has died."""
    ids = {r.id for r in refs}
    things = tuple(t for t in state.me.battlefield if t.id in ids)
    return died(move(state, refs, "graveyard"), things, action)


def died(state: State, things: Iterable[Thing], action: Action | None) -> State:
    """Those that leave look back: they see their own death and that of the others that went with them."""
    things = tuple(things)
    if not things or exiled_instead(state):
        return state
    gone = {t.id for t in things}
    watchers = (*(t for t in state.me.battlefield if t.id not in gone), *things)
    for it in things:
        worn = frozenset({"it was enchanted or equipped"}) if any(x.attached == it.id for x in (*state.me.battlefield, *things)) else frozenset()
        for t in watchers:
            if not t.card.known:
                for trig in t.card.triggers:
                    if (trig.when == v.DIES or trig.when == v.LEAVES and t.id == it.id) and sees_death(trig, t, it) and holds(state, trig.condition, me=t, was=worn):
                        state = trigger(state, t, trig, action, it)
        for g in state.grants:
            if isinstance(g.gives, v.Trigger) and g.what == it.id:                     # promised to it, until it dies once
                state = trigger(replace(state, grants=tuple(x for x in state.grants if x is not g)), it, g.gives, action, it)
    return state


def left_graveyard(before: State, after: State, action: Action | None) -> State:
    """Cards of ours that were in the graveyard and are no longer: once for all that went together."""
    if before.me.graveyard is after.me.graveyard or not before.me.graveyard:
        return after
    still = {t.id for t in after.me.graveyard}
    gone = [t for t in before.me.graveyard if t.id not in still]
    if not gone:
        return after
    ids = {t.id for t in gone}
    for t in after.me.battlefield:
        if not t.card.known and t.id not in ids:
            for trig in t.card.triggers:
                if trig.when == v.LEFT_GRAVEYARD and holds(after, trig.condition, me=t) \
                        and (hit := next((g for g in gone if matches(trig.what, g.card, thing=g, asker=t.card)), None)) is not None:
                    after = trigger(after, t, trig, action, hit)
    return after


def life_changed(state: State, when: str, n: int, action: Action | None) -> State:
    """We gained (``LIFE_GAINED``) or an opponent lost (``LIFE_LOST``) so much life."""
    if n <= 0:
        return state
    much = Thing(f"{when}:{n}", NOTHING, counters=((v.THAT_MUCH, n),))
    for t in state.me.battlefield:
        if not t.card.known:
            for trig in t.card.triggers:
                if trig.when == when and holds(state, trig.condition, me=t):
                    state = trigger(state, t, trig, action, much)
    return state


__all__ = ["buried", "died", "left_graveyard", "life_changed"]
