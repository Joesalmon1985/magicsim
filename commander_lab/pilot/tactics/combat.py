"""The attack that wins, and what a spell that lets ours grow would make of it. Every other attack: ``defence``."""

from __future__ import annotations

from collections.abc import Set
from dataclasses import dataclass

from ..cards import vocabulary as v
from ..cards.card import Card
from ..model.rules import amount, forbidden, hasty, holds
from ..cards.words_more import DefendersAttack, ToughnessInCombat
from ..model.rules import matches, power as size, toughness
from ..model.standing import dealt, dormant
from ..model.state import Side, State, Thing
from . import facts

Attack = tuple[tuple[str, ...], str]                  # the ids of the attackers and the name of the player


@dataclass(frozen=True)
class Growth:
    """What all our creatures get until the end of the turn."""
    power: int = 0
    haste: bool = False


def growth(state: State, t: Thing, x: int) -> Growth:
    """Of all our creatures, from this spell cast with this X."""
    out = Growth()
    todo = list(t.card.cast)
    while todo:
        e = todo.pop(0)
        if isinstance(e, v.If):
            todo = [*(e.then if holds(state, e.condition, me=t, x=x) else e.otherwise), *todo]
        elif isinstance(e, v.Boost) and not e.target and isinstance(e.what, v.Filter) and e.what.whose == v.YOU and v.CREATURE in e.what.types:
            out = Growth(out.power + amount(state, e.power, me=t, x=x), out.haste or "haste" in e.keywords)
    return out


def grows(card: Card) -> bool:
    """Could this spell make our creatures larger by its X?"""
    return bool(card.cost and card.cost.xs) and any(isinstance(e, v.Boost) and e.power == "X" for e in facts.spell_words(card))


def strike(state: State, more: Growth = Growth()) -> tuple[Attack, ...]:
    """Attacks that kill every opponent this turn, whatever is blocked; empty if we see none. Each opponent is met by the smallest
    group that does it, the one with most life first."""
    if any(map(_sheltered, state.others)):
        return ()
    able = sorted(((_blow(state, t) + more.power, t.id) for t in state.me.battlefield if t.card.is_creature and not t.tapped and not dormant(state, t)
                   and ("defender" not in t.card.keywords or _ours(state, DefendersAttack, t)) and (more.haste or hasty(state, t)) and not forbidden(state, v.ATTACK_WITH, t.card)), reverse=True)
    able = [a for a in able if a[0] > 0]
    out: list[Attack] = []
    for o in sorted((o for o in state.others if o.life > 0), key=lambda o: (-o.life, o.name)):
        group = _enough(able, o, {t.id for t in state.me.battlefield if (need := t.still_needs(o.name)) is not None and _blow(state, t) + more.power >= need})
        if not group:
            return ()
        able = [a for a in able if a not in group]
        out.append((tuple(i for _, i in group), o.name))
    return tuple(out)


def _ours(state: State, kind: type, t: Thing) -> bool:
    """A static of ours of this kind speaks of the permanent."""
    return any(isinstance(s, kind) and who == state.me.name and matches(s.what, t.card, thing=t) for s, who in state.statics)


def _blow(state: State, t: Thing) -> int:
    """The combat damage it deals."""
    return dealt(state, toughness(t) if _ours(state, ToughnessInCombat, t) else size(state, t), t.card, combat=True)


def unhurt(state: State, name: str) -> tuple[bool, bool]:
    """Nothing deals damage to this player now; and nothing deals any at all in combat."""
    shields = [(s, whose) for s, whose in state.statics if isinstance(s, v.Protection) and s.what is None and not s.colours]
    nobody = any(s.who == v.EACH for s, _ in shields)
    return nobody or any(s.who == v.YOU and whose == name for s, whose in shields), nobody


def _sheltered(o: Side) -> bool:
    """Something of theirs may keep all damage from them until their next turn: whether it still does is not shown."""
    def whole(s: object) -> bool:
        return isinstance(s, v.Protection) and s.what is None and s.who == v.YOU
    return any(whole(s) for t in o.battlefield for s in t.card.static) or any(
        isinstance(e, v.Grant) and whole(e.gives) for t in o.battlefield for trig in t.card.triggers for e in trig.effects)


def _enough(able: list[tuple[int, str]], o: Side, chiefs: Set[str] = frozenset()) -> list[tuple[int, str]]:
    """The strongest may each be blocked by one untapped creature; the rest must do. ``chiefs``: our commanders that kill this player with one blow."""
    walls = sum(1 for t in o.battlefield if t.card.is_creature and not t.tapped)
    if not walls:
        single = [a for a in able if a[0] >= o.life or a[1] in chiefs]
        if single:
            return [single[-1]]
    for n in range(walls + 1, len(able) + 1):
        if sum(p for p, _ in able[walls:n]) >= o.life:
            return able[:n]
    return []


__all__ = ["Attack", "Growth", "grows", "growth", "strike", "unhurt"]
