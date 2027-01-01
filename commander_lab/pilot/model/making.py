"""Making tokens, growing armies, putting counters."""

from __future__ import annotations

from ..cards import find
from ..cards import vocabulary as v
from ..cards.vocabulary import IT, SELF, YOU
from ..cards.words_standing import MoreOfTheSame
from .enter import differing, enter, stop, with_counters
from .standing import counters_on
from .move import changed, leave
from .events import buried, counters_put
from .rules import MINUS, PLUS, amount, matches
from .scene import Scene, number
from .state import Side, State, Thing, replace


MOST_TOKENS = 500                                                             # the engine makes no more for one player


def _times(state: State) -> int:
    """Each doubler doubles what the others made."""
    out = 1
    for s, who in state.statics:
        if isinstance(s, v.MoreTokens) and who == state.me.name:
            out *= s.times
    return out


def _change_places(state: State, e: v.ChangePlaces, scene: Scene) -> State:
    """The dead are set aside first, so that who dies now stays dead."""
    def swapped(o: Side) -> Side:
        rises, falls = [t for t in o.graveyard if matches(e.what, t.card)], [t for t in o.battlefield if matches(e.what, t.card, thing=t)]
        return replace(o, battlefield=(*(t for t in o.battlefield if t not in falls), *(Thing(t.id, t.card, sick=True) for t in rises)),
                       graveyard=(*(t for t in o.graveyard if t not in rises), *(Thing(t.id, t.card) for t in falls if not t.token and not t.commander)))
    state, rises = leave(state, {t.id for t in state.me.graveyard if matches(e.what, t.card)})
    state = buried(state, tuple(t.ref for t in state.me.battlefield if matches(e.what, t.card, thing=t)), scene.item.action)
    state = replace(state, others=tuple(map(swapped, state.others)))
    for t in rises:
        state = enter(state, Thing(t.id, t.card), scene.item.action)
    return state


def _name(state: State, kind: str) -> str:
    """An id that no permanent has: an earlier token may be gone while a later one is still here."""
    return f"token:{kind}:{1 + max((int(n) for t in state.me.battlefield if t.token and (n := t.id.rpartition(':')[2]).isdecimal()), default=0)}"


def _token(state: State, e: v.MakeToken, scene: Scene) -> State:
    if e.who != YOU:
        return state
    if e.copy_of is None:
        card = find(e.token)
    else:
        host = next((t for t in state.me.battlefield if scene.me and t.id == scene.me.attached), None)
        of = scene.me if e.copy_of == v.SELF else scene.item.cause if e.copy_of == IT else host if e.copy_of == "attached" else scene.aim
        if of is None:
            return stop(state, "what is copied")
        card = of.card
    card = differing(card, e.but)
    if card.is_creature:
        card = next((find(s.instead) for s, who in state.statics if isinstance(s, v.MoreTokens) and s.instead and who == state.me.name), card)
    for _ in range(number(state, e.count, scene) * _times(state)):
        if sum(t.token for t in state.me.battlefield) >= MOST_TOKENS:
            break
        state = enter(state, Thing(_name(state, card.name), card, token=True, tapped=e.but.tapped), scene.item.action if e.copy_of else None, but=v.But(until=e.but.until))
    return _with_company(state, card.name, number(state, e.count, scene))


def _with_company(state: State, name: str, n: int) -> State:
    """What else is created with them. The doublers of the first are taken to come after these: that is ours to choose."""
    for s, who in state.statics:
        if isinstance(s, v.MoreTokens) and s.also and who == state.me.name and n > 0 and (not s.only or name in s.only):
            for other in s.also:
                if other != name or isinstance(s, MoreOfTheSame):
                    card = find(other)
                    for _ in range((n if (s.each or s.only) and not isinstance(s, MoreOfTheSame) else 1) * _times(state)):
                        if sum(t.token for t in state.me.battlefield) < MOST_TOKENS:
                            state = enter(state, Thing(_name(state, card.name), card, token=True), None)
    return state


def _amass(state: State, e: v.Amass, scene: Scene) -> State:
    n = number(state, e.n, scene)
    army = next((t for t in state.me.battlefield if "Army" in t.card.subtypes), None)
    if army is None:
        return enter(state, Thing(_name(state, e.token), find(e.token), token=True, counters=((PLUS, n),)), None)
    return grow(state, army, PLUS, n)


def grow(state: State, t: Thing, kind: str, n: int, cost: bool = False) -> State:
    """So many counters more, or fewer; what the board says of its size goes with them."""
    n = counters_on(state, t, kind, n, cost)
    more = n if kind == PLUS else -n
    size = {"power": t.power + more, "toughness": (t.toughness or 0) + more} if kind in (PLUS, MINUS) and t.power is not None else {}
    state = changed(state, t.id, counters=with_counters(t.counters, kind, n), **size)
    return counters_put(state, state.thing(t.id), kind, n, None)


def _counters(state: State, e: v.PutCounters, scene: Scene) -> State:
    ids = {scene.me.id} if e.on == SELF and scene.me else {scene.item.cause.id} if e.on == IT and scene.item.cause else {
        t.id for t in scene.item.targets} if isinstance(e.on, v.Filter) else set()
    if not ids:
        return stop(state, "where the counters go")
    for t in state.me.battlefield:
        if t.id in ids:
            state = grow(state, t, e.kind, amount(state, e.n, me=t, x=scene.x, it=scene.item.cause))
    return state


__all__ = ["MOST_TOKENS"]
