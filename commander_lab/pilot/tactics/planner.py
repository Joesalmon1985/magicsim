"""The best plan for each aim in this position. Which of them is played is not decided here."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from itertools import islice

from ..cards import find
from ..cards import vocabulary as v
from ..cards.card import Card
from ..decks.recipe import DRAW, Deck, ENGINE, Recipe, WIN
from ..model.actions import Refused, Wishes, actions
from ..model.apply import apply
from ..model.rules import spell_cost
from ..model.state import Action, Item, Kind, PASS, State, Thing, replace
from ..weights import WEIGHTS, total
from . import combat, facts, loops, riches, risk
from .plan import Aim, Features, Plan
from .proof import prove
from .search import Goal, Line, mana_at_hand, search
from .value import mana_next_turn, value
from .wanted import wanted

AIMS = {WIN: Aim.WIN, DRAW: Aim.DRAW, ENGINE: Aim.DEVELOP}
WIDTH, DEPTH = 5, 6                                   # of the search for a good turn
WAYS = 40                                             # to play one card that are looked at in one position
WORK = 500                                            # plays tried in it at most; what a full hand leaves out comes after the next replan
BIG_DRAW = 4.0                                        # cards that count as a draw towards a win


def plans(state: State, deck: Deck, avoid: Refused = frozenset()) -> tuple[Plan, ...]:
    """At our priority. Always holds at least HOLD. ``avoid``: what the engine has refused."""
    state = in_order(state)
    hold = _plan(state, deck, Aim.HOLD, "wait", Line((PASS,), state))
    assert hold is not None                                          # waiting is always allowed
    if state.stack and not state.stack[0].mine:
        return (*_answers(state, deck, avoid), hold)
    if state.stack:
        return (hold,)                                               # ours resolves first; breaking a Diamond in answer is part of a plan
    if not state.main_phase:
        return (hold,)
    found = [p for r in deck.recipes if (p := of_recipe(state, deck, r, avoid)) is not None]
    engine = riches.endless(deck, state)
    if state.step == "PRECOMBAT_MAIN" and combat.strike(state):
        found += _some(_plan(state, deck, Aim.WIN, "attack", Line((PASS,), replace(state, won=True))))
    elif (end := riches.finish(state, engine, deck, avoid)) is not None:
        found += _some(_plan(state, deck, Aim.WIN, "grow and attack", end))
    if any(p.certain and p.after.won for p in found):
        return (*found, hold)
    planned = frozenset(p.name for p in found)
    turn = develop(state, deck, frozenset(n for r in deck.recipes if r.name in planned for g in r.pieces for n in g), avoid,
                   riches.rich(state, engine, avoid) if engine is not None else None)
    return (*found, *((turn,) if turn is not None else ()), _land(state, deck, avoid, turn) or hold)


def _land(state: State, deck: Deck, avoid: Refused, turn: Plan | None) -> Plan | None:
    """What waiting is measured by: a land costs nothing, so if one leaves us better off it is played before we wait. The one the good
    turn plays, if it plays one."""
    if state.lands_played:
        return None
    if (first := next((a for a in turn.steps if a.kind is Kind.LAND), None) if turn is not None else None) is not None:
        return _plan(state, deck, Aim.DEVELOP, "a land", loops.settled(apply(state, first), (first,)))
    here = [(value(after := loops.settled(apply(state, a), (a,)).after, deck), a, after) for a in actions(state, Wishes(
        wants=wanted(state, deck, lands_only=True), keep=_needed(deck), avoid=avoid)) if a.kind is Kind.LAND]
    best = max(here, key=lambda x: x[0], default=None)
    return _plan(state, deck, Aim.DEVELOP, "a land", Line((best[1],), best[2])) if best is not None and best[0] > value(state, deck) else None


def in_order(state: State) -> State:
    """The same position with its things in one fixed order, so that ties do not hang on how the engine happens to list them."""
    def zone(things: tuple[Thing, ...]) -> tuple[Thing, ...]:
        return tuple(sorted(things, key=lambda t: (t.card.value, t.card.name, t.tapped, t.sick, t.counters, t.id)))
    me = state.me
    return replace(state, hand=zone(state.hand), me=replace(me, battlefield=zone(me.battlefield), graveyard=zone(me.graveyard), command=zone(me.command)),
                   others=tuple(sorted(state.others, key=lambda o: (o.life, o.hand_size, o.library_size, sorted(t.card.name for t in o.battlefield), o.name))))


# ---- recipes -----------------------------------------------------------------------------------------------------
def of_recipe(state: State, deck: Deck, r: Recipe, avoid: Refused = frozenset()) -> Plan | None:
    if not _reachable(state, r):
        return None
    pieces = frozenset(n for group in r.pieces for n in group)
    missing = frozenset(n for group in r.pieces if not _held(state, r, group) for n in group)
    top = bool(missing) and (any(s.to == v.TOP and s.who == v.YOU for t in _zones(state, r) for s in facts.searches(t.card)) or bool(set(state.top)))
    useful = pieces | {t.card.name for t in (*state.hand, *state.me.battlefield, *state.me.graveyard, *state.me.command)
                       if _helps(t.card, missing, top, r)}
    goal = Goal(done=lambda s: _done(s, r, state.fresh), left=lambda s: _left(s, r),
                wishes=Wishes(wants=missing | wanted(state, deck, lands_only=True), dig=missing if r.aim == WIN else frozenset(), keep=pieces | set(r.also), only=useful, avoid=avoid),
                pieces=r.pieces)
    if r.aim == ENGINE and loops.can_start(state, r) and (first := loops.run(state, r, _mana_for(r, state), avoid)) is not None:
        found = [Line(first.steps + line.steps, line.after) for line in search(first.after, goal)]
    elif r.aim == WIN and r.loop:
        found = _loop_wins(state, r, goal)
    else:
        found = search(state, goal)
    if not found:
        return None
    best = max(found, key=lambda line: (value(line.after, deck), -len(line.steps)))
    return _plan(state, deck, AIMS[r.aim], r.name, best)


def _loop_wins(state: State, r: Recipe, goal: Goal) -> list[Line]:
    """Get the loop started, turn it until there is enough, finish."""
    started = [Line((), state)] if loops.can_start(state, r) else search(state, replace(goal, done=lambda s: loops.can_start(s, r) and not s.stack))
    for line in started:
        turned = loops.run(line.after, r, lambda s: s.me.library_size == 0, goal.wishes.avoid)
        if turned is None:
            continue
        end = loops.once(turned.after, r.finish, r, goal.wishes.avoid) if not turned.after.won else Line((), turned.after)
        if end is not None and end.after.won:
            return [Line(line.steps + turned.steps + end.steps, end.after)]
    return []


def _mana_for(r: Recipe, state: State) -> Callable[[State], bool]:
    """Enough for the dearest way to what is missing: the piece itself, or any search for it with X as its value."""
    missing = [n for group in r.pieces if not _in_play(state, group) for n in group]
    costs = [find(n).value for n in missing] + [t.card.value + find(n).value for t in state.hand for n in missing if _finds(t.card, n, r)]
    need = max(costs, default=0)
    return lambda s: len(s.pool) >= need


def _needed(deck: Deck) -> frozenset[str]:
    return frozenset(n for r in deck.recipes for g in (*r.pieces, r.also) for n in g)


def _held(state: State, r: Recipe, group: tuple[str, ...]) -> bool:
    return any(t.card.name in group for t in _zones(state, r))


def _zones(state: State, r: Recipe) -> tuple[Thing, ...]:
    """Where a piece can be played from: the graveyard too, if something in play allows it or a piece of the recipe will."""
    ours = (*state.hand, *state.me.battlefield, *state.me.command)
    here = {t.id for t in state.me.battlefield}
    coming = (i.card for i in state.stack if i.mine and i.is_spell)
    cards = (*coming, *(t.card for t in ours if t.id in here or any(t.card.name in g for g in r.pieces)))
    opens = any(isinstance(s, v.CastFromGraveyard) for c in cards for s in c.static)
    return (*ours, *state.me.graveyard) if opens else ours


def _in_play(state: State, group: tuple[str, ...]) -> bool:
    return any(t.card.name in group for t in state.me.battlefield)


def _reachable(state: State, r: Recipe) -> bool:
    """Each piece is held, or something we hold can find one. Cheap, so that most recipes cost nothing."""
    zones = _zones(state, r)
    for group in r.pieces:
        if not _held(state, r, group) and not any(n in state.unseen and _finds(t.card, n, r) for n in group for t in zones):
            return False
    return not all(_in_play(state, group) for group in r.pieces) or r.aim == WIN


def _helps(card: Card, missing: frozenset[str], top: bool, r: Recipe) -> bool:
    """``top``: what we look for may lie on top of the library, so that a card drawn is that one."""
    return bool(top and facts.draws(card) or card.is_land or facts.makes(card) or facts.fodder(card) or any(_finds(card, n, r) for n in missing))


def _finds(card: Card, name: str, r: Recipe) -> bool:
    """The library is given up for a win only."""
    return facts.finds(card, name) or r.aim == WIN and facts.digs(card)


def _done(state: State, r: Recipe, before: float = 0.0) -> bool:
    if r.aim == WIN:
        return state.won
    if state.lost:
        return False
    last = r.pieces[-1]
    if r.aim == DRAW and state.stopped:
        return state.fresh - before >= BIG_DRAW
    return not state.stopped and not state.stack and _in_play(state, last)


def _left(state: State, r: Recipe) -> float:
    """How far from done: a piece in hand is one play away, one to be found two; and the mana that is short."""
    far, mana = 0.0, 0
    on_stack = {i.card.name for i in state.stack if i.mine}
    sought = {ref.name for i in state.stack if i.action for p in i.action.picks if p.what == "search" for ref in p.refs}
    in_hand = {t.card.name for t in _zones(state, r)}
    there = state.unseen | {t.card.name for t in state.me.graveyard}            # what lies elsewhere does not come back
    for group in r.pieces:
        names = set(group)
        if names & on_stack:
            far += 0.5
        elif _in_play(state, group) or state.me.library_size == 0 and names & {t.card.name for t in state.me.graveyard}:
            continue
        else:
            far += 1.0 if names & in_hand else 1.5 if names & sought else 2.0 if names & set(state.top) else 3.0 if names & there else 9.0
            mana += min(find(n).value for n in group)
    here = mana_at_hand(state)                                      # floating or untapped alike: nothing is tapped before it is needed
    return far + 0.35 * max(0, mana - here) - 0.02 * here


# ---- a good turn -------------------------------------------------------------------------------------------------
def develop(state: State, deck: Deck, planned: frozenset[str] = frozenset(),
            avoid: Refused = frozenset(), rich: Line | None = None) -> Plan | None:
    """Plays that leave us better off, found step by step with a narrow beam. ``rich``: the mana of an endless loop, made first."""
    wants = wanted(state, deck, without=planned)
    wishes = Wishes(wants=wants, keep=_needed(deck), payments=1, avoid=avoid)
    start = value(state, deck)
    first = rich or Line((), state)
    beam, best, best_value, seen = [first], None, start + 0.05, {first.after.key}
    tried = 0
    for _ in range(DEPTH):
        layer: list[tuple[float, int, Line]] = []
        for line in beam:
            if tried > WORK:
                break
            for a in _some_of_each(line.after, wishes):
                tried += 1
                now = loops.settled(apply(line.after, a), (*line.steps, a))
                if now.after.key in seen or now.after.lost:
                    continue
                seen.add(now.after.key)
                worth = value(now.after, deck)
                layer.append((worth + 0.4 * len(now.after.pool), -len(layer), now))
                if worth > best_value:
                    best, best_value = now, worth
        beam = [line for _, _, line in sorted(layer, reverse=True, key=lambda e: e[:2]) if not line.after.over][:WIDTH]
        if not beam:
            break
    return _plan(state, deck, Aim.WIN if best.after.won else Aim.DEVELOP, "a good turn", best) if best is not None else None


def _some_of_each(state: State, w: Wishes) -> Iterator[Action]:
    """Plays of every card we could use, of each only the first few ways: one with many targets must not take the place of the rest."""
    names = dict.fromkeys(t.card.name for t in (*state.hand, *state.me.command, *state.me.battlefield, *state.me.graveyard))
    for n in names:
        if w.only is None or n in w.only:
            ours = (a for a in actions(state, replace(w, only=frozenset({n}))) if a.kind is not Kind.PASS and a.kind is not Kind.MANA)
            yield from islice(ours, WAYS)


# ---- answers -----------------------------------------------------------------------------------------------------
def _answers(state: State, deck: Deck, avoid: Refused) -> Iterable[Plan]:
    """Each way to stop the opponent's object on top of the stack."""
    top = state.stack[0]
    if not top.is_spell:
        return
    stake = at_stake(state, top)
    names = frozenset(t.card.name for t in state.hand if facts.answers(t.card))
    if not names or stake <= 0:
        return
    protects = any(ref.id == i.id for ref in top.targets for i in state.stack if i.mine)
    best: dict[str, Plan] = {}
    for a in actions(state, Wishes(only=names, payments=1, avoid=avoid)):
        if a.kind is not Kind.CAST or not any(t.id == top.id for t in a.targets):
            continue
        after = replace(apply(state, a), stack=state.stack[1:])
        plan = _plan(state, deck, Aim.PROTECT if protects else Aim.ANSWER, f"stop {top.card.name}", Line((a,), after), saved=stake)
        old = best.get(a.source.name)                                                              # type: ignore[union-attr]
        if plan is not None and (old is None or plan.features.gain > old.features.gain):
            best[a.source.name] = plan                                                             # type: ignore[union-attr]
    yield from best.values()


def at_stake(state: State, item: Item) -> float:
    """What we save by stopping it, in the measure of ``value``."""
    aimed = [i for ref in item.targets for i in state.stack if i.mine and i.id == ref.id]
    if aimed:
        return total({"spell": 1, "mana_value": aimed[0].card.value, "draws": min(facts.draws(aimed[0].card), 6)}, WEIGHTS.stake)
    threat = facts.threat(item.card)
    return threat if threat >= WEIGHTS.threat["least"] else 0.0


# ---- numbers for strategy ----------------------------------------------------------------------------------------
def _some(plan: Plan | None) -> list[Plan]:
    return [plan] if plan is not None else []


def _plan(state: State, deck: Deck, aim: Aim, name: str, line: Line, saved: float = 0.0) -> Plan | None:
    """The plan with its numbers. What it claims is checked first: None if a step may not be done, and a win only if it is one."""
    proof = prove(state, line.steps)
    if not proof.legal:
        return None
    after = line.after if proof.won or not line.after.won else proof.after
    if line.after.won and not proof.won:
        aim = Aim.DEVELOP
    rates = WEIGHTS.rates
    danger, kinds, known = risk.of_plan(state, line.steps)
    new = after.fresh - state.fresh                                        # some may be on their way already
    chance = (1.0 if proof.certain else rates["win_at_most"]) if after.won else min(rates["win_at_most"], rates["win_for_each_fresh_card"] * new * (1.0 if new >= BIG_DRAW else 0.0))
    gain = 0.0 if after.won else value(after, deck) - value(state, deck)                # a win is counted as a win, not as a position
    f = Features(
        wins=chance, cards=len(after.hand) + new - len(state.hand), gain=gain + saved,
        mana=float(mana_next_turn(after) - mana_next_turn(state)), life=max(0, after.me.life) / 40.0,
        answers=float(_answers_ready(after)), risk=danger, known=float(known),
        spent=float(sum(1 for a in line.steps if a.kind is Kind.CAST) + sum(len(a.payment.sacrificed) + len(a.payment.discarded)
                                                                         for a in line.steps)),
        danger=max((facts.threat(i.card) / 10.0 for i in state.stack if not i.mine), default=0.0), round=float(state.round),
        saves_game=float(saved > 0 and facts.ends_game(state.stack[0].card)))
    return Plan(aim, name, line.steps, after, proof.certain, chance, kinds, _needed(deck), f)


def _answers_ready(state: State) -> int:
    """Answers in hand that we could pay for now, each alone."""
    mana = mana_at_hand(state)
    n = 0
    for t in state.hand:
        if facts.answers(t.card):
            costs = [c.value for w in (None, *t.card.ways) if (c := spell_cost(state, t, w, 0)) is not None]
            n += bool(costs) and min(costs) <= mana
    return n


__all__ = ["at_stake", "develop", "of_recipe", "plans"]
