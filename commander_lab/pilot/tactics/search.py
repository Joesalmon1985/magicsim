"""One search over our own actions, for every deck and aim. Best first, a table of visited positions, a limit of plays tried."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from heapq import heappop, heappush
from itertools import count
from math import inf

from ..budget import part
from ..cards import find
from ..cards.card import FREE, Card, Cost, cost_of
from ..cards.vocabulary import (HAND, SELF, Bounce, CastFromGraveyard, Dig, DigForLife, DiscardCost, Draw, DrawForLife, ExileTopToPlay, ExileUntilNamed,
                                ExileUntilRepeat, MakeSacrifice, May, NewHands, Return, RevealUntil, Search, Unsaid, Untap)
from ..model.actions import Wishes, actions
from ..model.apply import apply
from ..model.choices import VICTIMS
from ..model.mana import abilities_of, outside, sources
from ..model.rules import castable
from ..model.state import Action, Item, Kind, NOTHING, PASS, Payment, Pick, Spend, State, replace
from . import facts
from .floated import floats

BRINGS = (Bounce, Dig, DigForLife, Draw, DrawForLife, ExileTopToPlay, ExileUntilNamed, ExileUntilRepeat, NewHands, Return, RevealUntil, Search, Unsaid)

MANY = 3                                              # cards drawn at once, not known, that are worth our hand


@dataclass(frozen=True)
class Goal:
    done: Callable[[State], bool]
    left: Callable[[State], float]                    # how far it still is, 0 when there; orders the search
    wishes: Wishes
    pieces: tuple[tuple[str, ...], ...] = ()          # one of each group is still to be paid for: what pays one leaves the others payable
    cut: list[bool] = field(default_factory=list, compare=False)          # of each search for it: did it end at its limit? Then finding nothing does not mean there is nothing
    in_turn: bool = False                             # one play after the other: no piece is played while another waits, which leaves far fewer ways, each paid for in several
    wins: bool = True                                 # worth the last round too: every payment of every play takes seconds with many sources
    worth: Callable[[State], float] | None = None     # of an end: the search goes on as long as its ends still get better


@dataclass(frozen=True)
class Line:
    steps: tuple[Action, ...]
    after: State


def successors(state: State, w: Wishes, pieces: tuple[tuple[str, ...], ...] = (), in_turn: bool = False) -> Iterable[Action]:
    """With our own play on the stack we let it resolve, give up our hand for mana if that is not the same afterwards, or answer it
    ourselves with a piece that can be played now, and the mana that is only there now: what it waits for may be just that."""
    if not state.stack:
        return [*floats(state, w), *(a for a in _useful(state, w, pieces, _sparing(state, w, pieces)) if a.kind is not Kind.ACTIVATE or not _for_nothing(state, a))]
    whole, now = _in_answer(state), _now(state, pieces)
    if not whole and not now and not any(True for _ in _last_use(state)):
        return (PASS,)
    out = [PASS]
    if whole:
        names = frozenset(t.card.name for t in (*state.me.battlefield, *state.hand) if t.id in whole)
        out += [m for m in actions(state, replace(w, only=names)) if m.kind is Kind.MANA and m.source is not None and m.source.id in whole]
    if now and not in_turn:
        burnt = {t.card.name for t, _, _ in outside(state)}
        only = now | burnt if w.only is None else (now | burnt) & w.only
        out += [a for a in actions(state, replace(w, only=frozenset(only))) if a.kind is not Kind.PASS and a not in out]
    return [*_useful(state, w, pieces, out), *_last_use(state)]


def _whole(state: State) -> frozenset[str]:
    """Sources whose mana costs our whole hand."""
    return frozenset(t.id for t, a, _ in outside(state) if any(isinstance(c, DiscardCost) and c.what == "hand" for c in a.extra))


def _now(state: State, pieces: tuple[tuple[str, ...], ...]) -> set[str]:
    """Pieces that can be played while something of ours waits."""
    return {t.card.name for t in (*state.hand, *state.me.graveyard) if any(t.card.name in g for g in pieces)
            and (t.card.instant_speed or castable(state, t))} if state.stack[0].mine else set()


def _brings(state: State) -> bool:
    """The object on top puts cards into our hand that a plan can count on, so that a hand given up before is not the same as one given up
    after: a card that is looked for, a known one from the top, or very many."""
    top = state.stack[0]
    for e in facts.spell_words(top.card) if top.is_spell else facts.words(top.effects):
        if isinstance(e, BRINGS) and getattr(e, "to", HAND) == HAND and (not isinstance(e, Draw) or state.top or isinstance(e.n, int) and e.n >= MANY):
            return True
    return False


def _in_answer(state: State) -> frozenset[str]:
    """Sources whose mana costs our whole hand and that are worth using before the object on top resolves: with one that brings cards, or
    where it comes out otherwise than right after it. A discard may set something off, and what resolves may look at our graveyard."""
    whole = _whole(state)
    if not whole or _brings(state) or not state.stack[0].mine:
        return whole
    then = _after(state, PASS)
    if then.over or then.stopped or {t.id for t in then.hand} != {t.id for t in state.hand}:
        return whole
    out = set()
    for m in _one_way(state, whole):
        first = _after(state, m)
        if len(first.stack) > len(state.stack) or m not in _one_way(then, whole) or _after(first, PASS).key != _after(then, m).key:
            out.add(m.source.id)                                        # type: ignore[union-attr]
    return frozenset(out)


def _one_way(state: State, ids: frozenset[str]) -> list[Action]:
    """One mana play for each of these sources."""
    names = frozenset(t.card.name for t in state.me.battlefield if t.id in ids)
    found: dict[str, Action] = {}
    for m in actions(state, Wishes(only=names, payments=1)):
        if m.kind is Kind.MANA and m.source is not None and m.source.id in ids:
            found.setdefault(m.source.id, m)
    return list(found.values())


def _for_nothing(state: State, a: Action) -> bool:
    """It only untaps its own permanent, for at least as much mana as that makes then."""
    t = state.thing(a.source.id) if a.source is not None else None
    ability = t.card.ability(a.ability) if t is not None else None
    if t is None or ability is None or not ability.effects or not all(isinstance(e, Untap) and e.what.name == SELF for e in ability.effects):
        return False
    up = replace(state, me=replace(state.me, battlefield=tuple(replace(b, tapped=False) if b.id == t.id else b for b in state.me.battlefield)))
    made = max((max(map(len, s.makes)) for s in sources(up) if s.ref.id == t.id), default=0)
    return sum(isinstance(p, Spend) for p in a.payment.steps) >= made > 0


def _useful(state: State, w: Wishes, pieces: tuple[tuple[str, ...], ...], found: Iterable[Action]) -> Iterable[Action]:
    """Mana that costs our whole hand is made only if something still there afterwards takes it, and in the colours that asks for: in one
    of any colour where it asks for none."""
    whole = _whole(state)
    if not whole or not pieces:
        return found
    costs = [c for card in _there_after(state, w, pieces) for c in _costs(card)]
    asked = {c for cost in costs for p in cost.pips for c in p}
    out, plain = [], set()
    for a in found:
        if a.kind is Kind.MANA and a.source is not None and a.source.id in whole:
            colour = next((p.word for p in a.picks if p.what == "colour"), "")
            if not costs or not asked & set(colour) and (a.source in plain or any(asked & set(m) for t, _, s in outside(state) if t.id == a.source.id for m in s.makes)):
                continue
            plain.add(a.source)
        out.append(a)
    return out


def _there_after(state: State, w: Wishes, pieces: tuple[tuple[str, ...], ...]) -> set[Card]:
    """What can still be used once our hand is gone: what lies in play (the prices of its triggers too), in the command zone or in a
    graveyard we may cast from, what the object on top is about to bring, and the pieces that any of these can find."""
    names = {n for g in pieces for n in g}
    mine = state.me
    cards = {t.card for t in (*mine.battlefield, *mine.command) if w.only is None or t.card.name in w.only}
    cards |= {t.card for t in mine.battlefield if _asked(t.card)}
    if state.stack:
        named = {n for p in (state.stack[0].action.picks if state.stack[0].action else ()) for n in (p.word, *(r.name for r in p.refs)) if n in names | w.wants}
        cards |= {find(n) for n in named or names | w.wants}
    cards |= {t.card for t in mine.graveyard if any(x.zone == "graveyard" for x in t.card.ways)}
    for _ in range(2):
        if any(isinstance(s, CastFromGraveyard) for c in (*cards, *(t.card for t in mine.battlefield)) for s in c.static):
            cards |= {t.card for t in (*mine.graveyard, *state.hand) if w.only is None or t.card.name in w.only}
        if any(facts.draws(c) for c in cards):
            cards |= {find(n) for n in state.top}
        cards |= {find(n) for n in names if any(facts.finds(c, n) or facts.digs(c) for c in cards)}
    return cards


@lru_cache(maxsize=None)
def _asked(card: Card) -> tuple[Cost, ...]:
    """What its triggers and abilities ask for as they resolve."""
    return tuple(cost_of(e.cost) for x in (*card.triggers, *card.abilities) for e in facts.words(x.effects) if isinstance(e, May) and e.cost)


@lru_cache(maxsize=None)
def _costs(card: Card) -> tuple[Cost, ...]:
    """What it takes mana for."""
    every = (card.cost or FREE, *(cost_of(x.cost) for x in (*card.ways, *card.optional, *card.abilities) if x.cost), *_asked(card))
    return tuple(c for c in every if c.value or c.xs)


def _last_use(state: State) -> Iterable[Action]:
    """A trigger of ours is about to sacrifice its own permanent (another land beside a City of Traitors): its mana is there until then."""
    top = state.stack[0]
    if not top.mine or top.is_spell or not any(isinstance(e, MakeSacrifice) and e.what.name == SELF for e in top.effects):
        return
    for s in sources(state):
        thing = state.thing(s.ref.id)
        if thing is not None and top.thing is not None and s.ref.id == top.thing.id and not s.cost.value and s.partner is None:
            for made in s.makes:
                yield Action(Kind.MANA, s.ref, abilities_of(state, thing)[s.index].key, payment=Payment(life=s.life), picks=(Pick("colour", word=made),))


def _sparing(state: State, w: Wishes, pieces: tuple[tuple[str, ...], ...]) -> Iterable[Action]:
    """All actions; the payments tried first for a piece spare the mana for the other pieces, those for anything else spare it for all."""
    used = {t.card.name for t in (*state.me.battlefield, *state.me.graveyard)}
    left = [(g, min((c for n in g if (c := find(n).cost) is not None), key=lambda c: c.value, default=FREE)) for g in pieces if not used & set(g)]
    here = mana_at_hand(state)
    if not left or w.only is None or sum(c.value for _, c in left) > here:
        return actions(state, w)
    ours = {t.card.name for t in (*state.hand, *state.me.command, *state.me.graveyard, *state.me.battlefield)} & w.only
    out: dict[Action, None] = {}
    rest = ours
    for g, _ in left:
        if mine := rest & set(g):
            out.update(dict.fromkeys(actions(state, replace(w, only=mine, reserve=tuple(c for h, c in left if h is not g and c.value)))))
            rest = rest - mine
    out.update(dict.fromkeys(actions(state, replace(w, only=rest, reserve=tuple(c for _, c in left if c.value)))))
    return out


UNLUCKY = 2.0                                         # so far off a way is held that chance will not allow: what is certain is found first
NODES = 400                                           # positions one search looks at, at most
ROUNDS = ((1, VICTIMS), (3, VICTIMS), (8, 5))          # payments and cards given up that are tried for each play
LATER = 4.0                                           # how far back each further round of a position is put
TRIES = 600                                           # and plays it tries: they are what costs time


def search(start: State, goal: Goal, *, nodes: int = NODES, tries: int = TRIES, lines: int = 6) -> list[Line]:
    """Ways to reach the goal, the first found first; those that need luck come last and do not end the search: a certain one may be a little longer.
    It ends with ``lines`` of them, or where ends differ in worth, once so many in a row were no better than the best before.

    Each position is looked at in ``ROUNDS``: first every play as it is paid for best, much later the same plays with other payments and
    other cards given up. So nothing is left out for its place in a list, only for the limit. A search with one play after the other has
    few plays, so it looks at their payments at once: which colours are left decides whether the same finder can be paid for twice."""
    n, rounds = count(), ROUNDS[goal.in_turn:len(ROUNDS) - (not goal.wins)]
    todo: list[tuple[float, int, State, tuple[Action, ...], int, frozenset[Action]]] = [(goal.left(start), next(n), start, (), 0, frozenset())]
    seen: dict[tuple, float] = {}                                 # by how likely a way we came there
    far: dict[tuple, float] = {}                                  # how far each position is, measured once
    soonest: dict[tuple, tuple[int, float]] = {}                  # in how many plays it waits already, how likely: a longer way there is never looked at, but for a likelier one
    found: list[Line] = []
    lucky: list[Line] = []
    best, idle = -inf, 0
    with part(0.6) as time:                                       # the ways found by then are kept
        while todo and nodes > 0 and tries > 0 and idle < lines:
            near, _, state, steps, turn, tried = heappop(todo)
            if not turn:
                if seen.get(state.key, -1.0) >= state.chance:
                    continue
                seen[state.key] = state.chance
                nodes -= 1
            payments, victims = rounds[turn]
            ways = [a for a in successors(state, replace(goal.wishes, payments=payments, victims=victims), goal.pieces, goal.in_turn) if a not in tried]
            if payments == 1:
                once: dict[Action, Action] = {}
                for a in ways:
                    once.setdefault(replace(a, payment=NOTHING), a)
                ways = list(once.values())
            if turn + 1 < len(rounds) and ways != [PASS]:
                heappush(todo, (near + LATER, next(n), state, steps, turn + 1, tried.union(ways)))
            for a in ways:
                tries -= 1
                after = _after(state, a)
                if goal.done(after):
                    (found if after.chance == start.chance else lucky).append(Line((*steps, a), after))
                    if after.chance == start.chance:
                        worth = goal.worth(after) if goal.worth is not None else 0.0
                        best, idle = (worth, 0) if goal.worth is not None and worth > best else (best, idle + 1)
                elif not after.over and seen.get(after.key, -1.0) < after.chance:
                    played, key = len(steps) + 1, after.key
                    before, chance = soonest.get(key, (played + 1, -1.0))
                    if before <= played and chance >= after.chance:
                        continue
                    soonest[key] = played, after.chance
                    if key not in far:
                        far[key] = goal.left(after)
                    heappush(todo, (far[key] + 0.15 * played + UNLUCKY * (start.chance - after.chance), next(n), after, (*steps, a), 0, frozenset()))
    goal.cut.append(time.spent or bool(todo) and idle < lines)
    if len(found) < lines and lucky:
        first, likeliest = lucky[:lines - len(found)], max(lucky, key=lambda line: line.after.chance)
        found += first + [likeliest] * (likeliest.after.chance > max(line.after.chance for line in first))
    return found


def _names(state: State) -> tuple:
    """What lies where, whatever is tapped."""
    return (*(tuple(sorted(t.card.name for t in z)) for z in (state.me.battlefield, state.hand)), tuple((i.card.name, str(i.action and i.action.picks)) for i in state.stack))


def _after(state: State, a: Action) -> State:
    """Kept with the position: the next way to win starts from the same one, and all that was worked out there serves again."""
    known = state.memo.setdefault("after", {})
    if (after := known.get(a)) is None:
        after = known[a] = apply(state, a)
    return after


def mana_at_hand(state: State) -> int:
    """Floating and untapped mana, each permanent once: never too little."""
    if "at hand" not in state.memo:
        best: dict[str, int] = {}
        for s in sources(state):
            best[s.ref.id] = max(best.get(s.ref.id, 0), s.most)
        state.memo["at hand"] = len(state.pool) + sum(best.values())
    return state.memo["at hand"]


def colours_at_hand(state: State) -> dict[str, int]:
    """Of each colour, how much there can be at most: floating, and each permanent once."""
    if "colours" not in state.memo:
        best: dict[tuple[str, str], int] = {}
        for s in sources(state):
            for made in s.makes:
                for c in set(made):
                    best[s.ref.id, c] = max(best.get((s.ref.id, c), 0), made.count(c))
        state.memo["colours"] = {c: state.pool.count(c) + sum(n for (_, k), n in best.items() if k == c) for c in "WUBRG"}
    return state.memo["colours"]


RICHER = 0.1                                          # a mana more, among positions equally far
WIDTH, DEPTH = 12, 24                                 # of a search by steps: positions kept after each play, and plays
ALIKE = 2                                             # of these with the same cards in the same places, paid for in different ways
PAID = 3                                              # ways to pay for each play
STEPS = 2500                                          # plays it tries in all


def by_steps(start: State, goal: Goal, width: int = WIDTH, depth: int = DEPTH, tries: int = STEPS) -> list[Line]:
    with part(0.6):
        return _by_steps(start, goal, width, depth, tries)
    goal.cut.append(True)
    return []


def _by_steps(start: State, goal: Goal, width: int, depth: int, tries: int) -> list[Line]:
    """The first way there, looked for one play at a time: of all positions after so many plays only the ``width`` best go on. For long
    chains in which many plays seem to bring nothing, one by one: ``search`` would try all of them in every order first. A play is
    followed until there is something to choose again, so that what each tapped land sets off is no step of its own."""
    wishes = replace(goal.wishes, payments=PAID, victims=VICTIMS)
    now: list[tuple[State, tuple[Action, ...]]] = [(start, ())]
    seen, n = {start.key}, count()
    for _ in range(depth):
        ahead: list[tuple[float, int, State, tuple[Action, ...]]] = []
        for before, so_far in now:
            for a in successors(before, wishes, goal.pieces, goal.in_turn):
                state, steps, following = before, so_far, True
                while following:
                    tries -= 1
                    state, steps = _after(state, a), (*steps, a)
                    if goal.done(state):
                        return [Line(steps, state)]
                    if state.over or state.key in seen or state.chance < start.chance:
                        break
                    seen.add(state.key)
                    a = PASS
                    following = bool(state.stack) and list(successors(state, wishes, goal.pieces, goal.in_turn)) == [PASS]
                else:
                    ahead.append((goal.left(state) - RICHER * mana_at_hand(state), next(n), state, steps))
                if tries < 0:
                    goal.cut.append(True)
                    return []
        now, alike = [], Counter[tuple]()
        for *_, s, steps in sorted(ahead, key=lambda x: x[:2]):
            alike[board := _names(s)] += 1
            if alike[board] <= ALIKE and len(now) < width:
                now.append((s, steps))
        if not now:
            break
    return []


__all__ = ["NODES", "TRIES", "Goal", "Line", "by_steps", "colours_at_hand", "mana_at_hand", "search", "successors"]
