"""The checker. Whoever makes a plan only proposes it; whether it is certain is said here and nowhere else.

It knows nothing of how a plan was found: it walks the steps from the position we are in, asks the model of each whether it may be
done there, and looks at the end by the rules. Cards may be drawn unseen on the way, as long as no step counts on one of them and all
have a name at the end. Where chance decided (``model/chance.py``) nothing after it is certain, however likely. So a fault in a search, a loop or a shortcut costs a plan, never a false proof.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..cards import vocabulary as v
from ..cards.card import Card
from ..model import chance
from ..model.apply import apply
from ..model.legal import refused
from ..model.mana import abilities_of
from ..model.move import steps_of
from ..model.rules import power
from ..model.state import Action, Item, Kind, LIB, State, Tap, Thing, UNNAMED, replace
from .combat import growth, strike


@dataclass(frozen=True)
class Proof:
    """``legal``: each step may be done where it stands, as far as the walk could see. ``clear``: that was to the end, and nothing
    was unknown on the way but what ``after.chance`` counts. ``certain``: clear, and chance decided nothing. ``won``: the end is won by
    the rules, by an effect, by an attack that nobody can survive, or because no opponent has a library left."""
    after: State
    legal: bool = True
    clear: bool = False
    won: bool = False
    why: str = ""                                      # for people: what was refused, or where the model stopped

    @property
    def certain(self) -> bool:
        return self.clear and self.after.chance == 1.0 and not self.after.luck and not self.after.lots


def prove(start: State, steps: tuple[Action, ...]) -> Proof:
    """The walk. A card of ours that we could not read whole is walked like the others, but nothing is certain with it; nor with one
    that may lie elsewhere, unless the model has counted how likely that is."""
    proof, doubt, elsewhere, supposed = _walk(start, steps)
    if supposed is not None:
        away = max(0, len(start.unseen) - start.me.library_size) + max(0, proof.after.drawn - start.drawn)
        there = max(0.0, 1 - away / max(1, len(start.unseen))) ** len(supposed)
        proof = replace(proof, after=chance.guess(chance.happens(proof.after, there, chance.MILLED), chance.MILLED))
    doubt = doubt or elsewhere * (not proof.after.luck)
    return replace(proof, clear=False, why=doubt) if doubt and proof.clear else proof


def _walk(start: State, steps: tuple[Action, ...]) -> tuple[Proof, str, str, set[str] | None]:
    """With what it doubts, and the cards it played that we only take to have been milled: None if it never had to."""
    state, doubt, elsewhere, supposed = start, "", "", None
    for k, a in enumerate(steps):
        if a.kind is Kind.PASS and not state.stack:                        # we go on to combat: that ends what is walked
            return _end(start, state, k == len(steps) - 1), doubt, elsewhere, supposed
        if state.over and state.stopped is not UNNAMED:                   # the plan goes further than the model sees
            return Proof(state, won=state.won, clear=state.won, why=state.stopped), doubt, elsewhere, supposed
        if why := _nameless(state, a) or refused(state, a):
            return Proof(state, legal=False, why=f"{a}: {why}"), doubt, elsewhere, supposed
        after = _grown(state, apply(state, a), a)
        doubt = doubt or _in_part(state, a)
        if supposed is not None:
            supposed |= _from_grave(state, a)
        elif after.guessed and not state.guessed and (len(start.unseen) > start.me.library_size or state.drawn):
            supposed = set()
        elsewhere = elsewhere or _elsewhere(start, state, a)
        state = after
    return _end(start, state, True), doubt, elsewhere, supposed


def _end(start: State, state: State, last: bool) -> Proof:
    if state.stopped or state.lost or not last:
        return Proof(state, why=state.stopped)
    if state.won:
        return Proof(state, clear=True, won=True, why=", ".join(state.luck))
    if emptied(start, state) and not state.stack:
        return Proof(state, clear=True, won=True, why="no library left to draw from")
    attack = not state.stack and state.mine and state.step == "PRECOMBAT_MAIN" and bool(strike(state))
    return Proof(state, clear=not (attack and _unread(start)), won=attack, why=", ".join(state.luck))


def emptied(start: State, state: State) -> bool:
    """No opponent who lives has a library any more: each loses in the draw step to come. Some had one when we began, or the number was
    never told us; not all: with one of them emptied the plan is made anew for the rest. We must have the cards that we draw before them."""
    alive = [o for o in state.others if o.life > 0 and not o.lost]
    return bool(alive) and all(o.library_size <= 0 for o in alive) and any(o.library_size > 0 for o in start.others) and state.promised <= state.me.library_size


def _nameless(state: State, a: Action) -> str:
    """While cards of our hand have no name, whatever we have not seen may be one of them: no step may count on where it is. A search
    may look for it: the model takes the chance that it is still there."""
    if not state.drawn:
        return ""
    p = a.payment
    named = (*((a.source,) if a.source else ()), *a.targets, *(r for k in a.picks if k.what not in ("search", "order") for r in k.refs), *p.discarded, *p.exiled, *p.sacrificed, *p.returned)
    return next((f"{r.name} may be among the cards just drawn" for r in named if r.name in state.unseen), "")


def _from_grave(state: State, a: Action) -> set[str]:
    """What it plays or aims at in our graveyard that nobody has seen there."""
    refs = (*((a.source,) if a.source else ()), *a.targets, *(r for p in a.picks for r in p.refs))
    return {r.name for r in refs if r.id.startswith(LIB) and state.zone_of(r.id) == "graveyard"}


def _elsewhere(start: State, before: State, a: Action) -> str:
    """A step may count on a card we have not seen only if it must lie in the library: not if more of them have not been seen than lie
    there (one is exiled face down, or was taken from us), and not if one of them came to our hand without a name."""
    if len(start.unseen) <= start.me.library_size and not before.drawn:
        return ""
    found = next((r.name for p in a.picks if p.what == "search" for r in p.refs if r.name in before.unseen), "")
    return f"{found} may not be in the library" if found else ""


def _unread(state: State) -> bool:
    """An opponent has something in play whose words we could not read: it may forbid or tax an attack."""
    return any(isinstance(s, v.Unsaid) and not s.trifle and _FIGHT.search(s.text) for o in state.others for t in o.battlefield for s in t.card.static)


_FIGHT = re.compile(r"attack|block|damage|combat|can't|prevent|life total|lose the game|win the game|protection|instead|destroy|exile|sacrifice|return|tap|creatures? .*gets?|-\d", re.I)


def _silent(card: Card) -> bool:
    """A card of ours that says something we could not read and that may be to our harm."""
    return any(isinstance(s, v.Unsaid) and not s.trifle and not s.helps for s in card.static)


def _in_part(state: State, a: Action) -> str:
    """The card played, or a source of mana that may be spent on some things only, if its description leaves something out."""
    if a.kind is Kind.CAST and a.source is not None and (t := state.thing(a.source.id)) is not None and _silent(t.card):
        return f"{t.card.name} is not read whole"
    for s in steps_of(a.payment):
        if isinstance(s, Tap) and (t := state.thing(s.source.id)) is not None and _silent(t.card):
            if any(isinstance(e, v.AddMana) and (e.only or e.only_spells) for made in abilities_of(state, t)[s.ability:s.ability + 1] for e in made.effects):
                return f"{t.card.name} is not read whole"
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
