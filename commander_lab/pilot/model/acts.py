"""What the words of ``cards/words_acts.py`` do to a position."""

from __future__ import annotations

from ..cards.from_grave import GivesEncore, encore_of
from ..cards.words_acts import AtCombatant, Attacking, AttachToNew, Bite, CameThisTurn, ForATurn, MadeToken, TheirLifeAtMost
from .guard import attached
from .move import changed
from .rules import power
from .scene import Scene
from .state import State, Thing, replace


def holds_act(state: State, condition: object, me: Thing | None) -> bool:
    if isinstance(condition, TheirLifeAtMost):
        return any(o.life <= condition.n and o.life > 0 and not o.lost for o in state.others)
    if isinstance(condition, CameThisTurn):
        now = state.thing(me.id) if me else None
        return now is not None and now.sick
    if isinstance(condition, MadeToken):
        return any(t.token and t.sick for t in state.me.battlefield)
    assert isinstance(condition, Attacking)
    return len(state.combat) >= condition.n


def _bite(state: State, e: Bite, scene: Scene) -> State:
    from .effects import _die, _size                                       # it knows our words, so we cannot import it before
    theirs = next((t for o in state.others for t in o.battlefield if any(r.id == t.id for r in scene.item.targets) and t.card.is_creature), None)
    if theirs is None:
        return state
    if e.by_self and scene.item.card.is_creature:                           # on another card "it" is a creature of ours named before
        mine = state.thing(scene.me.id) if scene.me else None
        mine = mine if mine is not None and any(t.id == mine.id for t in state.me.battlefield) else None
    else:
        mine = max((t for t in state.me.battlefield if t.card.is_creature), key=lambda t: (power(state, t), t.id), default=None)
    if mine is None:
        return state
    hit, back = power(state, mine), (theirs.power if theirs.power is not None else theirs.card.power or 0) if e.fight else 0

    def dies(t: Thing) -> bool:
        if "indestructible" in t.card.keywords:
            return False
        if t.id == theirs.id:
            return hit > 0 and (hit >= _size(t) or "deathtouch" in mine.card.keywords)
        return t.id == mine.id and back > 0 and (back >= _size(t) or "deathtouch" in theirs.card.keywords)
    return _die(state, dies, scene)


def _at_combatant(state: State, e: AtCombatant, scene: Scene) -> State:
    from .effects import _damage
    return _damage(state, e, scene)


def _for_a_turn(state: State, e: ForATurn, scene: Scene) -> State:
    from .effects import _put_from_hand
    before = {t.id for t in state.me.battlefield}
    state = _put_from_hand(state, e, scene)
    for i in [t.id for t in state.me.battlefield if t.id not in before and t.card.is_creature]:
        state = changed(state, i, sick=False, until="exile")
    return state


def _attach_to_new(state: State, e: AttachToNew, scene: Scene) -> State:
    me = state.thing(scene.me.id) if scene.me else None
    new = [t for t in state.me.battlefield if t.token and t.card.is_creature and t.sick]
    if me is None or not new or not any(t.id == me.id for t in state.me.battlefield):
        return state
    to = new[-1].id
    return changed(attached(state, me, to), me.id, attached=to)


def _gives_encore(state: State, e: GivesEncore, scene: Scene) -> State:
    card = next((g.card for g in state.me.graveyard for r in scene.item.targets if r.id == g.id), None)
    return state if card is None else replace(state, grants=(*state.grants, encore_of(card.name, card.cost)))


DO = {GivesEncore: _gives_encore, Bite: _bite, AtCombatant: _at_combatant, ForATurn: _for_a_turn, AttachToNew: _attach_to_new}

__all__ = ["DO", "holds_act"]
