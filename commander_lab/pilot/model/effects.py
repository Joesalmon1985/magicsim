"""What each word of the vocabulary does to a position. One function per effect; an effect without one stops the model."""

from __future__ import annotations

from collections.abc import Callable
from math import comb

from ..cards import find
from ..cards import vocabulary as v
from ..cards.card import Cost, cost_of
from ..cards.vocabulary import IT, SELF, YOU
from . import chance
from .chiefs import DO as _CHIEFS
from . import standing
from .digs import at_random, dig_for_life, exile_until_named, exile_until_repeat, no_library
from ..cards.words_more import COUNTERED, DamageOne, DoubleOwnPower, NthThisTurn, SearchToSelf
from .enter import MakeCopies, cast_happens, copies_of, differing, discarded, enter, happened, hurt, imprinted, safe, stop, tapped
from .more import damage_one, double_own_power, nth_this_turn, to_self
from .events import buried, damaged, life_changed, their_milled, theirs_died
from .mana import _more, outputs
from .move import changed, exiled_instead, from_library, hand_gone, leave, move, paid, put, taps, worth_in_grave, underneath, on_top_of_library
from .pay import pay
from .scene import Scene, number
from .guard import attached
from .making import _amass, _change_places, _counters, _token
from .refill import given_up, held_back
from .rules import MINUS, PLUS, Unreadable, all_abilities, amount, exact, free_at_once, holds, matches
from .state import Item, Kind, LIB, Pick, Ref, Side, State, Thing, UNKNOWN, added, meant, replace


def resolve(state: State, effects: tuple[v.Effect, ...], scene: Scene) -> State:
    for e in effects:
        if state.over:
            return state
        if scene.item.thing and (now := state.thing(scene.item.thing.id)) is not None and now is not scene.item.thing:
            scene = replace(scene, item=replace(scene.item, thing=now))        # as it is after the effect before
        do = _DO.get(type(e))
        try:
            state = do(state, e, scene) if do else stop(state, f"{type(e).__name__} of {scene.item.card.name}")
        except Unreadable as why:
            return stop(state, str(why))
    return state


# ---- mana, cards, life -------------------------------------------------------------------------------------------
def _add_mana(state: State, e: v.AddMana, scene: Scene) -> State:
    target = next((o for o in state.others for t in scene.item.targets if t.id == o.id or t.name == o.name), None)
    thing = scene.me or Thing(scene.item.id, scene.item.card)
    if isinstance(e.times, v.Count) and e.times.whose == "target":
        made = (e.mana * amount(state, e.times, target=target),)
    elif isinstance(e.times, v.Value) and e.mana:                             # of what was given up for it
        made = (e.mana * number(state, e.times, scene),)
    else:
        made = outputs(state, thing, e, scene.gone)
    if scene.item.action is not None and scene.item.action.kind is Kind.MANA and any(
            isinstance(c, v.TapSelf) for a in all_abilities(state, thing) if a.key == scene.item.action.ability for c in a.extra):
        made = tuple(dict.fromkeys(m for one in made for m in _more(state, thing, one)))
    if made and (colour := scene.pick("colour")):                              # all of it, "WWBRG", or the one colour it is all of
        fit = [m for m in made if sorted(m) == sorted(colour.word)] or [m for m in made if len(colour.word) == 1 and m[0] == colour.word]
        if not fit:
            return stop(state, f"{thing.card.name} does not make {colour.word}")
        made = (fit[0],)
    made = sorted(made, key=lambda m: not set(m) <= set(state.colours))[:1]       # type: ignore[assignment]    # nobody chose: one of our colours
    if not made or not made[0]:
        return state
    where = "bound" if e.only is not None or e.only_spells or e.only_abilities else "pool"
    return replace(state, **{where: added(getattr(state, where), made[0])})


def _search(state: State, e: v.Search, scene: Scene) -> State:
    if e.who != YOU:
        return state                                                          # what others find is not ours to foresee
    pick = scene.pick("search")
    what = exact(state, e.what, me=scene.me, x=scene.x, aim=scene.aim, it=scene.item.cause, gone=scene.gone)
    if pick is None and scene.item.action is not None and not any(matches(what, find(n), x=scene.x, asker=scene.item.card) for n in state.unseen):
        return replace(state, top=())                                         # there is nothing to find
    if pick is None:
        return stop(state, "a search without a choice")
    if e.within is not None and sum(find(r.name).value for r in pick.refs) > e.within: return stop(state, "more than it may find")
    for ref in (refs := pick.refs[:number(state, e.count, scene) if e.within is None else None]):
        known = state.thing(ref.id) if v.GRAVEYARD in e.zones and not ref.id.startswith(LIB) else None
        if known is None and ref.name not in state.unseen or not matches(what, find(ref.name), x=scene.x, asker=scene.item.card):
            return stop(state, f"{ref.name} is not to be found")
        if any(isinstance(s, v.TakesSearches) and who != state.me.name for s, who in state.statics):
            return stop(from_library(state, ref.name)[0], "an opponent takes what we find")
        if known is None and (state := chance.happens(state, chance.in_library(state, ref.name), chance.MAYBE_DRAWN)).over:
            return state
        if known is not None:
            state, (thing, *_) = leave(state, {known.id})
        else:
            state, thing = from_library(state, ref.name)
            state = replace(state, top=())                                    # shuffled
        if e.to_grave:
            continue                                                          # who gets which is not ours to say
        if e.pay_above is not None and (more := thing.card.value - number(state, e.pay_above, scene)) > 0:
            p = pay(state, Cost(generic=more))
            if p is None:
                state = put(state, (thing,), "graveyard")
                continue
            state = _priced(state, p)
        if e.to == v.TOP:
            state = replace(state, top=(ref.name,), unseen=state.unseen | {ref.name},
                            me=replace(state.me, library_size=state.me.library_size + 1))
        elif e.to == v.BATTLEFIELD:
            state = enter(state, replace(thing, tapped=e.tapped), scene.item.action, zone=v.LIBRARY if known is None else v.GRAVEYARD)
        elif (free := e.cast_free) and (e.cast_if is None or holds(state, e.cast_if, was=scene.was)) \
                and free_at_once(state, thing.card, free) and scene.pick("cast it"):
            aimed = scene.item.action.pick("target", thing.card.name) if scene.item.action else None
            item = Item(thing.id, thing.card, True, state.me.name, action=scene.item.action, targets=aimed.refs if aimed else (), thing=thing, free=True, zone="exile")
            state = cast_happens(state, item)
        else:
            state = put(state, (thing,), e.to)
    if e.to_grave:
        kept = max(0, len(refs) - e.to_grave)
        return stop(replace(state, fresh=state.fresh + kept), "which cards an opponent leaves us")
    return state


def _draw(state: State, e: v.Draw, scene: Scene) -> State:
    if e.who != YOU and e.who != v.EACH and not (e.who == v.CONTROLLER and _ours(state, scene)):
        return _others_draw(state, e, number(state, e.n, scene), scene)
    n = 0 if e.may and scene.declined else number(state, e.n, scene)
    if e.who == v.EACH:
        state = _others_draw(state, e, n, scene)
    if n and state.unsure and (state := chance.happens(state, chance.at_least(state, n), chance.HOW_MANY)).over:
        return state
    for _ in range(standing.drawn(state, n)):
        if state.me.library_size == 0:
            if any(isinstance(s, v.WinsOnEmptyDraw) and who == state.me.name for s, who in state.statics):
                return replace(state, won=True)
            return state if safe(state) else replace(state, lost=True)
        if state.top:
            state, thing = from_library(state, state.top[0])
            state = put(state, (thing,), "hand")
        else:
            state = _unnamed(state.with_me(library_size=state.me.library_size - 1))
    return state


def _others_draw(state: State, e: v.Draw, n: int, scene: Scene) -> State:
    """Their hands are not foreseen, but who has to draw from an empty library has lost."""
    if e.may or e.unless_paid or e.who not in (v.EACH, v.OPPONENTS):
        return state
    n, sure = (min(n, 1), False) if held_back(state) else (n, True)
    return replace(state, others=tuple(replace(o, library_size=max(0, o.library_size - n), hand_size=o.hand_size + min(n, o.library_size),
                                               lost=o.lost or sure and o.library_size < n) for o in state.others))


def _unnamed(state: State) -> State:
    """A card we cannot name comes to hand. The rest of the effect is carried out; then the plan ends (``apply``)."""
    return replace(state, drawn=state.drawn + 1, fresh=state.fresh + 1)


def _ours(state: State, scene: Scene) -> bool:
    """Is what the trigger speaks of, or what was aimed at, under our control?"""
    ids = {scene.item.cause.id} if scene.item.cause else {t.id for t in scene.item.targets}
    return any(t.id in ids for t in state.me.battlefield) or any(i.id in ids and i.mine for i in state.stack)


def _draw_for_life(state: State, e: v.DrawForLife, scene: Scene) -> State:
    """How many we expect: the life we can spare by the average cost of what is left in the library."""
    costs = [find(n).value for n in state.unseen]
    average = max(0.8, sum(costs) / len(costs)) if costs else 1.0
    if safe(state):
        return stop(replace(state, fresh=state.fresh + state.me.library_size), "the whole library")
    return stop(replace(state, fresh=state.fresh + min(state.me.library_size, max(0, state.me.life - 1) / average)), "a big draw")


def _exile_then_hand(state: State, e: v.ExileThenHand, scene: Scene) -> State:
    n = min(amount(state, e.n), state.me.library_size)
    return replace(state, me=replace(state.me, library_size=state.me.library_size - n), top=state.top[n:], fresh=state.fresh + 0.9 * n)


def _dig(state: State, e: v.Dig, scene: Scene) -> State:
    """Certain only where we know what lies on top; the others are cards we expect to have if they come to hand."""
    if e.to == v.TOP:
        return state
    look = min(number(state, e.look, scene), state.me.library_size)
    if look == 0:
        return state
    if look == 1 and not state.top and e.rest == v.HAND:                       # whatever it is, it comes to us
        return _unnamed(state.with_me(library_size=state.me.library_size - 1))
    if len(state.top) < look or look > 1:
        gained = look if e.rest == v.HAND else _expected(state, e.what, look, number(state, e.take, scene))
        return stop(replace(state, fresh=state.fresh + gained), "what the top cards are")
    state, thing = from_library(state, state.top[0])
    to = e.to if matches(e.what, thing.card) else e.rest
    if to == v.BATTLEFIELD:
        return enter(state, replace(thing, tapped=e.tapped), scene.item.action, zone=v.LIBRARY)
    return put(state, (thing,), to) if to != v.BOTTOM else replace(
        state, unseen=state.unseen | {thing.card.name}, me=replace(state.me, library_size=state.me.library_size + 1))


def _expected(state: State, what: v.Filter, look: int, take: int) -> float:
    """How many of the cards wanted we may take from so many looked at, on average, to hand or straight onto the battlefield."""
    more = dict(state.more)
    size = max(state.me.library_size, len(state.unseen) + sum(more.values()))
    fit = sum(1 + more.get(n, 0) for n in state.unseen if matches(what, find(n)))
    return sum(min(k, take) * comb(fit, k) * comb(size - fit, look - k) for k in range(1, min(look, fit) + 1)) / comb(size, look)


def _reveal_until(state: State, e: v.RevealUntil, scene: Scene) -> State:
    """Known if the library holds no more of them than are looked for: then all enter, in the order we want their triggers in.
    Where some of them may lie elsewhere the chance is that all are still there."""
    order, n = scene.pick("order"), number(state, e.count, scene)
    fit = {c for c in state.unseen if matches(e.what, find(c))}
    if order is None or {r.name for r in order.refs} != fit or len(fit) > n:
        return stop(state, "which cards are revealed")
    entered = []
    for ref in reversed(order.refs):                                          # the last trigger put on the stack resolves first
        if (state := chance.happens(state, chance.in_library(state, ref.name), chance.MAYBE_DRAWN)).over:
            return state
        state, thing = from_library(state, ref.name)
        state = enter(state, thing, scene.item.action, zone=v.LIBRARY)
        entered.append(thing.ref)
    state = replace(state, top=())
    return move(state, tuple(entered), "gone") if e.given_away else state


def _to_play(state: State, e: v.ExileTopToPlay, scene: Scene) -> State:
    n = min(number(state, e.n, scene), state.me.library_size)
    if n == 0:
        return state
    return stop(replace(state, me=replace(state.me, library_size=state.me.library_size - n), fresh=state.fresh + n), "what the top cards are")


def _put_from_hand(state: State, e: v.PutFromHand, scene: Scene) -> State:
    pick = scene.pick("put")
    refs = (scene.me.ref,) if e.what.name == SELF and scene.me else pick.refs if pick else ()
    if not refs:
        return stop(state, "which card is put down")
    if e.to != v.BATTLEFIELD:
        return stop(state, "what goes back on top")
    state, things = leave(state, {r.id for r in refs})
    for t in things:
        state = enter(state, replace(t, tapped=True) if e.tapped else t, scene.item.action)
    return state


def _new_hands(state: State, e: v.NewHands, scene: Scene) -> State:
    state, n = given_up(chance.all_goes(state), e, lambda x: amount(state, x))      # type: ignore[arg-type]  # the hand is counted before it goes
    return _draw(state, v.Draw(n, who=YOU if e.may else e.who), scene)


def _discard(state: State, e: v.Discard, scene: Scene) -> State:
    if e.who != YOU:                                                          # which cards is not foreseen, but how many are left
        n = number(state, e.n, scene)
        state = replace(state, others=tuple(replace(o, hand_size=max(0, o.hand_size - n)) if o in _hit(state, e.who, scene) else o for o in state.others))
        if e.who != v.EACH:
            return state
    if e.random:
        return at_random(state, number(state, e.n, scene))
    pick = scene.pick("discard")
    if pick is None:
        return state if not state.hand and not state.drawn else stop(state, "which card is discarded")
    n = min(sum(r == UNKNOWN for r in pick.refs), state.drawn)                 # of those just drawn: what they are we shall see
    state = replace(state, drawn=state.drawn - n, milled=state.milled + n * (not exiled_instead(state)))
    return discarded(state, tuple(r for r in pick.refs if r != UNKNOWN), scene.item.action)


def _mill(state: State, e: v.Mill, scene: Scene) -> State:
    n = number(state, e.n, scene)
    whom = scene.item.targets[0] if scene.item.targets else None
    if e.half:
        side = next((s for s in (state.me, *state.others) if whom is not None and (whom.id == s.id or whom.name == s.name)), None)
        if side is None:
            return stop(state, "whose library is halved")
        n = (side.library_size + (e.half == "up")) // 2
    if whom is None or whom.name == state.me.name:
        if state.unsure:
            return stop(state, chance.HOW_MANY)
        n = min(n, state.me.library_size)
        for name in state.top[:n]:
            state, thing = from_library(state, name)
            state, n = put(state, (thing,), "exile" if e.exile else "graveyard"), n - 1
        state = replace(state, me=replace(state.me, library_size=state.me.library_size - n), milled=state.milled + n * (not (e.exile or exiled_instead(state))))
        return all_milled(state) if state.me.library_size == 0 else state
    for s, who in state.statics:
        if isinstance(s, v.MoreMilled) and who == state.me.name:
            n *= s.times
    return their_milled(_side(state, whom, lambda s: replace(s, library_size=max(0, s.library_size - n))), state, whom.id, scene.item.action)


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
    n = number(state, e.n, scene)
    if e.ours:
        lost = n * (sum(o.life > 0 and not o.lost for o in state.others) if e.who == v.OPPONENTS else 1)
        return _gain_life(_lose_life(state, replace(e, ours=False), scene), v.GainLife(lost), scene)
    if e.who == v.OPPONENTS:
        return _all_lose(state, n, scene)
    if e.who == v.OPPONENT and not scene.item.card.known and (still := [o for o in state.others if o.life > 0 and not o.lost]):
        low = min(still, key=lambda o: o.life)                                  # the one we can finish soonest
        return life_changed(_side(state, Ref(low.id, low.name), lambda s: replace(s, life=s.life - n)), v.LIFE_LOST, n, scene.item.action, low.id)
    return state if e.who != YOU else hurt(state, n)


def _all_lose(state: State, n: int, scene: Scene) -> State:
    hit = [o.id for o in state.others if o.life > 0 and not o.lost]
    state = replace(state, others=tuple(replace(o, life=o.life - n) for o in state.others))
    for whom in hit:
        state = life_changed(state, v.LIFE_LOST, n, scene.item.action, whom)
    return state


def _return(state: State, e: v.Return, scene: Scene) -> State:
    """From our graveyard, or this very card from where it is."""
    if e.each:
        if state.milled:
            return stop(state, "which cards without a name return")
        refs: tuple[Ref, ...] = tuple(t.ref for t in state.me.graveyard if matches(e.what, t.card))
        if not refs:
            return state
    elif e.what.name == IT and scene.item.cause is not None:
        refs = (scene.item.cause.ref,)
    elif e.what.name == SELF and scene.me:
        refs = (scene.me.ref,)
    elif e.top:
        fit = [t.ref for t in state.me.graveyard if matches(e.what, t.card)]
        if state.milled:
            return stop(state, "which card lies on top of the graveyard")
        refs = tuple(fit[-1:])                                                # the engine lists the graveyard from the bottom
        if not refs:
            return state
    else:
        refs = scene.item.targets
    if e.zone == v.EXILE and e.to == v.HAND:                                  # face down: the prompt names it only when we hold it
        return _unnamed(state)
    for ref in refs:
        thing = next((t for t in (state.me.command if e.zone == v.COMMAND else state.me.graveyard) if t.id == ref.id), None)
        if thing is None and e.theirs:
            thing = next((t for o in state.others for t in o.graveyard if t.id == ref.id), None)
            state = replace(state, others=tuple(replace(o, graveyard=tuple(t for t in o.graveyard if t.id != ref.id)) for o in state.others))
        if thing is None:
            return stop(state, "a card that is not in our graveyard")
        if e.to == v.BATTLEFIELD:
            state = enter(leave(state, {ref.id})[0], thing, scene.item.action, but=e.but, zone=e.zone)
        else:
            state = on_top_of_library(state, (ref,)) if e.to == v.TOP else underneath(state, ref) if e.to == v.BOTTOM else move(state, (ref,), e.to)
    return state if refs or e.up_to else stop(state, "which card returns")


def _gain_life(state: State, e: v.GainLife, scene: Scene) -> State:
    if e.who != YOU:
        return state
    n = standing.gained(state, number(state, e.n, scene))
    return life_changed(state.with_me(life=state.me.life + n), v.LIFE_GAINED, n, scene.item.action)


def _damage(state: State, e: v.Damage, scene: Scene) -> State:
    n = number(state, e.n, scene)
    ours, n = standing.dealt(state, n, scene.item.card, to_us=True), standing.dealt(state, n, scene.item.card)
    if e.to == YOU:
        return hurt(state, ours, damage=True)
    if e.to == "each opponent":
        hit = sum(o.life > 0 and not o.lost for o in state.others)
        state = _all_lose(state, n, scene)
        for _ in range(hit):
            state = life_changed(state, v.NONCOMBAT_DAMAGE, n, scene.item.action)
        return damaged(state, scene.item.source, hit, scene.item.action) if n > 0 else state
    if not scene.item.targets:
        return stop(state, "where the damage goes")
    whom = scene.item.targets[0]
    if whom.id == state.me.id or whom.name == state.me.name:
        return hurt(state, ours, damage=True)
    if any(whom.id == o.id or whom.name == o.name for o in state.others):
        state = life_changed(_side(state, whom, lambda s: replace(s, life=s.life - n)), v.LIFE_LOST, n, scene.item.action, whom.id)
        return damaged(life_changed(state, v.NONCOMBAT_DAMAGE, n, scene.item.action), scene.item.source, 1 if n > 0 else 0, scene.item.action)
    return _die(state, lambda t: t.id == whom.id and _size(t) <= n, scene)


def _size(t: Thing) -> int:
    return t.toughness if t.toughness is not None else (t.card.toughness or 0) + t.counter(PLUS) - t.counter(MINUS)


def _die(state: State, dies: Callable[[Thing], bool], scene: Scene) -> State:
    """These creatures die, whoever controls them."""
    def goes(t: Thing) -> bool:
        return t.card.is_creature and dies(t)
    old, state = state, replace(state, others=tuple(replace(o, battlefield=tuple(t for t in o.battlefield if not goes(t))) for o in state.others))
    return theirs_died(old, buried(state, tuple(t.ref for t in state.me.battlefield if goes(t)), scene.item.action), scene.item.action)


# ---- permanents and the stack ------------------------------------------------------------------------------------
def worth_untapping(state: State, e: v.Untap, me: Thing | None) -> list[Thing]:
    """Of ours that are tapped and fit, first what makes most."""
    fit = [t for t in state.me.battlefield if t.tapped and matches(e.what, t.card, thing=t) and not (e.what.other and me and t.id == me.id)]
    return sorted(fit, key=lambda t: (-max((len(x.mana or "1") for a in t.card.mana_abilities for x in a.effects if isinstance(x, v.AddMana)), default=0),
                                      t.card.name, t.id))


def _untap(state: State, e: v.Untap, scene: Scene) -> State:
    aimed = {t.id for t in scene.item.targets}                               # another effect of the same card may have asked for them
    picked = {t.id for s in (state.me, *state.others) for t in s.battlefield if t.id in aimed and matches(e.what, t.card, thing=t, whose=e.what.whose)}
    picked |= {r.id for r in (scene.pick("untap") or Pick("untap")).refs}
    if e.what.name == SELF and scene.me:
        picked = {scene.me.id}
    elif e.what.name in (IT, "attached"):
        picked = _meant(e.what.name, scene)
    elif e.each:
        picked = set()
    elif not e.each and not picked:                                      # up to so many: those that make most
        picked = {t.id for t in worth_untapping(state, e, scene.me)[:number(state, e.count, scene)]}
    return state.with_me(battlefield=tuple(
        replace(t, tapped=False) if t.tapped and (e.each and matches(e.what, t.card, thing=t) or t.id in picked) else t
        for t in state.me.battlefield))


def _meant(word: str, scene: Scene) -> set[str]:
    """"it": what was aimed at, else what the trigger speaks of. "attached": what this is attached to."""
    if word == "attached":
        return {scene.me.attached} if scene.me and scene.me.attached else set()
    return {t.id for t in scene.item.targets} or ({scene.item.cause.id} if scene.item.cause else set())


def _remove(to: str) -> Callable[[State, object, Scene], State]:
    def do(state: State, e: object, scene: Scene) -> State:
        ids = {t.id for t in scene.item.targets}
        if e.what.name == IT and scene.item.cause is not None:                                       # type: ignore[attr-defined]
            ids = {scene.item.cause.id}
        zones = getattr(e, "zones", None) or (getattr(e, "zone", v.BATTLEFIELD),)
        here = [t.id for z in ("battlefield", "graveyard") if z in zones for s in (state.me, *state.others) for t in getattr(s, z)]
        ids &= {*here, *(i.id for i in state.stack if v.STACK in zones)}      # the other targets are for its other effects
        if getattr(e, "each", False):
            if getattr(e, "zone", "") == v.LIBRARY:
                return no_library(state)
            if getattr(e, "zone", "") == v.GRAVEYARD:
                return replace(state, others=tuple(replace(o, graveyard=()) for o in state.others))
            what = exact(state, e.what, me=scene.me, x=scene.x)                                      # type: ignore[attr-defined]
            ids = {t.id for s, whose in ((state.me, YOU), *((o, v.OPPONENT) for o in state.others)) for t in s.battlefield
                   if matches(what, t.card, thing=t, whose=whose)}
        if getattr(e, "returns", "") == "at once":
            state, things = leave(state, ids)
            for t in things:
                state = enter(state, Thing(t.id, t.card, commander=t.commander, token=t.token), scene.item.action) if not t.token else state
            return state
        back = [i.thing for i in state.stack if i.id in ids and i.mine and i.thing and not i.is_copy]
        before, state = state, replace(state, others=tuple(replace(o, battlefield=tuple(t for t in o.battlefield if t.id not in ids),
                                                    graveyard=tuple(t for t in o.graveyard if t.id not in ids)) for o in state.others),
                        stack=tuple(i for i in state.stack if i.id not in ids))
        state = put(state, tuple(back), to) if back else state                # our own spell taken off the stack
        refs, end = tuple(t.ref for t in (*state.me.battlefield, *state.me.graveyard) if t.id in ids), getattr(e, "to", to)
        if end == v.TOP and e.what.name == SELF and not scene.item.card.known:          # type: ignore[attr-defined]
            return on_top_of_library(state, refs)
        return theirs_died(before, buried(state, refs, scene.item.action), scene.item.action) if end == v.GRAVEYARD else move(state, refs, end)
    return do


def _counter(state: State, e: v.Counter, scene: Scene) -> State:
    """The spell is gone; with "unless" that is only sure if its controller cannot pay, which the reader of the plan judges."""
    ids = {t.id for t in scene.item.targets}
    gone = [Thing(i.id, i.card) for i in state.stack if i.id in ids and i.is_spell]
    state = replace(state, stack=tuple(i for i in state.stack if i.id not in ids))
    return happened(state, COUNTERED, gone, scene.item.action) if scene.item.mine else state


def _sacrifice(state: State, e: v.MakeSacrifice, scene: Scene) -> State:
    if e.who == YOU and e.what.name == SELF and scene.me:
        return buried(state, (scene.me.ref,), scene.item.action)
    if e.who != YOU:
        n = number(state, e.count, scene)
        old, state = state, replace(state, others=tuple(_without_worst(o, e.what, n) if o in _hit(state, e.who, scene) else o for o in state.others))
        state = theirs_died(old, state, scene.item.action)
    if e.who not in (YOU, v.EACH) or not any(matches(e.what, t.card, thing=t) for t in state.me.battlefield):
        return state
    pick = scene.pick("sacrifice")
    return buried(state, pick.refs, scene.item.action) if pick else stop(state, "what is sacrificed")


def _hit(state: State, who: str, scene: Scene) -> tuple[Side, ...]:
    """The opponents it speaks of: all, the one it was aimed at, or else the one with most cards in hand."""
    if who in (v.OPPONENTS, v.EACH):
        return state.others
    aimed = {x for t in scene.item.targets for x in (t.id, t.name)}
    return tuple(o for o in state.others if o.id in aimed or o.name in aimed)[:1] or tuple(sorted(state.others, key=lambda o: -o.hand_size)[:1])


def _without_worst(o: Side, what: v.Filter, n: int) -> Side:
    """They give up what they miss least."""
    fit = sorted((t for t in o.battlefield if matches(replace(what, whose="anyone"), t.card, thing=t)), key=lambda t: (not t.token, t.commander, t.card.value, t.card.name, t.id))
    gone = {t.id for t in fit[:n]}
    return replace(o, battlefield=tuple(t for t in o.battlefield if t.id not in gone), graveyard=(*o.graveyard, *(t for t in fit[:n] if not t.token))) if gone else o


def _new_targets(state: State, e: v.NewTargets, scene: Scene) -> State:
    """A copy resolves as ours; a spell we take is ours; one that is sent elsewhere no longer hurts what it was aimed at."""
    if e.what == SELF:
        pick = scene.pick("copy")
        copy = replace(scene.item, id=f"copy:{scene.item.id}", is_copy=True, thing=None, zone="", targets=pick.refs if pick else scene.item.targets,
                       action=replace(scene.item.action, ability="", targets=pick.refs) if pick and scene.item.action else None)
        return replace(state, stack=(copy, *state.stack)) if pick else state
    ids = {t.id for t in scene.item.targets}
    aimed = next((i for i in state.stack if i.id in ids), None)
    if aimed is None:
        return state if ids else stop(state, "whose targets change")
    if e.copy:                                                                # of a spell that makes a copy of a creature, this creature is the new target
        fits, by = copies_of(aimed.card) if aimed.is_spell else None, state.thing(scene.me.id) if scene.me else None
        if fits is not None and by is not None and matches(fits, by.card, thing=by, whose=YOU):
            aimed = replace(aimed, targets=(by.ref,), action=replace(aimed.action, targets=(by.ref,), picks=()) if aimed.action else None)
        return replace(state, stack=(replace(aimed, id=f"copy:{len(state.stack)}:{aimed.id}", mine=True, owner=state.me.name, is_copy=True), *state.stack))
    if e.control:
        return replace(state, stack=tuple(replace(i, mine=True) if i is aimed else i for i in state.stack))
    ours = {t.id for t in state.me.battlefield} | {i.id for i in state.stack if i.mine} | {state.me.id}
    if any(t.id in ours for t in aimed.targets):
        return replace(state, stack=tuple(i for i in state.stack if i is not aimed))
    return state


def _gain_control(state: State, e: v.GainControl, scene: Scene) -> State:
    ids = {t.id for t in scene.item.targets}
    owner = next((o for o in state.others if any(t.id in ids for t in o.battlefield)), None)
    if owner is None and e.lasts == v.TURN and not e.giving:                                      # one of ours: it stays, and what comes with it is what we want
        return state.with_me(battlefield=tuple(replace(t, sick=t.sick and "haste" not in e.but.keywords) if t.id in ids else t for t in state.me.battlefield))
    if owner is None:
        return move(state, (scene.me.ref,), "graveyard") if e.giving and scene.me else state
    taken = next(t for t in owner.battlefield if t.id in ids)
    given: tuple[Thing, ...] = ()
    if e.giving and scene.me and state.thing(scene.me.id):
        state, given = leave(state, {scene.me.id})
    elif e.giving:
        return state                                                          # it is gone already: nothing to exchange
    state = replace(state, others=tuple(replace(o, battlefield=(*(t for t in o.battlefield if t is not taken), *given)) if o is owner else o
                                        for o in state.others))
    hasty = "haste" in (*e.but.keywords, *taken.card.keywords)
    return state.with_me(battlefield=(*state.me.battlefield, replace(taken, sick=not hasty, until="gone" if e.lasts == v.TURN else "")))


def _become_copy(state: State, e: v.BecomeCopy, scene: Scene) -> State:
    if scene.aim is None or scene.me is None:
        return stop(state, "what is copied")
    return changed(state, scene.me.id, card=differing(scene.aim.card, e.but), power=None, toughness=None, again=scene.me.again or scene.me.card)


def _attach(state: State, e: v.Attach, scene: Scene) -> State:
    it = scene.item.cause if e.what.name == IT else None
    if scene.me is None or not (scene.item.targets or it) or it and not any(t.id == it.id for t in state.me.battlefield):
        return stop(state, "what it is attached to")
    to = it.id if it else scene.item.targets[0].id
    return changed(attached(state, scene.me, to), scene.me.id, attached=to)


def _tap(state: State, e: v.Tap, scene: Scene) -> State:
    ids = {t.id for t in scene.item.targets} | (_meant("attached", scene) if e.what.name == "attached" else set())
    ids |= {scene.me.id} if e.what.name == SELF and scene.me else set()
    for t in state.me.battlefield:
        if (t.id in ids or e.each and matches(e.what, t.card, thing=t)) and not t.tapped:
            state = tapped(changed(state, t.id, tapped=True), (t,), scene.item.action)
    return replace(state, others=tuple(replace(o, battlefield=tuple(replace(t, tapped=True) if t.id in ids else t for t in o.battlefield))
                                       for o in state.others))


def _boost(state: State, e: v.Boost, scene: Scene) -> State:
    """What shrinks a creature to nothing kills it. Ours that are there then grow until the end of the turn: for the attack to come."""
    less = number(state, e.toughness, scene)
    if less >= 0 or isinstance(e.what, str):
        return state if isinstance(e.what, str) else _swell(state, e, scene)
    ids = {t.id for t in scene.item.targets}
    what = exact(state, e.what, me=scene.me, x=scene.x)

    if e.target:
        return _die(state, lambda t: t.id in ids and _size(t) + less <= 0, scene)
    fit = {t.id for s, whose in ((state.me, YOU), *((o, v.OPPONENT) for o in state.others)) for t in s.battlefield
           if matches(what, t.card, thing=t, whose=whose)}
    return _die(state, lambda t: t.id in fit and _size(t) + less <= 0, scene)




def _swell(state: State, e: v.Boost, scene: Scene) -> State:
    more, quick = number(state, e.power, scene), "haste" in e.keywords
    what, aimed = exact(state, e.what, me=scene.me, x=scene.x), {t.id for t in scene.item.targets}                   # type: ignore[arg-type]
    fit = {t.id for t in state.me.battlefield if t.card.is_creature and (t.id in aimed if e.target else matches(what, t.card, thing=t, whose=YOU))}
    if not fit or more <= 0 and not quick:
        return state
    if quick:
        state = state.with_me(battlefield=tuple(replace(t, sick=False) if t.id in fit else t for t in state.me.battlefield))
    return replace(state, swollen=(*state.swollen, *((i, more) for i in sorted(fit)))) if more > 0 else state


def _if(state: State, e: v.If, scene: Scene) -> State:
    yes = holds(state, e.condition, me=scene.me, x=scene.x, was=scene.was, it=scene.item.cause, aim=scene.aim)
    return resolve(state, e.then if yes else e.otherwise, scene)


def _may(state: State, e: v.May, scene: Scene) -> State:
    """Only if the plan says yes. Its price is paid now, as the payer thinks best; what cannot be paid is not done."""
    a, about = scene.item.action, scene.item.cause
    said = next((p for p in (a.picks if a else ()) if p.what == "may" and p.of == scene.asks
                 and (not p.refs or about is not None and meant(p.refs[0], about))), None)
    if a is None:
        return stop(state, "whether we do it")                                # nobody planned it: neither yes nor no is known
    if said is None or said.word != "yes":
        return resolve(state, e.otherwise, scene)
    if e.giving:
        if (gone := scene.pick("discard")) is None or any(state.zone_of(r.id) != "hand" for r in gone.refs):
            return resolve(state, e.otherwise, scene)
        state = discarded(state, gone.refs, a)
    if e.cost:
        p = pay(state, cost_of(e.cost * number(state, e.times, scene)))
        if p is None:
            return resolve(state, e.otherwise, scene)
        state = tapped(_priced(state, p), _tapped_by(state, p.steps), a)
    return resolve(state, e.effects, scene)


def _priced(state: State, p: Payment) -> State:
    """Paid while something resolves: kept, for the link sends it with the play that led here."""
    return replace(paid(state, p), prices=(*state.prices, p))


def _tapped_by(state: State, steps: tuple) -> tuple[Thing, ...]:
    return tuple(t for s in steps if taps(state, s) and (t := state.thing(s.source.id)) is not None)


def _choose(state: State, e: v.Choose, scene: Scene) -> State:
    pick = scene.pick("mode")
    if pick is None:
        return stop(state, "no mode chosen") if e.least else state
    return resolve(state, tuple(x for k in pick.word.split(",") if k for x in e.modes[int(k)]), scene)


def _grant(state: State, e: v.Grant, scene: Scene) -> State:
    if e.what == "target" and isinstance(e.gives, v.Trigger):
        if not scene.item.targets:
            return stop(state, "which creature it is about")
        e = replace(e, what=scene.item.targets[0].id, by=scene.item.card.name if e.by else "")
    elif e.what == "target" and isinstance(e.gives, v.CastFromGraveyard):
        if not scene.item.targets:
            return stop(state, "which card it is about")
        e = replace(e, gives=replace(e.gives, what=v.Filter(name=scene.item.targets[0].name)))
    return replace(state, grants=(*state.grants, e))


def _imprint(state: State, e: v.Imprint, scene: Scene) -> State:
    state, colours = imprinted(state, scene.item.action)
    return changed(state, scene.me.id, imprint=colours) if scene.me and colours else state


def _exile_and_hold(state: State, e: v.ExileObject, scene: Scene) -> State:
    """A permanent that lends the abilities of what it exiled remembers it."""
    after = _remove("exile")(state, e, scene)
    if scene.me and scene.aim and any(isinstance(s, v.AbilitiesOf) and s.zone != v.BATTLEFIELD for s in scene.me.card.static):
        after = changed(after, scene.me.id, holds=(*scene.me.holds, scene.aim.card.name))
    return after


def _owed(state: State, e: v.NextUpkeep, scene: Scene) -> State:
    """What loses us the game then unless we pay, and the cards we must draw: a library may be too small for them. All else that waits for
    the upkeep has no weight for this turn's planning."""
    if not scene.item.mine:
        return state
    return replace(state, owed=(*state.owed, *(x.unless_paid for x in e.effects if isinstance(x, v.LoseGame))), promised=state.promised + v.promised((e,)))


def _nothing(state: State, e: object, scene: Scene) -> State:
    """Later, or without weight for this turn's planning: scry, boosts, parts said to be left out."""
    return state


def _copies(state: State, e: MakeCopies, scene: Scene) -> State:
    made = tuple(replace(e.item, id=f"copy:{k}:{e.item.id}", is_copy=True) for k in range(e.n))
    return replace(state, stack=(*made, *state.stack))


_DO: dict[type, Callable[..., State]] = {
    v.AddMana: _add_mana, v.Search: _search, v.Draw: _draw, v.DrawForLife: _draw_for_life, v.ExileThenHand: _exile_then_hand,
    v.ExileUntilNamed: exile_until_named, v.ExileUntilRepeat: exile_until_repeat, v.NewHands: _new_hands, v.Discard: _discard,
    v.Return: _return, v.Mill: _mill, v.LoseLife: _lose_life, v.GainLife: _gain_life, v.Damage: _damage, v.Untap: _untap, v.Counter: _counter,
    v.ChangePlaces: _change_places, v.Bounce: _remove("hand"), v.Destroy: _remove("graveyard"), v.ExileObject: _exile_and_hold, v.MakeSacrifice: _sacrifice,
    v.NewTargets: _new_targets, v.GainControl: _gain_control, v.BecomeCopy: _become_copy, v.Attach: _attach, v.Tap: _tap,
    v.DigForLife: dig_for_life, v.RevealUntil: _reveal_until, v.ExileTopToPlay: _to_play, v.PutFromHand: _put_from_hand,
    v.Choose: _choose, v.Imprint: _imprint,
    v.MakeToken: _token, v.Amass: _amass, v.PutCounters: _counters, v.If: _if, v.May: _may, v.NextUpkeep: _owed, v.Boost: _boost,
    v.Scry: _nothing, v.ShuffleItself: _nothing, v.Unsaid: lambda s, e, c: s if e.trifle else stop(s, e.text),
    v.Dig: _dig,
    v.GiveItself: lambda s, e, c: move(s, (c.me.ref,), "gone") if c.me else s,
    MakeCopies: _copies,
    v.WinGame: lambda s, e, c: replace(s, won=True),
    v.ExtraTurn: lambda s, e, c: replace(s, turns=(e.lose_after, *s.turns)) if c.item.mine else s,
    v.Grant: _grant,
    DamageOne: damage_one, DoubleOwnPower: double_own_power, NthThisTurn: lambda s, e, c: nth_this_turn(s, e, c, resolve),
    SearchToSelf: lambda s, e, c: to_self(s, _search(s, e, c), c),
    **_CHIEFS, **standing.DO,
}


__all__ = ["Scene", "resolve"]
