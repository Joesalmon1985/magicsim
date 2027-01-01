"""Casting, entering, and what they set off: how a spell gets on the stack, how a permanent comes in, which triggers follow."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, fields, is_dataclass
from dataclasses import replace as fresh_copy          # a Card keeps what it worked out once: that must not be handed on
from functools import lru_cache

from ..cards import vocabulary as v
from ..cards.card import Card, make, parts_of
from ..cards.from_grave import SACRIFICED
from ..cards.vocabulary import SELF, YOU
from ..cards.words_more import AreLands, ComesWith, EminenceTrigger, GivesStorm, MANA_SPENT, OneMoreCounter
from ..cards.words_standing import ChoosesColour
from .standing import counters_on
from .move import changed, move, put
from .rules import amount, best_card_type, best_type, holds, matches
from .state import Action, Item, Ref, Spend, State, Thing, UNNAMED, replace


@dataclass(frozen=True)
class MakeCopies:
    """Storm: no word of the cards, since its number is counted when the spell is cast."""
    item: Item
    n: int


def stop(state: State, why: str) -> State:
    return replace(state, stopped=why if state.stopped is UNNAMED else state.stopped or why)


def safe(state: State) -> bool:
    return any(isinstance(s, v.CannotLose) and who == state.me.name for s, who in state.statics)


def hurt(state: State, n: int, damage: bool = False) -> State:
    if damage and safe(state):
        n = min(n, max(0, state.me.life - 1))
    return life_paid(replace(state.with_me(life=state.me.life - n), lost=state.me.life <= n and not safe(state)), n)


NOTHING = make("life", "", "Kindred")                # stands for "that much life" as what a trigger speaks of


def life_paid(state: State, n: int) -> State:
    """We lost or paid so much life."""
    if n > 0:
        much = Thing(f"{v.OWN_LIFE_LOST}:{n}", NOTHING, counters=((v.THAT_MUCH, n),))
        for t in state.me.battlefield:
            if not t.card.known:
                for trig in t.card.triggers:
                    if trig.when == v.OWN_LIFE_LOST and holds(state, trig.condition, me=t):
                        state = trigger(state, t, trig, None, much)
    return state


def with_counters(counters: tuple[tuple[str, int], ...], kind: str, n: int) -> tuple[tuple[str, int], ...]:
    """One of +1/+1 takes one of -1/-1 away, and itself."""
    now = dict(counters)
    now[kind] = now.get(kind, 0) + n
    if (gone := min(now.get("+1/+1", 0), now.get("-1/-1", 0))) > 0:
        now = {k: left for k, c in now.items() if (left := c - gone * (k in ("+1/+1", "-1/-1")))}
    return tuple(sorted(now.items()))


@lru_cache(maxsize=512)
def differing(card: Card, but: v.But) -> Card:
    """The card as this copy has it."""
    if fresh_copy(but, tapped=False, counters=()) == v.But() or but.if_noncreature and card.is_creature:
        return card
    types = (card.types | {t for t in but.types if t in v.PERMANENT_TYPES}) - ({v.CREATURE} if but.no_creature else set())
    line = " ".join((*card.supers, *types)) + " - " + " ".join((*card.subtypes, *(t for t in but.types if t not in v.PERMANENT_TYPES)))
    new = make(card.name, "", line)
    size = tuple(int(n) for n in but.pt.split("/")) if but.pt else (card.power, card.toughness)
    return fresh_copy(card, types=new.types, subtypes=new.subtypes, power=size[0], toughness=size[1], supers=card.supers - ({v.LEGENDARY} if but.not_legendary else set()),
                         keywords=card.keywords | set(but.keywords), extra_colours=card.extra_colours + but.colours)


@lru_cache(maxsize=512)
def of_kind(card: Card, kind: str) -> Card:
    """The card once a creature type is named for it: its statics and triggers speak of that type, and what its abilities count. What its mana
    may be spent on does so by itself (mana.py)."""
    def said(x: object) -> object:
        if isinstance(x, tuple):
            return tuple(kind if y == v.CHOSEN else said(y) for y in x)
        if is_dataclass(x) and not isinstance(x, type):
            return fresh_copy(x, **{f.name: said(getattr(x, f.name)) for f in fields(x) if f.init})                # type: ignore[type-var]
        return x
    static, triggers = said(card.static), said(card.triggers)
    def made(e: v.Effect) -> v.Effect:
        return fresh_copy(e, any=said(e.any)) if isinstance(e, v.AddMana) else said(e)                            # type: ignore[arg-type, return-value]
    abilities = tuple(fresh_copy(a, effects=tuple(made(e) for e in a.effects)) for a in card.abilities)
    if (static, triggers, abilities) == (card.static, card.triggers, card.abilities):
        return card
    return fresh_copy(card, static=static, triggers=triggers, abilities=abilities)


def discarded(state: State, refs: tuple[Ref, ...], action: Action | None) -> State:
    things = tuple(t for t in state.hand if t.id in {r.id for r in refs})
    return happened(move(state, refs, "graveyard"), v.DISCARDED, things, action)


def cast_happens(state: State, item: Item) -> State:
    """A spell of ours is now on the stack: counted, copied by storm, and what triggers on casting goes above it."""
    storm = state.table_casts
    state = replace(state, stack=(item, *state.stack), casts=state.casts + 1,
                    table_casts=state.table_casts + 1, creature_casts=state.creature_casts + item.card.is_creature)
    state = replace(state, our_casts=(*state.our_casts, item.card))
    what = item.thing or Thing(item.id, item.card)
    if item.action is not None:
        for trig in item.card.triggers:
            if trig.when == v.SPELL_CAST and trig.what == SELF and holds(state, trig.condition, was=was_of(state, item)):
                state = trigger(state, what, trig, item.action, what)
    state = happened(state, v.SPELL_CAST, (what,), item.action, was_of(state, item))
    if "storm" in item.card.keywords or any(isinstance(s, GivesStorm) and who == state.me.name and matches(s.what, item.card) for s, who in state.statics):
        copies = Item(f"storm:{item.id}", item.card, True, state.me.name, (MakeCopies(item, storm),), False, source=item.id)    # type: ignore[arg-type]
        state = replace(state, stack=(copies, *state.stack))
    return state


def imprinted(state: State, action: Action | None) -> tuple[State, str]:
    """The chosen card goes to exile; its colours stay with the permanent."""
    chosen = action.pick("imprint") if action else None
    if chosen is None:
        return state, ""
    return move(state, chosen.refs, "exile"), "".join(c for r in chosen.refs if (t := state.thing(r.id)) for c in sorted(t.card.colours))


def was_of(state: State, item: Item) -> frozenset[str]:
    """What can be said of how this spell was cast."""
    words = {"cast"}
    if state.casts == 2:
        words.add("their second this turn")
    if item.free:
        words.add("cast without mana")
    if item.zone == "graveyard":
        words.add("cast from a graveyard")
    if item.zone in ("graveyard", "exile", "command"):
        words.add("cast from elsewhere")
    if (a := item.action) is not None:
        words |= parts_of(item.way)
        if item.free and a.source is not None and a.source.name != item.card.name:
            return frozenset(words)
        spent = "".join(s.colour for s in a.payment.steps if isinstance(s, Spend))
        words |= {f"{{{c}}}" * 2 + " spent" for c in "WUBRG" if spent.count(c) >= 2}
        if any(t.id in {b.id for b in state.me.battlefield} for t in a.targets):
            words.add("a target is ours")
    return frozenset(words)


def copies_of(card: Card) -> v.Filter | None:
    """What this spell makes a token copy of."""
    return next((e.copy_of for e in card.cast if isinstance(e, v.MakeToken) and isinstance(e.copy_of, v.Filter)), None)


def _copied(state: State, trig: v.Trigger) -> tuple[Ref, ...]:
    """Nobody said which spell it copies: one of ours that makes a copy of a creature, which may be this one; else the last of ours."""
    what = next((e.what for e in trig.effects if isinstance(e, v.NewTargets) and e.copy and isinstance(e.what, v.Filter)), None)
    fit = [i for i in state.stack if what is not None and i.mine and i.is_spell and matches(what, i.card)]
    return tuple(Ref(i.id, i.card.name) for i in sorted(fit, key=lambda i: copies_of(i.card) is None)[:1])


def trigger(state: State, thing: Thing, trig: v.Trigger, action: Action | None = None, cause: Thing | None = None) -> State:
    """On the stack, with the targets the action holds for it; without a legal target it never gets there."""
    targets: tuple[Ref, ...] = ()
    if trig.once:
        mark = f"once:{thing.id}:{trig.when}"
        if mark in state.used:
            return state
        state = replace(state, used=(*state.used, mark))
    if action is not None:
        if action.pick("none", thing.card.name) is not None:
            return state
        pick = action.pick("target", thing.card.name)
        targets = pick.refs if pick else ()
    targets = targets or _copied(state, trig)
    by = cause if cause is not None else thing
    twice = 1 + sum(isinstance(s, v.ExtraTrigger) and who == state.me.name and matches(s.what, thing.card, thing=thing)
                    and s.when in ("", trig.when) and matches(s.cause, by.card, thing=by) for s, who in state.statics)
    for _ in range(twice):
        item = Item(f"trigger:{thing.id}:{len(state.stack)}", thing.card, True, state.me.name, trig.effects, False, action, targets,
                    source=thing.id, thing=thing, cause=cause if cause is not None else thing)
        state = replace(state, stack=(item, *state.stack))
    return state


def happened(state: State, when: str, things: Iterable[Thing], action: Action | None, was: frozenset[str] = frozenset()) -> State:
    """This happened to these things by our doing: every trigger of our permanents that speaks of it."""
    above = tuple(t for t in state.me.command if any(isinstance(x, EminenceTrigger) for x in t.card.triggers))      # from the command zone too
    watch = (*state.me.battlefield, *above)
    for it in things:
        for t in watch:
            for trig in t.card.triggers:
                if t in above and not isinstance(trig, EminenceTrigger):
                    continue
                if trig.when == when and trig.who in (YOU, v.EACH) and not isinstance(trig.what, str) \
                        and matches(trig.what, it.card, thing=it, asker=t.card) and not (trig.what.other and t.id == it.id) \
                        and holds(state, trig.condition, me=t, was=was):
                    state = trigger(state, t, trig, action, it)
        for g in state.grants:
            if isinstance(g.gives, v.Trigger) and g.what == "ours" and g.gives.when == when and matches(g.gives.what, it.card, thing=it):
                state = trigger(state, it, g.gives, action, it)                # for the rest of the turn (Glimpse of Nature)
    return state


def tapped(state: State, things: Iterable[Thing], action: Action | None) -> State:
    """What triggers on tapping: of the permanent itself, and of others that watch it."""
    for t in things:
        for trig in t.card.triggers:
            if trig.when == v.TAPPED and trig.what == SELF:
                state = trigger(state, t, trig, action, t)
    return happened(state, v.TAPPED, things, action)


def _kept_out(state: State, thing: Thing, zone: str) -> State | None:
    """A lock keeps it from entering unless it was cast: it stays where it is, or is exiled."""
    for s, _ in state.statics:
        if isinstance(s, v.StaysOut) and not thing.token and (not s.zones or zone in s.zones) and matches(s.what, thing.card, thing=thing):
            if s.exiled or zone != v.LIBRARY:
                return put(state, (thing,), "exile" if s.exiled else zone)
            return replace(state.with_me(library_size=state.me.library_size + 1), unseen=state.unseen | {thing.card.name})
    return None


def spent_on(action: Action | None) -> int:
    """The mana that was paid to cast this."""
    return sum(isinstance(s, Spend) for s in action.payment.steps) if action is not None else 0


def extra_counters(state: State) -> int:
    return sum(isinstance(s, OneMoreCounter) and who == state.me.name for s, who in state.statics)


def _more_counters(state: State, thing: Thing, counters: tuple[tuple[str, int], ...]) -> tuple[tuple[str, int], ...]:
    """What our permanents add to those it enters with, and then one more of each kind there is."""
    for s, who in state.statics:
        if isinstance(s, ComesWith) and who == state.me.name and matches(s.what, thing.card, thing=thing) \
                and not (s.what.other and any(x is s for x in thing.card.static)):
            counters = with_counters(counters, s.kind, amount(state, s.n))
    for kind, n in counters:
        if n > 0 and (more := counters_on(state, thing, kind, n) - n):
            counters = with_counters(counters, kind, more)
    return counters


def silent(state: State, when: str, thing: Thing) -> bool:
    """A lock in play: this happening to this permanent sets nothing off."""
    return any(isinstance(s, v.NoTriggers) and when in s.when and matches(s.what, thing.card, thing=thing) for s, _ in state.statics)


def _as_land(state: State, new: Thing) -> Thing:
    """What enters, as those see it who wait for a land."""
    if new.card.is_land or not any(isinstance(s, AreLands) and who == state.me.name and matches(s.what, new.card, thing=new) for s, who in state.statics):
        return new
    return replace(new, card=fresh_copy(new.card, types=new.card.types | {v.LAND}))


def enter(state: State, thing: Thing, action: Action | None, *, but: v.But = v.But(), was: frozenset[str] = frozenset(), zone: str = "") -> State:
    """A permanent of ours enters, with the choices the action holds; its triggers go on the stack. ``was``: how it was cast, if it was;
    ``zone``: where it comes from, if a lock may ask."""
    if not was and (out := _kept_out(state, thing, zone)) is not None:
        return out
    copies = next((e for e in thing.card.enters if isinstance(e, v.EntersAsCopy)), None)
    if copies is not None:
        chosen = action.pick("copy") if action else None
        if chosen is None and action is None:
            return stop(state, "what is copied")
        of = chosen and next((t for s in (state.me, *state.others) for t in s.battlefield if t.id == chosen.refs[0].id), None)
        if not of:                                                            # it stays as printed, and a 0/0 dies
            return put(state, (thing,), "graveyard" if thing.card.is_creature and not thing.card.toughness else "battlefield")
        thing = replace(thing, card=differing(of.card, copies.but))
    is_tapped, counters = thing.tapped or but.tapped, thing.counters
    for kind in but.counters:
        counters = with_counters(counters, kind, 1)
    x = action.x_of(thing.id) if action is not None and was else 0
    paying = action.pick("enter paying") if action else None
    for e in thing.card.enters:
        if isinstance(e, v.EntersTapped):
            if isinstance(e.unless, v.PayLife) and paying is not None and paying.word == "yes":
                state = hurt(state, amount(state, e.unless.n))
            elif e.unless is None or isinstance(e.unless, v.PayLife) or not holds(state, e.unless):        # type: ignore[arg-type]
                is_tapped = True
        elif isinstance(e, v.EntersWith):
            if isinstance(e.n, v.Value) and e.n.what == MANA_SPENT:
                n = spent_on(action) if was else 0
            else:
                n = amount(state, e.n, x=x)
            counters = with_counters(counters, e.kind, n)
        elif isinstance(e, v.EntersOnlyIf):
            if paying is None or not paying.refs:
                return put(state, (thing,), "graveyard")
            state = move(state, paying.refs, "graveyard") if isinstance(e.cost, v.Sacrifice) else discarded(state, paying.refs, action)
    counters = _more_counters(state, thing, counters)
    is_tapped = is_tapped or any(isinstance(s, v.EnterTapped) and who != state.me.name and matches(s.what, thing.card) for s, who in state.statics)
    choice = next((e for e in thing.card.enters if isinstance(e, v.ChoosesType)), None)
    named = "" if choice is None else best_card_type(state, choice.among) if choice.among else best_type(state)
    new = replace(thing, card=of_kind(thing.card, named) if named else thing.card, tapped=is_tapped, counters=counters, of_type=named)
    if any(isinstance(e, ChoosesColour) for e in thing.card.enters):
        new = replace(new, imprint=state.colours[:1])
    state = put(state, (new,), "battlefield")
    if "haste" in but.keywords:
        state = changed(state, new.id, sick=False)
    if but.until:
        state = changed(state, new.id, until=but.until if but.until == SACRIFICED else "exile")
    if silent(state, v.ENTERS, new):
        return state
    state = happened(state, v.ENTERS, (_as_land(state, new),), action, was)
    way = thing.card.way(action.ability) if action and was else None
    then = tuple(e for e in (way.then if way is not None else ()) if not isinstance(e, v.Attach))
    if then:
        state = trigger(state, new, v.Trigger(v.ENTERS, then), None, new)
    for e in thing.card.enters:
        if isinstance(e, v.Imprint):                                          # written "As it enters", but a trigger in the game
            state = trigger(state, new, v.Trigger(v.ENTERS, (e,)), action)
    for trig in thing.card.triggers:
        if (trig.when == v.ENTERS or trig.when == "chapter 1") and trig.what == SELF and holds(state, trig.condition, me=new, was=was):
            state = trigger(state, new, trig, action)
    return state


__all__ = ["MakeCopies", "cast_happens", "differing", "discarded", "enter", "extra_counters", "happened", "hurt", "spent_on", "imprinted", "safe", "silent", "stop", "tapped", "trigger", "was_of",
           "with_counters"]
