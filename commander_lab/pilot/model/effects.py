"""What each word of the vocabulary does to a position. One function per effect; an effect without one stops the model."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..cards import find
from ..cards import vocabulary as v
from ..cards.vocabulary import SELF, YOU
from .mana import outputs
from .move import changed, from_library, leave, move, put, worth_in_grave
from .rules import amount, holds, matches
from .state import Action, Item, LIB, Pick, Ref, Side, State, Thing, added, replace


@dataclass(frozen=True)
class Scene:
    """Who asks and with what: the item that resolves."""
    item: Item
    was: frozenset[str] = frozenset()
    aim: Thing | None = None                          # the permanent or card it was aimed at, as it was then

    @property
    def x(self) -> int:
        return self.item.action.x if self.item.action else 0

    @property
    def me(self) -> Thing | None:
        return self.item.thing

    def pick(self, what: str) -> Pick | None:
        return self.item.action.pick(what) if self.item.action else None


@dataclass(frozen=True)
class MakeCopies:
    """Storm: no word of the cards, since its number is counted when the spell is cast."""
    item: Item
    n: int


def stop(state: State, why: str) -> State:
    return replace(state, stopped=state.stopped or why)


def resolve(state: State, effects: tuple[v.Effect, ...], scene: Scene) -> State:
    for e in effects:
        if state.over:
            return state
        if scene.item.thing and (now := state.thing(scene.item.thing.id)) is not None and now is not scene.item.thing:
            scene = replace(scene, item=replace(scene.item, thing=now))        # as it is after the effect before
        do = _DO.get(type(e))
        state = do(state, e, scene) if do else stop(state, f"{type(e).__name__} of {scene.item.card.name}")
    return state


# ---- mana, cards, life -------------------------------------------------------------------------------------------
def _add_mana(state: State, e: v.AddMana, scene: Scene) -> State:
    target = next((o for o in state.others for t in scene.item.targets if t.id == o.id or t.name == o.name), None)
    thing = scene.me or Thing(scene.item.id, scene.item.card)
    if isinstance(e.times, v.Count) and e.times.whose == "target":
        made = (e.mana * amount(state, e.times, target=target),)
    else:
        made = outputs(state, thing, e)
    colour = scene.pick("colour")
    if len(made) > 1 and colour:
        made = tuple(m for m in made if m[0] == colour.word) or made
    return replace(state, pool=added(state.pool, made[0])) if made and made[0] else state


def _search(state: State, e: v.Search, scene: Scene) -> State:
    pick = scene.pick("search")
    if pick is None:
        return stop(state, "a search without a choice")
    for ref in pick.refs[:amount(state, e.count, x=scene.x)]:
        if ref.name not in state.unseen or not matches(e.what, find(ref.name), x=scene.x, asker=scene.item.card):
            return stop(state, f"{ref.name} is not to be found")
        if any(isinstance(s, v.TakesSearches) and who != state.me.name for s, who in state.statics):
            return stop(from_library(state, ref.name)[0], "an opponent takes what we find")
        state, thing = from_library(state, ref.name)
        state = replace(state, top=())                                        # shuffled
        if e.to == v.TOP:
            state = replace(state, top=(ref.name,), unseen=state.unseen | {ref.name},
                            me=replace(state.me, library_size=state.me.library_size + 1))
        elif e.to == v.BATTLEFIELD:
            state = enter(state, replace(thing, tapped=e.tapped), scene.item.action)
        elif (free := e.cast_free) and (e.cast_if is None or holds(state, e.cast_if, was=scene.was)) \
                and matches(free, thing.card) and not thing.card.is_land and scene.pick("cast it"):
            item = Item(thing.id, thing.card, True, state.me.name, thing=thing, free=True, zone="exile", action=scene.item.action)
            state = cast_happens(state, item)
        else:
            state = put(state, (thing,), e.to)
    return state


def _draw(state: State, e: v.Draw, scene: Scene) -> State:
    if e.who != YOU:
        return stop(state, "others draw")
    n = amount(state, e.n, me=scene.me, x=scene.x)
    for _ in range(n):
        if state.me.library_size == 0:
            return replace(state, lost=True)
        if not state.top:
            return stop(replace(state, fresh=state.fresh + n), "a draw")
        state, thing = from_library(state, state.top[0])
        state = put(state, (thing,), "hand")
        n -= 1
    return state


def _draw_for_life(state: State, e: v.DrawForLife, scene: Scene) -> State:
    """How many we expect: the life we can spare by the average cost of what is left in the library."""
    costs = [find(n).value for n in state.unseen]
    average = max(0.8, sum(costs) / len(costs)) if costs else 1.0
    return stop(replace(state, fresh=state.fresh + min(state.me.library_size, max(0, state.me.life - 1) / average)), "a big draw")


def _exile_then_hand(state: State, e: v.ExileThenHand, scene: Scene) -> State:
    n = min(amount(state, e.n), state.me.library_size)
    return replace(state, me=replace(state.me, library_size=state.me.library_size - n), top=state.top[n:], fresh=state.fresh + 0.9 * n)


def _exile_until_named(state: State, e: v.ExileUntilNamed, scene: Scene) -> State:
    named = scene.pick("name")
    if named is None:
        return stop(state, "no name chosen")
    if named.word in state.unseen:
        return stop(state, "how deep the named card lies")
    return _no_library(state)


def _exile_until_repeat(state: State, e: v.ExileUntilRepeat, scene: Scene) -> State:
    """Our decks hold each card once but for basic lands: the whole library can go, or a card we want be taken on the way."""
    if scene.pick("search"):
        return stop(state, "how deep the wanted card lies")
    return _no_library(state)


def _no_library(state: State) -> State:
    return replace(state, me=replace(state.me, library_size=0), unseen=frozenset(), top=())


def _new_hands(state: State, e: v.NewHands, scene: Scene) -> State:
    if not e.shuffle:
        state = move(state, tuple(t.ref for t in state.hand), "graveyard")
    n = 7.0 if e.n == "most" else float(amount(state, e.n))
    return stop(replace(state, hand=(), fresh=state.fresh + n), "new hands")


def _discard(state: State, e: v.Discard, scene: Scene) -> State:
    if e.who != YOU:
        return stop(state, "others discard")
    if e.random:
        return state if not state.hand else stop(state, "a discard at random")
    pick = scene.pick("discard")
    return move(state, pick.refs, "graveyard") if pick else stop(state, "which card is discarded")


def _mill(state: State, e: v.Mill, scene: Scene) -> State:
    n = amount(state, e.n, x=scene.x)
    whom = scene.item.targets[0] if scene.item.targets else None
    if whom is None or whom.name == state.me.name:
        n = min(n, state.me.library_size)
        for name in state.top[:n]:
            state, thing = from_library(state, name)
            state, n = put(state, (thing,), "graveyard"), n - 1
        state = replace(state, me=replace(state.me, library_size=state.me.library_size - n), milled=state.milled + n)
        return all_milled(state) if state.me.library_size == 0 else state
    return _side(state, whom, lambda s: replace(s, library_size=max(0, s.library_size - n)))


def all_milled(state: State) -> State:
    """With no library left every card we have not seen lies in the graveyard, but for those exiled meanwhile: we give up
    the least worth first."""
    sure = len(state.unseen) <= state.milled
    names = sorted(state.unseen, key=lambda n: (-worth_in_grave(find(n)), n))[:state.milled]
    state = replace(state, milled=state.milled - len(names), unseen=frozenset(), guessed=state.guessed or not sure)
    return put(state, tuple(Thing(LIB + n, find(n)) for n in names), "graveyard")


def _side(state: State, whom: Ref, change: Callable[[Side], Side]) -> State:
    return replace(state, others=tuple(change(o) if whom.id == o.id or whom.name == o.name else o for o in state.others))


def _lose_life(state: State, e: v.LoseLife, scene: Scene) -> State:
    n = amount(state, e.n, me=scene.me, x=scene.x, aim=scene.aim)
    if e.who != YOU:
        return replace(state, others=tuple(replace(o, life=o.life - n) for o in state.others)) if e.who == v.OPPONENTS else state
    return _hurt(state, n)


def _hurt(state: State, n: int) -> State:
    return replace(state.with_me(life=state.me.life - n), lost=state.me.life <= n)


def _return(state: State, e: v.Return, scene: Scene) -> State:
    """From our graveyard, the cards that were targeted."""
    for ref in scene.item.targets:
        thing = next((t for t in state.me.graveyard if t.id == ref.id), None)
        if thing is None or e.zone != v.GRAVEYARD:
            return stop(state, "a card that is not in our graveyard")
        state = enter(leave(state, {ref.id})[0], thing, scene.item.action) if e.to == v.BATTLEFIELD else move(state, (ref,), e.to)
    return state if scene.item.targets else stop(state, "which card returns")


def _gain_life(state: State, e: v.GainLife, scene: Scene) -> State:
    return state.with_me(life=state.me.life + amount(state, e.n, me=scene.me, x=scene.x, aim=scene.aim)) if e.who == YOU else state


def _damage(state: State, e: v.Damage, scene: Scene) -> State:
    n = amount(state, e.n, me=scene.me, x=scene.x)
    if e.to == YOU:
        return _hurt(state, n)
    if e.to == "each opponent":
        return replace(state, others=tuple(replace(o, life=o.life - n) for o in state.others))
    whom = next((t for t in scene.item.targets if any(t.id == o.id for o in state.others)), None)
    return _side(state, whom, lambda s: replace(s, life=s.life - n)) if whom else stop(state, "where the damage goes")


# ---- permanents and the stack ------------------------------------------------------------------------------------
def _untap(state: State, e: v.Untap, scene: Scene) -> State:
    picked = {t.id for t in scene.item.targets} | {r.id for r in (scene.pick("untap") or Pick("untap")).refs}
    if e.what.name == SELF and scene.me:
        picked = {scene.me.id}
    elif not e.each and not picked:                                      # up to so many: those that make most
        fit = [t for t in state.me.battlefield if t.tapped and matches(e.what, t.card, thing=t)]
        fit.sort(key=lambda t: -max((len(m) for a in t.card.mana_abilities for x in a.effects if isinstance(x, v.AddMana)
                                     for m in [x.mana or "1"]), default=0))
        picked = {t.id for t in fit[:amount(state, e.count)]}
    return state.with_me(battlefield=tuple(
        replace(t, tapped=False) if t.tapped and (e.each and matches(e.what, t.card, thing=t) or t.id in picked) else t
        for t in state.me.battlefield))


def _remove(to: str) -> Callable[[State, object, Scene], State]:
    def do(state: State, e: object, scene: Scene) -> State:
        ids = {t.id for t in scene.item.targets}
        state = replace(state, others=tuple(
            replace(o, battlefield=tuple(t for t in o.battlefield if t.id not in ids)) for o in state.others),
            stack=tuple(i for i in state.stack if i.id not in ids))
        return move(state, tuple(t.ref for t in state.me.battlefield if t.id in ids), to)
    return do


def _counter(state: State, e: v.Counter, scene: Scene) -> State:
    """The spell is gone; with "unless" that is only sure if its controller cannot pay, which the reader of the plan judges."""
    ids = {t.id for t in scene.item.targets}
    return replace(state, stack=tuple(i for i in state.stack if i.id not in ids))


def _sacrifice_self(state: State, e: v.MakeSacrifice, scene: Scene) -> State:
    if e.who == YOU and e.what.name == SELF and scene.me:
        return move(state, (scene.me.ref,), "graveyard")
    return stop(state, "who sacrifices what")


def _token(state: State, e: v.MakeToken, scene: Scene) -> State:
    if e.who != YOU:
        return state
    for _ in range(amount(state, e.count, x=scene.x)):
        n = sum(t.token for t in state.me.battlefield)
        state = enter(state, Thing(f"token:{e.token}:{n}", find(e.token), token=True), None)
    return state


def _counters(state: State, e: v.PutCounters, scene: Scene) -> State:
    if e.on != SELF or scene.me is None:
        return stop(state, "where the counters go")
    here = state.thing(scene.me.id) or scene.me
    return changed(state, here.id, counters=_with(here.counters, e.kind, amount(state, e.n, me=here)))


def _with(counters: tuple[tuple[str, int], ...], kind: str, n: int) -> tuple[tuple[str, int], ...]:
    now = dict(counters)
    now[kind] = now.get(kind, 0) + n
    return tuple(sorted(now.items()))


def _if(state: State, e: v.If, scene: Scene) -> State:
    return resolve(state, e.then if holds(state, e.condition, me=scene.me, x=scene.x, was=scene.was) else e.otherwise, scene)


def _may(state: State, e: v.May, scene: Scene) -> State:
    return resolve(state, e.effects, scene) if scene.pick("may") and not e.cost and not e.giving else state


def _nothing(state: State, e: object, scene: Scene) -> State:
    """Later, or without weight for this turn's planning: scry, boosts, next upkeep, parts said to be left out."""
    return state


_DO: dict[type, Callable[..., State]] = {
    v.AddMana: _add_mana, v.Search: _search, v.Draw: _draw, v.DrawForLife: _draw_for_life, v.ExileThenHand: _exile_then_hand,
    v.ExileUntilNamed: _exile_until_named, v.ExileUntilRepeat: _exile_until_repeat, v.NewHands: _new_hands, v.Discard: _discard,
    v.Return: _return, v.Mill: _mill, v.LoseLife: _lose_life, v.GainLife: _gain_life, v.Damage: _damage, v.Untap: _untap, v.Counter: _counter,
    v.Bounce: _remove("hand"), v.Destroy: _remove("graveyard"), v.ExileObject: _remove("exile"), v.MakeSacrifice: _sacrifice_self,
    v.MakeToken: _token, v.PutCounters: _counters, v.If: _if, v.May: _may, v.NextUpkeep: _nothing, v.Boost: _nothing,
    v.Scry: _nothing, v.Unsaid: lambda s, e, c: stop(s, e.text),
    v.Dig: lambda s, e, c: s if e.to == v.TOP else stop(s, "what the top cards are"),
    v.GiveItself: lambda s, e, c: move(s, (c.me.ref,), "gone") if c.me else s,
    MakeCopies: lambda s, e, c: _copies(s, e, c),
    v.WinGame: lambda s, e, c: replace(s, won=True),
    v.ExtraTurn: lambda s, e, c: stop(s, "another turn"),
    v.Grant: lambda s, e, c: replace(s, grants=(*s.grants, e)),
}


# ---- casting and entering ----------------------------------------------------------------------------------------
def cast_happens(state: State, item: Item) -> State:
    """A spell of ours is now on the stack: counted, copied by storm, and what triggers on casting goes above it."""
    storm = state.table_casts
    state = replace(state, stack=(item, *state.stack), casts=state.casts + 1,
                    table_casts=state.table_casts + 1, creature_casts=state.creature_casts + item.card.is_creature)
    for t in state.me.battlefield:
        for trig in t.card.triggers:
            if trig.when == v.SPELL_CAST and trig.who in (YOU, v.EACH) and not isinstance(trig.what, str) and matches(trig.what, item.card):
                state = trigger(state, t, trig)
    if "storm" in item.card.keywords:
        copies = Item(f"storm:{item.id}", item.card, True, state.me.name, (MakeCopies(item, storm),), False, source=item.id)    # type: ignore[arg-type]
        state = replace(state, stack=(copies, *state.stack))
    return state


def _copies(state: State, e: MakeCopies, scene: Scene) -> State:
    made = tuple(replace(e.item, id=f"copy:{k}:{e.item.id}", is_copy=True) for k in range(e.n))
    return replace(state, stack=(*made, *state.stack))


def trigger(state: State, thing: Thing, trig: v.Trigger, action: Action | None = None) -> State:
    item = Item(f"trigger:{thing.id}:{len(state.stack)}", thing.card, True, state.me.name, trig.effects, False, action,
                source=thing.id, thing=thing)
    return replace(state, stack=(item, *state.stack))


def enter(state: State, thing: Thing, action: Action | None) -> State:
    """A permanent of ours enters, with the choices the action holds; its triggers go on the stack."""
    tapped, counters, imprint = thing.tapped, thing.counters, ""
    paying = action.pick("enter paying") if action else None
    for e in thing.card.enters:
        if isinstance(e, v.EntersTapped):
            if isinstance(e.unless, v.PayLife) and paying is not None and paying.word == "yes":
                state = _hurt(state, amount(state, e.unless.n))
            elif e.unless is None or isinstance(e.unless, v.PayLife) or not holds(state, e.unless):        # type: ignore[arg-type]
                tapped = True
        elif isinstance(e, v.EntersWith):
            counters = _with(counters, e.kind, amount(state, e.n))
        elif isinstance(e, v.EntersOnlyIf):
            if paying is None or not paying.refs:
                return put(state, (thing,), "graveyard")
            state = move(state, paying.refs, "graveyard")
        elif isinstance(e, v.Imprint) and (chosen := action.pick("imprint") if action else None):
            imprint = "".join(c for r in chosen.refs if (t := state.thing(r.id)) for c in sorted(t.card.colours))
            state = move(state, chosen.refs, "exile")
        elif isinstance(e, v.EntersAsCopy):
            return stop(state, "what is copied")
    new = replace(thing, tapped=tapped, counters=counters, imprint=imprint)
    state = put(state, (new,), "battlefield")
    for trig in thing.card.triggers:
        if trig.when == v.ENTERS and trig.what == SELF:
            state = trigger(state, new, trig, action)
    return state


__all__ = ["Scene", "cast_happens", "enter", "resolve", "stop", "trigger"]
