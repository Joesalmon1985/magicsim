"""The checker. Whoever makes a plan only proposes it; whether it is certain is said here and nowhere else.

It knows nothing of how a plan was found: it walks the steps from the position we are in, asks the model of each whether it may be
done there, and looks at the end by the rules. Cards may be drawn unseen on the way, as long as no step counts on one of them and all
have a name at the end. So a fault in a search, a loop or a shortcut costs a plan, never a false proof.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..cards import vocabulary as v
from ..cards.card import Card
from ..model.apply import apply
from ..model.legal import refused
from ..model.mana import abilities_of
from ..model.move import steps_of
from ..model.rules import power
from ..model.state import Action, Item, Kind, State, Tap, Thing, UNNAMED, replace
from .combat import growth, strike


@dataclass(frozen=True)
class Proof:
    """``legal``: each step may be done where it stands, as far as the walk could see. ``certain``: that was to the end, and nothing
    was unknown on the way. ``won``: the end is won by the rules, by an effect or by an attack that nobody can survive."""
    after: State
    legal: bool = True
    certain: bool = False
    won: bool = False
    why: str = ""                                      # for people: what was refused, or where the model stopped


def prove(start: State, steps: tuple[Action, ...]) -> Proof:
    """The walk. A card of ours that we could not read whole is walked like the others, but nothing is certain with it."""
    proof, unread = _walk(start, steps)
    return replace(proof, certain=False, why=f"{unread} is not read whole") if unread and proof.certain else proof


def _walk(start: State, steps: tuple[Action, ...]) -> tuple[Proof, str]:
    state, unread = start, ""
    for k, a in enumerate(steps):
        if a.kind is Kind.PASS and not state.stack:                        # we go on to combat: that ends what is walked
            return _end(start, state, k == len(steps) - 1), unread
        if state.over and state.stopped is not UNNAMED:                   # the plan goes further than the model sees
            return Proof(state, won=state.won, certain=state.won, why=state.stopped), unread
        if why := _nameless(state, a) or refused(state, a):
            return Proof(state, legal=False, why=f"{a}: {why}"), unread
        unread = unread or _in_part(state, a)
        state = _grown(state, apply(state, a), a)
    return _end(start, state, True), unread


def _end(start: State, state: State, last: bool) -> Proof:
    if state.stopped or state.lost or not last:
        return Proof(state, why=state.stopped)
    if state.won:
        return Proof(state, certain=True, won=True)
    attack = not state.stack and state.mine and state.step == "PRECOMBAT_MAIN" and bool(strike(state))
    return Proof(state, certain=not (attack and _unread(start)), won=attack)


def _nameless(state: State, a: Action) -> str:
    """While cards of our hand have no name, whatever we have not seen may be one of them: no step may count on where it is."""
    if not state.drawn:
        return ""
    p = a.payment
    named = (*((a.source,) if a.source else ()), *a.targets, *(r for k in a.picks for r in k.refs), *p.discarded, *p.exiled, *p.sacrificed, *p.returned)
    return next((f"{r.name} may be among the cards just drawn" for r in named if r.name in state.unseen), "")


def _unread(state: State) -> bool:
    """An opponent has something in play whose words we could not read: it may forbid or tax an attack."""
    return any(_silent(t.card) for o in state.others for t in o.battlefield)


def _silent(card: Card) -> bool:
    return any(isinstance(s, v.Unsaid) and not s.trifle for s in card.static)


def _in_part(state: State, a: Action) -> str:
    """The card played, or a source of mana that may be spent on some things only, if its description leaves something out."""
    if a.kind is Kind.CAST and a.source is not None and (t := state.thing(a.source.id)) is not None and _silent(t.card):
        return t.card.name
    for s in steps_of(a.payment):
        if isinstance(s, Tap) and (t := state.thing(s.source.id)) is not None and _silent(t.card):
            if any(isinstance(e, v.AddMana) and (e.only or e.only_spells) for e in abilities_of(state, t)[s.ability].effects):
                return t.card.name
    return ""


def _grown(before: State, after: State, a: Action) -> State:
    """A spell of ours that lets creatures grow has resolved: those that are there then have grown until the end of the turn."""
    if a.kind is not Kind.PASS or after.over or not (top := before.stack[0]).mine or not top.is_spell or top.action is None:
        return after
    more = growth(before, _as_thing(top), top.action.x)
    if not more.power and not more.haste:
        return after
    return after.with_me(battlefield=tuple(
        replace(t, power=power(after, t) + more.power, sick=t.sick and not more.haste) if t.card.is_creature else t for t in after.me.battlefield))


def _as_thing(i: Item) -> Thing:
    return i.thing or Thing(i.id, i.card)


__all__ = ["Proof", "prove"]
