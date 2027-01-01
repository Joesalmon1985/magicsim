"""An Action in the engine's words: what is sent when it starts."""

from __future__ import annotations

import re
from collections import Counter as Bag

from ..cards import find
from ..cards.card import parts_of
from ..cards.generic import catalogue
from ..cards.text import effects_said, said_of
from ..cards.vocabulary import HAND, Ability, AddCounters, AddMana, Effect, PayLife, RemoveCounters, TapOther, TapSelf
from ..model.apply import apply, paid_later
from ..model.legal import refused
from ..model.mana import abilities_of, outputs, source, usable
from ..model.pay import fresh
from ..model.state import Action, Kind, Payment, Pick, Spend, State, Tap, Thing, replace
from ..wire import answers as w
from ..wire.prompts import Option


def entries(payment: Payment, state: State | None = None) -> tuple[str, ...]:
    """The payment as the bridge carries it out, one entry for each time it is asked.

    Mana made while paying is spent by the engine itself, so only mana that floated before is named, and it goes first. A
    filter is followed by what pays for it. Creatures for convoke come last. A colour that is named pays all it can: first go those of
    which nothing is to be left.
    """
    made: Bag = Bag()
    floating, taps, convoked = [], [], []
    for s in payment.steps:                                                 # in the order of ``carried_out``
        if isinstance(s, Spend):
            if made[s.colour]:
                made[s.colour] -= 1
            else:
                floating.append(s.colour)
        elif isinstance(s, Tap):
            taps += _tap(s, state)
            made.update(fresh(s))
        else:
            convoked.append(w.convoke(s.source.id, s.pays) if s.pays != "1" else f"convoke:{s.source.id}")
    pool = state.pool if state is not None else ""
    floating = sorted(floating, key=lambda c: (floating.count(c) < pool.count(c), c == "C"))
    return (*(w.POOL[c] for c in floating), *taps, *convoked)


def _number(s: Tap, state: State | None) -> int:
    """The bridge counts the mana abilities that can be used now, we count all: of a tapped land that may be sacrificed the last is its first."""
    thing = state.thing(s.source.id) if state is not None else None
    if state is None or thing is None:
        return s.ability
    def offered(k: int, a: Ability) -> bool:
        with_others = any(isinstance(c, TapOther) for c in a.extra)
        return usable(state, thing, a) and (not with_others or source(state, thing, a, k, True) is not None)
    return sum(offered(k, a) for k, a in enumerate(abilities_of(state, thing)[:s.ability]))


def _tap(s: Tap, state: State | None) -> list[str]:
    out = [w.tap(s.source.id, _number(s, state) if s.many else None)]
    over = Bag(c for f in s.feeds if isinstance(f, Tap) for c in fresh(f))
    for f in s.feeds:
        if isinstance(f, Tap):
            out += _tap(f, state)
        elif over[f.colour]:
            over[f.colour] -= 1
        else:
            out.append(w.POOL[f.colour])
    return out


APART = ("overload", "bestow", "flashback", "escape", "harmonize")          # to the engine a spell of its own beside the plain one


def words_of(action: Action, offered: Option | None) -> str:
    """The engine's words for the ability we mean."""
    if action.kind is Kind.CAST and action.source is not None and (key := next((x for x in APART if x in parts_of(action.ability)), "")):
        return key if any(x.key in APART for x in find(action.source.name).ways) else ""       # else there is but one
    if action.source is None or action.kind is not Kind.ACTIVATE or offered is None:
        return ""
    key, _, lender = action.ability.partition(" of ")                         # an ability it has of another permanent stands in that one's words
    card = find(lender or action.source.name)
    ability = card.ability(key)
    if ability is None:
        return "encore " if key == "encore" else ""                          # given to it for the turn: the engine prints it as its own
    if ability.zone == HAND:                                                 # its words may stand in tags; unnamed, the bridge takes the cast
        return ability.cost
    loyalty = next((f"{sign}{c.count}" if c.count else "0" for c in ability.extra for kind, sign in ((AddCounters, "+"), (RemoveCounters, "-"))
                    if isinstance(c, kind) and c.kind == "loyalty"), "")
    return offered.ability(loyalty or ability.cost, said_of(card, ability))


def mana_words(action: Action, state: State | None = None) -> str:
    """The engine's words for a mana ability, up to the first name in them. Several of one permanent differ in nothing else. ``state``: who
    may have lent it, where the ability does not say."""
    assert action.source is not None
    key, _, lender = action.ability.partition(" of ")
    card = find(lender if lender in catalogue() else action.source.name)
    ability = card.ability(key) if card.name == lender or not lender else None
    if ability is None:                                                       # given by another permanent, whose words stand around it
        lenders = [lender] if lender in catalogue() else [t.card.name for t in state.me.battlefield] if state is not None else []
        lent = [t for n in dict.fromkeys(lenders) for r in catalogue().get(n, {}).get("rules") or ()
                for t in re.findall(r'"([^"]*)"', re.sub(r"<[^>]+>", "", r)) if "Add " in t]
        meant = [t for t in lent if ("any color" if key == "any" else f"{{{key}}}") in t]
        return (meant or lent)[0].strip().lower() if lent else "{t}: add "
    said = [t for r in catalogue().get(card.name, {}).get("rules") or () if effects_said(card, t := re.sub(r"<[^>]+>", "", r)) == ability.effects]
    said = [own] if (own := said_of(card, ability)) else said
    tapped = [t for t in said if ("{T}" in t.partition(":")[0]) == any(isinstance(c, TapSelf) for c in ability.extra)]
    if not said:                                                              # one line for several colours: "{T}: Add {R} or {W}. {this} deals ..."
        wanted = ["any color", "any one color"] if key == "any" else [f"{{{key[0]}}}"]
        said = [t for r in catalogue().get(card.name, {}).get("rules") or () if any(x in (t := re.sub(r"<[^>]+>|^\(|\)$", "", r)).partition("Add ")[2] for x in wanted)
                and ("Pay " in t.partition(":")[0]) == any(isinstance(c, PayLife) for c in ability.extra)]
    return (tapped or said or [""])[0].partition("{this}")[0].strip().lower()


def is_offered(action: Action, offered: Option) -> bool:
    """A land in hand is listed with the abilities that can be used now. Of other cards the bridge does not tell them."""
    ability = find(action.source.name).ability(action.ability) if action.source and action.kind is Kind.ACTIVATE else None
    return ability is None or offered.action != "land" or bool(offered.ability(ability.cost))


def pays_for_itself(action: Action) -> bool:
    """An ability paid for with mana of the same permanent ("{3}: Untap" of a Monolith). The engine does not let a permanent pay for its own
    ability while that is announced, and would tap others instead: its mana is made before."""
    steps = [s for s in action.payment.steps if isinstance(s, Tap)]
    return action.kind is Kind.ACTIVATE and any(t.source == action.source for s in steps for t in (s, *_within(s)))


def floated_first(action: Action, state: State) -> tuple[Action, ...]:
    """The same play with its mana made before it. The engine lists only what it finds payable, and does not count there what another
    permanent adds to a source, how much a source makes that counts something, or what a source makes that must be paid for itself: once
    that mana floats, the play is listed. Empty: this is not why it is missing."""
    if not pays_for_itself(action) and not any(isinstance(s, Tap) and (s.feeds or _more_than_said(s, state) or _varies(s, state)) for s in action.payment.steps):
        return ()
    first, p, now = made_first(action.payment, state)
    last = replace(action, payment=p)
    return (*first, last) if first and not refused(now, last) else ()


def made_first(p: Payment, state: State) -> tuple[tuple[Action, ...], Payment, State]:
    """The mana of this payment as plays of their own, what is left of the payment, and where we stand then. What a source costs is made
    before it."""
    now, first = state, []

    def make(s: Tap) -> bool:
        nonlocal now, p
        fed = tuple(f for f in s.feeds if isinstance(f, Tap))
        if fed and not all(make(f) for f in fed):
            return False
        thing = now.thing(s.source.id)
        if thing is None:
            return False
        if s.ability >= len(abilities_of(now, thing)):
            return False
        ability = abilities_of(now, thing)[s.ability]
        made = source(now, thing, ability, s.ability, s.many)
        if made is None or made.gone and not (s.feeds or s in inside):
            return False
        life = sum(c.n for c in ability.extra if isinstance(c, PayLife) and isinstance(c.n, int))
        beside = (made.partner,) if made.partner is not None else ()
        gone = (s.source,) if made.gone else ()
        price = Payment(tuple(f for f in s.feeds if isinstance(f, Spend)), life=life, tapped=beside, sacrificed=gone)
        play = Action(Kind.MANA, s.source, ability.key, payment=price, picks=(Pick("colour", word=s.makes),))
        if refused(now, play):
            return False
        first.append(play)
        now = apply(now, play)
        p = replace(p, life=p.life - life, tapped=tuple(r for r in p.tapped if r not in beside), sacrificed=tuple(r for r in p.sacrificed if r not in gone))
        return True

    inside = {f for s in p.steps if isinstance(s, Tap) for f in _within(s)}
    for s in p.steps:
        if not isinstance(s, Tap):
            continue
        kept = now, p, len(first)
        if not make(s):                                                          # its feeds alone would be mana for nothing
            now, p = kept[0], kept[1]
            del first[kept[2]:]
            continue
        steps = list(p.steps)
        steps.remove(s)
        p = replace(p, steps=tuple(steps))
    return tuple(first), p, now


def _within(s: Tap) -> list[Tap]:
    return [t for f in s.feeds if isinstance(f, Tap) for t in (f, *_within(f))]


def _made_by(s: Tap, state: State, thing: Thing) -> tuple[Effect, ...]:
    """Nothing if it has lost that ability since the plan was made, as with the Mantle that gave it."""
    abilities = abilities_of(state, thing)
    return abilities[s.ability].effects if s.ability < len(abilities) else ()


def _varies(s: Tap, state: State) -> bool:
    """What it makes hangs on what else is there."""
    thing = state.thing(s.source.id)
    return thing is not None and any(isinstance(e, AddMana) and not (isinstance(e.times, int) and isinstance(e.any, int)) for e in _made_by(s, state, thing))


def _more_than_said(s: Tap, state: State) -> bool:
    thing = state.thing(s.source.id)
    said = [len(o) for e in _made_by(s, state, thing) if isinstance(e, AddMana) for o in outputs(state, thing, e)] if thing else []
    return bool(said) and len(s.makes) > max(said)


ASK_US = " - and no more than that"                       # no ability says so: the bridge, which looks for a part, then lets us choose


def _stands_in_another(said: str, action: Action) -> bool:
    """A lent ability's words are the beginning of one that it has itself, as with Delighted Halfling's, for legendary spells only."""
    assert action.source is not None
    lent = " of " in action.ability or find(action.source.name).ability(action.ability) is None
    own = [re.sub(r"<[^>]+>", "", r).strip().lower() for r in catalogue().get(action.source.name, {}).get("rules") or ()]
    return lent and len(said) > len("{t}: add ") and any(said in r and said != r for r in own)


def start(action: Action, exact: bool, offered: Option | None = None, state: State | None = None) -> w.Answer:
    """The answer at priority that begins this action. ``exact``: nothing but the named sources may pay. A bridge from before
    the repairs drops a later "pay {1}?" while a used-up exact plan is held, so there it may fill in."""
    if action.kind is Kind.PASS or action.source is None:
        return w.NO
    later = tuple(e for then, p in paid_later(state, action) for e in entries(p, then)) if state is not None else ()
    if action.kind is Kind.MANA:
        said, plan = mana_words(action, state), ",".join((*entries(action.payment, state), *later))
        said += ASK_US * _stands_in_another(said, action)
        return {**w.float_mana(action.source.id), **({"text": said} if said else {}), **({"mana_plan": plan} if plan else {})}
    return w.play(action.source.id, (*entries(action.payment, state), *later), exact=exact, ability=words_of(action, offered))


__all__ = ["entries", "floated_first", "is_offered", "made_first", "mana_words", "pays_for_itself", "start", "words_of"]
