"""Pure questions about a position: does it match, how many, what does it cost, is it allowed.

Each is asked in one place, whatever the mode, the deck or the kind of play.
"""

from __future__ import annotations

from collections import Counter

from ..cards import find
from ..cards.card import Card, Cost, cost_of, on_top
from ..cards.vocabulary import (All, ANY, ACTIVATE, AbilitiesOf, Ability, ActsAsHasty, AnyColour, AsFlash, AtLeast, Boost, CAST,
                                CAST_FROM_ELSEWHERE, CAST_FROM_GRAVE, BATTLEFIELD, CREATURE, CannotLose, CardTypes, CastFromGraveyard, Colours, Condition, Count, Counters,
                                CountersFree, Devotion, ExileCost, Filter, Forbid, HasAbility, IT, IsA, OPPONENT, OPPONENTS, SELF, SLOW,
                                Free, LandsFromGraveyard, NO_CREATURE_KINDS, THAT_MUCH, Tax, Trigger, TurnIs, Value, Was, Way, YOU)
from ..cards.vocabulary import PERMANENT_TYPES
from ..cards.from_grave import OPPONENTS_IN
from ..cards.words_acts import Conditions as ACT_CONDITIONS
from ..cards.words_deeds import AtMost, BehindOnLands
from ..cards.words_more import MANA_SPENT, CheaperByCounters, FirstOf, OnceEachTurn, SomeLandsFromGraveyard
from .state import Item, Ref, Side, State, Thing, replace

COMMANDER_TAX = 2


class Unreadable(ValueError):
    """An amount hangs on an object we do not know, as with a trigger the prompt shows without what set it off."""


# ---- filters and amounts -----------------------------------------------------------------------------------------
PLUS, MINUS = "+1/+1", "-1/-1"
LIFE_TO_SPARE = 20                                    # above it no mana ability is too dear


def matches(what: Filter, card: Card, *, thing: Thing | None = None, x: int = 0, whose: str = YOU, asker: Card | None = None) -> bool:
    if what is ANY:
        return True
    if what.other and asker is card:
        return False
    if what.either:
        return any(matches(f, card, thing=thing, x=x, whose=whose, asker=asker) for f in what.either)
    if what.types and not card.types & set(what.types):
        return False
    if what.both and not card.types >= set(what.both) or what.many_coloured and len(card.colours) < 2 \
            or what.max_toughness is not None and (thing.toughness if thing is not None and thing.toughness is not None else card.toughness or 0) > what.max_toughness:
        return False
    if what.without and ((card.types | card.subtypes | card.supers | card.colours | card.keywords) & set(what.without)
                         or thing is not None and thing.counters and any(thing.counter(k) for k in what.without)):
        return False
    if what.fell and not (thing is not None and thing.fell) or what.keyword and what.keyword not in card.keywords:
        return False
    if what.hardy and not _toughness(card, thing) > _power(card, thing):
        return False
    if what.subtypes and not card.subtypes & set(what.subtypes) and not ("changeling" in card.keywords and set(what.subtypes) - NO_CREATURE_KINDS):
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
    if what.max_value is not None and (most := _bound(what.max_value, x)) is not None and card.value > most:
        return False
    if what.min_value is not None and (least := _bound(what.min_value, x)) is not None and card.value < least:
        return False
    if what.counter and not (thing is not None and thing.counter(what.counter)):
        return False
    if what.max_power is not None and _power(card, thing) > what.max_power or what.min_power is not None and _power(card, thing) < what.min_power:
        return False
    if what.whose != "anyone" and what.whose != whose:
        return False
    if what.token is not None and what.token != bool(thing and thing.token):
        return False
    if what.tapped is not None and what.tapped != bool(thing and thing.tapped):
        return False
    return what.makes_mana is None or what.makes_mana == bool(card.mana_abilities)


def sees_death(trig: Trigger, watcher: Thing, it: Thing) -> bool:
    """Does this trigger of the watcher speak of ``it`` going from the battlefield to the graveyard?"""
    if trig.what == SELF:
        return watcher.id == it.id
    return not isinstance(trig.what, str) and not (trig.what.other and watcher.id == it.id) \
        and matches(trig.what, it.card, thing=it, asker=watcher.card)


def _bound(n: object, x: int) -> int | None:
    """None: it depends on the position, which ``exact`` has to fill in; without it the bound is not known."""
    return x if n == "X" else n if isinstance(n, int) else None


def exact(state: State, what: Filter, **seen: object) -> Filter:
    """The filter with its amounts worked out in this position. ``seen`` as in ``amount``."""
    if what.either:
        return replace(what, either=tuple(exact(state, f, **seen) for f in what.either))
    if (what.max_value is None or isinstance(what.max_value, (int, str))) and (what.min_value is None or isinstance(what.min_value, (int, str))):
        return what
    return replace(what, max_value=None if what.max_value is None else amount(state, what.max_value, **seen),       # type: ignore[arg-type]
                   min_value=None if what.min_value is None else amount(state, what.min_value, **seen))             # type: ignore[arg-type]


def power(state: State, t: Thing) -> int:
    """Its power now. What the board showed is kept, but for a creature whose size counts something: that changes under way."""
    own = [s for s in t.card.static if isinstance(s, Boost) and s.what == SELF and not isinstance(s.power, int)]
    grew = sum(n for i, n in state.swollen if i == t.id) if state.swollen else 0
    if t.power is not None and not own:
        return t.power + grew
    boosts = sum(amount(state, s.power, me=t) for s, who in state.statics
                 if isinstance(s, Boost) and who == state.me.name and not isinstance(s.what, str) and matches(s.what, t.card, thing=t)
                 and not _others_only(s, t))
    return (t.card.power or 0) + grew + t.counter(PLUS) - t.counter(MINUS) + boosts + sum(amount(state, s.power, me=t) for s in own)


def still_in(state: State) -> tuple[Side, ...]:
    """The opponents who have not lost: life left, and no draw from an empty library, or something that keeps them in the game."""
    if all(o.life > 0 and not o.lost for o in state.others):
        return state.others
    spared = {who for s, who in state.statics if isinstance(s, CannotLose)}
    return tuple(o for o in state.others if o.life > 0 and not o.lost or o.name in spared)


def hasty(state: State, t: Thing) -> bool:
    """It may attack: it was here since the turn began, or has haste."""
    return not t.sick or "haste" in t.card.keywords or any(
        who == state.me.name and isinstance(s, Boost) and "haste" in s.keywords and not isinstance(s.what, str) and matches(s.what, t.card, thing=t)
        and not _others_only(s, t)
        for s, who in state.statics)


def rested(state: State, t: Thing) -> bool:
    """It may use an ability with {T}: as for an attack, or something lets it use abilities as if it had haste."""
    return CREATURE not in t.card.types or hasty(state, t) or any(
        who == state.me.name and isinstance(s, ActsAsHasty) and matches(s.what, t.card, thing=t) for s, who in state.statics)


def toughness(t: Thing) -> int:
    """As the board shows it, else the card's with its counters."""
    return t.toughness if t.toughness is not None else (t.card.toughness or 0) + t.counter(PLUS) - t.counter(MINUS)


def _toughness(card: Card, thing: Thing | None) -> int:
    return (thing.toughness if thing is not None and thing.toughness is not None else card.toughness) or 0


def _others_only(s: object, t: Thing) -> bool:
    """A static of this very permanent that speaks of the others."""
    return s.what.other and any(x is s for x in t.card.static)          # type: ignore[attr-defined]


def _power(card: Card, thing: Thing | None) -> int:
    return (thing.power if thing is not None and thing.power is not None else card.power) or 0


def amount(state: State, n: object, *, me: Thing | None = None, x: int = 0, target: Side | None = None, aim: Thing | None = None,
           it: Thing | None = None, gone: Ref | None = None) -> int:
    """The number a card means now. ``target``: the player, ``aim``: the object it was aimed at, ``it``: what a trigger speaks of,
    ``gone``: what was sacrificed for it."""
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
    if isinstance(n, Count) and n.zone == "worn":                           # attached to the one that asks
        return n.times * sum(t.attached == me.id and matches(n.what, t.card, thing=t) for t in state.me.battlefield) + n.plus if me else n.plus
    if isinstance(n, Count):
        return n.times * _count(state, n, target) + n.plus
    if isinstance(n, Colours):
        return len({c for t in state.me.battlefield if t is not me and (me is None or t.id != me.id) or not n.what.other for c in t.card.colours
                    if matches(n.what, t.card, thing=t)})
    if isinstance(n, Value):
        got = n.times * _value(state, n, me, x, aim, it, gone) + n.plus
        return got // 2 if n.half else got
    raise ValueError(f"unknown amount {n!r}")


def _value(state: State, n: Value, me: Thing | None, x: int, aim: Thing | None, it: Thing | None, gone: Ref | None) -> int:
    if n.what == "X":
        return x
    if n.what == OPPONENTS_IN:
        return sum(o.life > 0 and not o.lost for o in state.others)
    if n.what == MANA_SPENT:
        raise Unreadable("the mana spent")
    if n.what == THAT_MUCH:
        if it is None:
            raise Unreadable("how much it was")
        return it.counter(THAT_MUCH)
    if isinstance(n.of, Filter):
        but = it if it is not None else me
        there = [t for s in (state.me, *state.others) for t in s.battlefield if not (n.of.other and but is not None and t.id == but.id)
                 and matches(n.of, t.card, thing=t, whose=YOU if s is state.me else OPPONENT)]
        return max((power(state, t) if n.what == "power" else t.card.value for t in there), default=0)
    whom = {"target": aim, SELF: me, IT: it}.get(n.of) if n.of != "sacrificed" else Thing(gone.id, find(gone.name)) if gone else None
    if whom is None:
        raise Unreadable(f"{n.what} of {n.of}")
    if n.what.endswith(" counters"):
        return whom.counter(n.what.removesuffix(" counters"))
    if n.what == "colours":
        return len(whom.card.colours)
    return power(state, whom) if n.what == "power" else toughness(whom) if n.what == "toughness" else whom.card.value


def _count(state: State, n: Count, target: Side | None) -> int:
    if n.zone == "players":
        return len(state.others)
    if n.zone == "players hit":
        return len(state.hit)
    if n.zone == "library":
        return state.me.library_size
    if n.zone == "cast this turn" and n.whose == YOU:                       # of ours only how many there were is known
        return state.casts
    if n.zone == "cast this turn":
        return sum(matches(n.what, c) for c in state.other_casts)
    if n.zone == "hand":
        if n.whose == "target":
            return target.hand_size if target else 0
        return state.held if n.whose == YOU else sum(o.hand_size for o in state.others)
    sides = (state.me,) if n.whose == YOU else state.others if n.whose in (OPPONENT, OPPONENTS) else (state.me, *state.others)
    unknown = state.milled if n.zone == "graveyard" and n.what is ANY and state.me in sides else 0
    return unknown + sum(matches(n.what, t.card, thing=t, whose=YOU if s is state.me else OPPONENT) for s in sides for t in getattr(s, n.zone))


def holds(state: State, condition: Condition | None, *, me: Thing | None = None, x: int = 0, was: frozenset[str] = frozenset(),
          it: Thing | None = None, aim: Thing | None = None) -> bool:
    if condition is None:
        return True
    if isinstance(condition, AtLeast):
        return amount(state, condition.amount, me=me, x=x, it=it) >= amount(state, condition.n, me=me, x=x, it=it)
    if isinstance(condition, AtMost):
        return amount(state, condition.amount, me=me, x=x, it=it) <= condition.n
    if isinstance(condition, ACT_CONDITIONS):
        from .acts import holds_act                                      # it knows the effects, which know us
        return holds_act(state, condition, me)
    if isinstance(condition, BehindOnLands):
        ours = sum(t.card.is_land for t in state.me.battlefield)
        return any(sum(t.card.is_land for t in o.battlefield) > ours for o in state.others)
    if isinstance(condition, All):
        return all(holds(state, c, me=me, x=x, was=was, it=it, aim=aim) for c in condition.of)
    if isinstance(condition, Was):
        return condition.word in was or condition.word == "attached" and me is not None and any(t.id == me.attached for t in state.me.battlefield)
    if isinstance(condition, IsA):
        whom = it if condition.of == IT else aim
        return whom is not None and matches(condition.what, whom.card, thing=whom)
    if isinstance(condition, FirstOf):
        if condition.what is ANY and not condition.has_x:
            return state.casts == 1
        fit = [c for c in state.our_casts if matches(condition.what, c) and (not condition.has_x or c.cost is not None and c.cost.xs)]
        return len(state.our_casts) == state.casts and len(fit) == 1 and fit[0] is state.our_casts[-1]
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
    if during == SLOW:
        return not (state.main_phase and not state.stack)
    return during != "not theirs" or not state.mine


def best_type(state: State) -> str:
    """The creature type most of the coloured creatures have that we can cast, then most of those we may still draw."""
    at_hand, later = Counter(), Counter()                                                            # type: ignore[var-annotated]
    for cards, n in ((t.card for t in (*state.hand, *state.me.command)), at_hand), ((find(name) for name in state.unseen), later):
        for c in cards:
            if c.is_creature and c.colours:
                n.update(c.subtypes)
    return max(sorted(at_hand | later), key=lambda t: (at_hand[t], later[t]), default="")


def best_card_type(state: State, among: tuple[str, ...]) -> str:
    """Of these card types the one most of our cards in hand have, then most of those we may still draw."""
    at_hand, later = (Counter(t for c in cards for t in c.types if t in among) for cards in
                      ((t.card for t in (*state.hand, *state.me.command)), (find(name) for name in state.unseen)))
    return max(among, key=lambda t: (at_hand[t], later[t]))


def forbidden(state: State, action: str, card: Card, *, mana_ability: bool = False, x: int = 0) -> bool:
    """A lock in play stops us from doing this with this card, or a spell with split second on the stack. ``x``: of the spell as it is
    cast, for on the stack it is as dear as it was made."""
    if x and card.cost is not None and card.cost.xs:
        cost = card.cost.with_x(x)
        card = replace(card, cost=cost, value=cost.value)                    # the value is remembered by the card: both change together
    if action in (CAST, ACTIVATE) and not mana_ability and any(i.is_spell and "split_second" in i.card.keywords for i in state.stack):
        return True
    for s, controller in state.statics:
        if not isinstance(s, Forbid) or s.action != action or not _concerns(state, s.who, s.during, controller):
            continue
        if mana_ability and not s.mana_abilities_too or not matches(exact(state, s.what), card):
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
        if isinstance(s, Tax) and not s.abilities and _concerns(state, s.who, s.during, controller) and matches(s.what, card) \
                and not (s.what.other and any(x is s for x in card.static)):
            n = amount(state, s.n) * (state.casts if s.per_earlier_spell else 1)
            if n < 0:                                        # a reduction: its minimum only limits it
                less, floor = less + n, max(floor, s.minimum)
            else:
                more, least = more + n, max(least, s.minimum)
    for s, controller in state.statics:
        if isinstance(s, CheaperByCounters) and controller == state.me.name and matches(s.what, card) and (not s.first_x or _first_x(state, card)):
            less -= sum(t.counter(s.kind) for t in state.me.battlefield if any(x is s for x in t.card.static))
    if state.zone_of(thing.id) == "command":
        more += COMMANDER_TAX * dict(state.commander_casts).get(card.name, 0)
    from .standing import cheaper                           # it asks us
    less -= cheaper(state, thing)
    if (way is None or way.cost is None) and not x and any(isinstance(s, Free) and _concerns(state, s.who, "", c) and matches(s.what, card) for s, c in state.statics):
        base = cost_of("")                                       # what is added to it is still to be paid
    cost = _reduced(base.with_x(x).plus(more), less, floor)
    return cost.plus(max(0, least - cost.value))


def _first_x(state: State, card: Card) -> bool:
    """Would this be the first spell with {X} we cast this turn?"""
    return bool(card.cost and card.cost.xs) and len(state.our_casts) == state.casts and not any(c.cost and c.cost.xs for c in state.our_casts)


def _reduced(cost: Cost, less: int, floor: int) -> Cost:
    """A reduction takes generic mana only, and does not go below its minimum nor raise a cost already below it."""
    return cost.plus(-min(-less, cost.generic, max(0, cost.value - floor)))


def ability_cost(state: State, thing: Thing, ability: Ability, x: int = 0) -> Cost:
    """What activating it costs in mana now."""
    from .standing import equips_free
    if equips_free(state, ability):
        return cost_of("")
    more, less, floor = 0, -amount(state, ability.cheaper_by, me=thing), 0
    for s, controller in state.statics:
        if isinstance(s, Tax) and s.abilities and not (s.not_mana and ability.is_mana) and _concerns(state, s.who, s.during, controller) and (
                any(t.attached == thing.id and s in t.card.static for t in state.me.battlefield) if s.what.name == "attached" else matches(s.what, thing.card, thing=thing)):
            n = amount(state, s.n)
            more, less, floor = more + max(0, n), less + min(0, n), max(floor, s.minimum if n < 0 else 0)
    cost = _reduced(cost_of(ability.cost).with_x(x).plus(more), less, floor)
    if any(isinstance(s, AnyColour) and who == state.me.name and matches(s.what, thing.card, thing=thing) for s, who in state.statics):
        cost = Cost(tuple(p for p in cost.pips if p == {"C"}), cost.generic + sum(p != {"C"} for p in cost.pips))
    return cost


def surroundings(state: State) -> int | None:
    """One number for everything around a permanent that decides which mana abilities it has and what they make, as long as nothing is
    counted: statics, grants, what is attached to what, whose turn, our life when it is short. None: a lock counts something."""
    if "surroundings" not in state.memo:
        statics, me = state.statics, state.me
        if any(isinstance(s, Forbid) and s.mana_abilities_too and (s.per_turn is not None or exact(state, s.what) is not s.what) for s, _ in statics):
            number = None
        else:
            key = (tuple([id(s) for s, _ in statics]), tuple([who for _, who in statics]), tuple([id(g) for g in state.grants]),
                   tuple([(t.attached, t.card.name) for t in me.battlefield if t.attached]), state.active, state.main_phase and not state.stack,
                   min(me.life, LIFE_TO_SPARE), state.colours)
            known = state.shared.setdefault("surroundings", {})
            number = known.setdefault(key, (len(known), statics, state.grants))[0]             # kept with it, so that no id is used again
        state.memo["surroundings"] = number
    return state.memo["surroundings"]


def all_abilities(state: State, thing: Thing) -> tuple[Ability, ...]:
    """The activated abilities of a permanent of ours: printed, read from the board, and given by statics and grants."""
    around = surroundings(state)
    if around is None:
        return _all_abilities(state, thing)
    known = state.shared.setdefault("abilities", {})
    if (kept := known.get((id(thing), around))) is not None:
        return kept[1]
    out = _all_abilities(state, thing)
    if not borrows(state, thing):
        known[id(thing), around] = (thing, out)
    return out


def _lending(state: State) -> tuple[HasAbility | AbilitiesOf, ...]:
    if "lending" not in state.memo:
        state.memo["lending"] = tuple(s for s, who in state.statics if who == state.me.name and isinstance(s, (HasAbility, AbilitiesOf)))
    return state.memo["lending"]


def borrows(state: State, thing: Thing) -> bool:
    """Its abilities may be those of other cards: they hang on what else is there."""
    return any(isinstance(s, AbilitiesOf) for s in (*thing.card.static, *_lending(state)))


def _all_abilities(state: State, thing: Thing) -> tuple[Ability, ...]:
    given = list(thing.given)
    for s in _lending(state):
        if isinstance(s, HasAbility) and not isinstance(s.what, str) and matches(s.what, thing.card, thing=thing):
            given.append(s.ability)
        elif isinstance(s, AbilitiesOf) and not isinstance(s.given_to, str) and matches(s.given_to, thing.card, thing=thing):
            given += _borrowed(state, thing, s)
    for s in thing.card.static:
        if isinstance(s, HasAbility) and s.what == SELF:
            given.append(s.ability)
        elif isinstance(s, AbilitiesOf) and s.given_to == SELF:
            given += _borrowed(state, thing, s)
    if "attached" not in state.memo:
        state.memo["attached"] = tuple(t for t in state.me.battlefield if t.attached)
    for t in state.memo["attached"]:
        if t.attached == thing.id:
            given += [s.ability for s in t.card.static if isinstance(s, HasAbility) and s.what == "attached"]
    given += [g.gives for g in state.grants if isinstance(g.gives, Ability) and not isinstance(g.what, str) and matches(g.what, thing.card, thing=thing)]
    if not given:
        return thing.card.abilities
    out = list(thing.card.abilities)
    printed = len(out)
    for a in given:                                                    # what the board shows and we work out ourselves is one ability
        if not any((a.cost, a.extra, a.effects) == (b.cost, b.extra, b.effects) for b in out[printed:]):
            out.append(a if all(a.key != b.key for b in out) else replace(a, key=f"{a.key} of {_lender(state, a)}"))
    return tuple(out)


def _lender(state: State, a: Ability) -> str:
    """Who gives this ability: a key means one ability only, so the second of a name is told by its giver."""
    return next((t.card.name for t in state.me.battlefield for s in t.card.static
                 if isinstance(s, HasAbility) and (s.ability.cost, s.ability.extra, s.ability.effects) == (a.cost, a.extra, a.effects)), "another")


def _borrowed(state: State, thing: Thing, s: AbilitiesOf) -> list[Ability]:
    """Named by their owner too: two cards may each have an "untap" of another cost."""
    if s.zone == BATTLEFIELD:
        cards = [t.card for t in state.me.battlefield if t.id != thing.id and t.card.name != thing.card.name and matches(s.what, t.card, thing=t)]
    else:
        cards = [c for t in state.me.battlefield if any(x is s for x in t.card.static) for c in map(find, t.holds) if matches(s.what, c)]
    return [replace(a, key=f"{a.key} of {c.name}") for c in dict.fromkeys(cards) for a in c.abilities if a.zone == BATTLEFIELD]


def castable(state: State, thing: Thing, way: Way | None = None) -> bool:
    """Timing, zone and locks allow it; whether it can be paid is another question."""
    card, zone = thing.card, state.zone_of(thing.id)
    if card.is_land or (card.cost if way is None or way.cost is None else way.cost) is None or forbidden(state, CAST, card):
        return False
    if zone != "hand" and forbidden(state, CAST_FROM_ELSEWHERE, card) or zone == "graveyard" and forbidden(state, CAST_FROM_GRAVE, card):
        return False
    if way is not None and not isinstance(way.condition, Was) and not holds(state, way.condition, me=thing):
        return False
    allowed = way.zone if way is not None else "hand"
    if zone != allowed and not (allowed == "hand" and (zone == "command" or zone == "exile" and thing.id in state.lent)):
        return False
    return card.instant_speed or (state.main_phase and not state.stack) or any(
        isinstance(s, AsFlash) and controller == state.me.name and matches(s.what, card) for s, controller in state.statics)


def ways(state: State, thing: Thing) -> tuple[Way | None, ...]:
    """The printed way (None), the others the card has, those a permanent gives it (escape), and each with an additional cost that may be paid."""
    card, out = thing.card, []
    if state.zone_of(thing.id) in ("hand", "command", "exile"):
        out.append(None)
    out += [w for w in card.ways]
    for s, controller in state.statics:
        if isinstance(s, CastFromGraveyard) and controller == state.me.name and matches(s.what, card) and leave_left(state, s, card) is not None:
            out.append(escape(s.exile, s.exiled_after))
    out += [on_top(w, price) for w in out for price in card.optional if w is None or w.cost is None or price.cost is None]
    return tuple(w for w in out if castable(state, thing, w))


def free_at_once(state: State, card: Card, what: Filter) -> bool:
    """A card just found may be cast for nothing. Left out, so that it comes to our hand: what asks for a further cost, for an X or for modes."""
    return (card.cost is not None and not card.is_land and not card.cost.xs and not card.extra and not card.modes and matches(what, card)
            and not forbidden(state, CAST, card) and not forbidden(state, CAST_FROM_ELSEWHERE, card))


def escapes(state: State, card: Card) -> int | None:
    """How many others in our graveyard it takes to cast this card from there, by leave of a permanent, and have it as if from the hand."""
    if card.is_land or card.cost is None or forbidden(state, CAST, card) or forbidden(state, CAST_FROM_GRAVE, card) or forbidden(state, CAST_FROM_ELSEWHERE, card):
        return None
    return min((s.exile for s, controller in state.statics if isinstance(s, CastFromGraveyard) and controller == state.me.name
                and not s.exiled_after and matches(s.what, card) and leave_left(state, s, card) is not None), default=None)


def leave_left(state: State, s: CastFromGraveyard | SomeLandsFromGraveyard, card: Card) -> str | None:
    """None: this leave to use a card of the graveyard is used up for the turn. Else the mark that says so, "" where there is no limit."""
    if not isinstance(s, OnceEachTurn) and not (isinstance(s, SomeLandsFromGraveyard) and s.once):
        return ""
    if not state.mine:
        return None
    source = next((t.id for t in state.me.battlefield if any(x is s for x in t.card.static)), "")
    kinds = sorted(card.types & PERMANENT_TYPES) if isinstance(s, OnceEachTurn) and s.each_type else [type(s).__name__]
    return next((mark for k in kinds if (mark := f"grave:{source}:{k}") not in state.used), None)


def leave_used(state: State, card: Card, land: bool = False) -> State:
    """A card of ours is played from the graveyard: a leave that is good once a turn is used up, if no other allows it."""
    kind = LandsFromGraveyard if land else CastFromGraveyard
    marks = [mark for s, who in state.statics if who == state.me.name and isinstance(s, kind) and matches(s.what if hasattr(s, "what") else ANY, card)
             and (mark := leave_left(state, s, card)) is not None]
    return state if not marks or "" in marks else replace(state, used=(*state.used, marks[0]))


def escape(exile: int, exiled_after: bool = False) -> Way:
    return Way("flashback" if exiled_after else "escape", cost=None, extra=(ExileCost(Filter(other=True), "graveyard", exile),) if exile else (), zone="graveyard")


def usable(state: State, thing: Thing, ability: Ability) -> bool:
    """An activated ability may be used now, its costs aside."""
    if state.zone_of(thing.id) != ability.zone or forbidden(state, ACTIVATE, thing.card, mana_ability=ability.is_mana):
        return False
    if ability.sorcery_speed and not (state.main_phase and not state.stack) or ability.per_turn and thing.id in state.used:
        return False
    return holds(state, ability.condition, me=thing)


def countered_if_free(state: State, item: Item) -> bool:
    return item.free and item.is_spell and any(
        isinstance(s, CountersFree) and _concerns(state, s.who, "", controller) for s, controller in state.statics)


__all__ = ["MINUS", "PLUS", "Unreadable", "ability_cost", "all_abilities", "amount", "borrows", "castable", "countered_if_free", "escape", "escapes", "exact", "forbidden", "free_at_once", "hasty", "holds",
           "leave_left", "leave_used", "matches", "power", "rested", "sees_death", "spell_cost", "surroundings", "usable", "ways"]
