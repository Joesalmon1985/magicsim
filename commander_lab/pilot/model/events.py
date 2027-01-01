"""What sets off triggers besides entering, casting, tapping and discarding: dying and life totals.

Only cards the reader made (``known`` false) watch these: the hand-described ones say what they do in their own way."""

from __future__ import annotations

from collections.abc import Iterable

from ..cards import find, vocabulary as v
from ..cards.words_deeds import THEIR_GRAVE, counters_on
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
                whose = Thing(f"by:{g.by}", find(g.by)) if g.by else it                # the engine shows the card that promised it (Saffi Eriksdotter)
                state = trigger(replace(state, grants=tuple(x for x in state.grants if x is not g)), whose, g.gives, action, it)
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


def life_changed(state: State, when: str, n: int, action: Action | None, whom: str = "") -> State:
    """We gained (``LIFE_GAINED``) or an opponent lost (``LIFE_LOST``) so much life; ``whom``: which one."""
    if n <= 0:
        return state
    much = Thing(f"{when}:{n}", NOTHING, counters=((v.THAT_MUCH, n),), of_type=whom)
    for t in state.me.battlefield:
        if not t.card.known:
            for trig in t.card.triggers:
                if trig.when == when and holds(state, trig.condition, me=t):
                    state = trigger(state, t, trig, action, much)
    return state


def damaged(state: State, source: str, hit: int, action: Action | None) -> State:
    """A permanent of ours has dealt damage to so many opponents other than by fighting: once for each of them."""
    it = next((t for t in state.me.battlefield if t.id == source), None)
    if it is not None:
        for t in state.me.battlefield:
            for trig in () if t.card.known else t.card.triggers:
                if trig.when == v.DAMAGES and source == (t.attached if trig.what == "attached" else t.id) and holds(state, trig.condition, me=t):
                    for _ in range(hit):
                        state = trigger(state, t, trig, action, it)
    return state


def counters_put(state: State, thing: Thing, kind: str, n: int, action: Action | None, theirs: bool = False) -> State:
    """We put ``n`` counters of this kind on a permanent."""
    if n <= 0:
        return state
    about = replace(thing, counters=((v.THAT_MUCH, n),))
    for t in state.me.battlefield:
        if not t.card.known:
            for trig in t.card.triggers:
                if trig.when in (counters_on(kind), counters_on("any")) and (t.id == thing.id if trig.what == v.SELF else not isinstance(trig.what, str) and matches(
                        trig.what, thing.card, thing=thing, whose=v.OPPONENT if theirs else v.YOU, asker=t.card)) and holds(state, trig.condition, me=t):
                    state = trigger(state, t, trig, action, about)
    return state


def theirs_died(before: State, after: State, action: Action | None) -> State:
    """Creatures of opponents that were there before and are gone now have died."""
    if before.others is after.others:
        return after
    watchers = [(t, trig) for t in after.me.battlefield if not t.card.known for trig in t.card.triggers if trig.when == v.DIES and not isinstance(trig.what, str)]
    if not watchers:
        return after
    still = {t.id for o in after.others for t in o.battlefield}
    for o in before.others:
        for it in o.battlefield:
            if it.id not in still and it.card.is_creature:
                for t, trig in watchers:
                    if matches(trig.what, it.card, thing=it, whose=v.OPPONENT, asker=t.card) and holds(after, trig.condition, me=t):
                        after = trigger(after, t, trig, action, replace(it, of_type=o.id))
    return after


def their_milled(after: State, before: State, whom: str, action: Action | None) -> State:
    """Cards have gone from an opponent's library to the graveyard."""
    n = sum(o.library_size for o in before.others) - sum(o.library_size for o in after.others)
    if n <= 0:
        return after
    much = Thing(f"{THEIR_GRAVE}:{n}", NOTHING, counters=((v.THAT_MUCH, n),), of_type=whom)
    for t in after.me.battlefield:
        if not t.card.known:
            for trig in t.card.triggers:
                if trig.when == THEIR_GRAVE and holds(after, trig.condition, me=t):
                    after = trigger(after, t, trig, action, much)
    return after


__all__ = ["buried", "counters_put", "damaged", "died", "left_graveyard", "life_changed", "their_milled", "theirs_died"]
