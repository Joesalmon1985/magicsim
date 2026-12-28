"""Pure questions about a position: does it match, how many, what does it cost, is it allowed.

Each is asked in one place, whatever the mode, the deck or the kind of play.
"""

from __future__ import annotations

from ..cards.card import Card, Cost, cost_of
from ..cards.vocabulary import (ANY, ACTIVATE, Ability, AsFlash, AtLeast, CAST, CAST_FROM_ELSEWHERE, CardTypes, CastFromGraveyard,
                                Condition, Count, Counters, CountersFree, Devotion, ExileCost, Filter, Forbid, OPPONENT, OPPONENTS,
                                SELF, Tax, TurnIs, Value, Was, Way, YOU)
from .state import Item, Side, State, Thing

COMMANDER_TAX = 2


# ---- filters and amounts -----------------------------------------------------------------------------------------
def matches(what: Filter, card: Card, *, thing: Thing | None = None, x: int = 0, whose: str = YOU, asker: Card | None = None) -> bool:
    if what is ANY:
        return True
    if what.other and asker is card:
        return False
    if what.either:
        return any(matches(f, card, thing=thing, x=x, whose=whose, asker=asker) for f in what.either)
    words = card.types | card.subtypes | card.supers
    if what.types and not card.types & set(what.types):
        return False
    if what.without and words & set(what.without):
        return False
    if what.subtypes and not card.subtypes & set(what.subtypes):
        return False
    if what.supers and not card.supers & set(what.supers):
        return False
    if what.colours and not (card.colours & set(what.colours) or ("C" in what.colours and not card.colours)):
        return False
    if what.name == "our commander":
        return thing is not None and thing.commander
    if what.name == SELF:
        return asker is card
    if what.name and what.name != card.name:
        return False
    if what.value is not None and card.value != (asker.value if what.value == "same" and asker else what.value):
        return False
    if what.max_value is not None and card.value > (x if what.max_value == "X" else what.max_value):    # type: ignore[operator]
        return False
    if what.min_value is not None and card.value < what.min_value:
        return False
    if what.max_power is not None and _power(card, thing) > what.max_power:
        return False
    if what.whose != "anyone" and what.whose != whose:
        return False
    if what.token is not None and what.token != bool(thing and thing.token):
        return False
    if what.tapped is not None and what.tapped != bool(thing and thing.tapped):
        return False
    return what.makes_mana is None or what.makes_mana == bool(card.mana_abilities)


def _power(card: Card, thing: Thing | None) -> int:
    return (thing.power if thing is not None and thing.power is not None else card.power) or 0


def amount(state: State, n: object, *, me: Thing | None = None, x: int = 0, target: Side | None = None, aim: Thing | None = None) -> int:
    """The number a card means now. ``target``: the player, ``aim``: the object it was aimed at."""
    if isinstance(n, int):
        return n
    if n == "X":
        return x
    if isinstance(n, Counters):
        return me.counter(n.kind) if me else 0
    if isinstance(n, Devotion):
        return sum(1 for t in state.me.battlefield if t.card.cost for p in t.card.cost.pips if n.colour in p)
    if isinstance(n, CardTypes):
        return len({ty for t in state.me.graveyard for ty in t.card.types})
    if isinstance(n, Count):
        return n.times * _count(state, n, target) + n.plus
    if isinstance(n, Value):
        whom = aim if n.of == "target" else me if n.of == SELF else None
        if whom is None:
            raise ValueError(f"nobody to read {n!r} from")
        return (_power(whom.card, whom) if n.what == "power" else whom.card.value) + n.plus
    raise ValueError(f"unknown amount {n!r}")


def _count(state: State, n: Count, target: Side | None) -> int:
    if n.zone == "players":
        return len(state.others)
    if n.zone == "library":
        return state.me.library_size
    if n.zone == "cast this turn":
        return max(0, state.table_casts - state.casts) if n.what is ANY else 0          # which spells they were is not kept
    if n.zone == "hand":
        if n.whose == "target":
            return target.hand_size if target else 0
        return len(state.hand) if n.whose == YOU else sum(o.hand_size for o in state.others)
    sides = (state.me,) if n.whose == YOU else state.others if n.whose in (OPPONENT, OPPONENTS) else (state.me, *state.others)
    unknown = state.milled if n.zone == "graveyard" and n.what is ANY and state.me in sides else 0
    return unknown + sum(matches(n.what, t.card, thing=t) for s in sides for t in getattr(s, n.zone))


def holds(state: State, condition: Condition | None, *, me: Thing | None = None, x: int = 0, was: frozenset[str] = frozenset()) -> bool:
    if condition is None:
        return True
    if isinstance(condition, AtLeast):
        return amount(state, condition.amount, me=me, x=x) >= amount(state, condition.n, me=me, x=x)
    if isinstance(condition, Was):
        return condition.word in was
    if isinstance(condition, TurnIs):
        return state.mine == (condition.whose == YOU) and (condition.first is None or state.round <= condition.first)
    raise ValueError(f"unknown condition {condition!r}")


# ---- locks and taxes ---------------------------------------------------------------------------------------------
def _concerns(state: State, who: str, during: str, controller: str) -> bool:
    """Does a static of ``controller`` reach us now?"""
    ours = controller == state.me.name
    if who in (OPPONENT, OPPONENTS) and ours or who == YOU and not ours:
        return False
    if during == YOU:
        return state.active == controller
    if during == OPPONENTS:
        return state.active != controller
    return during != "not theirs" or not state.mine


def forbidden(state: State, action: str, card: Card, *, mana_ability: bool = False) -> bool:
    """A lock in play stops us from doing this with this card."""
    for s, controller in state.statics:
        if not isinstance(s, Forbid) or s.action != action or not _concerns(state, s.who, s.during, controller):
            continue
        if mana_ability and not s.mana_abilities_too or not matches(s.what, card):
            continue
        if s.per_turn is None:
            return True
        earlier = state.casts - state.creature_casts if "Creature" in s.what.without else state.casts
        if earlier >= s.per_turn:
            return True
    return False


def spell_cost(state: State, thing: Thing, way: Way | None = None, x: int = 0) -> Cost | None:
    """What we pay in mana now, with X, tax and reductions."""
    card = thing.card
    base = card.cost if way is None or way.cost is None else cost_of(way.cost)
    if base is None:
        return None
    more, least, less, floor = 0, 0, 0, 0
    for s, controller in state.statics:
        if isinstance(s, Tax) and not s.abilities and _concerns(state, s.who, s.during, controller) and matches(s.what, card):
            n = amount(state, s.n) * (state.casts if s.per_earlier_spell else 1)
            if n < 0:                                        # a reduction: its minimum only limits it
                less, floor = less + n, max(floor, s.minimum)
            else:
                more, least = more + n, max(least, s.minimum)
    if state.zone_of(thing.id) == "command":
        more += COMMANDER_TAX * dict(state.commander_casts).get(card.name, 0)
    cost = _reduced(base.with_x(x).plus(more), less, floor)
    return cost.plus(max(0, least - cost.value))


def _reduced(cost: Cost, less: int, floor: int) -> Cost:
    """A reduction takes generic mana only, and does not go below its minimum nor raise a cost already below it."""
    return cost.plus(-min(-less, cost.generic, max(0, cost.value - floor)))


def ability_cost(state: State, thing: Thing, ability: Ability, x: int = 0) -> Cost:
    """What activating it costs in mana now."""
    more, less, floor = 0, -amount(state, ability.cheaper_by, me=thing), 0
    for s, controller in state.statics:
        if isinstance(s, Tax) and s.abilities and _concerns(state, s.who, s.during, controller) and matches(s.what, thing.card):
            n = amount(state, s.n)
            more, less, floor = more + max(0, n), less + min(0, n), max(floor, s.minimum if n < 0 else 0)
    return _reduced(cost_of(ability.cost).with_x(x).plus(more), less, floor)


def castable(state: State, thing: Thing, way: Way | None = None) -> bool:
    """Timing, zone and locks allow it; whether it can be paid is another question."""
    card, zone = thing.card, state.zone_of(thing.id)
    if card.is_land or card.cost is None or forbidden(state, CAST, card):
        return False
    if zone != "hand" and forbidden(state, CAST_FROM_ELSEWHERE, card):
        return False
    if way is not None and not holds(state, way.condition, me=thing):
        return False
    allowed = way.zone if way is not None else "hand"
    if zone != allowed and not (zone == "command" and allowed == "hand"):
        return False
    return card.instant_speed or (state.main_phase and not state.stack) or any(
        isinstance(s, AsFlash) and controller == state.me.name and matches(s.what, card) for s, controller in state.statics)


def ways(state: State, thing: Thing) -> tuple[Way | None, ...]:
    """The printed way (None), the others the card has, and those a permanent gives it (escape)."""
    card, out = thing.card, []
    if state.zone_of(thing.id) in ("hand", "command"):
        out.append(None)
    out += [w for w in card.ways]
    for s, controller in state.statics:
        if isinstance(s, CastFromGraveyard) and controller == state.me.name and matches(s.what, card):
            out.append(escape(s.exile))
    return tuple(w for w in out if castable(state, thing, w))


def escape(exile: int) -> Way:
    return Way("escape", cost=None, extra=(ExileCost(Filter(other=True), "graveyard", exile),) if exile else (), zone="graveyard")


def usable(state: State, thing: Thing, ability: Ability) -> bool:
    """An activated ability may be used now, its costs aside."""
    if state.zone_of(thing.id) != ability.zone or forbidden(state, ACTIVATE, thing.card, mana_ability=ability.is_mana):
        return False
    if ability.sorcery_speed and not (state.main_phase and not state.stack):
        return False
    return holds(state, ability.condition, me=thing)


def countered_if_free(state: State, item: Item) -> bool:
    return item.free and item.is_spell and any(isinstance(s, CountersFree) for s, _ in state.statics)


__all__ = ["ability_cost", "amount", "castable", "countered_if_free", "escape", "forbidden", "holds", "matches", "spell_cost", "usable", "ways"]
