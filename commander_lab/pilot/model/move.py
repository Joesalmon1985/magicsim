"""Cards going from one zone to another. Every zone change of ours is made here."""

from __future__ import annotations

from collections import Counter as Bag
from functools import lru_cache

from ..cards import find
from ..cards import vocabulary as v
from ..cards.card import Card
from .chance import used
from .rules import all_abilities
from .state import LIB, Payment, Ref, Spend, State, Convoke, Tap, Thing, UNKNOWN, added, spent, replace


def leave(state: State, ids: set[str]) -> tuple[State, tuple[Thing, ...]]:
    """Take these cards out of wherever they are; they are returned in the order of the zones."""
    state, out = used(state, ids) if state.lots else state, []

    def keep(zone: tuple[Thing, ...]) -> tuple[Thing, ...]:
        out.extend(t for t in zone if t.id in ids)
        return tuple(t for t in zone if t.id not in ids) if out else zone
    hand = keep(state.hand)
    me = replace(state.me, battlefield=keep(state.me.battlefield), graveyard=keep(state.me.graveyard),
                 command=keep(state.me.command), exile=keep(state.me.exile), hand_size=len(hand))
    return replace(state, hand=hand, me=me), tuple(out)


def put(state: State, things: tuple[Thing, ...], zone: str) -> State:
    """Into a zone, as new objects: untapped, without counters. "gone": an opponent has it now. A commander goes to the command zone instead of grave or exile."""
    if zone == "graveyard" and exiled_instead(state):
        zone = "exile"
    if zone == "gone":
        return _given(state, things)
    for t in things:
        if t.token and zone != "battlefield":
            continue
        to = "command" if t.commander and zone in ("graveyard", "exile") else zone
        clean = Thing(t.id, t.card, fell=t.fell and to == "graveyard", commander=t.commander, token=t.token, imprint=t.imprint if to == "battlefield" else "",
                      sick=to == "battlefield" and "haste" not in t.card.keywords, tapped=t.tapped and to == "battlefield",
                      counters=t.counters if to == "battlefield" else (), of_type=t.of_type if to == "battlefield" else "")
        if to == "hand":
            state = replace(state, hand=(*state.hand, clean), me=replace(state.me, hand_size=len(state.hand) + 1))
        else:
            state = state.with_me(**{to: (*getattr(state.me, to), clean)})
    return state


def _given(state: State, things: tuple[Thing, ...]) -> State:
    """An opponent has these now: which of them is not known here, so the first still in the game."""
    to = next((o for o in state.others if o.life > 0 and not o.lost), None)
    return state if to is None else replace(state, others=tuple(
        replace(o, battlefield=(*o.battlefield, *(replace(t, attached="") for t in things))) if o is to else o for o in state.others))


def exiled_instead(state: State) -> bool:
    """A lock in play: our cards never reach the graveyard."""
    return any(isinstance(s, v.ExiledInstead) and (s.who == v.EACH or who != state.me.name) for s, who in state.statics)


def move(state: State, refs: tuple[Ref, ...], zone: str) -> State:
    if not refs:
        return state
    fell = {t.id for t in state.me.battlefield} if zone == "graveyard" else set()
    state, things = leave(state, {r.id for r in refs})
    return put(state, tuple(replace(t, fell=True) if t.id in fell else t for t in things), zone)


def from_library(state: State, name: str) -> tuple[State, Thing]:
    """A card of ours out of the library, by name: its id is not known before the engine shows it."""
    copies = dict(state.more).get(name, 0) if name in state.unseen else 0          # another one is left behind: Forest after Forest
    places = state.places if copies or state.more else {}
    thing = Thing(LIB + name if LIB + name not in places else f"{LIB}{name}#{copies}", find(name))
    top = tuple(n for n in state.top if n != name)
    return replace(state, unseen=state.unseen if copies else state.unseen - {name}, top=top,
                   more=tuple((n, k - (n == name)) for n, k in state.more if n != name or k > 1) if copies else state.more,
                   me=replace(state.me, library_size=max(0, state.me.library_size - 1))), thing


def changed(state: State, id: str, **how: object) -> State:
    """One permanent of ours, altered."""
    return state.with_me(battlefield=tuple(replace(t, **how) if t.id == id else t for t in state.me.battlefield))   # type: ignore[arg-type]


def underneath(state: State, ref: Ref) -> State:
    """To the bottom of the library: somewhere in it for us, and on top only if nothing else is left."""
    state, things = leave(state, {ref.id})
    for t in things:
        if not t.token:
            state = replace(state, top=state.top if state.me.library_size else (t.card.name,), unseen=state.unseen | {t.card.name},
                            me=replace(state.me, library_size=state.me.library_size + 1))
    return state


def on_top_of_library(state: State, refs: tuple[Ref, ...]) -> State:
    state, things = leave(state, {r.id for r in refs})
    for t in things:
        if not t.token:
            state = replace(state, top=(t.card.name, *state.top), unseen=state.unseen | {t.card.name},
                            me=replace(state.me, library_size=state.me.library_size + 1))
    return state


def steps_of(payment: Payment) -> tuple[Tap | Spend | Convoke, ...]:
    """Every step flat, in the order the engine asks: a filter, then what feeds it."""
    out: list[Tap | Spend | Convoke] = []
    for s in payment.steps:
        out.append(s)
        if isinstance(s, Tap):
            out += steps_of(Payment(s.feeds))
    return tuple(out)


@lru_cache(maxsize=None)
def worth_in_grave(card: Card) -> float:
    """Permanents that stay are dead there; cheap spells are what an escape wants."""
    if any(isinstance(e, v.WinGame) for e in (*card.cast, *(e for t in card.triggers for x in t.effects
                                                            for e in ((*x.then, *x.otherwise) if isinstance(x, v.If) else (x,))))):
        return 5.0
    return 0.0 if card.is_land else max(0.1, 1.0 + bool(card.mana_abilities) + 1.0 * (not card.is_permanent) - 0.2 * card.value)


@lru_cache(maxsize=None)
def _taps_another(card: Card) -> bool:
    return any(isinstance(c, v.TapOther) for a in card.mana_abilities for c in a.extra)


def taps(state: State, s: Spend | Tap | Convoke) -> bool:
    """Whether this part of a payment taps its source. What is paid for with mana, or by tapping
    another, may have no {T} among its costs: it stays as it is."""
    if isinstance(s, Spend):
        return False
    if isinstance(s, Convoke) or (thing := state.thing(s.source.id)) is None:
        return True
    if not s.feeds and not _taps_another(thing.card):
        return True
    made = [a for a in all_abilities(state, thing) if a.is_mana]
    return s.ability >= len(made) or any(isinstance(c, v.TapSelf) for c in made[s.ability].extra)


def _used(state: State, s: Tap) -> v.Ability | None:
    if (thing := state.thing(s.source.id)) is None:
        return None
    made = [a for a in all_abilities(state, thing) if a.is_mana]
    return made[s.ability] if s.ability < len(made) else None


def paid(state: State, p: Payment) -> State:
    """The position after a payment: mana spent, sources tapped or gone, life lost, cards given up."""
    pool, tapped, flat, tied, once = state.pool, {r.id for r in p.tapped}, steps_of(p), "", set[str]()
    for s in flat:
        if isinstance(s, Tap):
            pool = added(pool, s.makes)
            if (a := _used(state, s)) is not None:
                tied += s.makes if a.bound else ""
                once |= {s.source.id} if a.per_turn else set()
        if taps(state, s):
            tapped.add(s.source.id)
    for s in flat:
        if isinstance(s, Spend):
            pool = spent(pool, s.colour)
    if tied:                                                             # what is over of it can be spent on little
        over = "".join(((Bag(pool) - Bag(state.pool)) & Bag(tied)).elements())
        pool, state = "".join(sorted((Bag(pool) - Bag(over)).elements())), replace(state, bound=added(state.bound, over))
    if once:
        state = replace(state, used=tuple(sorted({*state.used, *once})))
    me = state.me
    field = tuple(replace(t, tapped=True) if t.id in tapped else t for t in me.battlefield) if tapped else me.battlefield
    state = replace(state, pool=pool, me=replace(me, battlefield=field, life=me.life - p.life))
    state = move(state, (*p.sacrificed, *p.discarded), "graveyard")
    state = replace(state, milled=state.milled - sum(r == UNKNOWN for r in p.exiled))
    return move(move(state, p.exiled, "exile"), p.returned, "hand")


def hand_gone(state: State) -> State:
    """Our whole hand went: the cards drawn without a name with it. They lie in the graveyard now, still without one."""
    return replace(state, drawn=0, milled=state.milled + state.drawn * (not exiled_instead(state))) if state.drawn else state


__all__ = ["changed", "exiled_instead", "hand_gone", "from_library", "leave", "move", "paid", "put", "steps_of", "taps", "worth_in_grave", "underneath", "on_top_of_library"]
