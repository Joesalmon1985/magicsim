"""The best plan for each aim in this position. Which of them is played is not decided here."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from heapq import nlargest

from ..cards import find
from ..cards import vocabulary as v
from ..cards.card import Card
from ..decks.recipe import DRAW, Deck, ENGINE, Recipe, WIN
from ..model.actions import Refused, Wishes, actions
from ..model.apply import apply
from ..model.chance import in_library
from ..model.rules import spell_cost
from ..model.state import Action, Kind, PASS, Ref, State, Thing, replace
from ..weights import WEIGHTS
from . import ahead, bound, combat, facts, loops, onward, pile, riches, risk, shield
from .defence import NOTHING, answers, survivals
from .numbers import BIG_DRAW, answers_ready, by_draw, needed, only, plan_of
from .plan import Aim, Plan
from .proof import prove
from .rewrite import before_luck, lasting_first, other_land, replayed, resolved
from .floated import in_haste, pays_its_way
from .search import NODES, TRIES, Goal, Line, by_steps, colours_at_hand, mana_at_hand, search
from .turns import answer_left, of_several, some_of_each, while_here
from .value import debt, hoped, value
from .wanted import wanted

AIMS = {WIN: Aim.WIN, DRAW: Aim.DRAW, ENGINE: Aim.DEVELOP}
DEPTH = 6                                             # of the search for a good turn
WORK = 500                                            # plays tried in it at most; what a full hand leaves out comes after the next replan
FUELS = 3                                             # sources of mana a search for next turn may take
FREE = 3                                              # plays that cost nothing put before what prepares the next turn
SETUPS = 60                                           # positions looked at for a win next turn
LOOK = 60                                             # and of that turn itself, if we hold all pieces
SEEK = 20                                             # and if we do not; twice that for a win that lacks only one
ENDS = 8                                              # positions in which an engine stands that are asked whether it turns
SURE = 0.95                                           # that a card is still in the library: one draw we have not seen does not take it away
GLANCE = 90                                           # and plays tried in it: under a Breach one position has very many
TWICE = 300                                           # the same where a spell can be cast again out of the graveyard: that win is longer
FINAL = 3                                             # good turns of which we ask what they leave for the next
SHORT = 300                                           # plays tried for a big draw: a longer look brought nothing more
STARTS = 60                                           # of a loop that are tried to the end
LOCKS = (v.Forbid, v.Tax, v.NoTriggers, v.StaysOut, v.PayLessMana, v.StaysTapped)          # of an opponent: what may stand between us and a win
LONG = 1500                                           # positions, where all is at hand but what opens the graveyard must be brought back first
SECOND = 200                                          # plays tried for another way to win once one is certain


def plans(state: State, deck: Deck, avoid: Refused = frozenset(), meant: Mapping[str, float] = NOTHING, glance: bool = False) -> tuple[Plan, ...]:
    """At our priority. Always holds at least HOLD. ``avoid``: what the engine has refused. ``meant``: what our spells on the stack were cast for.
    ``glance``: only to compare positions, not to be played: is there a way at all."""
    asked, state = state, in_order(state)
    avoid |= {t.ref for t in (*state.hand, *state.me.command) if t.card.name in deck.never_cast}
    state.memo["cut"] = asked.memo["cut"] = set()
    hold = plan_of(state, deck, Aim.HOLD, "wait", Line((PASS,), state))
    assert hold is not None                                          # waiting is always allowed
    if state.stack and not state.stack[0].mine:
        return (*(_won_first(p, state, deck, avoid) for p in answers(state, deck, avoid, meant)), hold)
    if state.combat and not state.mine:
        return (*survivals(state, deck, avoid), hold)
    if state.stack:
        return (hold,)                                               # ours resolves first; breaking a Diamond in answer is part of a plan
    if not state.main_phase:
        return (*(_before_ours(state, deck, avoid) if state.ours_next and state.step == "END_TURN" else ()), hold)
    found: list[Plan] = []
    engine, at_once = riches.endless(deck, state), None                      # the board as it is wins: seen first, so that nothing more is built up for it
    if state.step == "PRECOMBAT_MAIN" and combat.strike(state):
        at_once = plan_of(state, deck, Aim.WIN, "attack", Line((PASS,), replace(state, won=True)))
    elif (end := riches.finish(state, engine, deck, avoid)) is not None:
        at_once = plan_of(state, deck, Aim.WIN, "grow and attack", end)
    for r in sorted(deck.recipes, key=lambda r: r.aim != WIN):
        sure = any(p.certain and p.after.won for p in (*found, *only(at_once)))
        if sure and r.aim != WIN:                                                                    # nobody draws cards instead of winning
            break
        found += only(_promising(of_recipe(state, deck, r, avoid, SETUPS if glance else NODES, SECOND if sure or glance else TRIES), state, deck, r, avoid))             # another win only if it is near
    found += only(at_once)
    if any(p.certain and p.after.won for p in found):
        return (*found, *(_shielded(found, state, deck, avoid) if not glance else ()), hold)
    if not glance and (freed := _unlocked(state, deck, avoid)) is not None:
        return (*found, freed, hold)
    planned, finds = frozenset(p.name for p in found), _Then(avoid)
    if engine is not None and (dug := _dug(state, deck, engine, [p for p in found if p.aim is Aim.DEVELOP], avoid)) is not None:
        found += [replace(p, features=replace(p.features, wins=max(p.features.wins, WEIGHTS.rates["win_by_dig"])))
                  for p in only(plan_of(state, deck, Aim.DRAW, "all it can find", dug))]
    turn = develop(state, deck, frozenset(n for r in deck.recipes if r.name in planned for g in r.pieces for n in g), avoid,
                   riches.rich(state, engine, avoid) if engine is not None else None, finds)
    cut = [r for r in deck.recipes if r.aim == WIN and r.name in state.memo["cut"] and not any(p.name == r.name and p.after.won for p in found)]
    if not glance and (late := onward.won(state, turn, cut, lambda s, r: of_recipe(s, deck, r, avoid))) is not None:
        found += only(plan_of(state, deck, Aim.WIN, late[0].name, late[1]))
        if found[-1].certain:
            return (*found, *_shielded(found, state, deck, avoid), hold)
    ready = [p for r in deck.recipes if r.name not in planned and (p := _prepare(state, deck, r, avoid, finds)) is not None]
    rest, piled = _land(state, deck, avoid, turn) or hold, pile.best(state, deck, avoid, finds, _left) if not glance else None
    more = _another_turn(state, deck, avoid, finds, [Line((), state), *(Line(p.steps, p.after) for p in (*only(turn), *ready, rest) if p is not hold)])
    return tuple(_ahead(p, state, deck, finds) for p in (*found, *ready, *more, *only(piled, turn, _begun(state, deck, turn), _around(state, deck, turn, avoid, finds, glance)), rest))


def complete(state: State, deck: Deck) -> frozenset[str]:
    """The ways to win of which we hold every piece, and the engines that stand. When there is one more than a plan was made with, the
    rest of that plan was meant for a poorer position."""
    return frozenset(r.name for r in deck.recipes if r.aim != DRAW and all(_ready(state, r, g) if r.aim == ENGINE else _held(state, r, g) for g in r.pieces))


def _before_ours(state: State, deck: Deck, avoid: Refused) -> tuple[Plan, ...]:
    """The end of the turn before ours: what we spend now is there again in our turn, and what a search puts on top is drawn at once.
    What can be played at this time is said by the model; what is worth it, as in our own turn."""
    finds = _Then(avoid)
    ready = [p for r in deck.recipes if (p := _prepare(state, deck, r, avoid, finds)) is not None]
    return tuple(_ahead(p, state, deck, finds) for p in (*ready, *only(pile.best(state, deck, avoid, finds, _left), develop(state, deck, avoid=avoid, finds=finds))))


def _shielded(found: list[Plan], state: State, deck: Deck, avoid: Refused) -> list[Plan]:
    """A win that somebody may stop, with what keeps them from it played first."""
    ways, risky = {r.name: r for r in deck.recipes}, [p for p in found if p.after.won and p.features.risk][:2]
    lines = ((p, line) for p in risky for line in shield.behind(state, Line(p.steps, p.after), avoid, lambda s, r=ways.get(p.name): r and of_recipe(s, deck, r, avoid, SETUPS, GLANCE)))
    safer = (q for p, line in lines if (q := plan_of(state, deck, Aim.WIN, p.name, line)) is not None and q.features.risk < p.features.risk)
    return only(min(safer, key=lambda q: (q.features.risk, q.features.spent), default=None))


def _unlocked(state: State, deck: Deck, avoid: Refused) -> Plan | None:
    """A certain win that a lock of an opponent stands in the way of: what we hold takes the lock away first."""
    locks = frozenset(t.id for o in state.others for t in o.battlefield if any(isinstance(s, LOCKS) for s in t.card.static))
    aimed = [a for a in actions(state, Wishes(payments=2, avoid=avoid, keep=needed(deck))) if any(r.id in locks for r in a.targets)] if locks else []
    for a in aimed:
        line = loops.settled(apply(state, a), (a,))
        gone = {r.id for r in a.targets} & locks - {t.id for o in line.after.others for t in o.battlefield}
        if not gone or line.after.over:
            continue
        for p in plans(line.after, deck, avoid, glance=True):
            if p.certain and p.after.won:
                return plan_of(state, deck, Aim.WIN, p.name, Line(line.steps + p.steps, p.after))
    return None


def _dug(state: State, deck: Deck, engine: Recipe, engines: list[Plan], avoid: Refused) -> Line | None:
    """The dig of an endless engine; after a better engine that we can complete first (``engines``), so that its colours do not run out."""
    for p in sorted(engines, key=lambda p: -p.features.gain):
        if p.certain and not p.after.stopped and (dug := riches.dug(p.after, riches.endless(deck, p.after) or engine, avoid)) is not None:
            return Line(p.steps + dug.steps, dug.after)
    return riches.dug(state, engine, avoid)


def _ahead(plan: Plan, state: State, deck: Deck, finds: ahead.Finds) -> Plan:
    """The plan with what it leaves us for next turn."""
    if plan.after.won or plan.after.stopped:
        return plan
    wins = ahead.chance(plan.after, deck, finds)
    if not debt(plan.after):
        return replace(plan, features=replace(plan.features, wins_next=wins))
    return _owing(plan, state, deck, wins)


def _owing(plan: Plan, state: State, deck: Deck, wins: float) -> Plan:
    """A plan after which we owe the game, with the chance that we win before it falls due: that win or a loss. With no such win it keeps
    the loss that its position is worth, and is never chosen."""
    if not wins:
        return plan
    gain = value(plan.after, deck) + debt(plan.after) - value(state, deck) - debt(state)
    return replace(plan, features=replace(plan.features, wins=wins, lost=1.0 - wins, gain=(1.0 - wins) * gain))


def _another_turn(state: State, deck: Deck, avoid: Refused, finds: ahead.Finds, first: list[Line]) -> list[Plan]:
    """An extra turn at whose end we lose, taken after one of the plans ``first`` or at once: only for a win found in it."""
    names = frozenset(t.card.name for t in state.hand if facts.last_turn(t.card))
    if not names or debt(state):
        return []
    wishes = Wishes(wants=frozenset(), keep=needed(deck), only=names, payments=2, avoid=avoid)
    best: tuple[float, float, Line] | None = None
    for line in first:
        for a in actions(line.after, wishes) if not line.after.over and not line.after.stack else ():
            then = loops.settled(apply(line.after, a), (*line.steps, a))
            if any(then.after.turns) and (wins := ahead.chance(then.after, deck, finds)) and (best is None or (wins, value(then.after, deck)) > best[:2]):
                best = wins, value(then.after, deck), then
    return only(plan_of(state, deck, Aim.DEVELOP, "another turn", best[2])) if best is not None else []


def _won_first(plan: Plan, state: State, deck: Deck, avoid: Refused) -> Plan:
    """An answer that leaves us owing the game saves a spell of ours only for a win this turn."""
    if debt(plan.after) <= debt(state) or not state.mine:
        return plan
    after = loops.settled(replace(plan.after, stopped=""), ()).after
    ways = (of_recipe(after, deck, r, avoid, tries=GLANCE) for r in deck.recipes if r.aim == WIN) if after.main_phase and not after.over else ()
    wins = after.chance if after.won else max((p.features.wins for p in ways if p is not None), default=0.0)
    if not wins:
        return plan
    return replace(plan, features=replace(plan.features, lost=1.0 - wins, gain=plan.features.gain + debt(plan.after)))


class _Then:
    """A quick look whether a win is there next turn, for the plans of one decision: they differ little, so the plays that did it after
    one of them are tried first after the next. An engine counts as a win if it turns and has a finish in reach.
    What the engine of the game has refused today is not counted on tomorrow: we would wait for it for ever."""

    def __init__(self, avoid: Refused = frozenset()) -> None:
        self.avoid = avoid
        self.did: dict[Recipe, tuple[Action, ...]] = {}

    def __call__(self, state: State, deck: Deck, r: Recipe | None) -> Plan | None:
        if ("there", r, self.avoid) not in state.memo:
            state.memo["there", r, self.avoid] = self._looked(state, deck, r)
        return state.memo["there", r, self.avoid]

    def _looked(self, state: State, deck: Deck, r: Recipe | None) -> Plan | None:
        if r is None:
            return _counted(plan_of(state, deck, Aim.HOLD, "stands", Line((), state))) if riches.promised(state, deck, avoid=self.avoid) else _by_itself(state, deck, self.avoid)
        if r.aim == ENGINE and not _affordable(state, r):
            return None
        plan = self._again(state, deck, r) or _set_up(state, deck, r, self.avoid)
        if r.aim != ENGINE:
            if plan is not None and plan.certain:
                self.did[r] = plan.steps
            return plan
        if plan is None or plan.after.stopped:
            return None
        there = plan.after.chance / state.chance                                       # that what it fetches is not the card we draw meanwhile
        if not (wins := riches.prospect(plan.after, deck, r, self.avoid)):
            return None
        self.did[r] = plan.steps
        return _counted(plan, wins * there)

    def _again(self, state: State, deck: Deck, r: Recipe) -> Plan | None:
        """The same plays, if they do it here too."""
        if r not in self.did:
            return None
        proof = prove(state, self.did[r])
        done = proof.legal and (proof.certain or r.aim == ENGINE) and (loops.can_start(proof.after, r) if r.aim == ENGINE else proof.won)
        return plan_of(state, deck, AIMS[r.aim], r.name, Line(self.did[r], proof.after)) if done else None


def _promising(plan: Plan | None, state: State, deck: Deck, r: Recipe, avoid: Refused) -> Plan | None:
    """An engine with the chance that it wins this turn, beside what it is worth to have it."""
    if plan is None or r.aim != ENGINE or not r.loop or plan.after.won:
        return plan
    wins = riches.proven(plan.after, deck, r, avoid) * plan.after.chance / state.chance
    return replace(plan, features=replace(plan.features, wins=wins)) if wins else plan


def _counted(plan: Plan | None, wins: float = 1.0) -> Plan | None:
    """What brings the engine about, taken for the win that follows."""
    return replace(plan, features=replace(plan.features, wins=wins)) if plan is not None else None


def _affordable(state: State, r: Recipe) -> bool:
    """Before anything is searched for: at most one piece is still to be fetched, or something in play fetches one after the other; it lies
    in the library all but for certain, not among the cards drawn unseen; and next turn's mana pays for all that is not in play."""
    due = sum(min(find(n).value for n in g) for g in r.pieces if not _in_play(state, g))
    lacks = [g for g in r.pieces if not _held(state, r, g)]
    return bool(r.loop) and (len(lacks) <= 1 or _fetched_in_turn(state, lacks)) and all(any(in_library(state, n) >= SURE for n in g) for g in lacks) and due <= mana_at_hand(state) + sum(facts.makes(t.card) for t in state.hand)


def _fetched_in_turn(state: State, lacks: list[tuple[str, ...]]) -> bool:
    """An ability in play that may be used again finds each of them."""
    return all(any(facts.finds(t.card, n) and any(not a.per_turn and not a.is_mana and any(isinstance(e, v.Search) for e in facts.words(a.effects)) for a in t.card.abilities)
                   for t in state.me.battlefield for n in g) for g in lacks)


def _by_itself(state: State, deck: Deck, avoid: Refused) -> Plan | None:
    """A card that wins may need no other: the Oracle with next to no library."""
    names = sorted({t.card.name for t in state.hand if facts.wins(t.card)})
    return next((p for n in names if (p := _set_up(state, deck, Recipe(n, WIN, ((n,),)), avoid)) is not None), None)


def _set_up(state: State, deck: Deck, r: Recipe, avoid: Refused) -> Plan | None:
    if r.aim == WIN and any(facts.opens_graveyard(t.card) and not any(t.card.name in g for g in r.pieces) for t in state.hand):
        return of_recipe(state, deck, r, avoid, nodes=TWICE // 2, tries=TWICE)
    lacks = sum(not _held(state, r, g) for g in r.pieces)
    nodes = LOOK if not lacks else 2 * SEEK if lacks == 1 and r.aim != DRAW else SEEK
    if r.aim == ENGINE and lacks > 1:
        return of_recipe(state, deck, r, avoid, nodes=TWICE, tries=TWICE)            # one piece after the other: a longer way
    return of_recipe(state, deck, r, avoid, nodes=nodes, tries=GLANCE)


def later(deck: Deck) -> Callable[[State], float]:
    """What the win a position holds for next turn is worth, in the terms of a plan."""
    finds = _Then()
    return lambda s: WEIGHTS.plan["wins_next"] * ahead.chance(s, deck, finds)


def _prepare(state: State, deck: Deck, r: Recipe, avoid: Refused, finds: ahead.Finds) -> Plan | None:
    """Find now what is missing to win next turn: a piece, or if we hold them all, mana."""
    there = ahead.next_turn(state, deck)
    if r.aim == ENGINE or there is None:
        return None
    missing = frozenset(n for g in r.pieces if not _held(there, r, g) for n in g)
    anyway = finds(there, deck, r) is not None
    if missing and not _reachable(state, r) or not missing and anyway:
        return None
    wants = missing or _fuel(state)

    def complete(s: State) -> bool:
        then = ahead.next_turn(s, deck) if not s.stopped else None
        if then is None or not missing:
            return then is not None and all(_held(then, r, g) for g in r.pieces) and any(t.card.name in wants for t in then.hand)
        return sum(_held(then, r, g) for g in r.pieces) > held and _reachable(then, r)               # one more piece, and next turn the rest of them

    held = sum(_held(there, r, g) for g in r.pieces)
    useful = frozenset(t.card.name for t in (*state.hand, *state.me.battlefield, *state.me.command)
                       if _helps(t.card, wants, False, r) and not facts.leaves_by_itself(t.card))      # that would be gone next turn
    wishes = Wishes(wants=wants, keep=needed(deck), only=useful, avoid=avoid)
    found = search(state, Goal(done=complete, left=lambda s: _left(s, r), pieces=r.pieces, wishes=wishes), nodes=SETUPS, lines=3)
    if anyway:                                                       # then an opponent is given nothing for it: what finds the piece can wait
        found = [line for line in found if _given(line.after) <= _given(state)]
    good = [line for line in found if (then := ahead.next_turn(line.after, deck)) is not None
            and finds(then, deck, r) is not None and ahead.chance(line.after, deck, finds) > 0]              # by this recipe, not one that is there anyway
    best = max(good, key=lambda line: (ahead.chance(line.after, deck, finds), hoped(line.after, state, deck, value(state, deck)), -len(line.steps)), default=None)
    return plan_of(state, deck, Aim.DEVELOP, f"{r.name}, next turn", _with_free(state, best, deck, wishes, complete, finds)) if best is not None else None


def _with_free(state: State, line: Line, deck: Deck, w: Wishes, done: Callable[[State], bool], finds: ahead.Finds) -> Line:
    """The same plays after what costs us nothing, a land or a source that makes at least its price, where that leaves us better off and
    the win of next turn as likely. The search ends with its shortest lines, and done later it could undo what they did."""
    start = value(state, deck)
    before = Line((), state)
    worth, chance = hoped(line.after, state, deck, start), ahead.chance(line.after, deck, finds)
    for _ in range(FREE):
        names = frozenset(t.card.name for t in before.after.hand if t.card.is_land or t.card.is_permanent and facts.makes(t.card) >= t.card.value)
        free = Wishes(wants=wanted(state, deck, lands_only=True), keep=w.keep, only=names, payments=1, avoid=w.avoid)
        here, found = mana_at_hand(before.after), None
        for a in actions(before.after, free):
            if a.source is None or a.kind not in (Kind.LAND, Kind.CAST) or a.source.id not in {t.id for t in before.after.hand}:
                continue
            first = resolved(Line((*before.steps, a), apply(before.after, a)))
            if first.after.over or mana_at_hand(first.after) < here:
                continue
            rest = tuple(b for b in line.steps[len(before.steps):] if b.source is None or b.source.id != a.source.id or b.kind not in (Kind.LAND, Kind.CAST))
            if a.kind is Kind.LAND and any(b.kind is Kind.LAND for b in rest):
                continue
            other = replayed(first, rest, w)
            if other is None or not done(other.after) or (now := hoped(other.after, state, deck, start)) <= worth + 0.01:
                continue
            if ahead.chance(other.after, deck, finds) >= chance:
                found, worth = (first, other), now
        if found is None:
            break
        before, line = found
    return line


def _given(state: State) -> int:
    """Things that pass on when used and that an opponent has now."""
    return sum(facts.passes_on(t.card) for o in state.others for t in o.battlefield)


def _fuel(state: State) -> frozenset[str]:
    """The cards of the library that leave most mana when they have been paid for."""
    cards = [c for n in state.unseen if not (c := find(n)).is_land and facts.makes(c) > c.value]
    return frozenset(c.name for c in nlargest(FUELS, cards, key=lambda c: (facts.makes(c) - c.value, c.name)))


def _land(state: State, deck: Deck, avoid: Refused, turn: Plan | None) -> Plan | None:
    """What waiting is measured by: a land costs nothing, so if one leaves us better off it is played before we wait. The one the good
    turn plays, if it plays one."""
    if state.lands_played:
        return None
    if (first := next((a for a in turn.steps if a.kind is Kind.LAND), None) if turn is not None else None) is not None:
        return plan_of(state, deck, Aim.DEVELOP, "a land", loops.settled(apply(state, first), (first,)))
    here = [(value(after := loops.settled(apply(state, a), (a,)).after, deck), a, after) for a in actions(state, Wishes(
        wants=wanted(state, deck, lands_only=True), keep=needed(deck), avoid=avoid)) if a.kind is Kind.LAND]
    best = max(here, key=lambda x: x[0], default=None)
    return plan_of(state, deck, Aim.DEVELOP, "a land", Line((best[1],), best[2])) if best is not None and best[0] > value(state, deck) else None


def in_order(state: State) -> State:
    """The same position with its things in one fixed order, so that ties do not hang on how the engine happens to list them."""
    def zone(things: tuple[Thing, ...]) -> tuple[Thing, ...]:
        return tuple(sorted(things, key=lambda t: (t.card.value, t.card.name, t.tapped, t.sick, t.counters, t.id)))
    me = state.me
    return replace(state, hand=zone(state.hand), me=replace(me, battlefield=zone(me.battlefield), graveyard=zone(me.graveyard), command=zone(me.command)),
                   others=tuple(sorted(state.others, key=lambda o: (o.life, o.hand_size, o.library_size, sorted(t.card.name for t in o.battlefield), o.name))))


# ---- recipes -----------------------------------------------------------------------------------------------------
def of_recipe(state: State, deck: Deck, r: Recipe, avoid: Refused = frozenset(), nodes: int = NODES, tries: int = TRIES) -> Plan | None:
    """``nodes`` and ``tries``: as for ``search``; fewer to know whether there is a way than to choose the best. What untaps our sources is
    looked at only where there is no way without it: with it there are so many more ways that the search might end before it finds the short one."""
    if r.aim == WIN and r.loop and all(_held(state, r, g) for g in r.pieces) and any(facts.opens_graveyard(find(n)) and _brought_back(state, n) for n in _back(state, r)):
        nodes, tries = max(nodes, LONG), max(tries, 2 * LONG)
    if not _reachable(state, r):
        return None
    plan = _of_recipe(state, deck, r, avoid, nodes, tries, frozenset())
    engine = r.aim == ENGINE and bool(r.loop)
    ends = riches.prospect(plan.after, deck, r, avoid) if plan is not None and engine else float(plan is not None)
    if ends or nodes != NODES or engine and (won := state.memo.setdefault(("won", avoid), set())):
        if engine and ends == 1.0 and plan is not None and plan.after.chance == state.chance:
            state.memo.setdefault(("won", avoid), set()).add(r.name)                              # another engine need not be looked for so hard
        return plan
    untap = frozenset(t.card.name for t in (*state.hand, *state.me.battlefield, *state.me.command) if facts.untaps(t.card))
    if not engine:
        return _of_recipe(state, deck, r, avoid, nodes, tries, untap) if untap else plan
    other = _of_recipe(state, deck, in_haste(state, r), avoid, nodes, tries, untap | pays_its_way(state, r), turning=True)
    if other is None:
        return plan
    won.add(r.name)
    return other


def _of_recipe(state: State, deck: Deck, r: Recipe, avoid: Refused, nodes: int, tries: int, more: frozenset[str],
               turning: bool = False) -> Plan | None:
    """``turning``: an engine that wins or digs this turn, looked for step by step, not one that only stands."""
    pieces = frozenset(n for group in r.pieces for n in group)
    back, here = _back(state, r), {t.card.name for t in (*state.hand, *state.me.battlefield, *state.me.command, *state.lent_cards)}
    missing = frozenset(n for group in r.pieces if not _held(state, r, group) or back & set(group) and not here & set(group) for n in group)
    top = bool(missing) and (any(s.to == v.TOP and s.who == v.YOU for t in _zones(state, r) for s in facts.searches(t.card)) or bool(set(state.top)))
    useful = pieces | {t.card.name for t in (*state.hand, *state.me.battlefield, *state.me.graveyard, *state.me.command, *state.lent_cards)
                       if _helps(t.card, missing, top, r)} | more
    if not turning and not bound.enough(state, r.pieces, useful):
        return None
    if r.aim == DRAW:
        tries = min(tries, SHORT)                                    # what is found at all is found by then
    goal = Goal(done=_turning(deck, r, avoid, 6 * ENDS) if turning else lambda s: _done(s, r, state.fresh), left=lambda s: _left(s, r),
                wishes=Wishes(wants=missing | (more if turning else frozenset()) | wanted(state, deck, lands_only=True), dig=missing if r.aim == WIN else frozenset(), keep=pieces | set(r.also), only=useful, avoid=avoid),
                pieces=r.pieces, wins=r.aim == WIN, worth=None if r.aim == WIN or nodes < NODES else lambda s: _worth(s, state, deck))
    if r.aim == ENGINE and loops.can_start(state, r) and (first := loops.run(state, r, _mana_for(r, state), avoid)) is not None:
        found = [Line(first.steps + line.steps, line.after) for line in search(first.after, goal, nodes=nodes, tries=tries)]
    elif turning:
        found = by_steps(state, goal)
    elif r.aim == WIN and r.loop:
        found = _loop_wins(state, r, goal, nodes, tries)
    else:
        found = search(state, goal, nodes=nodes, tries=tries, lines=6 if nodes == NODES else 1)
    if r.aim == WIN and nodes == NODES and not any(line.after.chance == 1.0 for line in found):
        near = _at_once(state, r, missing) if r.loop else _bare(state, r, missing)
        if near != useful:
            fewer = replace(goal, in_turn=True, wishes=replace(goal.wishes, only=near))
            found += _loop_wins(state, r, fewer, nodes, tries) if r.loop else search(state, fewer, tries=tries)
    if not found:
        if nodes == NODES and any(goal.cut):
            state.memo.setdefault("cut", set()).add(r.name)
        return None
    if r.aim == ENGINE and r.loop and nodes == NODES and not turning and not any(riches.prospect(line.after, deck, r, avoid) for line in found):
        found += search(state, replace(goal, done=_turning(deck, r, avoid)), nodes=nodes, tries=SECOND)          # it stands, but short of its first turn
    ends = {id(line): riches.prospect(line.after, deck, r, avoid) if r.aim == ENGINE and r.loop else 0.0 for line in found}
    if r.aim == ENGINE and r.loop and nodes == NODES and max(ends.values()) < 1.0 and (kept := _last_word(state, found)):
        others = search(state, replace(goal, wishes=replace(goal.wishes, avoid=avoid | kept)), nodes=nodes, tries=SECOND)          # what wins with the engine is no tutor for it
        found += others
        ends |= {id(line): riches.prospect(line.after, deck, r, avoid) for line in others}
    best = max(found, key=lambda line: (ends[id(line)], _worth(line.after, state, deck), -len(line.steps)))
    best = before_luck(state, best, goal.wishes, goal.done)
    if nodes == NODES:
        best = other_land(state, best, deck, goal.wishes, goal.done)
    return plan_of(state, deck, AIMS[r.aim], r.name, lasting_first(state, best, deck, goal.wishes))


def _last_word(state: State, found: list[Line]) -> frozenset[Ref]:
    """Spells in our hand that end the game with endless mana, if each of these lines uses one of them up on the way."""
    ends = frozenset(t.ref for t in state.hand if combat.grows(t.card))
    return ends if ends and all(any(a.source in ends for a in line.steps) for line in found) else frozenset()


def _worth(after: State, before: State, deck: Deck) -> float:
    """Of an end, as strategy will see it: two that differ only in the card given up differ in the answers we can still pay for."""
    return hoped(after, before, deck, value(before, deck)) + (0.0 if after.won else WEIGHTS.plan["answers"] * answers_ready(after))


def _at_once(state: State, r: Recipe, missing: frozenset[str]) -> frozenset[str]:
    """The pieces, mana, and what finds a piece for now: not what puts one on top of the library, and every card that would draw it then."""
    slow = {t.card.name for t in _zones(state, r) if (found := facts.searches(t.card)) and all(s.to == v.TOP for s in found)}
    return frozenset(n for g in r.pieces for n in g) | {
        t.card.name for t in (*state.hand, *state.me.battlefield, *state.me.graveyard, *state.me.command) if _helps(t.card, missing, False, r)} - slow


def _bare(state: State, r: Recipe, missing: frozenset[str]) -> frozenset[str]:
    """The pieces, what finds them and what gives a creature up for mana: a full hand has too many other plays to come to the end of these."""
    return frozenset(n for g in r.pieces for n in g) | {t.card.name for t in _zones(state, r) if any(_finds(t.card, n, r) for n in missing)} | {
        t.card.name for t in state.me.battlefield for a in t.card.mana_abilities for c in a.extra if isinstance(c, v.Sacrifice) and c.what != v.SELF}


def _loop_wins(state: State, r: Recipe, goal: Goal, nodes: int, tries: int) -> list[Line]:
    """Get the loop started, turn it until there is enough, finish. A start from which it does not get there is no way: the search goes on.
    One that needs luck to the end is taken only if there is no other."""
    ends: dict[tuple, Line | None] = {}
    sure = True

    def wins(s: State) -> bool:
        if s.stack or not loops.can_start(s, r) or not all(_held(s, r, g) for g in r.pieces):
            return False
        if s.key not in ends and len(ends) < STARTS:
            ends[s.key] = _turned(s, r, goal)
        end = ends.get(s.key)
        return end is not None and (not sure or end.after.chance >= s.chance)
    found = [Line((), state)] if wins(state) else search(state, replace(goal, done=wins), nodes=nodes, tries=tries, lines=1)
    if not found and any(ends.values()):
        sure = False
        found = [Line((), state)] if wins(state) else search(state, replace(goal, done=wins), nodes=nodes, tries=tries, lines=1)
    out = []
    for line in found:
        line = before_luck(state, line, goal.wishes, lambda s: loops.can_start(s, r))
        end = ends.get(line.after.key) or _turned(line.after, r, goal)
        out += [Line(line.steps + end.steps, end.after)] if end is not None else []
    return out


def _turned(state: State, r: Recipe, goal: Goal) -> Line | None:
    turned = loops.run(state, r, lambda s: s.me.library_size == 0, goal.wishes.avoid)
    if turned is None:
        return None
    end = loops.once(turned.after, r.finish, r, goal.wishes.avoid) if not turned.after.won else Line((), turned.after)
    return Line(turned.steps + end.steps, end.after) if end is not None and end.after.won else None


def _mana_for(r: Recipe, state: State) -> Callable[[State], bool]:
    """Enough for the dearest way to what is missing: the piece itself, or any search for it with X as its value."""
    missing = [n for group in r.pieces if not _in_play(state, group) for n in group]
    costs = [find(n).value for n in missing] + [t.card.value + (0 if facts.casts_found(t.card, n) else find(n).value) for t in state.hand for n in missing if _finds(t.card, n, r)]
    need = max(costs, default=0)
    return lambda s: len(s.pool) >= need


def _held(state: State, r: Recipe, group: tuple[str, ...]) -> bool:
    return any(t.card.name in group for t in _zones(state, r))


def _zones(state: State, r: Recipe) -> tuple[Thing, ...]:
    """Where a piece can be played from: the graveyard too, if something in play allows it or what we play for the recipe will,
    held or, if it is a piece, to be found."""
    ours = (*state.hand, *state.me.battlefield, *state.me.command, *state.lent_cards)
    here = {t.id for t in state.me.battlefield}
    coming = (i.card for i in state.stack if i.mine and i.is_spell)
    cards = (*coming, *(t.card for t in ours if t.id in here or r.aim == WIN or any(t.card.name in g for g in r.pieces)))
    found = (c for g in r.pieces for n in g if n in state.unseen and facts.opens_graveyard(c := find(n)) and any(_finds(t.card, n, r) for t in ours))
    opens = any(map(facts.opens_graveyard, cards)) or next(found, None) is not None or any(facts.opens_graveyard(find(n)) for n in _back(state, r))
    return (*ours, *state.me.graveyard) if opens else ours


def _in_play(state: State, group: tuple[str, ...]) -> bool:
    return any(t.card.name in group for t in state.me.battlefield)


def _back(state: State, r: Recipe) -> frozenset[str]:
    """Pieces in our graveyard that something we can play brings back."""
    lost = {t.card.name for t in state.me.graveyard} & {n for g in r.pieces for n in g}
    if not lost:
        return frozenset()
    ours = {t.card for t in (*state.hand, *state.me.battlefield, *state.me.command, *state.lent_cards)} | {
        t.card for t in state.me.graveyard if any(w.zone == v.GRAVEYARD for w in t.card.ways)}
    return frozenset(n for n in lost if any(facts.returns(c, n) for c in ours if c.name != n))


def _brought_back(state: State, name: str) -> bool:
    """We can pay for something that returns it from the graveyard, one source of mana played first counted in."""
    cards = [(t, w) for t in state.hand for w in (None, *t.card.ways)] + [(t, w) for t in state.me.graveyard for w in t.card.ways if w.zone == v.GRAVEYARD]
    return any((c := spell_cost(state, t, w, 0)) is not None and c.value <= mana_at_hand(state) + 1 for t, w in cards if facts.returns(t.card, name))


def _reachable(state: State, r: Recipe) -> bool:
    """Each piece is held, or something we hold can find one. Cheap, so that most recipes cost nothing."""
    zones, back = _zones(state, r), _back(state, r)
    cards, top = {t.card for t in zones}, any(facts.draws(t.card) for t in zones) and set(state.top)
    if any(map(facts.opens_graveyard, cards)):                        # what is found can be played twice, so it may find the next piece itself
        cards |= {find(n) for g in r.pieces for n in g if n in state.unseen and any(_finds(c, n, r) for c in cards)}
    for group in r.pieces:
        if not _held(state, r, group) and not any(n in back or top and n in top or n in state.unseen and _finds(c, n, r) for n in group for c in cards):
            return False
    return not all(_in_play(state, group) for group in r.pieces) or r.aim == WIN


def _helps(card: Card, missing: frozenset[str], top: bool, r: Recipe) -> bool:
    """``top``: what we look for may lie on top of the library, so that a card drawn is that one."""
    return bool(r.aim == WIN and facts.opens_graveyard(card) or top and facts.draws(card) or card.is_land or facts.makes(card) or facts.fodder(card) or any(_finds(card, n, r) or facts.returns(card, n) for n in missing))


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
    return not state.stopped and not state.stack and (all(_ready(state, r, g) for g in r.pieces) if r.aim == ENGINE else _in_play(state, last))


def _turning(deck: Deck, r: Recipe, avoid: Refused, ends: int = ENDS) -> Callable[[State], bool]:
    """That the engine stands and wins or digs. To ask costs a turn of the loop: after a few ends that do not, there is hardly another."""
    asked: set[tuple[str, ...]] = set()

    def done(s: State) -> bool:
        if len(asked) >= ends or not _done(s, r):
            return False
        if riches.prospect(s, deck, r, avoid) > 0:
            return True
        asked.add((s.pool, *sorted(t.card.name + "*" * t.tapped for t in s.me.battlefield)))
        return False
    return done


def _ready(state: State, r: Recipe, group: tuple[str, ...]) -> bool:
    """An engine turns only with all of it: in play, or in hand if it is cast each turn and need not be in play before the first."""
    cast = group not in loops.needed(r) and any(d.how == "cast" and set(group) & set(d.cards) for d in r.loop) and len({d.cards for d in r.loop if d.how == "cast"}) == 1
    return _in_play(state, group) or any(t.card.name in group and (cast or not t.card.is_permanent) for t in state.hand)


def _left(state: State, r: Recipe) -> float:
    """How far from done: a piece in hand is one play away, one to be found two; and the mana that is short."""
    far, mana, due = 0.0, 0, []
    on_stack = {i.card.name for i in state.stack if i.mine} | {                                  # and what a trigger of ours is about to bring back
        ref.name for i in state.stack if i.mine and i.action for p in i.action.picks if p.what == "may" and p.word == "yes" for ref in p.refs}
    sought = {ref.name for i in state.stack if i.action for p in i.action.picks if p.what == "search" for ref in p.refs}
    in_hand = {t.card.name for t in _zones(state, r)}
    grave = {t.card.name for t in state.me.graveyard}
    in_play = {t.card.name for t in state.me.battlefield}
    for group in r.pieces:
        names = set(group)
        if names & on_stack:
            far += 0.5
        elif names & in_play or state.me.library_size == 0 and any(not find(n).is_creature for n in names & grave):       # it has done its work; the
            # creature that wins has not, if it lies there
            continue
        else:
            there = names & state.unseen or names & grave                   # what lies elsewhere does not come back
            far += 1.0 if names & in_hand else 1.5 if names & sought else 2.0 if names & set(state.top) else 3.0 if there else 9.0
            card = min(map(find, group), key=lambda c: c.value)
            cost = card.cost
            if not names & (in_hand | on_stack | sought) and (by := [c for t in state.me.battlefield if (c := facts.search_cost(t.card)) and any(facts.finds(t.card, n) for n in names & state.unseen)]):
                cost = min(by, key=lambda c: c.value)                                                # put into play by a permanent of ours: that is what we pay
            mana += cost.value if cost is not None else 0
            due += [cost] if cost is not None else []
    here = mana_at_hand(state)                                      # floating or untapped alike: nothing is tapped before it is needed
    pips = [next(iter(p)) for c in due for p in c.pips if len(p) == 1]
    there = colours_at_hand(state) if pips and mana <= here else {}
    short = 0.35 * max(0, mana - here, *(pips.count(p) - n for p, n in there.items()))         # enough of it, but not of these colours, is short too
    return far + short - 0.02 * here


# ---- a good turn -------------------------------------------------------------------------------------------------
def develop(state: State, deck: Deck, planned: frozenset[str] = frozenset(),
            avoid: Refused = frozenset(), rich: Line | None = None, finds: ahead.Finds | None = None) -> Plan | None:
    """Plays that leave us better off, found step by step with a narrow beam. ``rich``: the mana of an endless loop, made first."""
    wants = wanted(state, deck, without=planned)
    wishes = Wishes(wants=wants, keep=needed(deck), payments=1, avoid=avoid)
    start = value(state, deck)
    first = rich or Line((), state)
    beam, seen = [first], {first.after.key: first.after.chance}
    good: list[tuple[float, int, Line]] = []
    tried = 0
    for _ in range(DEPTH):
        layer: list[tuple[float, int, Line]] = []
        for line in beam:
            if tried > WORK:
                break
            for a in some_of_each(line.after, wishes):
                tried += 1
                now = loops.settled(apply(line.after, a), (*line.steps, a))
                if seen.get(now.after.key, -1.0) >= now.after.chance or now.after.lost:
                    continue
                seen[now.after.key] = now.after.chance
                worth = hoped(now.after, state, deck, start)
                layer.append((worth + 0.4 * len(now.after.pool) + while_here(now.after, deck), -len(layer), now))
                worth += WEIGHTS.plan["wins"] * by_draw(now.after, state)
                if worth > start + 0.05:
                    good.append((worth, -len(good), now))
        beam = of_several([line for _, _, line in sorted(layer, reverse=True, key=lambda e: e[:2]) if not line.after.over])
        if not beam:
            break
    if not good:
        return None
    then = sorted(((e[0] + _next(e[2].after, deck, finds or _Then(avoid)), e[1], e[2]) for e in nlargest(FINAL, good, key=lambda e: e[:2])), key=lambda e: e[:2], reverse=True)
    for _, _, best in then:                                            # one that its own proof refuses costs that turn, not the others
        plan = plan_of(state, deck, Aim.WIN if best.after.won else Aim.DEVELOP, "a good turn",
                       best if rich else answer_left(state, other_land(state, best, deck, wishes), deck, wishes))
        if plan is not None:
            return plan
    return next((p for _, _, line in sorted(good, key=lambda e: e[:2], reverse=True)[FINAL:3 * FINAL] if (p := plan_of(state, deck, Aim.DEVELOP, "a good turn", line)) is not None), None)


def _around(state: State, deck: Deck, turn: Plan | None, avoid: Refused, finds: ahead.Finds, glance: bool) -> Plan | None:
    """A good turn without the spells that an answer we know of stops: abilities and what it does not fit go on."""
    if glance or turn is None or turn.after.won or not turn.features.known:
        return None
    bare = frozenset(s for k in risk.exposed(state, turn.steps) if (s := turn.steps[k].source) is not None)
    return develop(state, deck, avoid=avoid | bare, finds=finds) if bare else None


def _begun(state: State, deck: Deck, turn: Plan | None) -> Plan | None:
    """The first play of a good turn that leaves us better off by itself. An answer takes one play, not the turn: who fears for all of it can
    still make this one, and think again."""
    if turn is None or turn.after.won or not turn.features.risk:
        return None
    here, now = value(state, deck), state
    for k, a in enumerate(turn.steps[:-1], 1):
        now = apply(now, a)
        if now.over:
            return None
        if not now.stack and a.kind is not Kind.LAND and value(now, deck) > here + 0.05 and any(b.payment.steps for b in turn.steps[k:]):
            return plan_of(state, deck, Aim.DEVELOP, "the first of a good turn", Line(turn.steps[:k], now))
    return None


def _next(after: State, deck: Deck, finds: ahead.Finds) -> float:
    """What a chance to win next turn is worth, in the measure of ``value``."""
    return 0.0 if after.won or after.stopped else WEIGHTS.plan["wins_next"] * ahead.chance(after, deck, finds)


__all__ = ["complete", "develop", "of_recipe", "plans"]
