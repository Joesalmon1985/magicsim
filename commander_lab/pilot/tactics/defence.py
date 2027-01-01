"""What a full table asks of us besides our own turn: which answer to an object of an opponent, which block, which attack.

Everything here is a plan with the same numbers as any other, and ``strategy.choose`` compares them. The model says what a play does;
the end of a fight is worked out below, with the blocks that are worst for whoever attacks.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from functools import lru_cache
from types import MappingProxyType

from ..cards import vocabulary as v
from ..cards.card import Card, cost_of
from ..decks.recipe import Deck
from ..model.actions import Refused, Wishes, actions
from ..model.apply import apply, resolve_top
from ..model.move import move
from ..model.rules import forbidden, hasty, matches
from ..model.rules import power as size
from ..model.state import LETHAL, Action, Assault, Item, Kind, Ref, Side, State, Thing, replace
from ..weights import WEIGHTS, total
from . import facts, risk, threat
from .asked import decide
from .combat import strike, unhurt
from .numbers import measured, only, plan_of, undominated
from .plan import Aim, Plan
from .search import Line
from .value import debt, on_board, value

WIDTH = 24                                            # sets of blocks followed at once
ONE_BY_ONE = 12                                       # attackers up to which each number of them is tried
HOPE = 0.1                                            # that somebody who can pay does not: only if the game is lost otherwise
NOTHING: Mapping[str, float] = MappingProxyType({})
SHOWN = 3                                             # of blocks or attacks offered to strategy


# ---- answers -----------------------------------------------------------------------------------------------------
def answers(state: State, deck: Deck, avoid: Refused = frozenset(), meant: Mapping[str, float] = NOTHING) -> Iterable[Plan]:
    """Each way to stop the opponent's object on top of the stack, spell or ability; of each card the best. ``meant``: what the plan was
    worth that a spell of ours on the stack belongs to."""
    top = state.stack[0]
    names = frozenset(t.card.name for t in (*state.hand, *state.me.battlefield) if reaches_stack(t.card))
    stake = at_stake(state, top, deck, meant) if names else 0.0
    yield from _silences(state, deck, avoid)
    if stake <= 0:
        return
    aim = Aim.PROTECT if any(ref.id == i.id for ref in top.targets for i in state.stack if i.mine) else Aim.ANSWER
    wins = threat.wins_now(state, top)
    later = frozenset(t.card.name for t in state.hand if t.card.name in names and threat.can_wait(state, top, t.card))
    best: dict[str, Plan] = {}
    for a in actions(state, Wishes(only=names - later, payments=1, avoid=avoid)):
        if a.source is None or top.id not in {r.id for r in (*a.targets, *(r for p in a.picks for r in p.refs))}:
            continue
        sure = works(state, a, top) or wins and HOPE * works(state, a, top, pays=False)
        if not sure:
            continue
        after = _answered(state, a, top)
        if aim is Aim.ANSWER and debt(after) > debt(state):
            continue                                                                               # we would lose in our next upkeep instead
        plan = plan_of(state, deck, aim, f"stop {top.card.name}", Line((a,), after), stake * sure, sure * wins)
        old = best.get(a.source.name)
        if plan is not None and (old is None or plan.features.gain > old.features.gain):
            best[a.source.name] = plan
    yield from best.values()


def _silences(state: State, deck: Deck, avoid: Refused) -> Iterable[Plan]:
    """What brings an opponent new cards in their own turn may resolve, if nothing can be cast with them before the turn is over."""
    names = frozenset(t.card.name for t in state.hand if facts.ends_casting(t.card))
    theirs = [i for i in state.stack if not i.mine and i.owner == state.active] if names else []
    cards = sum(facts.brings_now(facts.spell_words(i.card) if i.is_spell else i.effects) for i in theirs)
    if cards <= 0:
        return
    saved = total({"turn_of_new_cards": cards}, WEIGHTS.stake)
    best: dict[str, Plan] = {}
    for a in actions(state, Wishes(only=names, payments=1, avoid=avoid)):
        if a.kind is not Kind.CAST or a.source is None or a.targets and a.targets[0].name != state.active:
            continue
        after = resolve_top(apply(state, a))
        plan = plan_of(state, deck, Aim.ANSWER, "no more spells this turn", Line((a,), after), saved)
        old = best.get(a.source.name)
        if plan is not None and (old is None or plan.features.gain > old.features.gain):
            best[a.source.name] = plan
    yield from best.values()


@lru_cache(maxsize=None)
def reaches_stack(card: Card) -> bool:
    """It may be aimed at something on the stack: when cast, by an ability, or as it enters."""
    every = (*facts.spell_words(card), *(e for a in card.abilities for e in facts.words(a.effects)),
             *(e for t in card.triggers if t.when == v.ENTERS and card.instant_speed for e in facts.words(t.effects)))
    return any(_stops(e) for e in every)


def _stops(e: v.Effect) -> bool:
    return isinstance(e, v.Counter) or isinstance(e, v.NewTargets) and isinstance(e.what, v.Filter) and not e.copy \
        or isinstance(e, v.ExileObject) and e.zone == v.STACK or isinstance(e, v.Bounce) and v.STACK in e.zones


def works(state: State, a: Action, top: Item, pays: bool = True) -> float:
    """1 if this answer stops it, 0 if it does nothing to it. ``pays``: they pay what keeps it, if they can."""
    card = state.thing(a.source.id).card                                                             # type: ignore[union-attr]
    said = [e for e in (*(x for k in a.mode for x in facts.words(card.modes[k])), *facts.words(card.cast), *(
        x for b in card.abilities if a.kind is Kind.ACTIVATE and b.key == a.ability for x in facts.words(b.effects)), *(
        x for t in card.triggers if a.kind is Kind.CAST and t.when == v.ENTERS for x in facts.words(t.effects))) if _stops(e)]
    owner = threat.owner_of(state, top)
    if owner is None:
        return 0.0
    safe = top.is_spell and threat.uncounterable(state, owner, top.card)
    times = 1 + state.table_casts * ("storm" in card.keywords and a.kind is Kind.CAST)                 # each copy asks again
    for e in said:
        if isinstance(e, v.Counter):
            if not safe and not (pays and e.unless and times * cost_of(e.unless).value <= risk.open_mana(owner)):
                return 1.0
        elif isinstance(e, v.NewTargets):
            if e.control or _moves(state, e, top):
                return 1.0
        else:
            return 1.0
    return 0.0


def _moves(state: State, e: v.NewTargets, top: Item) -> bool:
    """It has a target that can become another: the engine lists the player a trigger speaks of, too, and that is none. What can only be
    turned to a creature of ours was aimed at a permanent."""
    there = {t.id for s in (state.me, *state.others) for t in s.battlefield} if e.itself else set()
    return not top.loose and any(not e.itself or r.id in there for r in top.targets)


def _answered(state: State, a: Action, top: Item) -> State:
    """The position with the answer resolved and what it stopped gone; what else lay on the stack is still there."""
    after = apply(state, a)
    while after.stack and after.stack[0].mine and not after.over and any(i.id == top.id for i in after.stack):
        after = resolve_top(after)
    below = state.stack[1:]
    return after if after.over and not after.stopped else replace(after, stopped="", stack=below)


def ends_game(item: Item) -> bool:
    """Ours."""
    return facts.ends_game(item.card) if item.is_spell else any(isinstance(e, v.WinGame) for e in facts.words(item.effects))


def at_stake(state: State, item: Item, deck: Deck, meant: Mapping[str, float] = NOTHING) -> float:
    """What we save by stopping it, in the measure of ``value``: our own spell it is aimed at, with the win or the big draw that it was
    cast for, or what it brings its owner and what it takes from us."""
    aimed = [i for ref in item.targets for i in state.stack if i.mine and i.id == ref.id]
    if aimed:
        mine = aimed[0]
        alone = total({"spell": mine.is_spell, "mana_value": mine.card.value * mine.is_spell, "draws": min(facts.draws(mine.card), 6),
                       "ends_game": ends_game(mine)}, WEIGHTS.stake)
        return max(alone, meant.get(mine.card.name, 0.0) * mine.is_spell)
    return threat.of(state, item) + _taken(state, item, deck)


def _taken(state: State, item: Item, deck: Deck) -> float:
    """What of ours it removes."""
    said = facts.spell_words(item.card) if item.is_spell else tuple(facts.words(item.effects))
    hit = {r.id for r in item.targets}
    out = 0.0
    for t in state.me.battlefield:
        for e in said:
            if not isinstance(e, (v.Destroy, v.Bounce, v.ExileObject, v.GainControl)) or isinstance(e, v.ExileObject) and e.zone != v.BATTLEFIELD:
                continue
            each = getattr(e, "each", False)
            if t.id in hit if not each else isinstance(e.what, v.Filter) and matches(e.what, t.card, thing=t, whose=v.OPPONENT):
                out += on_board(t, deck)
                break
    return out


# ---- a fight -----------------------------------------------------------------------------------------------------
def _toughness(t: Thing) -> int:
    return (t.toughness if t.toughness is not None else t.card.toughness) or 0


def _strikes_first(t: Thing) -> bool:
    return bool(t.card.keywords & {"first_strike", "double_strike"})


def may_block(b: Thing, a: Thing) -> bool:
    return b.card.is_creature and not b.tapped and not ("flying" in a.card.keywords and not b.card.keywords & {"flying", "reach"})


def _exchange(state: State, a: Thing, blockers: tuple[Thing, ...]) -> tuple[int, set[str]]:
    """Damage that goes through to the player, and who dies."""
    n = max(0, size(state, a))
    if not blockers:
        return n * (2 if "double_strike" in a.card.keywords else 1), set()
    dead: set[str] = set()
    left = n
    for b in sorted(blockers, key=lambda b: (_toughness(b), b.id)):
        need = min(1, n) if "deathtouch" in a.card.keywords else _toughness(b)
        if left >= need > 0 and "indestructible" not in b.card.keywords:
            dead.add(b.id)
        left = max(0, left - need)
    back = [b for b in blockers if not (b.id in dead and _strikes_first(a) and not _strikes_first(b))]
    hurt = sum(max(0, size(state, b)) for b in back)
    if "indestructible" not in a.card.keywords and (hurt >= _toughness(a) or any("deathtouch" in b.card.keywords and size(state, b) > 0 for b in back)):
        dead.add(a.id)
        if any(map(_strikes_first, back)) and not _strikes_first(a) and sum(size(state, b) for b in back if _strikes_first(b)) >= _toughness(a):
            dead -= {b.id for b in blockers}
    return left if "trample" in a.card.keywords else 0, dead


Pairs = tuple[tuple[str, str], ...]                   # blocker, attacker


def fought(state: State, fight: tuple[Assault, ...], blocks: Pairs = ()) -> State:
    """The position after the damage, whoever attacks. ``blocks``: besides those already made."""
    there = {t.id: t for s in (state.me, *state.others) for t in s.battlefield}
    lost: dict[str, int] = {}
    dead: set[str] = set()
    killed: set[str] = set()                                                 # by one commander, whatever life is left
    hit = set(state.hit)
    if unhurt(state, "")[1]:
        fight = ()
    for f in fight:
        a = there.get(f.attacker.id)
        if a is None:
            continue
        by = tuple(there[i] for i in dict.fromkeys([*(r.id for r in f.blockers), *(b for b, at in blocks if at == a.id)]) if i in there)
        through, died = _exchange(state, a, by)
        dead |= died
        if unhurt(state, f.whom)[0]:
            continue
        lost[f.whom] = lost.get(f.whom, 0) + through
        if (need := a.still_needs(f.whom)) is not None and through >= need:
            killed.add(f.whom)
        if through and f.whom != state.me.name:
            hit.add(f.whom)
    me = replace(state.me, life=state.me.life - lost.get(state.me.name, 0))
    others = tuple(replace(o, life=o.life - lost.get(o.name, 0), battlefield=tuple(t for t in o.battlefield if t.id not in dead)) for o in state.others)
    others = tuple(o for o in others if o.life > 0 and o.name not in killed)
    lives = me.life > 0 and me.name not in killed
    after = replace(state, me=me, others=others, combat=(), hit=frozenset(hit), lost=not lives, won=not others and lives)
    return move(after, tuple(t.ref for t in state.me.battlefield if t.id in dead), "graveyard")


# ---- blocks ------------------------------------------------------------------------------------------------------
def blocks(state: State, deck: Deck, able: frozenset[str]) -> tuple[Plan, ...]:
    """No block, and the best sets of blocks. ``able``: the creatures the engine lets us block with."""
    fight = tuple(f for f in state.combat if f.whom == state.me.name)
    walls = [t for t in state.me.battlefield if t.id in able]
    none = fought(state, fight)
    found = _sets(state, fight, walls, lambda s: value(s, deck))
    ranked = [(), *[b for b in found if b][:SHOWN]]
    out = []
    for pairs in ranked:
        after = fought(state, fight, pairs)
        saves = float(none.lost and not after.lost)
        numbers = measured(state, deck, none if after.lost else after, (), False, saves_game=saves)
        step = Action(Kind.BLOCK, targets=tuple(Ref(i) for p in pairs for i in p))
        plan = Plan(Aim.BLOCK if pairs else Aim.HOLD, "block" if pairs else "no block", (step,), after, features=numbers)
        ours = sum(on_board(t, deck) for t in after.me.battlefield)
        theirs = -sum(on_board(t, deck) for o in after.others for t in o.battlefield)
        out.append((plan, (float(not after.lost), ours, float(after.me.life), theirs)))
    return tuple(undominated(out))


def _sets(state: State, fight: tuple[Assault, ...], walls: list[Thing], worth, width: int = WIDTH) -> list[Pairs]:             # type: ignore[no-untyped-def]
    """Sets of blocks, the best by ``worth`` first. The strongest attackers are looked at first; of equal ones the next is blocked
    only if the one before it is."""
    there = {t.id: t for s in (state.me, *state.others) for t in s.battlefield}
    come = sorted((there[f.attacker.id] for f in fight if f.attacker.id in there), key=lambda t: (-size(state, t), t.id))
    beam: list[Pairs] = [()]
    known: dict[Pairs, float] = {}
    last: dict[Thing, str] = {}

    def rank(p: Pairs) -> tuple[float, int]:
        if p not in known:
            known[p] = -worth(fought(state, fight, p))
        return known[p], len(p)
    for a in come:
        before = last.get(kind := replace(a, id=""))
        last[kind] = a.id
        fit = [b for b in walls if may_block(b, a)]
        alone = [] if "menace" in a.card.keywords else [(b,) for b in fit]
        pairs = [(b, c) for i, b in enumerate(fit) for c in fit[i + 1:]]
        more = list(beam)
        for old in beam:
            used = {b for b, _ in old}
            if before is not None and not any(at == before for _, at in old):
                continue
            more += [(*old, *((b.id, a.id) for b in group)) for group in (*alone, *pairs) if not any(b.id in used for b in group)]
        beam = sorted(more, key=rank)[:width]
    return beam


# ---- attacks -----------------------------------------------------------------------------------------------------
def attacks(state: State, deck: Deck, able: frozenset[str] | None = None) -> tuple[Plan, ...]:
    """No attack, the attack that wins, or the best few. An opponent blocks as is worst for us, and what is tapped then does not stand
    in the way of what they send back."""
    if won := strike(state):
        fight = tuple(Assault(Ref(i), whom) for group, whom in won for i in group)
        after = replace(state, won=True)
        return (Plan(Aim.WIN, "attack", (_attack(fight),), after, True, 1.0, features=measured(state, deck, after, (), True)),)
    ready = [t for t in state.me.battlefield if t.card.is_creature and not t.tapped and hasty(state, t) and size(state, t) > 0
             and "defender" not in t.card.keywords and not forbidden(state, v.ATTACK_WITH, t.card) and (able is None or t.id in able)]
    army = len(ready) > ONE_BY_ONE
    if army:
        ready.sort(key=lambda t: (_rank(state, t)[:2], t.token, t.card.name, t.id), reverse=True)
    before = _deadly(state)
    found: list[tuple[Plan, tuple[float, ...]]] = [_offered(state, deck, (), before)]
    now: tuple[Assault, ...] = ()
    while len(now) < len(ready):                                             # one attacker more, as long as it pays
        used = {f.attacker.id for f in now}
        left = [t for t in ready if t.id not in used]
        first: dict[object, int] = {}                                        # which of several equal ones attacks is no question
        for k, t in enumerate(left):
            first.setdefault(_rank(state, t) if army else replace(t, id=""), k)
        n = max(1, len(now)) if army else 1                                  # an army goes in groups: as many again as go already
        more = [_offered(state, deck, (*now, *(Assault(t.ref, o.name) for t in left[k:k + n])), before)
                for k in first.values() for o in state.others if o.life > 0]
        if not more:
            break
        best = max(more, key=lambda x: (_worth(x[0]), x[1]))
        found.append(best)
        now = tuple(Assault(a, w.name) for a, w in zip(best[0].steps[0].targets[::2], best[0].steps[0].targets[1::2]))
    kept = undominated(found)
    return tuple(p for p in kept if p in sorted(kept, key=_worth, reverse=True)[:SHOWN])


def _rank(state: State, t: Thing) -> tuple[object, ...]:
    """In an army those that fight alike and are missed alike are one."""
    return size(state, t), _toughness(t), t.card.keywords, t.token, bool(t.card.mana_abilities), t.commander


def _worth(p: Plan) -> float:
    return total(p.features.terms(), WEIGHTS.plan)


def _attack(fight: tuple[Assault, ...]) -> Action:
    return Action(Kind.ATTACK, targets=tuple(r for f in fight for r in (f.attacker, Ref("", f.whom))))


def _offered(state: State, deck: Deck, fight: tuple[Assault, ...], before: bool) -> tuple[Plan, tuple[float, ...]]:
    gone = {f.attacker.id for f in fight}
    sent = state.with_me(battlefield=tuple(replace(t, tapped=True) if t.id in gone and "vigilance" not in t.card.keywords else t
                                           for t in state.me.battlefield))
    blocked: Pairs = ()
    for o in state.others:
        theirs = tuple(f for f in fight if f.whom == o.name)
        if theirs:
            known = state.memo.setdefault("blocked", {})                     # who else is attacked does not change what one player blocks
            if theirs not in known:
                walls = [t for t in o.battlefield if t.card.is_creature]
                many = len(theirs) > ONE_BY_ONE and len(walls) * len(theirs) > 4 * WIDTH
                known[theirs] = _sets(sent, theirs, walls, lambda s: -value(s, deck), WIDTH // 4 if many else WIDTH)[0]
            blocked += known[theirs]
    after = _set_off(fought(sent, fight, blocked), sent, fight, blocked, deck) if fight else state
    exposed = float(not before and not after.won and _deadly(after))
    idle = -float(sum(facts.makes(t.card) for t in sent.me.battlefield if t.id in gone and t.card.mana_abilities))
    numbers = replace(measured(state, deck, after, (), False, exposed=exposed), idle=-idle)
    plan = Plan(Aim.ATTACK if fight else Aim.HOLD, "attack" if fight else "no attack", (_attack(fight),), after, features=numbers)
    return plan, (value(after, deck), sum(on_board(t, deck) for t in after.me.battlefield), -exposed, idle, numbers.answers)


def _set_off(after: State, sent: State, fight: tuple[Assault, ...], blocked: Pairs, deck: Deck) -> State:
    """What our own permanents do for an attack and for the damage: each trigger answered as ``asked`` would, and resolved."""
    if after.over:
        return after
    stopped = {a for _, a in blocked}
    there = {t.id: t for t in sent.me.battlefield}
    came = [there[f.attacker.id] for f in fight if f.attacker.id in there]
    through = [t for t in came if t.id not in stopped]
    for source in after.me.battlefield:
        for trig in source.card.triggers:
            whom = {v.ATTACKS: came, v.HITS_PLAYER: through, "second main phase": [source] if through else []}.get(trig.when, [])
            for t in whom:
                if t.id != source.id if trig.what == v.SELF else not (isinstance(trig.what, v.Filter) and matches(trig.what, t.card, thing=t)):
                    continue
                if after.over:
                    return after
                item = Item(f"trigger:{source.id}:{t.id}", source.card, True, after.me.name, trig.effects, False, thing=source, source=source.id, cause=t)
                put = replace(after, stack=(item,))
                a = decide(put, item, deck)
                done = resolve_top(replace(put, stack=(replace(item, action=a, targets=a.targets if a else ()),)))
                after = done if not done.lost else after
                if trig.once:                          # "one or more attack": once, however many there are
                    break
    return after if after.won or after.lost else replace(after, stack=())


def _deadly(state: State) -> bool:
    """Could the creatures we see kill us before our next turn, with ours that stand in their way? Each of ours stops one attacker of
    each opponent, the strongest it can; a commander that has hurt us before goes first if two more blows kill (something may double them)."""
    def kills(t: Thing) -> bool:
        need = t.still_needs(state.me.name)
        return need is not None and _theirs(state, o, t) * (1 if need == LETHAL else 2) >= need
    if unhurt(state, state.me.name)[0]:
        return False
    through = 0
    for o in state.others:
        come = sorted((t for t in o.battlefield if t.card.is_creature and _theirs(state, o, t) > 0 and "defender" not in t.card.keywords),
                      key=lambda t: (not kills(t), -_theirs(state, o, t), t.id))
        walls = [t for t in state.me.battlefield if t.card.is_creature and not t.tapped]
        for t in come:
            wall = next((b for b in walls if may_block(b, t)), None) if "menace" not in t.card.keywords else None
            if wall is not None:
                walls.remove(wall)
            elif kills(t):
                return True
            else:
                through += _theirs(state, o, t)
    return through >= state.me.life


def _theirs(state: State, o: Side, t: Thing) -> int:
    return size(state, t) * (2 if "double_strike" in t.card.keywords else 1)


# ---- a deadly attack that blocks alone do not stop ---------------------------------------------------------------
def survivals(state: State, deck: Deck, avoid: Refused = frozenset()) -> Iterator[Plan]:
    """While we are attacked: plays after which we live, if we do not without them."""
    fight = tuple(f for f in state.combat if f.whom == state.me.name)
    if not fight or not _dies(state, fight, deck):
        return
    for a in actions(state, Wishes(payments=1, avoid=avoid)):
        if a.source is None or a.kind is Kind.MANA:
            continue
        after = apply(state, a)
        while after.stack and after.stack[0].mine and not after.over:
            after = resolve_top(after)
        left = {t.id for o in after.others for t in o.battlefield}
        if not after.lost and not _dies(after, tuple(f for f in fight if f.attacker.id in left), deck):
            yield from only(plan_of(state, deck, Aim.ANSWER, "live", Line((a,), after), saves_game=1.0))


def _dies(state: State, fight: tuple[Assault, ...], deck: Deck) -> bool:
    free = [t for t in state.me.battlefield if t.card.is_creature and not t.tapped] if state.step == "DECLARE_ATTACKERS" else []
    return fought(state, fight, _sets(state, fight, free, lambda s: value(s, deck))[0]).lost


__all__ = ["answers", "at_stake", "attacks", "blocks", "ends_game", "fought", "survivals", "works"]
