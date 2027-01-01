"""What the words of ``cards.words_standing`` do: statics under a condition, counters, damage, draws and life made larger, costs made
smaller, and the few spells that ask something of the whole board."""

from __future__ import annotations

from functools import lru_cache

from ..cards import vocabulary as v
from ..cards.words_more import OneMoreCounter
from ..cards.words_standing import (CheaperSelf, CopyOurTokens, DamageTimes, DrawsTwice, EachHurtsItsOwner, EquipFor, HalfCopies, Ignite, LifeAtLeast, MoreCounters, MoreLife,
                                    NoCreatureWhile, OfOneType, While, ZoneTax)
from .state import State, Thing, replace


# ---- statics under a condition -------------------------------------------------------------------------------------------
@lru_cache(maxsize=1024)
def _named(gives: v.Static, name: str) -> v.Static:
    """What speaks of the permanent itself, said of its name, so that those who collect statics need not know who said it."""
    if isinstance(gives, (v.Boost, v.ExtraTrigger)) and isinstance(gives.what, v.Filter) and gives.what.name == v.SELF:
        return replace(gives, what=replace(gives.what, name=name))
    return gives


def _true(state: State, condition: object, t: Thing) -> bool:
    from .rules import holds                                              # rules reads the state, which asks here
    if isinstance(condition, LifeAtLeast):
        return state.me.life >= condition.n
    return holds(state, condition, me=t)                                  # type: ignore[arg-type]


def conditional(state: State) -> list[tuple[v.Static, str]]:
    """The statics of ours whose condition holds now. Those of the opponents' permanents are not weighed: their conditions speak of
    what is theirs."""
    out = []
    for things, grave in ((state.me.battlefield, False), (state.me.graveyard, True)):
        for t in things:
            for s in t.card.static:
                if isinstance(s, While) and s.from_grave == grave and _true(state, s.condition, t):
                    gives = s.gives
                    while isinstance(gives, While):
                        gives = gives.gives if _true(state, gives.condition, t) else None       # type: ignore[assignment]
                    if gives is not None:
                        out.append((_named(gives, t.card.name), state.me.name))
    return out


def dormant(state: State, t: Thing) -> bool:
    """It is no creature now (a god without its devotion)."""
    for s in t.card.static:
        if isinstance(s, NoCreatureWhile):
            colours = set(s.condition.colours)
            return sum(bool(colours & set(p)) for x in state.me.battlefield if x.card.cost for p in x.card.cost.pips) < s.condition.n
    return False


# ---- what is made larger ---------------------------------------------------------------------------------------------------
def _ours(state: State, kind: type) -> list:
    return [s for s, who in state.statics if isinstance(s, kind) and who == state.me.name]


def counters_on(state: State, thing: Thing, kind: str, n: int, cost: bool = False) -> int:
    """So many counters are put instead of ``n``. We choose the order: first the additions, then the doublings. A level is no counter."""
    from .rules import matches
    if n <= 0 or kind == "level":
        return max(n, 0) if kind == "level" else n
    more, times = len(_ours(state, OneMoreCounter)), 1
    for s in _ours(state, MoreCounters):
        if (not s.kind or s.kind == kind) and not (cost and s.effects_only) and matches(s.what, thing.card, thing=thing):
            more, times = more + s.plus, times * s.times
    return (n + more) * times


def dealt(state: State, n: int, card: object, *, combat: bool = False, to_us: bool = False) -> int:
    """The damage a source of ours deals. Whom it hurts chooses the order, so the doublings come first."""
    from .rules import matches
    if n <= 0:
        return n
    more, times = 0, 1
    for s in _ours(state, DamageTimes):
        if not (combat and s.noncombat) and not (to_us and not s.ourselves) and matches(s.what, card):      # type: ignore[arg-type]
            more, times = more + s.plus, times * s.times
    return n * times + more


def drawn(state: State, n: int) -> int:
    return n << len(_ours(state, DrawsTwice))


def gained(state: State, n: int) -> int:
    if n <= 0:
        return n
    more, times = 0, 1
    for s in _ours(state, MoreLife):
        more, times = more + s.plus, times * s.times
    return (n + more) * times


# ---- what is made cheaper --------------------------------------------------------------------------------------------------
def cheaper(state: State, thing: Thing) -> int:
    """The generic mana this spell of ours costs less by what it says itself, and by the zone it is cast from."""
    from .rules import matches, power
    less = 0
    for s in thing.card.static:
        if isinstance(s, CheaperSelf):
            fit = [t for t in state.me.battlefield if matches(s.what, t.card, thing=t)]
            if s.measure == "greatest power":
                less += max((power(state, t) for t in fit), default=0)
            elif s.measure == "power":
                less += sum(max(0, power(state, t)) for t in fit)
            else:
                less += sum(t.card.value for t in fit) if s.measure == "value" else len(fit)
    if zoned := _ours(state, ZoneTax):
        zone = state.zone_of(thing.id)
        less -= sum(s.n for s in zoned if zone in s.zones)
    return less


def equips_free(state: State, ability: v.Ability) -> bool:
    return bool(_ours(state, EquipFor)) and ability.key == "equip"


# ---- spells that ask something of the whole board ----------------------------------------------------------------------------
def _safe(t: Thing) -> bool:
    return "indestructible" in t.card.keywords


def _of_one_type(state: State, e: OfOneType, scene) -> State:
    from .effects import _die, _draw
    from .move import move
    from .rules import matches
    everyone = [t for s in (state.me, *state.others) for t in s.battlefield]
    kinds = sorted({k for t in everyone for k in t.card.subtypes if t.card.is_creature or e.does == "draw"}) or [""]

    def of(t: Thing, kind: str) -> bool:
        return bool(kind) and matches(v.Filter(subtypes=(kind,)), t.card, thing=t)

    def worth(kind: str) -> int:
        if e.does == "draw":
            return sum(of(t, kind) for t in state.me.battlefield)
        gone = lambda side: sum(t.card.is_creature and not of(t, kind) and (e.does != "destroy others" or not _safe(t)) for t in side.battlefield)   # noqa: E731
        return sum(map(gone, state.others)) - gone(state.me)

    kind = max(kinds, key=worth)
    if e.does == "draw":
        return _draw(state, v.Draw(worth(kind)), scene)
    if e.does == "destroy others":
        return _die(state, lambda t: not of(t, kind) and not _safe(t), scene)

    def goes(t: Thing) -> bool:
        return t.card.is_creature and not of(t, kind)
    refs = tuple(t.ref for t in state.me.battlefield if goes(t))
    state = replace(state, others=tuple(replace(o, battlefield=tuple(t for t in o.battlefield if not goes(t)),
                                                hand_size=o.hand_size + sum(goes(t) and not t.token for t in o.battlefield)) for o in state.others))
    return move(state, refs, "hand") if refs else state


def _ignite(state: State, e: Ignite, scene) -> State:
    from .effects import _damage, _die, _size
    from .enter import stop
    from .rules import power
    me = scene.aim and state.thing(scene.aim.id)
    if me is None:
        return stop(state, "whose power it is")
    n = max(0, power(state, me))
    much = dealt(state, n, scene.item.card)
    state = _die(state, lambda t: t.id != me.id and _size(t) <= much and not _safe(t), scene)
    return _damage(state, v.Damage(n, to="each opponent"), scene)


def _tokens(state: State, card: object, n: int) -> State:
    from .enter import enter
    from .making import MOST_TOKENS, _name, _times
    for _ in range(n * _times(state)):
        if sum(t.token for t in state.me.battlefield) < MOST_TOKENS:
            state = enter(state, Thing(_name(state, card.name), card, token=True), None)       # type: ignore[attr-defined]
    return state


def _copy_our_tokens(state: State, e: CopyOurTokens, scene) -> State:
    for t in [t for t in state.me.battlefield if t.token]:
        state = _tokens(state, t.card, 1)
    return state


def _half_copies(state: State, e: HalfCopies, scene) -> State:
    from .effects import _die
    from .enter import differing, stop
    aim = scene.aim
    if aim is None:
        return stop(state, "what is cut in two")
    if _safe(aim):
        return state
    ours = any(t.id == aim.id for t in state.me.battlefield)
    state = _die(state, lambda t: t.id == aim.id, scene)
    if not ours:
        return state
    size = f"{((aim.card.power or 0) + 1) // 2}/{((aim.card.toughness or 0) + 1) // 2}"
    return _tokens(state, differing(aim.card, v.But(pt=size)), 2)


def _each_hurts_its_owner(state: State, e: EachHurtsItsOwner, scene) -> State:
    from .enter import hurt
    from .events import life_changed
    own = sum(t.card.is_creature for t in state.me.battlefield)
    theirs = [dealt(state, sum(t.card.is_creature for t in o.battlefield), scene.item.card) for o in state.others]
    state = replace(state, others=tuple(replace(o, life=o.life - n) for o, n in zip(state.others, theirs)))
    for n in theirs:
        state = life_changed(state, v.LIFE_LOST, n, scene.item.action)
    return hurt(state, dealt(state, own, scene.item.card, to_us=True), damage=True) if own else state


DO = {OfOneType: _of_one_type, Ignite: _ignite, CopyOurTokens: _copy_our_tokens, HalfCopies: _half_copies, EachHurtsItsOwner: _each_hurts_its_owner}

__all__ = ["DO", "cheaper", "conditional", "counters_on", "dealt", "dormant", "drawn", "equips_free", "gained"]
