"""With a loop that makes mana without end: make what the best use of it costs, and use it, until the game is won if that can be.

Mana without end is not counted out: what is made is enough for opponents with twice the life and a blocker more each (``harder``).
With a draw that repeats it is the whole library: then a finish may lie there too."""

from __future__ import annotations

from collections import Counter as Bag
from collections.abc import Callable, Iterator
from functools import lru_cache

from ..cards import find
from ..cards import vocabulary as v
from ..cards.card import Card, Cost, FREE, cost_of
from ..decks.recipe import Deck, Do, ENGINE, NO_DECK, Recipe
from ..model.actions import Refused, Wishes, casts
from ..model.apply import apply
from ..model.mana import sources
from ..model.rules import matches
from ..model.state import LIB, Ref, State, Thing, replace
from ..weights import WEIGHTS
from . import combat, facts, loops
from .search import Line
from .wanted import wanted

MOST_X = 20                                           # what an X spell gets when nothing says how much is enough
TURNS = 3                                              # of a loop that are tried before it is believed to go on
FINISH = 120                                          # the turns of a finish
LARGEST = 100                                         # the largest X tried for one
BROODS = 12                                           # turns of a loop whose mana stands on the board, not in the pool


def endless(deck: Deck, state: State) -> Recipe | None:
    """The engine that stands and turns."""
    return next(_turning(deck, state), None)


def _turning(deck: Deck, state: State, avoid: Refused = frozenset()) -> Iterator[Recipe]:
    """An engine that stands but does not turn bars nothing."""
    return (r for r in deck.recipes if r.aim == ENGINE and loops.can_start(state, r)
            and loops.run(state, r, lambda s: s is not state, avoid) is not None)


def rich(state: State, r: Recipe, avoid: Refused = frozenset()) -> Line | None:
    """Mana for the dearest thing we could do now, in its colours if the loop makes them."""
    costs = [cost_of(a.cost) for t in state.me.battlefield for a in t.card.abilities if not a.is_mana and a.cost]
    costs += [c.with_x(MOST_X) for t in (*state.hand, *state.me.command) if (c := t.card.cost) is not None]
    need = max(costs, key=lambda c: (c.value, str(c)), default=FREE)
    return _filled(state, r, need, avoid)


def _filled(state: State, r: Recipe, need: Cost, avoid: Refused, known: loops.Known | None = None) -> Line | None:
    """The loop until this floats, in its colours; as much of any colour if the loop does not make them: then other sources must."""
    most = 2 * need.value + 10
    line = loops.run(state, r, lambda s: loops.covers(s.pool, need), avoid, most, need=need, known=known)
    return line or (_tinted(state, r, need, avoid, known) if need.pips else None)


def _tinted(state: State, r: Recipe, need: Cost, avoid: Refused, known: loops.Known | None) -> Line | None:
    """The loop has no colours: what else can make them does, a filter paid with the mana of the loop too. None of them: the loop alone."""
    line: Line | loops.Turned = Line((), state)
    for _ in range(2 * len(need.pips) + 1):                       # one colour may be spent on the way to another
        more = loops.run(line.after, r, lambda s: len(s.pool) >= need.value, avoid, 2 * need.value + 10, need=need, known=known)
        if more is None:
            return None
        line = Line(line.steps + more.steps, more.after)
        lack = loops.short(line.after.pool, need)
        if not lack:
            return line
        made = next((m for c in sorted(lack[0]) if (m := loops.once(line.after, (Do("tap", colour=c),), r, avoid, need)) is not None), None)
        made = made or next((m for c in sorted(lack[0]) if (m := _woken(line.after, r, c, need, avoid, known)) is not None), None)
        made = made or loops.run(line.after, r, lambda s, n=len(lack): len(loops.short(s.pool, need)) < n, avoid, 2, need=need, known=known)          # type: ignore[misc]
        if made is None:                                          # nor does another turn of the loop, making this colour instead
            return line
        line = Line(line.steps + made.steps, made.after)
    return None


def _woken(state: State, r: Recipe, colour: str, need: Cost, avoid: Refused, known: loops.Known | None) -> Line | None:
    """A play of the loop that untaps may untap a tapped source of this colour for once, and then its own again."""
    asleep = [t for t in state.me.battlefield if t.tapped]
    awake = state.with_me(battlefield=tuple(replace(t, tapped=False) for t in state.me.battlefield))
    names = dict.fromkeys(s.ref.name for s in sources(awake) if s.ref in {t.ref for t in asleep} and not s.gone and any(colour in m for m in s.makes))
    for d in (d for d in r.loop if d.how == "use" and names):
        price = loops.cost_to(state, d)
        ready = loops.run(state, r, lambda s, n=2 * price.value: len(s.pool) >= need.value + n, avoid,                    # type: ignore[misc]
                          2 * need.value + 10, need=need, known=known) if price is not None else None
        for n in names if ready is not None else ():
            if (line := loops.once(ready.after, (replace(d, wakes=n), Do("tap", n, colour), d), r, avoid, need, colours=True)) is not None:
                return Line(ready.steps + line.steps, line.after)
    return None


def finish(state: State, r: Recipe | None, deck: Deck, avoid: Refused = frozenset()) -> Line | None:
    """The game won with what the engines that stand can make, or with the mana that is there. ``r``: the engine to begin with. Plans of one
    decision, and one decision after the other, come to the same places: each is worked out once."""
    return _finish(_Place(state), r, deck, avoid)


class _Place:
    """A position with all that a finish depends on: what tells two positions of one search apart, and what that takes as given."""
    def __init__(self, state: State) -> None:
        self.state = state
        self.key = (state.key, state.turn, state.step, state.unseen, state.casts, state.creature_casts, state.table_casts, state.commander_casts, state.lent,
                    tuple(sorted(t.id for t in state.me.battlefield if t.sick)), tuple(sorted((t.id, t.power, t.toughness) for t in state.me.battlefield)), state.swollen,
                    tuple((o.name, tuple(sorted((t.id, t.card.name, t.tapped) for t in o.battlefield))) for o in state.others))

    def __hash__(self) -> int:
        return hash(self.key)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _Place) and other.key == self.key


@lru_cache(maxsize=512)
def _finish(place: _Place, r: Recipe | None, deck: Deck, avoid: Refused) -> Line | None:
    state = place.state
    engines = list(dict.fromkeys((*((r,) if r is not None else ()), *_turning(deck, state, avoid))))
    for e in engines:
        if loops.can_start(state, e) and (woken := loops.awake_again(state, e, avoid)) is not None:            # else what floats is spent, and nothing starts it again
            rest = finish(woken.after, r, deck, avoid)
            return Line(woken.steps + rest.steps, rest.after) if rest is not None else None
    return _ending(state, engines, deck, avoid) or next(
        (line for e in engines if (line := _library(state, e, engines, deck, avoid)) is not None), None) or _joined(state, engines, deck, avoid)


def promised(state: State, deck: Deck, r: Recipe | None = None, avoid: Refused = frozenset()) -> bool:
    """Whether an engine that stands, ``r`` or any, has a finish, without playing it: each card of the finish is there or can be fetched, as
    ``_found`` would, or a spell that lets our creatures grow kills with an X that endless mana pays; and a turn of the loop leaves more.
    The turn is asked last, since it costs most. A card of which a play was refused does not count. Any other finish is looked for in full."""
    stand = [e for e in (deck.recipes if r is None else (r,)) if e.aim == ENGINE and loops.can_start(state, e)]
    out = frozenset(a if isinstance(a, Ref) else a.source for a in avoid)
    grows = [t for t in state.hand if combat.grows(t.card) and t.ref not in out]
    if not stand:
        return r is None and bool(grows) and finish(state, None, deck, avoid) is not None
    if any(e.finish and all(_near(state, n, out) for d in e.finish for n in (*d.cards, *d.aims) if n) and _leaves_more(_Board(state, e), e, avoid) for e in stand):
        return True
    if any(_enough(state, t) for t in grows) and any(_leaves_more(_Board(state, e), e, avoid) for e in stand):
        return True
    plain = tuple(e for e in stand if not e.finish)
    return bool(plain) and finish(state, None, replace(deck, recipes=plain), avoid) is not None


def prospect(state: State, deck: Deck, r: Recipe, avoid: Refused = frozenset()) -> float:
    """What this engine brings from here: 1 if it turns and has a finish, the part of games won with endless mana and an ability that digs
    with it, 0 if it does not turn, or leads nowhere. An engine whose pieces all stand is no win yet: its first turn may want mana."""
    key = "prospect", r, avoid
    if key not in state.memo:
        state.memo[key] = 0.0 if state.stopped or state.stack else 1.0 if promised(state, deck, r, avoid) else (
            WEIGHTS.rates["win_by_dig"] if loops.can_start(state, r) and _digs(_Board(state, r), r, avoid, state.unseen) else 0.0)
    return state.memo[key]


def proven(state: State, deck: Deck, r: Recipe, avoid: Refused = frozenset()) -> float:
    """``prospect`` of the plan that is offered in the end: a win only if its finish can be played out from here. The pieces may stand and the
    mana grow, yet never in the colours that the finish asks for: then it counts as endless mana does."""
    key = "proven", r, avoid
    if key not in state.memo:
        hope = prospect(state, deck, r, avoid)
        state.memo[key] = min(hope, WEIGHTS.rates["win_by_dig"]) if hope == 1.0 and not _shown(_Place(state), r, deck, avoid) else hope
    return state.memo[key]


@lru_cache(maxsize=512)
def _shown(place: _Place, r: Recipe, deck: Deck, avoid: Refused) -> bool:
    """Whether there is a finish. Of one that repeats it is enough to see that it can go on for ever; to deal the last damage takes long."""
    return _worked(place.state, r, avoid, proof=True) is not None or finish(place.state, r, deck, avoid) is not None


class _Board:
    """A position as far as a turn of this loop depends on it. From one plan or decision to the next it is mostly the same, and is asked once."""
    def __init__(self, state: State, e: Recipe) -> None:
        self.state, names = state, {n for d in e.loop for n in d.cards}
        me = state.me
        self.key = (e, tuple(sorted((t.id, t.card.name, t.tapped, t.sick, t.attached, t.counters, t.imprint, t.given) for t in me.battlefield)),
                    tuple(sorted((t.id, z) for z, things in enumerate((state.hand, me.graveyard, me.command)) for t in things if t.card.name in names)),
                    state.used, state.pool, me.life, state.casts, state.table_casts, state.grants, me.library_size > 0,
                    tuple(sorted((t.card.name, t.tapped) for o in state.others for t in o.battlefield)))

    def __hash__(self) -> int:
        return hash(self.key)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _Board) and other.key == self.key


@lru_cache(maxsize=64)
def _leaves_more(board: _Board, e: Recipe, avoid: Refused) -> bool:
    """Turn after turn: one that uses up what the next begins with is no loop."""
    state = board.state
    for _ in range(TURNS):
        here, was = loops.measure(state), loops.shape(state)
        turn = loops.run(state, e, lambda s, had=here: any(b > a for a, b in zip(had, loops.measure(s))), avoid, most=1)          # type: ignore[misc]
        if turn is None:
            return False
        state = turn.after
        if state.won:
            return True
        if loops.shape(state) == was and all(b >= a for a, b in zip(here, loops.measure(state))):       # nothing is used up: so on for ever
            return True
    return True


@lru_cache(maxsize=4096)
def _digs(board: _Board, e: Recipe, avoid: Refused, unseen: frozenset[str]) -> bool:
    """``unseen``: what there is to dig for, which the board does not say."""
    return _leaves_more(board, e, avoid) and dug(board.state, e, avoid) is not None


def _near(state: State, name: str, out: frozenset[Ref | None]) -> bool:
    here = [t for t in (*state.me.battlefield, *state.hand) if t.card.name == name]
    if here:
        return any(t.ref not in out for t in here)
    return name in state.unseen and any(t.ref not in out and facts.finds(t.card, name) and any(isinstance(e, v.Search) for a in t.card.abilities for e in facts.words(a.effects))
                                        for t in state.me.battlefield)


def _joined(state: State, turning: list[Recipe], deck: Deck, avoid: Refused) -> Line | None:
    """In the middle of a turn, as when a plan ended there: the rest of the turn first, then the engine as from the start."""
    for r in deck.recipes:
        if r.aim != ENGINE or r in turning or not loops.can_start(state, r):
            continue
        for k in range(1, len(r.loop)):
            rest = loops.once(state, r.loop[k:], r, avoid)
            if rest is None or rest.after.won or loops.run(rest.after, r, lambda s, at=rest.after: s is not at, avoid) is None:     # type: ignore[misc]
                continue
            if (end := _ending(rest.after, [r], deck, avoid)) is not None:
                return Line(rest.steps + end.steps, end.after)
    return None


def _ending(state: State, engines: list[Recipe], deck: Deck, avoid: Refused) -> Line | None:
    """With the cards we have."""
    for e in engines:
        if (line := _worked(state, e, avoid)) is not None:
            return line
    if state.step != "PRECOMBAT_MAIN":
        return None
    for e in (*engines, None):
        if (line := _grown(state, e, deck, avoid)) is not None:
            return line
    for e in engines:
        for against in (harder, _as_seen):
            if (line := loops.run(state, e, lambda s, a=against: bool(combat.strike(a(s))), avoid, by=1)) is not None:   # type: ignore[misc]
                return replace(line, after=replace(line.after, won=True))
    return None


def harder(state: State) -> State:
    """The same table, but every opponent has twice the life and a blocker we have not seen."""
    return replace(state, others=tuple(replace(o, life=2 * o.life, battlefield=(*o.battlefield, _body("unseen"))) for o in state.others))


def _as_seen(state: State) -> State:
    return state


def _body(id: str) -> Thing:
    return Thing(id, Card("a creature", None, types=frozenset({v.CREATURE})), power=0)


# ---- the whole library ---------------------------------------------------------------------------------------------
def _library(state: State, r: Recipe, engines: list[Recipe], deck: Deck, avoid: Refused) -> Line | None:
    """Draw it all, one card after the other, then finish with what was in it. Only if it holds a finish, and
    each card not seen lies there: else the cards stay where they are."""
    outlets = sorted(((cost_of(a.cost).value, t.card.name, a.key) for t in state.me.battlefield for a in t.card.abilities
                      if not a.is_mana and any(isinstance(e, (v.Draw, v.Dig)) for e in a.effects)))
    if not outlets or not state.unseen or state.me.library_size != len(state.unseen) or _ending(_all_drawn(state), engines, deck, avoid) is None:
        return None
    for _, name, key in outlets:
        line, known = Line((), state), loops.Known()
        while (size := line.after.me.library_size) > 0:
            drawn = _played(line, r, Do("use", name, key=key), avoid, known)
            if drawn is None or drawn.after.me.library_size >= size:
                break
            line = drawn
        else:
            end = _ending(line.after, engines, deck, avoid) if not line.after.stopped else None
            if end is not None:
                return Line(line.steps + end.steps, end.after)
    return None


def dug(state: State, r: Recipe, avoid: Refused = frozenset()) -> Line | None:
    """An ability that goes through the library, with mana for it again and again. Either it takes a card out of the first few and puts the
    others below: so it comes to every card it may take. Or it takes the top card whatever it is, as every draw does: so it comes to all,
    which is worth it if a finish lies there. The first use; what it found is seen before the next, but all of them count."""
    best: tuple[tuple[bool, int], Line] | None = None                    # what puts them into play comes before what only draws
    for t in state.me.battlefield:
        for a in t.card.abilities:
            digs = [e for e in a.effects if isinstance(e, v.Dig) and e.take and e.to in (v.BATTLEFIELD, v.HAND) and e.rest == v.BOTTOM]
            whole = not digs and _takes_the_top(a.effects) and state.me.library_size > 0
            there = min(state.me.library_size, len(state.unseen)) if whole else sum(any(matches(e.what, find(n)) for e in digs) for n in state.unseen)
            if a.is_mana or a.per_turn or a.cost == "" or any(isinstance(c, v.TapSelf) for c in a.extra) or not there or best is not None and (not whole, there) <= best[0]:
                continue
            d = Do("use", t.card.name, key=a.key)
            first = _used(state, r, d, avoid)
            if first is None or first.after.fresh <= state.fresh or _used(replace(first.after, stopped=""), r, d, avoid) is None:
                continue                                                   # a land gives its colour once: it must be there for a second use too
            if whole and not any(_ending(s, [r], NO_DECK, avoid) for s in (_all_drawn(state), _drawn_on_the_way(state))):
                continue
            best = (not whole, there), replace(first, after=_all_taken(state, first.after, digs, there))
    return best[1] if best else None


def _takes_the_top(effects: tuple) -> bool:
    """We have the top card after it, in hand or in play, whatever it is."""
    return any(isinstance(e, v.Draw) and e.who in (v.YOU, v.EACH) or isinstance(e, v.Dig) and e.rest == v.HAND for e in effects)


def _used(state: State, r: Recipe, d: Do, avoid: Refused) -> Line | None:
    """Once, with the mana the loop floats, or with what it leaves on the board: creatures that tap for mana."""
    price, on = loops.cost_to(state, d), loops.upkeep(state, r)
    if price is None:
        return None
    wishes = Wishes(only=frozenset({d.cards[0]}), avoid=avoid)
    ready = _filled(state, r, Cost((*price.pips, *on.pips), price.generic + loops.to_start(state, r)), avoid)
    use = next(loops.fitting(ready.after, d, wishes, on=on), None) if ready is not None else None
    for _ in range(BROODS if use is None else 0):
        ready = Line((), state) if ready is None else ready
        more = loops.run(ready.after, r, lambda s, at=ready.after: s is not at, avoid, by=1)                               # type: ignore[misc]
        if more is None or more.after.over:
            return None
        ready = Line(ready.steps + more.steps, more.after)
        # the loop has to go on after it: what its next turn wants stays
        if (use := next((u for u in loops.fitting(ready.after, d, wishes, on=on) if loops.can_start(loops.settled(apply(ready.after, u), ()).after, r)), None)) is not None:
            break
    return loops.settled(apply(ready.after, use), (*ready.steps, use)) if ready is not None and use is not None else None


def _all_taken(before: State, after: State, digs: list[v.Dig], n: int) -> State:
    """Every card it may take, in the end. What comes into play is known by name: it stands there next turn."""
    if not digs or any(e.to != v.BATTLEFIELD for e in digs):
        return replace(after, fresh=before.fresh + n)
    names = sorted(c for c in before.unseen if any(matches(e.what, find(c)) for e in digs))
    here = replace(before.me, library_size=max(0, before.me.library_size - n),
                   battlefield=(*before.me.battlefield, *(Thing(LIB + c, find(c), sick=True) for c in names)))
    return replace(before, me=here, unseen=before.unseen - set(names), top=())


def _all_drawn(state: State) -> State:
    return replace(state, unseen=frozenset(), top=(), me=replace(state.me, library_size=0),
                   hand=(*state.hand, *(Thing(LIB + n, find(n)) for n in sorted(state.unseen))))


def _drawn_on_the_way(state: State) -> State:
    """Whatever spell lets our creatures grow comes to our hand before the library is empty: what it fetches still lies there."""
    return replace(state, hand=(*state.hand, *(Thing(LIB + n, find(n)) for n in sorted(state.unseen) if combat.grows(find(n)))),
                   unseen=frozenset(n for n in state.unseen if not combat.grows(find(n))))


# ---- the finish an engine names ------------------------------------------------------------------------------------
def _worked(state: State, r: Recipe, avoid: Refused, proof: bool = False) -> Line | None:
    """Find what the finish lacks, then repeat it until the game is won. Each play waits until the loop has made its mana."""
    line: Line | None = Line((), state)
    known = loops.Known()
    for n in dict.fromkeys(n for d in r.finish for n in (*d.cards, *d.aims) if n):
        line = _found(line, r, n, avoid, known) if line is not None else None
    if line is None or not r.finish:
        return None
    begun = (_all_played(line, r, r.finish[k:], avoid, known) for k in range(len(r.finish)))           # a circle too: a tapped land is woken first
    line = next((b for b in begun if b is not None), None)
    rounds: list[Line] = []                                             # where each began
    for _ in range(FINISH):
        if line is None or line.after.won:
            return line
        if proof and any(_no_poorer(line.after, since.after) for since in rounds):
            return line
        line = loops.repeated(line, rounds)
        rounds.append(line)
        before = loops.measure(line.after)[-1]
        line = _all_played(line, r, r.finish, avoid, known)
        if line is None or not line.after.won and loops.measure(line.after)[-1] <= before:
            return None
    return None


def _no_poorer(now: State, then: State) -> bool:
    """The same board as before, no life lost, and all the mana that floated then: whatever was played from there can be played again."""
    return loops.shape(now) == loops.shape(then) and now.me.life >= then.me.life and not Bag(then.pool) - Bag(now.pool)


def _all_played(line: Line | None, r: Recipe, plays: tuple[Do, ...], avoid: Refused, known: loops.Known) -> Line | None:
    for d in plays:
        line = _played(line, r, d, avoid, known) if line is not None and not line.after.won else line
    return line


def _found(line: Line, r: Recipe, name: str, avoid: Refused, known: loops.Known) -> Line | None:
    """This card in play, or in hand for a play of the finish that casts it: searched for if it lies in the library."""
    state = line.after
    if any(t.card.name == name for t in state.me.battlefield):
        return line
    if any(t.card.name == name for t in state.hand):
        cast = any(d.how == "cast" and name in d.cards for d in r.finish)
        return line if cast else _played(line, r, Do("cast", name), avoid, known)
    if name not in state.unseen:
        return None
    for t in state.me.battlefield:
        for a in t.card.abilities:
            if any(isinstance(e, v.Search) for e in facts.words(a.effects)) and facts.finds(t.card, name):
                if (then := _played(line, r, Do("use", t.card.name, key=a.key, finds=(name,)), avoid, known)) is not None:
                    return then
    return None


def _played(line: Line, r: Recipe, d: Do, avoid: Refused, known: loops.Known) -> Line | None:
    """One play, once the loop has made what it costs and what the loop goes on with."""
    price, on = loops.cost_to(line.after, d), loops.upkeep(line.after, r)
    ready = _filled(line.after, r, Cost((*price.pips, *on.pips), price.generic), avoid, known) if price is not None else None
    done = loops.play(ready.after, d, r, avoid, known) if ready is not None else None
    return Line(line.steps + ready.steps + done.steps, done.after) if ready is not None and done is not None else None


# ---- creatures that grow by X --------------------------------------------------------------------------------------
def _grown(state: State, r: Recipe | None, deck: Deck, avoid: Refused) -> Line | None:
    """A spell that lets our creatures grow by X, so that the attack after it kills everybody: with a loop also a harder table than we
    see, if that can be; else with the least X."""
    for t in (*state.hand, *(state.me.graveyard if r is not None else ())):
        if not combat.grows(t.card):
            continue
        before = _regained(state, t, r, avoid) if r is not None and t not in state.hand else Line((), state)
        spell = next((h for h in before.after.hand if h.card is t.card), None) if before is not None else None
        if before is None or spell is None:
            continue
        for against in (harder, _as_seen) if r is not None else (_as_seen,):
            for x in _enough(against(before.after), spell):
                line = _cast(before, spell, x, r, against, deck, avoid)
                if line is not None:
                    return line
            if r is not None and (line := _bred(before, spell, r, against, deck, avoid)) is not None:
                return line
    return None


def _bred(before: Line, t: Thing, r: Recipe, against: Callable[[State], State], deck: Deck, avoid: Refused) -> Line | None:
    """A loop that leaves creatures which make mana, or tap for a land, and floats none: turned until some of them can pay and the
    rest is enough."""
    line, mana = before, replace(r, loop=r.loop[:-1]) if len(r.loop) > 1 else None             # the plays before the last make what it costs
    for _ in range(BROODS):
        more = loops.run(line.after, r, lambda s, at=line.after: s is not at, avoid, by=1)                               # type: ignore[misc]
        if more is None or more.after.won:
            return None
        line = Line(line.steps + more.steps, more.after)
        for x in _enough(against(line.after), t):
            if (end := _cast(line, t, x, mana, against, deck, avoid)) is not None:
                return end
    return None


def _regained(state: State, t: Thing, r: Recipe, avoid: Refused) -> Line | None:
    """A card out of the graveyard back in hand, by an ability of ours that takes it there."""
    known = loops.Known()
    for s in (*state.me.battlefield, *state.hand):
        for a in s.card.abilities:
            if any(isinstance(e, v.Return) and e.zone == v.GRAVEYARD and e.to == v.HAND for e in a.effects):
                line = _played(Line((), state), r, Do("use", s.card.name, key=a.key, at=t.card.name), avoid, known)
                if line is not None and any(h.card is t.card for h in line.after.hand):
                    return line
    return None


def _enough(state: State, t: Thing) -> list[int]:
    """The least X with the creature the spell brings along, and the least without it."""
    boards = [state]
    if any(s.to == v.BATTLEFIELD for s in facts.searches(t.card)):
        boards.insert(0, state.with_me(battlefield=(*state.me.battlefield, _body("guest"))))
    return sorted({x for b in boards if (x := _least(lambda n, b=b: bool(combat.strike(b, combat.growth(b, t, n)))))})          # type: ignore[misc]


def _least(kills: Callable[[int], bool]) -> int:
    """The least X that does it, 0 for none. What kills with more kills with more still, so it is found by halving."""
    if not kills(LARGEST):
        return 0
    low, high = 0, LARGEST
    while high - low > 1:
        x = (low + high) // 2
        low, high = (low, x) if kills(x) else (x, high)
    return high


def _cast(before: Line, t: Thing, x: int, r: Recipe | None, against: Callable[[State], State], deck: Deck, avoid: Refused) -> Line | None:
    cost = t.card.cost
    assert cost is not None
    bodies = frozenset(b.ref for b in before.after.me.battlefield if b.card.is_creature)
    for spared in (avoid | bodies, avoid) if r is not None else (avoid,):              # who attacks is tapped for mana only if it must be
        ready = _filled(before.after, r, cost.with_x(x), spared) if r is not None else Line((), before.after)
        if ready is None:
            continue
        steps = before.steps + ready.steps
        w = Wishes(wants=wanted(ready.after, deck), payments=2, avoid=avoid)
        for a in (*casts(ready.after, t, None, replace(w, spare=frozenset(b.id for b in bodies)), x=x), *casts(ready.after, t, None, w, x=x)):
            if a in avoid or a.source in avoid:
                continue
            line = loops.settled(apply(ready.after, a), (*steps, a))
            if not line.after.stopped and combat.strike(against(line.after)):
                return Line(line.steps, replace(line.after, won=True))               # but for the attack, which the prompts of combat carry out
    return None


__all__ = ["dug", "endless", "finish", "harder", "promised", "rich"]
