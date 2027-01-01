"""What our permanents can make now: every mana ability as concrete outputs, with what it costs."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property, lru_cache
from itertools import combinations_with_replacement

from ..budget import tick
from ..cards.card import Card, Cost, FREE, cost_of
from ..cards.vocabulary import (CHOSEN, Ability, AddMana, Damage, Devotion, DiscardCost, Effect, ExileCost, Filter, If, LoseLife, MoreMana, PayLessMana, PayLife,
                                SELF, Sacrifice, StaysTapped, TAPPED, TapOther, TapSelf)
from ..cards.words_deeds import MoreForColorless
from .rules import all_abilities, amount, borrows, forbidden, holds, matches, rested, surroundings, usable
from .state import Ref, Side, State, Thing, replace

ANY_COLOUR = "WUBRG"
COUNTED = ("legends", "own permanents", "own lands", "opponents' lands")       # AddMana.among: whose colours it takes


@dataclass(frozen=True)
class Source:
    """One mana ability of one permanent, or a card in hand that makes mana."""
    ref: Ref
    index: int                         # its place among the permanent's mana abilities
    makes: tuple[str, ...]             # each entry one possible output: ("B",), ("CCC",), ("W", "U", "B", "R", "G")
    many: bool = False                 # the permanent has several mana abilities
    cost: Cost = FREE
    life: int = 0
    gone: bool = False                 # it is sacrificed or exiled by it
    lasting: bool = True               # it untaps next turn
    partner: Ref | None = None         # a creature tapped with it
    only: Filter | None = None         # what its mana may be spent on
    only_spells: bool = False

    @cached_property
    def most(self) -> int:
        """Mana it leaves at best when its own cost is paid."""
        return max(map(len, self.makes)) - self.cost.value
    only_abilities: bool = False
    later: int = 0                     # life lost by a trigger that waits on the stack
    wastes: int = 0                    # mana it could still make without being given up, if this gives it up
    again: bool = False                # it costs mana and nothing else: one payment may use it as often as that mana lasts

    def allows(self, spell: Card | None, ability_of: Card | None = None) -> bool:
        """May its mana pay for this spell, or for an ability of this card?"""
        if self.only_spells and spell is None or self.only_abilities and spell is not None:
            return False
        if self.only is None:
            return True
        paid_for = ability_of if self.only_abilities else spell if self.only_spells else spell or ability_of
        return paid_for is not None and matches(self.only, paid_for)


def special(a: Ability) -> bool:
    """It spends our hand, a creature or a card, or taps several others: a decision of its own, not a step of a payment."""
    return any(isinstance(c, (DiscardCost, ExileCost)) or isinstance(c, TapOther) and c.count > 1 or isinstance(c, Sacrifice) and c.what != SELF for c in a.extra)


def abilities_of(state: State, thing: Thing) -> tuple[Ability, ...]:
    """Printed mana abilities, then those another permanent or a spell gives it."""
    return tuple(a for a in all_abilities(state, thing) if a.is_mana)


def sources(state: State, exclude: frozenset[str] = frozenset()) -> tuple[Source, ...]:
    """All that can be used inside a payment. What spends another resource (our hand, a creature, a card) is a decision of
    its own: ``outside`` lists it."""
    if "sources" not in state.memo:
        state.memo["sources"] = tuple(_of_each(state))
    if not exclude:
        return state.memo["sources"]
    left = (s if s.partner is None or s.partner.id not in exclude else _with_another(state, s, exclude) for s in state.memo["sources"] if s.ref.id not in exclude)
    return tuple(s for s in left if s is not None)


def _with_another(state: State, s: Source, exclude: frozenset[str]) -> Source | None:
    """Its partner is wanted elsewhere: the next one that will do."""
    thing = state.thing(s.ref.id)
    assert thing is not None
    what = next(c.what for c in abilities_of(state, thing)[s.index].extra if isinstance(c, TapOther))
    other = _partner(state, thing, what, exclude)
    return replace(s, partner=other) if other is not None else None


def _partner(state: State, thing: Thing, what: Filter, exclude: frozenset[str] = frozenset()) -> Ref | None:
    """The cheapest creature that can be tapped with it."""
    return next((t.ref for t in sorted(state.me.battlefield, key=lambda t: t.card.value)
                 if not t.tapped and t.id != thing.id and t.id not in exclude and matches(what, t.card, thing=t)), None)


def _of_each(state: State) -> Iterator[Source]:
    """Of several permanents that are equal but for their id one is asked, and the others make the same."""
    known: dict[int, tuple[tuple[Source, ...], dict[str, tuple[Source, ...]]]] = {}
    twins = state.shared.setdefault("twins", {})
    under = {t.attached for t in state.me.battlefield}                     # an aura on it tells it from its like
    for t in state.me.battlefield:
        like = id(state.like(t)) if t.token and t.id not in under else 0
        if not like:
            yield from _of(state, t)
        elif (own := known.get(like)) is None:
            yield from (own := _of(state, t))
            if all(s.partner is None for s in own):
                known[like] = twins.setdefault(tuple(own), (tuple(own), {}))
        else:
            first, by_id = own
            if (twin := by_id.get(t.id)) is None:
                twin = by_id[t.id] = tuple(replace(s, ref=t.ref) for s in first)
            yield from twin


def _of(state: State, thing: Thing) -> list[Source]:
    """Kept as long as its surroundings are the same, unless what it makes counts something."""
    around = surroundings(state)
    if around is None:
        return _worked_out(state, thing)
    known = state.shared.setdefault("sources", {})
    if (kept := known.get((id(thing), around))) is not None:
        return kept[1]
    out = _worked_out(state, thing)
    if not borrows(state, thing) and all(map(_fixed, abilities_of(state, thing))) \
            and all(isinstance(e.n, int) for t in thing.card.triggers for e in t.effects if isinstance(e, Damage)):
        known[id(thing), around] = (thing, out)
    return out


@lru_cache(maxsize=None)
def _fixed(a: Ability) -> bool:
    """What it makes hangs on nothing but the permanent and its surroundings."""
    return a.condition is None and a.per_turn is None and not any(isinstance(c, TapOther) for c in a.extra) and all(
        isinstance(e.times, int) and isinstance(e.any, int) and e.among not in COUNTED if isinstance(e, AddMana) else
        isinstance(e, (Damage, LoseLife)) and isinstance(e.n, int) for e in a.effects)


def _worked_out(state: State, thing: Thing) -> list[Source]:
    tick(1)
    out = []
    abilities = abilities_of(state, thing)
    for k, a in enumerate(abilities):
        if special(a):
            continue
        if (s := source(state, thing, a, k, len(abilities) > 1)) is not None:
            out.append(s)
    still = max((len(s.makes[0]) for s in out if not s.gone), default=0)
    return [replace(s, wastes=still) if s.gone and still else s for s in out]


def usable(state: State, thing: Thing, a: Ability) -> bool:
    """It may be activated now, whether or not anything would come of it."""
    if any(isinstance(c, TapSelf) for c in a.extra) and (thing.tapped or not rested(state, thing)) or forbidden(state, "activate", thing.card, mana_ability=True):
        return False
    return not (state.zone_of(thing.id) != a.zone or a.per_turn and thing.id in state.used or not holds(state, a.condition, me=thing))


def source(state: State, thing: Thing, a: Ability, index: int, many: bool) -> Source | None:
    """This ability as a source, or None if it cannot be used now."""
    if not usable(state, thing, a):
        return None
    taps = any(isinstance(c, TapSelf) for c in a.extra)
    life = sum(c.n for c in a.extra if isinstance(c, PayLife) and isinstance(c.n, int))
    makes: tuple[str, ...] = ()
    limit: AddMana | None = None
    for e in _done(state, thing, a):
        if isinstance(e, AddMana):
            makes, limit = outputs(state, thing, e), e
        elif isinstance(e, (Damage, LoseLife)):
            life += amount(state, e.n)
    later = 0
    if taps:
        later = sum(amount(state, e.n) for t in thing.card.triggers if t.when == TAPPED and t.what == SELF
                    for e in t.effects if isinstance(e, Damage))
        makes = tuple(dict.fromkeys(m for made in makes for m in _more(state, thing, made)))
    partner = None
    for c in a.extra:
        if isinstance(c, TapOther):
            if c.count > 1:                                                     # itself too, if that is not its price already
                if sum(not t.tapped and not (taps and t.id == thing.id) and matches(c.what, t.card, thing=t) for t in state.me.battlefield) < c.count:
                    return None
            elif (partner := _partner(state, thing, c.what)) is None:
                return None
    if not makes or life + later >= state.me.life:
        return None
    if limit is not None and limit.only is not None and CHOSEN in limit.only.subtypes:
        limit = replace(limit, only=replace(limit.only, subtypes=(thing.of_type,)))
    return Source(thing.ref, index, makes, many, cost_of(a.cost), life, any(isinstance(c, (Sacrifice, ExileCost)) for c in a.extra),
                  not any(isinstance(s, StaysTapped) for s in thing.card.static), partner,
                  *((limit.only, limit.only_spells, limit.only_abilities) if limit else (None, False, False)), later,
                  again=not a.extra and a.per_turn is None and cost_of(a.cost).value > 0)


def _done(state: State, thing: Thing, a: Ability) -> Iterator[Effect]:
    """What the ability does as things stand."""
    for e in a.effects:
        yield (e.then if holds(state, e.condition, me=thing) else e.otherwise)[0] if isinstance(e, If) else e


def of_itself(state: State, thing: Thing, a: Ability) -> tuple[str, ...]:
    """What the ability makes before anything is added to it. More than one: the engine asks which."""
    return next((outputs(state, thing, e) for e in _done(state, thing, a) if isinstance(e, AddMana)), ())


def outputs(state: State, thing: Thing, e: AddMana, gone: Ref | None = None) -> tuple[str, ...]:
    """The different results of "add mana": as text, sorted by colour. ``gone``: what was given up for it (Burnt Offering)."""
    times = amount(state, e.times, me=thing, gone=gone)
    if e.mana:
        return (e.mana * times,) if times else ()
    colours = _among(state, thing, e.among)
    if e.any == Devotion(""):                                              # to the colour we choose
        return tuple(c * n for c in colours if (n := times * amount(state, Devotion(c))))
    n = amount(state, e.any, me=thing, gone=gone) * times
    if e.each:
        return (colours * n,) if n and colours else ()
    if e.split and n > 1:
        return _mixed(colours, n)
    return tuple(c * n for c in colours) if n else ()


def _mixed(colours: str, n: int) -> tuple[str, ...]:
    """Any combination. With more than three mana not all of them: one colour throughout, or as many colours as there are."""
    if n <= 3:
        return tuple("".join(m) for m in combinations_with_replacement(colours, n))
    spread = [sorted((colours * n)[k:k + n], key=ANY_COLOUR.index) for k in range(len(colours))]
    pairs = [a + b * (n - 1) for a in colours for b in colours if a != b]
    return tuple(dict.fromkeys((*("".join(s) for s in spread), *(c * n for c in colours), *("".join(sorted(p, key=ANY_COLOUR.index)) for p in pairs))))


def _among(state: State, thing: Thing, among: str) -> str:
    if among == "identity":
        return state.colours or ANY_COLOUR
    if among == "imprint":
        return thing.imprint
    if among == "legends":
        found = {c for t in state.me.battlefield if "Legendary" in t.card.supers and t.card.types & {"Creature", "Planeswalker"}
                 for c in t.card.colours}
        return "".join(c for c in ANY_COLOUR if c in found)
    if among == "own permanents":
        return "".join(c for c in ANY_COLOUR if any(c in t.card.colours for t in state.me.battlefield))
    if among == "opponents' lands":
        found = {c for o in state.others for t in o.battlefield if t.card.is_land for c in _land_makes(state, t, o)}
        return "".join(c for c in ANY_COLOUR if c in found)
    if among == "own lands":                                               # of any type: colourless too
        found = {c for t in state.me.battlefield if t.card.is_land for c in _land_makes(state, t, state.me)}
        return "".join(c for c in "WUBRGC" if c in found)
    return among


def _land_makes(state: State, land: Thing, whose: Side) -> set[str]:
    """The colours it can make for whoever has it. A land that itself looks at other lands adds nothing we can be sure of, and of "a colour of
    your commander" we know those of the commanders."""
    out: set[str] = set()
    for e in (e for a in (*land.card.mana_abilities, *(g for g in land.given if g.is_mana)) for e in _done(state, land, a) if isinstance(e, AddMana)):
        if e.mana:
            out |= set(e.mana)
        elif e.among == "identity":
            out |= set(state.colours) if whose is state.me else {c for t in (*whose.command, *whose.battlefield) if t.commander for c in t.card.colours}
        elif e.among == "imprint":
            out |= set(land.imprint)
        elif e.among not in COUNTED:
            out |= set(e.among)
    return out


def _more(state: State, thing: Thing, made: str) -> list[str]:
    """After effects that change what tapping this permanent makes."""
    out = [made]
    if "taps for more" not in state.memo:
        state.memo["taps for more"] = tuple(s for s, _ in state.statics if isinstance(s, PayLessMana)), sorted(
            (sc for sc in state.statics if isinstance(sc[0], MoreMana)), key=lambda sc: sc[0].times == 1)
    less, more = state.memo["taps for more"]
    for s in less:
        if matches(s.what, thing.card, thing=thing) and len(made) > s.only_if_more_than:
            out = [s.mana]
    for s, controller in more:                                             # "three times as much" first: what is added comes after it
        by = next((t for t in state.me.battlefield if t.attached == thing.id and any(x is s for x in t.card.static)), None) if isinstance(s.what, str) else None
        if controller != state.me.name or by is None and (isinstance(s.what, str) or not matches(s.what, thing.card, thing=thing)):
            continue
        if isinstance(s, MoreForColorless) and "C" not in made:
            continue
        if s.times > 1:
            out = [m * s.times for m in out]
        elif s.mana in ("any", "imprint"):
            kinds = ANY_COLOUR if s.mana == "any" else by.imprint if by is not None else ""
            out = [m + c for m in out for c in kinds] or out
        else:
            out = [m + extra for m in out for extra in ((s.mana,) if s.mana else dict.fromkeys(m))]
    return out


def _special(state: State, thing: Thing) -> list[tuple[int, Ability]]:
    """Those of its mana abilities, by their place, that are decisions of their own."""
    abilities = all_abilities(state, thing)
    known = state.shared.setdefault("special", {})
    if (kept := known.get(id(abilities))) is None:
        kept = known[id(abilities)] = abilities, [(k, a) for k, a in enumerate(a for a in abilities if a.is_mana) if special(a)]
    return kept[1]


def outside(state: State) -> tuple[tuple[Thing, Ability, Source], ...]:
    """Mana abilities that cost a creature, a card or our hand: used by an Action of their own."""
    if "outside" in state.memo:
        return state.memo["outside"]
    out = []
    for t in (*state.me.battlefield, *state.hand):
        for k, a in _special(state, t):
            if usable(state, t, a) and (s := source(state, t, a, k, len(all_abilities(state, t)) > 1)) is not None:
                out.append((t, a, s))
    state.memo["outside"] = tuple(out)
    return state.memo["outside"]
