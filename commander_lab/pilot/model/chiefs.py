"""What the words of ``cards.words_chiefs`` do, and what is asked for them."""

from __future__ import annotations

from ..cards import vocabulary as v
from ..cards.words_chiefs import Bring, DrainEmptyHands, Gather
from .acts import DO as _ACTS
from .deeds import DO as _DEEDS
from .enter import enter
from .events import life_changed
from .guard import attached
from .move import changed, leave
from .rules import matches
from .scene import Scene
from .state import Pick, State, replace


def _gather(state: State, e: Gather, scene: Scene) -> State:
    me = state.thing(scene.me.id) if scene.me else None
    chosen = {t.id for t in scene.item.targets}
    it = next((t for t in state.me.battlefield if t.id in chosen and matches(e.what, t.card, thing=t)), None)
    if me is None or it is None:
        return state                                                  # "up to one": none will do
    return changed(attached(state, it, me.id), it.id, attached=me.id)


def _bring(state: State, e: Bring, scene: Scene) -> State:
    pick = scene.pick("put")
    me = state.thing(scene.me.id) if scene.me else None
    ref = pick.refs[0] if pick and pick.refs else None
    if me is None or ref is None or state.zone_of(ref.id) not in ("hand", "graveyard"):
        return state
    zone = state.zone_of(ref.id)
    state, things = leave(state, {ref.id})
    for t in things:
        state = enter(state, t, scene.item.action, zone=zone)
        if (there := state.thing(t.id)) is not None:
            state = changed(attached(state, there, me.id), t.id, attached=me.id)
    return state


def _drain(state: State, e: DrainEmptyHands, scene: Scene) -> State:
    hit = [o for o in state.others if not o.hand_size and o.life > 0 and not o.lost]
    state = replace(state, others=tuple(replace(o, life=o.life - e.n) if o in hit else o for o in state.others))
    for o in hit:
        state = life_changed(state, v.LIFE_LOST, e.n, scene.item.action, o.id)
    return state


def ask_bring(state: State, e: Bring, a: object) -> list | None:
    """Each card that could come, the dearest first."""
    fit = [t for t in (*state.hand, *state.me.graveyard) if t.id != a.thing.id and t.id not in a.gone and matches(e.what, t.card)]    # type: ignore[attr-defined]
    return [((), (Pick("put", (t.ref,), of=a.of),)) for t in sorted(fit, key=lambda t: (-t.card.value, t.card.name, t.id))] or None   # type: ignore[attr-defined]


DO = {Gather: _gather, Bring: _bring, DrainEmptyHands: _drain, **_DEEDS, **_ACTS}

__all__ = ["DO", "ask_bring"]
