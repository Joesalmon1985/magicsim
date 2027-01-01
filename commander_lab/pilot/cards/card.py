"""One card as data, and the table of all described cards."""

from __future__ import annotations

import re
from dataclasses import dataclass, fields, is_dataclass, replace
from functools import cached_property

from .vocabulary import (Ability, AddMana, COLOURS, CREATURE, CostPart, Draw, Effect, Entering, INSTANT, LAND, PERMANENT_TYPES, Static,
                         Trigger, Unsaid, Way, YOU)

_SYMBOL = re.compile(r"\{([^}]+)\}")
_SUPERS = {"Legendary", "Basic", "Snow", "World"}
_TYPES = PERMANENT_TYPES | {"Instant", "Sorcery", "Kindred"}


def unread(effects: object) -> bool:
    """A part of this that matters is not read: a mode of which that is true is never chosen, though the others may be."""
    return any(isinstance(e, Unsaid) and not e.trifle for e in effects)        # type: ignore[attr-defined]


@dataclass(frozen=True)
class Cost:
    """A mana cost. ``pips`` are the coloured symbols, each a set of colours that pay it; "P" in one: or two life."""
    pips: tuple[frozenset[str], ...] = ()
    generic: int = 0
    xs: int = 0                                      # how many {X}

    @property
    def value(self) -> int:
        return len(self.pips) + self.generic

    def with_x(self, x: int) -> "Cost":
        return Cost(self.pips, self.generic + self.xs * x, 0)

    def plus(self, generic: int) -> "Cost":
        return Cost(self.pips, max(0, self.generic + generic), self.xs) if generic else self

    def __str__(self) -> str:
        pips = "".join("{" + "/".join(sorted(p, key=lambda c: ("WUBRGCP".find(c), c))) + "}" for p in self.pips)
        return "{X}" * self.xs + (f"{{{self.generic}}}" if self.generic or not (self.pips or self.xs) else "") + pips


FREE = Cost()


def cost_of(text: str) -> Cost:
    pips, generic, xs = [], 0, 0
    for s in _SYMBOL.findall((text or "").partition("{*}")[0]):                    # two halves of one card: the first
        if s.isdigit():
            generic += int(s)
        elif s == "X":
            xs += 1
        else:
            parts = s.split("/")
            if parts[0].isdigit():                   # {2/B}: read as the coloured half
                parts = parts[1:]
            pips.append(frozenset(parts))
    return Cost(tuple(pips), generic, xs)


@dataclass(frozen=True, eq=False)                  # compared by identity: one Card per name, so states hash fast
class Card:
    name: str
    cost: Cost | None                                # None: cannot be cast for it (a land, Living End)
    types: frozenset[str]
    supers: frozenset[str] = frozenset()
    subtypes: frozenset[str] = frozenset()
    power: int | None = None
    toughness: int | None = None
    cast: tuple[Effect, ...] = ()                    # an instant or sorcery resolving
    modes: tuple[tuple[Effect, ...], ...] = ()       # instead of ``cast``: choose ``choose`` of these
    choose: int = 1                                  # at most
    choose_least: int = 1
    choose_all_if: object = None                     # a Condition: then all may be chosen
    extra: tuple[CostPart, ...] = ()                 # additional costs of casting
    optional: tuple[Way, ...] = ()                   # additional costs we may add: bargain, kicker
    ways: tuple[Way, ...] = ()                       # other ways to cast it
    abilities: tuple[Ability, ...] = ()
    triggers: tuple[Trigger, ...] = ()
    static: tuple[Static, ...] = ()
    enters: tuple[Entering, ...] = ()
    keywords: frozenset[str] = frozenset()           # flash, haste, convoke, storm, delve, uncounterable ...
    extra_colours: str = ""                          # colours the cost does not show
    back: str = ""                                   # the name of its other side, which may be played instead
    known: bool = True                               # False: made by the generic reader, or nothing is known

    @cached_property
    def colours(self) -> frozenset[str]:
        if "devoid" in self.keywords:
            return frozenset()
        pips = {c for p in (self.cost.pips if self.cost else ()) for c in p if c in COLOURS}
        return frozenset(pips | set(self.extra_colours))

    @cached_property
    def identity(self) -> frozenset[str]:
        """Its colour identity: the colours of its cost and of every symbol in its text."""
        return self.colours | frozenset(_symbols((self.abilities, self.triggers, self.static, self.ways, self.optional, self.cast)))

    @cached_property
    def value(self) -> int:
        return self.cost.value if self.cost else 0

    @cached_property
    def is_land(self) -> bool:
        return LAND in self.types

    @cached_property
    def is_creature(self) -> bool:
        return CREATURE in self.types

    @cached_property
    def is_permanent(self) -> bool:
        return bool(self.types & PERMANENT_TYPES)

    @cached_property
    def instant_speed(self) -> bool:
        return INSTANT in self.types or "flash" in self.keywords

    @cached_property
    def mana_abilities(self) -> tuple[Ability, ...]:
        return tuple(a for a in self.abilities if a.is_mana)

    def ability(self, key: str) -> Ability | None:
        return next((a for a in self.abilities if a.key == key), None)

    def way(self, key: str) -> Way | None:
        """"escape+bargained": cast in one way, with a price on top."""
        found = [w for w in (*self.ways, *self.optional) if w.key in parts_of(key)]
        return on_top(found[0], found[1]) if len(found) > 1 else found[0] if found else None


def parts_of(key: str) -> frozenset[str]:
    """The parts of the key of a cast."""
    return frozenset(key.split("+")) if key else frozenset()


def on_top(way: Way | None, price: Way) -> Way:
    """This way of casting with an additional cost that may be paid. A price in mana is written with the printed cost in it."""
    if way is None:
        return price
    return Way(f"{way.key}+{price.key}", price.cost if way.cost is None else way.cost, (*way.extra, *price.extra), way.condition, way.zone,
               (*way.then, *price.then), way.instead)


def _symbols(part: object) -> set[str]:
    """The colours of all mana symbols somewhere in a description: of costs "{2}{U}" and of the mana made."""
    if isinstance(part, str):
        return {c for symbol in _SYMBOL.findall(part) for c in symbol if c in COLOURS}
    if isinstance(part, AddMana):
        return {c for c in part.mana if c in COLOURS}
    if isinstance(part, tuple):
        return set().union(*map(_symbols, part))
    if is_dataclass(part):
        return set().union(*(_symbols(getattr(part, f.name)) for f in fields(part)))
    return set()


TABLE: dict[str, Card] = {}                          # filled on import of ``cards``, never changed afterwards


def _as_offered(t: Trigger) -> Trigger:
    """"You may draw": that it can be declined belongs to the draw, where the model asks for it."""
    if not t.may or not t.effects or not all(isinstance(e, Draw) and e.who == YOU for e in t.effects):
        return t
    return replace(t, effects=tuple(replace(e, may=True) for e in t.effects))                   # type: ignore[type-var]


def make(name: str, cost: str | None, line: str, **parts: object) -> Card:
    """A Card from its type line: ``make("Badlands", "", "Land - Swamp Mountain", ...)``. Lists become tuples.
    ``cost`` None: it has no mana cost, so that it cannot be cast but in a way of its own; that is not a cost of nothing."""
    left, _, right = line.partition(" - ")
    words = left.split()
    pt = parts.pop("pt", None)
    power, toughness = (int(v) for v in pt.split("/")) if isinstance(pt, str) else (None, None)
    keywords = frozenset(str(parts.pop("keywords", "")).split())
    modes = tuple(tuple(m) for m in parts.pop("modes", ()))  # type: ignore[attr-defined]
    fixed = {k: tuple(v) if isinstance(v, list) else v for k, v in parts.items()}
    fixed["triggers"] = tuple(_as_offered(t) for t in fixed.get("triggers", ()))               # type: ignore[attr-defined]
    types = frozenset(w for w in words if w in _TYPES)
    return Card(name=name, cost=None if cost is None or LAND in types and not cost else cost_of(cost), types=types,
                supers=frozenset(w for w in words if w in _SUPERS), subtypes=frozenset(right.split()),
                power=power, toughness=toughness, keywords=keywords, modes=modes, **fixed)  # type: ignore[arg-type]


def card(name: str, cost: str | None, line: str, **parts: object) -> Card:
    """Describe a card and put it in the table. A name may be described once."""
    if name in TABLE:
        raise ValueError(f"{name} is described twice")
    TABLE[name] = c = make(name, cost, line, **parts)
    return c
