"""What the further effects of ``cards/words_more.py`` do to a position."""

from __future__ import annotations

from collections.abc import Callable

from ..cards import vocabulary as v
from ..cards.words_more import DamageOne, DoubleOwnPower, NthThisTurn
from .events import life_changed
from .move import changed
from .rules import power
from .scene import Scene, number
from .state import LIB, State, replace


def damage_one(state: State, e: DamageOne, scene: Scene) -> State:
    """Which opponent is not ours to choose: the one with most life is sure to die if any of them would."""
    still = [o for o in state.others if o.life > 0 and not o.lost]
    n = number(state, e.n, scene)
    if not still or n <= 0:
        return state
    whom = max(still, key=lambda o: o.life)
    state = replace(state, others=tuple(replace(o, life=o.life - n) if o is whom else o for o in state.others))
    return life_changed(life_changed(state, v.LIFE_LOST, n, scene.item.action, whom.id), v.NONCOMBAT_DAMAGE, n, scene.item.action)


def double_own_power(state: State, e: DoubleOwnPower, scene: Scene) -> State:
    me = state.thing(scene.me.id) if scene.me else None
    if me is None or (more := power(state, me)) <= 0:
        return state
    return replace(state, swollen=(*state.swollen, (me.id, more)))


def nth_this_turn(state: State, e: NthThisTurn, scene: Scene, resolve: Callable[..., State]) -> State:
    mark = f"nth:{scene.item.source}:"
    n = sum(m.startswith(mark) for m in state.used)
    state = replace(state, used=(*state.used, mark + str(n)))
    return resolve(state, e.each[n], scene) if n < len(e.each) else state


def to_self(before: State, after: State, scene: Scene) -> State:
    """What the search has just put onto the battlefield is attached to the permanent that searched."""
    me = scene.me
    if me is None or after.stopped and not before.stopped or not any(t.id == me.id for t in after.me.battlefield):
        return after
    known = {t.id for t in before.me.battlefield}
    for t in after.me.battlefield:
        if t.id not in known and t.id.startswith(LIB):
            after = changed(after, t.id, attached=me.id)
    return after
