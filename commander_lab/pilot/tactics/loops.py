"""Loops: a few plays that leave more than they use. Each repetition is made of real actions carried out in the model, so a line
that comes out holds nothing unproved; ``Repeat`` says where it repeats and what each turn gains, for whoever checks it.

What an untap or a trigger is aimed at, and which colour is made, is judged by what is left afterwards: nothing here knows a card."""

from __future__ import annotations

from collections import Counter as Bag
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from functools import lru_cache

from ..cards import find
from ..cards.card import Cost, FREE, cost_of
from ..cards.vocabulary import Choose, PayLife, Tap as TapDown, TapOther, TapSelf, Untap
from ..decks.recipe import Do, Recipe
from ..model.actions import Refused, Wishes, actions
from ..model.apply import apply
from ..model.legal import refused
from ..model.mana import Source, abilities_of, sources
from ..model.pay import fresh, payments
from ..model.rules import ability_cost, all_abilities, matches, spell_cost
from ..model.state import Action, Kind, PASS, Pick, Ref, Spend, State, Tap, Thing, UNNAMED, added, replace, spent
from .search import Line, mana_at_hand

CASTS = ("casts", "creature_casts", "table_casts")
NEAR = 10                                             # life at which a turn is walked and not counted
MOST = 40                                             # turns, where the caller does not know how many it may take
CHOICE = 4                                            # cards looked at for a play that any of many can be
WIDTH = 8                                             # positions kept between two plays of one turn
KINDS = {"cast": Kind.CAST, "tap": Kind.MANA, "use": Kind.ACTIVATE}


@dataclass(frozen=True)
class Repeat:
    """``times`` turns alike, one after the other: the same plays, the same gain. ``at``: the place of the first one's first step."""
    at: int
    turn: tuple[Action, ...]
    times: int
    gain: tuple[int, ...]                             # of each turn, as ``measure`` counts


@dataclass(frozen=True)
class Turned(Line):
    repeats: tuple[Repeat, ...] = ()


def stands(state: State, needs: tuple[str | tuple[str, ...], ...]) -> bool:
    here = {t.card.name for t in state.me.battlefield}
    return all(n in here if isinstance(n, str) else bool(here & set(n)) for n in needs)


def needed(recipe: Recipe) -> tuple[str | tuple[str, ...], ...]:
    return recipe.loop_needs or recipe.pieces[0]


def can_start(state: State, recipe: Recipe) -> bool:
    return bool(recipe.loop) and stands(state, needed(recipe))


def upkeep(state: State, recipe: Recipe) -> Cost:
    """The coloured mana the loop itself starts with: what its source costs, if each of its sources costs some. What the loop uses in
    another way is no source, though it may make mana; nor is an ability that makes too little to pay for the rest of the turn."""
    names = {n for g in needed(recipe) for n in ((g,) if isinstance(g, str) else g)} - {n for d in recipe.loop if d.how == "use" for n in d.cards}
    awake = state.with_me(battlefield=tuple(replace(t, tapped=False, sick=False) for t in state.me.battlefield))
    makers = [(s.cost, max(map(len, s.makes), default=0) - s.cost.value) for s in sources(awake) if s.ref.name in names]
    rest = sum(p.value for d in recipe.loop if d.how == "use" and (p := cost_to(state, d)) is not None)
    enough = [c for c, left in makers if left >= rest] or [c for c, _ in makers]
    return Cost(min(enough, key=lambda c: c.value).pips) if enough else FREE


def to_start(state: State, recipe: Recipe) -> int:
    """The mana that must be left for the loop to begin again, if it begins with a spell that is cast again each turn."""
    first = with_the_best(state, recipe).loop[0]
    ours = {t.card.name: t.card.value for t in (*state.hand, *state.me.battlefield)}
    return max((ours[n] for n in first.cards if n in ours), default=0) if first.how == "cast" and isinstance(first.at, tuple) else 0


def measure(state: State) -> tuple[int, int, int, int]:
    """What a turn may leave more of: mana (floating, or in untapped sources), things on the board, cards seen, damage done."""
    return (mana_at_hand(state), len(state.me.battlefield), len(state.me.graveyard) + state.milled - state.me.library_size,
            -sum(max(0, o.life) for o in state.others))


@dataclass
class Known:
    """What one plan has found so far: the turns and single plays, by what they were found for; and with how much mana a colour was
    sought in vain."""
    turns: dict[tuple, tuple[Action, ...]] = field(default_factory=dict)
    vain: dict[tuple, int] = field(default_factory=dict)
    same: dict[Recipe, Recipe] = field(default_factory=dict)          # a loop with a choice of cards goes on with those of its first turn


# ---- turning -----------------------------------------------------------------------------------------------------
def run(state: State, recipe: Recipe, enough: Callable[[State], bool], avoid: Refused = frozenset(), most: int = MOST,
        need: Cost = FREE, by: int | None = None, known: Known | None = None) -> Turned | None:
    """The loop until there is enough. None: it does not run, leaves less and less, or does not get there. ``need``: the cost the
    mana is for, whose colours come first. ``by``: what must grow each turn, as a place in ``measure``."""
    steps: tuple[Action, ...] = ()
    repeats: tuple[Repeat, ...] = ()
    known = known or Known()
    recipe = with_the_best(state, recipe)
    now = measure(state)
    last: tuple[tuple[Action, ...], _Sum | None] = ((), None)            # the turn before, and what it added
    left = most + 1
    while left > 0:
        left -= 1
        if enough(state):
            return Turned(steps, state, repeats)
        lack = short(state.pool, need)
        turn = _turn(state, known.same.get(recipe, recipe), avoid, need, known) or (_turn(state, recipe, avoid, need, known) if recipe in known.same else None)
        if turn is None or turn.after.lost or not turn.after.won and not stands(turn.after, needed(recipe)):
            return None
        then = measure(turn.after)
        gain = tuple(b - a for a, b in zip(now, then))
        grew = _grows(gain, by) or by is None and len(short(turn.after.pool, need)) < len(lack)
        if not grew and not turn.after.won and not enough(turn.after):       # the last turn may bring less than it costs: a library of one card
            return None
        repeats = _noted(repeats, turn.steps, len(steps), gain)
        more = _sum(state, turn.after)
        steps, state, now = steps + turn.steps, turn.after, then
        if state.won:
            return Turned(steps, state, repeats)
        if more is not None and last == (turn.steps, more) and _grows(gain, by) and all(n > 0 for _, n in more.pool):     # walked twice alike: the rest is counted
            n, state = _counted(state, more, left, enough, need, known)
            steps, left, now = steps + turn.steps * n, left - n, measure(state)
            repeats = (*repeats[:-1], replace(repeats[-1], times=repeats[-1].times + n))
        last = turn.steps, more
    return None


def with_the_best(state: State, recipe: Recipe) -> Recipe:
    """The same loop with the CHOICE best of the cards that we have, where it has a choice of many: those that make most beyond their cost."""
    many = {d.cards for d in recipe.loop if len(d.cards) > CHOICE}
    if not many:
        return recipe
    ours = {t.card.name: t.card for t in (*state.hand, *state.me.battlefield)}
    awake = state.with_me(battlefield=(*state.me.battlefield, *(Thing("try:" + n, c) for n, c in sorted(ours.items()) if any(n in m for m in many))))
    makes = {s.ref.name: max(map(len, s.makes), default=0) - s.cost.value - ours[s.ref.name].value for s in sources(awake) if s.ref.id.startswith("try:")}
    best = tuple(sorted(makes, key=lambda n: (-makes[n], n))[:CHOICE])
    return replace(recipe, loop=tuple(replace(d, card=tuple(n for n in best if n in d.cards) or d.card) if d.cards in many else d for d in recipe.loop))


def with_these(recipe: Recipe, turn: Line) -> Recipe:
    """The same loop with only the cards that this turn of it used, where it has a choice of many."""
    used = {a.source.name for a in turn.steps if a.source is not None}
    return replace(recipe, loop=tuple(replace(d, card=tuple(n for n in d.cards if n in used) or d.card) for d in recipe.loop))


def _grows(gain: tuple[int, ...], by: int | None) -> bool:
    return gain[by] > 0 if by is not None else max(gain) > 0


@dataclass(frozen=True)
class _Sum:
    """What one turn adds, if it changes nothing but sums: mana, life, spells cast."""
    pool: tuple[tuple[str, int], ...]
    life: tuple[int, ...]                             # ours, then the opponents'
    casts: tuple[int, ...]


def _sum(a: State, b: State) -> _Sum | None:
    sides = (a.me, *a.others), (b.me, *b.others)
    if len(sides[0]) != len(sides[1]) or any(replace(x, life=y.life) != y for x, y in zip(*sides)):
        return None
    casts = tuple(getattr(b, f) - getattr(a, f) for f in CASTS)
    if replace(a, pool=b.pool, me=b.me, others=b.others, **{f: getattr(b, f) for f in CASTS}) != b:                 # type: ignore[arg-type]
        return None
    pool = Bag(b.pool)
    pool.subtract(a.pool)
    return _Sum(tuple(sorted((c, n) for c, n in pool.items() if n)), tuple(y.life - x.life for x, y in zip(*sides)), casts)


def _plus(state: State, d: _Sum) -> State:
    """After one more such turn, that takes no mana from the pool."""
    life = [side.life + n for side, n in zip((state.me, *state.others), d.life)]
    return replace(state, pool=added(state.pool, "".join(c * n for c, n in d.pool)), me=state.me if not d.life[0] else replace(state.me, life=life[0]),
                   others=state.others if not any(d.life[1:]) else tuple(replace(o, life=n) for o, n in zip(state.others, life[1:])),
                   **{f: getattr(state, f) + n for f, n in zip(CASTS, d.casts)})                                              # type: ignore[arg-type]


def _counted(state: State, d: _Sum, most: int, enough: Callable[[State], bool], need: Cost, known: Known) -> tuple[int, State]:
    """The same turn as often as walking would do it: until there is enough, another colour is missing, one that was sought in vain is
    worth another try, or a life comes near its end. What comes then is walked again."""
    lack, n = short(state.pool, need), 0
    again = known.vain.get((shape(state), lack, True), 0) if lack else 0
    while n < most and not enough(state) and short(state.pool, need) == lack and (not lack or len(state.pool) < again) and not _near_the_end(state, d):
        n, state = n + 1, _plus(state, d)
    return n, state


def _near_the_end(state: State, d: _Sum) -> bool:
    """Of a life: ours pays for plays, and what a player does who has none left is for the model to say."""
    return d.life[0] < 0 and state.me.life <= NEAR - 2 * d.life[0] or any(0 < o.life <= -n for o, n in zip(state.others, d.life[1:]))


def repeated(line: Line, rounds: list[Line]) -> Line:
    """``line`` with the rounds that come next, if they are those we had: ``rounds`` are the places where each began. What hurts and leaves
    all else as it was, mana too, comes again. Mana left over may spare the next round its own, unless two were alike and left it."""
    for k, since in enumerate(reversed(rounds)):
        d, plays = _sum(since.after, line.after), line.steps[len(since.steps):]
        if d is None or not any(n < 0 for n in d.life[1:]) or _alive(since.after) != _alive(line.after):
            continue
        if d.pool:
            before = rounds[-2] if k == 0 and len(rounds) > 1 and all(n > 0 for _, n in d.pool) else None
            if before is None or since.steps[len(before.steps):] != plays or _sum(before.after, since.after) != d:
                continue
        n, state = 0, line.after
        while not _near_the_end(state, d):
            n, state = n + 1, _plus(state, d)
        if n:
            return Line(line.steps + plays * n, state)
    return line


def _alive(state: State) -> int:
    return sum(o.life > 0 and not o.lost for o in state.others)


def _turn(state: State, recipe: Recipe, avoid: Refused, need: Cost, known: Known, led: bool = False) -> Line | None:
    """One turn. A colour that is missing comes first if the loop can afford it: the turn costs no mana, or what floats after it is
    still as much as is needed. Else the turn that leaves most."""
    lack = short(state.pool, need)
    for colours in (True, False) if lack else (False,):
        place = (shape(state), lack, colours)
        if colours and len(state.pool) < known.vain.get(place, 0):
            continue
        turn = _again(state, known.turns.get(place, ())) or once(state, recipe.loop, recipe, avoid, need, colours=colours)
        if turn is not None and (not colours or len(short(turn.after.pool, need)) < len(lack) and (
                measure(turn.after)[0] >= measure(state)[0] or len(turn.after.pool) >= need.value)):
            known.turns[place] = turn.steps
            if any(len(d.cards) > 1 for d in recipe.loop):
                known.same.setdefault(recipe, with_these(recipe, turn))
            return turn
        known.vain[place] = len(state.pool) + max(1, need.value)
    return _from_the_middle(state, recipe, avoid, need, known) if not led and recipe.loop[0].how == "tap" else None


def awake_again(state: State, recipe: Recipe, avoid: Refused = frozenset()) -> Line | None:
    """A loop that begins with a source whose source is tapped: the plays that wake it. None: it can begin, or they cannot be made."""
    if recipe.loop[0].how != "tap" or once(state, recipe.loop[:1], recipe, avoid) is not None:
        return None
    leads = (once(state, recipe.loop[k:], recipe, avoid) for k in range(1, len(recipe.loop)))
    return next((x for x in leads if x is not None and once(x.after, recipe.loop[:1], recipe, avoid) is not None), None)


def _from_the_middle(state: State, recipe: Recipe, avoid: Refused, need: Cost, known: Known) -> Line | None:
    """Its source is tapped already: the plays after that one, which untap it, and then a whole turn."""
    for k in range(1, len(recipe.loop)):
        if (lead := once(state, recipe.loop[k:], recipe, avoid, need)) is not None and (turn := _turn(lead.after, recipe, avoid, need, known, True)) is not None:
            return Line(lead.steps + turn.steps, turn.after)
    return None


def _noted(repeats: tuple[Repeat, ...], turn: tuple[Action, ...], at: int, gain: tuple[int, ...]) -> tuple[Repeat, ...]:
    last = repeats[-1] if repeats else None
    if last is not None and last.turn == turn and last.gain == gain and last.at + last.times * len(turn) == at:
        return (*repeats[:-1], replace(last, times=last.times + 1))
    return (*repeats, Repeat(at, turn, 1, gain))


def shape(state: State) -> tuple:
    """What a play may use besides mana: the same again means that the same plays are there."""
    me = state.me
    return (tuple(sorted((t.id, t.tapped, t.sick, t.attached, t.counters) for t in me.battlefield)), tuple(sorted(t.id for t in state.hand)),
            tuple(sorted(t.id for t in me.graveyard)), state.milled, state.used, state.top)


def play(state: State, d: Do, recipe: Recipe, avoid: Refused, known: Known) -> Line | None:
    """One play by itself."""
    place = (shape(state), d)
    line = _again(state, known.turns.get(place, ())) or once(state, (d,), recipe, avoid)
    if line is not None:
        known.turns[place] = line.steps
    return line


def _again(state: State, turn: tuple[Action, ...]) -> Line | None:
    """The plays that did it from the same board before, if they can be paid now."""
    for a in turn:
        pool = state.pool
        for s in a.payment.steps:
            if not isinstance(s, Spend):
                if refused(state, a):
                    return None
                break
            if s.colour not in pool:
                return None
            pool = spent(pool, s.colour)
        state = apply(state, a)
        if ended(state):
            return None
    return Line(turn, state) if turn else None


def once(state: State, doings: tuple[Do, ...], recipe: Recipe, avoid: Refused = frozenset(), need: Cost = FREE,
         colours: bool = False) -> Line | None:
    """These plays one after the other, each resolved before the next, in the way that leaves most: ``colours``, of what ``need`` lacks."""
    keep = frozenset({n for d in (*recipe.loop, *recipe.finish) for n in d.cards} | {n for group in recipe.pieces for n in group} | set(recipe.also))
    beam, on = [Line((), state)], upkeep(state, recipe)
    comes_again = frozenset(n for d in recipe.loop if d.how == "cast" for n in d.cards) if doings == recipe.loop else frozenset()
    at_last = {n for d in recipe.finish for n in d.cards} | set(recipe.also)         # the finish wants them: no turn may use them up
    ends = {n for d in recipe.finish if d.how == "use" for n in d.cards}         # not tapped for mana: the finish needs them standing
    spared = tuple(dict.fromkeys(t.card.name for t in state.me.battlefield if t.card.name not in ends))
    taps = frozenset(t.card.name for t in state.me.battlefield for a in all_abilities(state, t)
                     if any(d.how == "use" and t.card.name in d.cards and a.key == d.key for d in recipe.loop) and any(isinstance(c, TapSelf) for c in a.extra))
    for d in doings:
        found: dict[tuple, Line] = {}
        wishes = Wishes(keep=keep - comes_again if d.how == "use" else keep, wants=frozenset(d.finds), only=frozenset(d.cards), avoid=avoid)
        for line in beam:
            tried: set[tuple] = set()
            if d.how == "cast" and not d.at and any(t.card.name in d.cards and not t.tapped for t in line.after.me.battlefield):
                found.setdefault(_place(line.after), line)             # there already, before the first turn of the loop; or another one is
                if len(d.cards) == 1:
                    continue
            for a in fitting(line.after, d if d.cards else replace(d, card=spared), wishes, need, on):
                if (same := _alike(line.after, a)) in tried or _only_taps(a) or _wakes_the_wakeful(line.after, a):
                    continue
                tried.add(same)
                then = settled(apply(line.after, a), (*line.steps, a))
                if then.after.won:
                    return then
                if not ended(then.after) and (not d.wakes or any(t.card.name == d.wakes and not t.tapped for t in then.after.me.battlefield)):
                    found.setdefault(_place(then.after), then)
        if not found:
            return None
        last = d is doings[-1] and doings == recipe.loop
        beam = sorted(found.values(), key=lambda line: (not last or _again_at_hand(line.after, recipe), *(o := _order(line.after, need, on, colours, taps))[:2],
                                                        sum(t.card.name in at_last for t in line.after.hand), *o[2:]), reverse=True)[:WIDTH]
    return beam[0]


def _again_at_hand(state: State, recipe: Recipe) -> bool:
    """What the loop casts can be cast in the next turn of it: another thing given up instead would be the end of the loop. Of two that
    return each other, the first of them."""
    away = {t.card.name for t in (*state.hand, *state.me.graveyard, *state.me.command)}
    casts = [bool(away & set(d.cards)) for d in recipe.loop if d.how == "cast"]
    return all(casts) or any(casts[:1]) and any(d.how == "tap" and set(d.cards) & set(c.cards) for d in recipe.loop for c in recipe.loop if c.how == "cast")


def _alike(state: State, a: Action) -> tuple:
    """The same for plays that differ only in which of several equal tokens, ours or theirs, they are aimed at."""
    tokens = state.memo.get("tokens")
    if tokens is None:
        sides = (state.me, *state.others)
        worn = {t.attached for side in sides for t in side.battlefield if t.attached}
        tokens = state.memo["tokens"] = {t.id: (k, id(state.like(t))) for k, side in enumerate(sides) for t in side.battlefield if t.token and t.id not in worn}
    return (a.source, a.ability, a.mode, a.x, a.payment, tuple(tokens.get(r.id, r) for r in a.targets),
            tuple((p.what, tuple(tokens.get(r.id, r) for r in p.refs), p.word, p.of) for p in a.picks))


def _wakes_the_wakeful(state: State, a: Action) -> bool:
    """It untaps what is untapped, and is not tapped to pay for this either: as good as no target, and there are many of them."""
    if len(a.picks) != 2 or a.picks[1].what != "mode" or a.picks[0].what != "target" or len(a.picks[0].refs) != 1:
        return False
    if not a.picks[1].word.isdigit() or int(a.picks[1].word) not in _untaps(a.picks[1].of):
        return False
    paid = {r.id for r in a.payment.tapped} | {s.source.id for s in a.payment.steps if isinstance(s, Tap)}
    aim = a.picks[0].refs[0].id
    awake = [t.id for t in state.me.battlefield if not t.tapped]
    return aim in awake and aim not in paid and awake[0] != aim                # one of them is kept: a trigger must have a target


def _only_taps(a: Action) -> bool:
    """Something that may tap or untap taps: to untap leaves us as much or more."""
    return any(p.what == "mode" and p.word.isdigit() and int(p.word) in _taps(p.of) for p in a.picks)


@lru_cache(maxsize=None)
def _untaps(name: str) -> frozenset[int]:
    """The modes that do nothing but untap."""
    return frozenset(k for t in find(name).triggers for e in t.effects if isinstance(e, Choose) for k, m in enumerate(e.modes) if m and all(isinstance(x, Untap) for x in m))


@lru_cache(maxsize=None)
def _taps(name: str) -> frozenset[int]:
    """The modes that tap, of a trigger that has one that untaps."""
    return frozenset(k for t in find(name).triggers for e in t.effects if isinstance(e, Choose) and any(isinstance(x, Untap) for m in e.modes for x in m)
                     for k, m in enumerate(e.modes) if any(isinstance(x, TapDown) for x in m))


def _place(state: State) -> tuple:
    """Positions that are alike, what came this turn told apart: it may not tap."""
    return state.key, state.chance, frozenset(t.id for t in state.me.battlefield if t.sick)


def _order(state: State, need: Cost, on: Cost, colours: bool, taps: frozenset[str]) -> tuple:
    """What the loop goes on with first, those of its cards untapped whose ability taps them, then the colours if they are asked for, then all that is left."""
    mana, things, seen, harm = measure(state)
    lack = -len(short(state.pool, need))
    ready = sum(not t.tapped for t in state.me.battlefield if t.card.name in taps)
    return state.chance, _goes_on(state, on), ready, lack * colours, mana, len(state.pool), lack, harm, things, seen, sum(not t.tapped for t in state.me.battlefield)


def _goes_on(state: State, on: Cost) -> bool:
    lack = short(state.pool, on)
    return not lack or all(any(p & set(m) for s in sources(state) if not s.cost.value and not s.only for m in s.makes) for p in lack)


def ended(state: State) -> bool:
    """Nothing more can be planned. Cards drawn without a name are no use yet, and no hindrance to what needs none of them."""
    return state.lost or bool(state.stopped) and state.stopped is not UNNAMED


def settled(state: State, steps: tuple[Action, ...]) -> Line:
    while state.stack and not state.over:
        state, steps = apply(state, PASS), (*steps, PASS)
    return Line(steps, state)


# ---- one play ----------------------------------------------------------------------------------------------------
def fitting(state: State, d: Do, w: Wishes, need: Cost = FREE, on: Cost = FREE) -> Iterator[Action]:
    """The ways to do it. Floating mana pays first, and of that what ``need`` has no use for."""
    state = replace(state, stopped="") if state.stopped is UNNAMED else state
    if d.how == "tap":
        yield from (a for a in floats(state, d, need, on) if a not in w.avoid and a.source not in w.avoid)
    price = cost_to(state, d) if d.how != "tap" else None
    if d.itself and price is not None:                                 # listed as if just this floated, then paid by its own source
        as_if = "".join(min(p) for p in price.pips) + "C" * price.generic
        own = [paid for a in _listed(replace(state, pool=as_if), d, replace(w, payments=1)) if (paid := _paid_by_itself(state, a, w)) is not None]
        if own:
            yield from own
            return
    pool = _spare(state.pool, price, need, on) if price is not None else None
    listed = list(_listed(replace(state, pool=pool), d, replace(w, payments=1))) if pool is not None else []
    if not listed or any(not isinstance(s, Spend) for a in listed for s in a.payment.steps):
        listed = list(_listed(state, d, w))
    yield from (a for a in listed if price is None or _known_rest(a, price))


def _known_rest(a: Action, price: Cost) -> bool:
    """Of mana made while paying, the engine itself chooses what pays a generic cost: with several colours and some left over nobody
    knows which stay. Such mana is made first, and then spent by name."""
    made = Bag(c for s in a.payment.steps if isinstance(s, Tap) for c in fresh(s))
    return not price.generic or len(made) < 2 or not made - Bag(s.colour for s in a.payment.steps if isinstance(s, Spend))


def _listed(state: State, d: Do, w: Wishes) -> Iterator[Action]:
    for a in actions(state, w) if d.cards else ():
        if a.source is None or a.source.name not in d.cards or a.kind is not KINDS[d.how] or d.key and a.ability != d.key:
            continue
        if d.colour and not any(p.what == "colour" and p.word == d.colour for p in a.picks):
            continue
        if isinstance(d.at, tuple):
            if not any(p.what == "target" and r.name in d.at for p in a.picks for r in p.refs):
                continue
        elif d.at and a.targets and a.targets[0].name != (state.me.name if d.at == "me" else d.at):
            continue
        if d.finds and not any(r.name in d.finds for p in a.picks if p.what == "search" for r in p.refs):
            continue
        yield a


def floats(state: State, d: Do, need: Cost = FREE, on: Cost = FREE) -> Iterator[Action]:
    """The mana of a source made at priority. Of sources alike the first; of its outputs those that bring ``need`` nearest."""
    seen: set[tuple] = set()
    for s in sources(state):
        thing = state.thing(s.ref.id)
        if thing is None or s.gone or s.only is not None or s.only_spells or s.only_abilities or d.cards and s.ref.name not in d.cards:
            continue
        ability = abilities_of(state, thing)[s.index]
        alike = (s.ref.name, ability.key, s.makes, thing.counters)
        if alike in seen or d.key and ability.key != d.key:
            continue
        seen.add(alike)
        own = next(iter(payments(state, s.cost, ability_of=thing.card, exclude=frozenset({thing.id}), limit=1)), None)
        if own is None:
            continue
        life = sum(c.n for c in ability.extra if isinstance(c, PayLife) and isinstance(c.n, int))
        left = state.pool
        for step in own.steps:
            left = spent(left, step.colour) if isinstance(step, Spend) else left
        fit = [(len(short(left + m, on)), len(short(left + m, need)), k, m) for k, m in enumerate(s.makes) if not d.colour or d.colour in m]
        best = [m for *_, m in sorted(fit)[:2]]
        for partner in _partners(state, thing, s, ability.extra):
            paid = replace(own, life=own.life + life, tapped=(*own.tapped, *partner))
            yield from (Action(Kind.MANA, s.ref, ability.key, payment=paid, picks=(Pick("colour", word=m),)) for m in best)


def _partners(state: State, thing: Thing, s: Source, extra: tuple) -> list[tuple[Ref, ...]]:
    if s.partner is None:
        return [()]
    return [(t.ref,) for c in extra if isinstance(c, TapOther) for t in state.me.battlefield
            if not t.tapped and t.id != thing.id and matches(c.what, t.card, thing=t)]


def cost_to(state: State, d: Do) -> Cost | None:
    """What this play costs in mana, by the first of our things that can do it."""
    me = state.me
    for t in (*me.battlefield, *state.hand, *me.command) if d.how == "use" else (*state.hand, *me.command, *me.graveyard):
        if t.card.name in d.cards:
            if d.how == "cast":
                return spell_cost(state, t, None, 0)
            for a in all_abilities(state, t):
                if a.key == d.key:
                    return ability_cost(state, t, a)
    return None


def _paid_by_itself(state: State, a: Action, w: Wishes) -> Action | None:
    """With the mana of its own source, what floats is kept; None if that does not do."""
    assert a.source is not None
    thing = next(t for t in state.me.battlefield if t.id == a.source.id)
    ability = next(b for b in all_abilities(state, thing) if b.key == a.ability)
    others = frozenset(t.id for t in state.me.battlefield if t.id != thing.id)
    own = next(iter(payments(replace(state, pool=""), ability_cost(state, thing, ability), exclude=others, limit=1)), None)
    paid = replace(a, payment=own) if own is not None else None
    return paid if paid not in w.avoid else None


# ---- colours -----------------------------------------------------------------------------------------------------
def short(pool: str, need: Cost) -> tuple[frozenset[str], ...]:
    """The coloured symbols of a cost that this mana leaves unpaid."""
    out = []
    for p in _narrow_first(need):
        c = max((c for c in sorted(p) if c in pool), key=pool.count, default="")
        if c:
            pool = spent(pool, c)
        else:
            out.append(p)
    return tuple(out)


def covers(pool: str, need: Cost) -> bool:
    return len(pool) >= need.value and not short(pool, need)


def _spare(pool: str, price: Cost, need: Cost, on: Cost) -> str | None:
    """The mana to pay this with, so that ``on``, and as much as can be of ``need``, stays; None: what floats does not pay it."""
    if not covers(pool, price):
        return None
    out = ""
    for p in (*_narrow_first(price), *[frozenset("WUBRGC")] * price.generic):
        *_, c = min((len(short(spent(pool, c), on)), len(short(spent(pool, c), need)), -pool.count(c), c) for c in p if c in pool)
        out, pool = out + c, spent(pool, c)
    return "".join(sorted(out))


def _narrow_first(cost: Cost) -> list[frozenset[str]]:
    return sorted(cost.pips, key=lambda p: (len(p), sorted(p)))


__all__ = ["Known", "Repeat", "Turned", "can_start", "cost_to", "covers", "ended", "measure", "once", "play", "repeated", "run", "settled", "shape", "short", "stands", "upkeep"]
