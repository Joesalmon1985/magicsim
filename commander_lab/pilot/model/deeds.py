"""What the words of ``cards/words_deeds.py`` do to a position."""

from __future__ import annotations

from ..cards import find
from ..cards import vocabulary as v
from ..cards.card import cost_of
from ..cards.words_deeds import (Adapt, Animate, AttachIt, CommanderToHand, CopyEachToken, CounterOnHost, CountersOnNew, DoubleCounters, DrawForMana,
                                 HasteIt, IfNone, IfSpentOverPower, IfTapped, LoseTheDifference, MillThem, RevealForBasic, ShrinkThem, ThatPlayerLoses,
                                 ThatPlayerMills, TheirBest, TokenSized, WinIf)
from .enter import differing, enter, spent_on, stop
from .events import counters_put, life_changed, their_milled, theirs_died
from .guard import attached
from .making import _token, grow
from .move import changed, leave, paid, put, taps
from .pay import pay
from .rules import MINUS, PLUS, holds, matches, power, toughness
from .scene import Scene, number
from .state import Side, State, Thing, replace


def _alive(state: State) -> list[Side]:
    return [o for o in state.others if o.life > 0 and not o.lost]


def _me(state: State, scene: Scene) -> Thing | None:
    return state.thing(scene.me.id) if scene.me else None


def _do(state: State, effects: tuple, scene: Scene) -> State:
    from .effects import resolve                                           # it knows our words, so we cannot import it before
    return resolve(state, effects, scene)


def _attach_it(state: State, e: AttachIt, scene: Scene) -> State:
    it = state.thing(scene.item.cause.id) if scene.item.cause else _me(state, scene)
    if it is None or not scene.item.targets or not any(t.id == scene.item.targets[0].id for t in state.me.battlefield):
        return state
    to = scene.item.targets[0].id
    return changed(attached(state, it, to), it.id, attached=to)


def _spent_over(state: State, e: IfSpentOverPower, scene: Scene) -> State:
    me = _me(state, scene)
    return _do(state, e.then, scene) if me is not None and spent_on(scene.item.action) > power(state, me) else state


def _difference(state: State, e: LoseTheDifference, scene: Scene) -> State:
    cast, still = scene.item.cause, _alive(state)
    if cast is None or not still or scene.item.action is None:
        return state
    n = cast.card.value - spent_on(scene.item.action)
    return _lose(state, min(still, key=lambda o: o.life), n, scene) if n > 0 else state


def _lose(state: State, whom: Side, n: int, scene: Scene) -> State:
    state = replace(state, others=tuple(replace(o, life=o.life - n) if o is whom else o for o in state.others))
    return life_changed(state, v.LIFE_LOST, n, scene.item.action, whom.id)


def _that(state: State, scene: Scene) -> Side | None:
    of = scene.item.cause.of_type if scene.item.cause else ""
    return next((o for o in _alive(state) if of and of in (o.id, o.name)), None)


def _that_loses(state: State, e: ThatPlayerLoses, scene: Scene) -> State:
    whom = _that(state, scene)
    n = e.n or (scene.item.cause.counter(v.THAT_MUCH) * e.times if scene.item.cause else 0)
    return state if whom is None or n <= 0 else _lose(state, whom, n, scene)


def _that_mills(state: State, e: ThatPlayerMills, scene: Scene) -> State:
    whom = _that(state, scene)
    n = number(state, e.n, scene)
    return state if whom is None or n <= 0 else _mill_side(state, whom.id, n, scene)


def _mill_side(state: State, id: str, n: int, scene: Scene) -> State:
    for s, who in state.statics:
        if isinstance(s, v.MoreMilled) and who == state.me.name:
            n *= s.times
    before = state
    state = replace(state, others=tuple(replace(o, library_size=max(0, o.library_size - n)) if o.id == id else o for o in state.others))
    return their_milled(state, before, id, scene.item.action)


def _mill_them(state: State, e: MillThem, scene: Scene) -> State:
    still = _alive(state)
    if e.one:
        still = sorted(still, key=lambda o: (o.library_size, o.id))[:1]
    for o in still:
        if n := o.hand_size if e.hand else number(state, e.n, scene):
            state = _mill_side(state, o.id, n, scene)
    return state


def _shrink(state: State, e: ShrinkThem, scene: Scene) -> State:
    n = number(state, e.n, scene)
    if n <= 0:
        return state

    def dies(t: Thing) -> bool:
        return t.card.is_creature and toughness(t) <= n and (e.counters or "indestructible" not in t.card.keywords)
    hit = _alive(state)
    if e.one:
        hit = sorted(hit, key=lambda o: (-sum(t.card.value + 1 for t in o.battlefield if dies(t)), o.id))[:1]
    ids = {o.id for o in hit}
    if e.counters:                                                          # those that live keep the counters: only who watches hears of it
        for o in hit:
            for t in o.battlefield:
                if t.card.is_creature:
                    state = counters_put(state, t, MINUS, n, scene.item.action, theirs=True)
    after = replace(state, others=tuple(replace(o, battlefield=tuple(t for t in o.battlefield if not dies(t)),
                                                graveyard=(*o.graveyard, *(t for t in o.battlefield if dies(t) and not t.token))) if o.id in ids else o for o in state.others))
    return theirs_died(state, after, scene.item.action)


def _double(state: State, e: DoubleCounters, scene: Scene) -> State:
    if e.every:
        ids = {t.id for t in state.me.battlefield if matches(e.on, t.card, thing=t)}            # type: ignore[arg-type]
    elif isinstance(e.on, v.Filter):
        ids = {t.id for t in scene.item.targets}
    else:
        ids = {scene.me.id} if scene.me else set()
    for i in sorted(ids):
        t = state.thing(i)
        if t is None or not any(x.id == i for x in state.me.battlefield):
            continue
        for kind, n in t.counters:
            if (kind == e.kind or not e.kind and kind != MINUS) and n > 0 and (now := state.thing(i)) is not None:
                state = grow(state, now, kind, n)
    return state


def _adapt(state: State, e: Adapt, scene: Scene) -> State:
    me = _me(state, scene)
    return state if me is None or me.counter(PLUS) > 0 else grow(state, me, PLUS, e.n)


def _commander(state: State, e: CommanderToHand, scene: Scene) -> State:
    there = [t for t in state.me.command if t.commander]
    if not there:
        return state
    state, things = leave(state, {there[0].id})
    return put(state, things, "hand")


def _animate(state: State, e: Animate, scene: Scene) -> State:
    if e.what is None:
        them = [t for t in (_me(state, scene),) if t is not None and any(x.id == t.id for x in state.me.battlefield)]
    else:
        them = [t for t in state.me.battlefield if matches(e.what, t.card, thing=t)]
    size = tuple(int(n) for n in e.but.pt.split("/"))
    for t in them:
        more = t.counter(PLUS) - t.counter(MINUS)
        state = changed(state, t.id, card=differing(t.card, e.but), power=size[0] + more, toughness=size[1] + more, again=t.again or t.card)
    return state


def _haste(state: State, e: HasteIt, scene: Scene) -> State:
    return changed(state, scene.item.cause.id, sick=False) if scene.item.cause and any(t.id == scene.item.cause.id for t in state.me.battlefield) else state


def _draw_for_mana(state: State, e: DrawForMana, scene: Scene) -> State:
    most = scene.item.cause.counter(v.THAT_MUCH) if scene.item.cause else 0
    for n in range(min(most, state.me.library_size), 0, -1):
        if (p := pay(state, cost_of(f"{{{n}}}"))) is not None:
            used = tuple(t for s in p.steps if taps(state, s) and (t := state.thing(s.source.id)) is not None)
            state = replace(paid(state, p), prices=(*state.prices, p))
            for t in used:
                state = changed(state, t.id, tapped=True)
            return _do(state, (v.Draw(n),), scene)
    return state


def _reveal_basic(state: State, e: RevealForBasic, scene: Scene) -> State:
    if any(find(n).is_land and v.BASIC in find(n).supers for n in (*state.unseen, *(n for n, _ in state.more))):
        return stop(state, "which cards are revealed")
    return _do(state, (v.Mill(state.me.library_size, who=v.YOU),), replace(scene, item=replace(scene.item, targets=())))


def _copy_each(state: State, e: CopyEachToken, scene: Scene) -> State:
    for t in [t for t in state.me.battlefield if t.token and t.card.is_creature]:
        state = _token(state, v.MakeToken(copy_of=v.IT), replace(scene, item=replace(scene.item, cause=t)))
    return state


def _on_host(state: State, e: CounterOnHost, scene: Scene) -> State:
    me = _me(state, scene)
    host = next((t for t in state.me.battlefield if me and t.id == me.attached), None)
    return state if host is None else grow(state, host, PLUS, e.n)


def _sized(state: State, e: TokenSized, scene: Scene) -> State:
    n = scene.item.cause.card.value if scene.item.cause else 0
    return state if scene.item.cause is None else _token(state, v.MakeToken(e.token.replace("{n}", str(n))), scene)


def _if_none(state: State, e: IfNone, scene: Scene) -> State:
    return state if any(matches(e.what, t.card, thing=t) for t in state.me.battlefield) else _do(state, e.then, scene)


def _on_new(state: State, e: CountersOnNew, scene: Scene) -> State:
    for i in [t.id for t in state.me.battlefield if t.sick and t.card.is_creature and matches(e.what, t.card, thing=t)]:
        if (t := state.thing(i)) is not None:
            state = grow(state, t, PLUS, 1)
    return state


def _if_tapped(state: State, e: IfTapped, scene: Scene) -> State:
    me = _me(state, scene)
    return state if me is None or me.tapped else _do(state, e.otherwise, scene)


def _their_best(state: State, e: TheirBest, scene: Scene) -> State:
    for id in [o.id for o in state.others]:
        o = next(o for o in state.others if o.id == id)
        fit = sorted((g for g in o.graveyard if g.card.is_creature), key=lambda g: (-g.card.value, g.card.name, g.id))
        if fit:
            state = replace(state, others=tuple(replace(x, graveyard=tuple(g for g in x.graveyard if g.id != fit[0].id)) if x.id == id else x for x in state.others))
            state = enter(state, Thing(fit[0].id, fit[0].card), scene.item.action, zone=v.GRAVEYARD)
    return state


def _win_if(state: State, e: WinIf, scene: Scene) -> State:
    won = state.me.life >= e.life and holds(state, e.condition, me=_me(state, scene))
    return replace(state, won=True) if won else state


DO = {AttachIt: _attach_it, IfSpentOverPower: _spent_over, LoseTheDifference: _difference, ThatPlayerLoses: _that_loses, ThatPlayerMills: _that_mills,
      MillThem: _mill_them, ShrinkThem: _shrink, DoubleCounters: _double, Adapt: _adapt, CommanderToHand: _commander, Animate: _animate, HasteIt: _haste,
      DrawForMana: _draw_for_mana, RevealForBasic: _reveal_basic, CopyEachToken: _copy_each, CounterOnHost: _on_host, TokenSized: _sized, IfNone: _if_none,
      CountersOnNew: _on_new, IfTapped: _if_tapped, TheirBest: _their_best, WinIf: _win_if}

__all__ = ["DO"]
