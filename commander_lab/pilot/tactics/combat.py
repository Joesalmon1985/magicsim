"""Attacks: which creatures attack whom, and what a spell that lets ours grow would make of it."""

from __future__ import annotations

from dataclasses import dataclass

from ..cards import vocabulary as v
from ..model.rules import amount, forbidden, hasty, holds
from ..model.rules import power as size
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


def grows(t: Thing) -> bool:
    """Could this spell make our creatures larger by its X?"""
    return bool(t.card.cost and t.card.cost.xs) and any(isinstance(e, v.Boost) and e.power == "X" for e in facts.spell_words(t.card))


def strike(state: State, more: Growth = Growth()) -> tuple[Attack, ...]:
    """Attacks that kill every opponent this turn, whatever is blocked; empty if we see none. Each opponent is met by the smallest
    group that does it, the one with most life first."""
    if any(map(_sheltered, state.others)):
        return ()
    able = sorted(((size(state, t) + more.power, t.id) for t in state.me.battlefield if t.card.is_creature and not t.tapped
                   and "defender" not in t.card.keywords and (more.haste or hasty(state, t)) and not forbidden(state, v.ATTACK_WITH, t.card)), reverse=True)
    able = [a for a in able if a[0] > 0]
    out: list[Attack] = []
    for o in sorted((o for o in state.others if o.life > 0), key=lambda o: (-o.life, o.name)):
        group = _enough(able, o)
        if not group:
            return ()
        able = [a for a in able if a not in group]
        out.append((tuple(i for _, i in group), o.name))
    return tuple(out)


def _sheltered(o: Side) -> bool:
    """Something of theirs may keep all damage from them until their next turn: whether it still does is not shown."""
    def whole(s: object) -> bool:
        return isinstance(s, v.Protection) and s.what is None and s.who == v.YOU
    return any(whole(s) for t in o.battlefield for s in t.card.static) or any(
        isinstance(e, v.Grant) and whole(e.gives) for t in o.battlefield for trig in t.card.triggers for e in trig.effects)


def _enough(able: list[tuple[int, str]], o: Side) -> list[tuple[int, str]]:
    """The strongest may each be blocked by one untapped creature; the rest must do."""
    walls = sum(1 for t in o.battlefield if t.card.is_creature and not t.tapped)
    if not walls:
        single = [a for a in able if a[0] >= o.life]
        if single:
            return [single[-1]]
    for n in range(walls + 1, len(able) + 1):
        if sum(p for p, _ in able[walls:n]) >= o.life:
            return able[:n]
    return []


def power(t: Thing) -> int:
    return (t.power if t.power is not None else t.card.power) or 0


def attackers(state: State) -> tuple[Attack, ...]:
    """All opponents at once if that wins; else one player, only where nobody untapped could block and kill, and not with what
    makes mana."""
    if won := strike(state):
        return won
    able = [t for t in state.me.battlefield if t.card.is_creature and not t.tapped and not t.sick and power(t) > 0
            and not t.card.mana_abilities]
    best: tuple[int, tuple[str, ...], str] = (0, (), "")
    for o in sorted(state.others, key=lambda o: (o.life, o.name)):
        if o.life <= 0:
            continue
        walls = [t for t in o.battlefield if t.card.is_creature and not t.tapped]
        safe = [t for t in able if all(power(w) < (t.toughness or t.card.toughness or 0) for w in walls)]
        damage = sum(map(power, safe[len(walls):] if walls else safe))
        if damage > best[0]:
            best = damage, tuple(t.id for t in safe), o.name
    return ((best[1], best[2]),) if best[1] else ()


__all__ = ["Attack", "Growth", "attackers", "grows", "growth", "power", "strike"]
