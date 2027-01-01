"""Endless loops of whatever cards are there, found by one rule: plays that lead to a position in which nothing is worse than it was can be
made again, and again. What they leave more of is what the loop gives. No card is known here, and no loop is believed: every play is a legal
one carried out in the model, and a turn of the loop counts only when the same plays led on once more from where it ended."""

from __future__ import annotations

from collections import Counter as Bag
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import count

from ..budget import part
from ..cards import find as find_card
from ..cards.vocabulary import SELF, YOU, Sacrifice
from ..model.actions import Refused, Wishes, actions, by_costs
from ..model.apply import apply
from ..model.enter import copies_of
from ..model.mana import abilities_of, sources
from ..model.rules import matches
from ..model.state import Action, Kind, PASS, Payment, Pick, Ref, State, Thing, replace
from . import facts
from .search import Line, mana_at_hand

LONGEST = 16                                          # plays in one turn of a loop, with those that let the stack resolve
NODES = 700
FEW = 2                                               # lands awake at first
VICTIMS = 4                                           # looked at for what is given up
TWICE = 2                                             # walked at least so often more: the first turn may have used what lay there
MORE = 6                                              # turns walked until one leaves the colours as they were
COLOURS = 2                                           # looked at of a source that makes any
GROWS = frozenset({"+1/+1", "loyalty", "charge", "energy"})          # counters of which more is never worse for what a loop does


@dataclass(frozen=True)
class Endless:
    start: tuple[Action, ...]                         # what is played first, once
    turn: tuple[Action, ...]                          # and then again and again
    gives: tuple[tuple[str, int], ...]                # of each turn; empty: it runs, and leaves nothing that a position shows (things entered, died)
    eats: tuple[tuple[str, int], ...]                 # what ends it all the same: cards of the library, life
    after: State
    wins: bool = False                                # it is no loop: these plays win at once


def _kind(t: Thing) -> tuple:
    return t.card.name, t.token, t.commander, tuple(c for c in t.counters if c[0] not in GROWS)


def _as_good(after: Thing, before: Thing) -> bool:
    """That it came only now matters to what has to tap; whether it may attack is no matter of the loop. One that left and came
    back has the power it is printed with (None): the engine tells that of the first as a number, with all that adds to it."""
    return (before.tapped or not after.tapped) and (before.sick or not after.sick or not (facts.taps(after.card) or after.given)) and all(after.counter(k) >= n for k, n in before.counters if k in GROWS) \
        and (after.power is None or after.power >= (before.power or 0))


def _covers(after: tuple[Thing, ...], before: tuple[Thing, ...]) -> bool:
    """For each that was there one that is as good."""
    if len(after) < len(before):
        return False
    there: dict[tuple, list[Thing]] = {}
    for t in after:
        there.setdefault(_kind(t), []).append(t)
    for t in sorted(before, key=lambda t: (t.tapped, t.sick)):                # the hardest to match first
        same = there.get(_kind(t), [])
        fit = next((x for x in sorted(same, key=lambda x: (not x.tapped, not x.sick)) if _as_good(x, t)), None)
        if fit is None:
            return False
        same.remove(fit)
    return True


def _names(things: tuple[Thing, ...]) -> Bag[str]:
    return Bag(t.card.name for t in things)


def _worn(state: State) -> Bag[str]:
    """Whose ability "once each turn" is used up; one that left and came back is another, and may again."""
    here = {t.id: t.card.name for t in state.me.battlefield}
    return Bag(here[k] for i in state.used if (k := i.split(":")[1] if i.startswith("once:") else i) in here)


def _lie(state: State) -> int:
    return len(state.me.graveyard) + state.milled


def _waiting(state: State) -> tuple:
    return tuple((i.card.name, i.is_spell, i.mine) for i in state.stack)


def no_worse(after: State, before: State, own: frozenset[str] | None = None) -> bool:
    """Whatever could be done then can be done now, but for what ``eats`` names. ``own``: the cards the loop plays; of others in the
    graveyard, which only pay for it, the number counts."""
    if after.stopped or after.over or _waiting(after) != _waiting(before) or after.turn != before.turn or after.step != before.step:
        return False
    return (not _names(before.hand) - _names(after.hand) and len(after.pool) >= len(before.pool) and after.lands_played <= before.lands_played
            and after.commander_casts == before.commander_casts and not _worn(after) - _worn(before) and not _names(before.me.command) - _names(after.me.command)
            and _covers(after.me.battlefield, before.me.battlefield) and _lie(after) >= _lie(before)
            and not [n for n in _names(before.me.graveyard) - _names(after.me.graveyard) if own is None or n in own]
            and all(not _names(b.battlefield) - _names(a.battlefield) for b in before.others for a in after.others if a.id == b.id))      # who is dead has left


def _sums(s: State) -> dict[str, int]:
    return {"mana": mana_at_hand(s), "tokens": sum(t.token for t in s.me.battlefield), "permanents": sum(not t.token for t in s.me.battlefield), "life": s.me.life,
            "damage": -sum(o.life for o in s.others), "mill": -sum(o.library_size for o in s.others), "cards": len(s.hand) + int(s.fresh), "casts": s.casts,
            "counters": sum(n for t in s.me.battlefield for k, n in t.counters if k in GROWS), "turns": len(s.turns), "graveyard": len(s.me.graveyard) + s.milled,
            "library": s.me.library_size - s.promised}


def gained(after: State, before: State) -> tuple[tuple[tuple[str, int], ...], tuple[tuple[str, int], ...]]:
    a, b = _sums(after), _sums(before)
    more = {k: a[k] - b[k] for k in a}
    more["mill"] -= sum(o.library_size for o in before.others if all(o.id != x.id for x in after.others))         # who died took the library along: that is no milling
    eats = tuple((k, -more[k]) for k in ("library", "life") if more[k] < 0)
    return tuple((k, n) for k, n in more.items() if n > 0 and k != "library"), eats


def _sign(a: Action, foes: frozenset[str], paid: bool = True) -> tuple:
    """The same play the next time: what it is and what it does to whom, by name; ``foes`` are one like the other, so that it goes on with the
    next when one is dead. ``paid``: and what was given up for it."""
    def named(refs: tuple[Ref, ...]) -> tuple[str, ...]:
        return tuple("an opponent" if r.name in foes else r.name for r in refs)
    return (a.kind, a.source.name if a.source else "", a.ability, a.x, named(a.targets), tuple(r.name for r in a.payment.sacrificed) if paid else (),
            tuple((p.what, named(p.refs)) for p in a.picks if p.what != "colour"))


def _strays(state: State, a: Action, only: frozenset[str], spared: frozenset[str]) -> bool:
    """It uses something of ours that is not of the loop, or gives up what it is played for (``spared``). As food for it that ends some day,
    and as a target it hides what matters."""
    ours = {t.id: t for t in state.me.battlefield}
    if a.kind is Kind.CAST and a.source is not None and (what := copies_of(find_card(a.source.name))) is not None:      # answered by what copies it, it may begin
        first = next((t.id for t in state.me.battlefield if t.card.name not in only and matches(what, t.card, thing=t, whose=YOU)), "")      # with any creature: one will do
        ours.pop(first, None)
    return any((r.name not in only or r.name in spared) and (t := ours.get(r.id)) is not None and not t.token for r in a.payment.sacrificed) \
        or any(r.name not in only and (t := ours.get(r.id)) is not None and not t.token and not t.card.is_land for r in a.targets)


def plays(state: State, w: Wishes, spared: frozenset[str] = frozenset()) -> Iterator[Action]:
    """What the cards can do, and their mana made beforehand: what untaps a source wants it tapped, and more than one play may use it."""
    if state.stack:
        yield PASS
    made: Bag[tuple] = Bag()
    foes = frozenset(o.name for o in state.others)
    alive = sorted((o for o in state.others if o.life > 0 and not o.lost), key=lambda o: o.library_size <= 0)
    later = {o.name for o in alive[1:]}                  # aimed at one after the other
    lands = {t.card.name for t in state.me.battlefield if t.card.is_land and (w.only is None or t.card.name not in w.only)}
    asked = _asked_for(state, w.only)
    def scarce(colour: str) -> tuple[bool, int]:                  # first what the loop pays with and we have none of, then what we have least of
        return colour not in asked or colour in state.pool, state.pool.count(colour)
    for a in sorted(actions(state, w), key=lambda a: scarce(p.word[:1]) if a.kind is Kind.MANA and (p := a.pick("colour")) is not None else (False, 0)):
        if a.kind in (Kind.PASS, Kind.ATTACK, Kind.BLOCK) or w.only is not None and _strays(state, a, w.only, spared):
            continue
        if any(x.name in later for x in (*a.targets, *(x for p in a.picks for x in p.refs))):
            continue
        if any(t.name in lands for t in a.targets):                   # one land is like another here
            alike = (a.source, a.ability, tuple("" if t.name in lands else t.name for t in a.targets))
            made[alike] += 1
            if made[alike] > 1:
                continue
        if a.kind is Kind.MANA:
            made[_sign(a, foes)] += 1
            if made[_sign(a, foes)] > COLOURS:
                continue
        yield a
    others = False
    for s in sources(state):
        thing = state.thing(s.ref.id)
        if thing is None or s.partner is not None or s.cost.value or w.only is not None and s.ref.name not in w.only and not thing.card.is_land:
            continue
        if w.only is not None and s.ref.name not in w.only:           # lands that are not of the loop: one after the other, in one order
            if others:
                continue
            others = True
        if s.gone and not any(isinstance(c, Sacrifice) and c.what == SELF for c in abilities_of(state, thing)[s.index].extra):
            continue
        paid = Payment(life=s.life, sacrificed=(s.ref,) if s.gone else ())
        for more in by_costs(state, thing, paid, w):                  # a Petal given up for its mana may bring something back
            for made in sorted(dict.fromkeys(s.makes), key=lambda m: min((scarce(c) for c in m), default=(True, 0)))[:COLOURS]:
                yield Action(Kind.MANA, s.ref, abilities_of(state, thing)[s.index].key, payment=paid, picks=(Pick("colour", word=made), *more))


def _asked_for(state: State, only: frozenset[str] | None) -> frozenset[str]:
    """The colours that the loop's own cards cost."""
    if only is None:
        return frozenset()
    cards = (t.card for z in (state.hand, state.me.battlefield, state.me.graveyard, state.me.command) for t in z if t.card.name in only and t.card.cost is not None)
    return frozenset(c for card in cards for pip in card.cost.pips for c in pip)


def goes_on(state: State, turn: tuple[Action, ...], w: Wishes, gives: tuple[tuple[str, int], ...]) -> bool:
    """The same turn again and again, with the same gain, until one leaves every colour of mana as it was: then nothing can stop it but what
    ``eats`` names."""
    want = {k for k, _ in gives}
    for n in range(MORE):
        if "mill" in want and all(o.library_size <= 0 for o in state.others):       # there is nobody left to do it to
            return True
        then = again(state, turn, w)
        if then is not None and then.won:                             # it need not go on any longer
            return True
        if then is None or not no_worse(then, state, w.only) or not want <= {k for k, _ in gained(then, state)[0]}:
            return False
        if n >= TWICE and not Bag(state.pool) - Bag(then.pool):
            return True
        state = then
    return False


def again(state: State, turn: tuple[Action, ...], w: Wishes) -> State | None:
    done = walked(state, turn, w)
    return done.after if done is not None else None


def walked(state: State, turn: tuple[Action, ...], w: Wishes) -> Line | None:
    """The same plays from here, or None. Of two ways to pay or to make mana the one that keeps the colours we began with."""
    began, steps, foes = state.pool, list[Action](), w.foes | {o.name for o in state.others}
    for a in turn:
        if a.kind is Kind.PASS:
            if not state.stack:
                return None
            state = apply(state, PASS)
            steps.append(PASS)
            if state.over:
                break
            continue
        now = list(plays(state, w))
        same = [b for b in now if _sign(b, foes) == _sign(a, foes)] or [b for b in now if a.kind is Kind.CAST and _sign(b, foes, False) == _sign(a, foes, False)]     # paid otherwise
        if not same:
            return None
        step, state = max(((b, apply(state, b)) for b in same[:10]), key=lambda x: _kept(x[1], began))
        steps.append(step)
        if state.over:
            break
    return Line(tuple(steps), state)


def _kept(s: State, began: str) -> tuple:
    return not s.stopped, len(s.pool), sum(not t.tapped for t in s.me.battlefield), -sum((Bag(began) - Bag(s.pool)).values()), len(set(s.pool))


def wishes(state: State, only: frozenset[str] | None, avoid: Refused = frozenset(), wants: frozenset[str] = frozenset()) -> Wishes:
    """What is not of the loop is given up last."""
    others = frozenset(t.card.name for t in state.me.battlefield if only is not None and t.card.name not in only)
    return Wishes(only=only, payments=2, victims=VICTIMS, keep=others, avoid=avoid, wants=wants, foes=frozenset(o.name for o in state.others))


def any_(e: Endless) -> bool:
    return True


def find(state: State, only: frozenset[str] | None = None, nodes: int = NODES, wanted: Callable[[Endless], bool] = any_,
         avoid: Refused = frozenset(), spared: frozenset[str] = frozenset(), wants: frozenset[str] = frozenset()) -> Endless | None:
    """The first way to win, or loop that gives something; else a loop that only runs. ``only``: the cards it may play. ``wanted``: what is looked
    for among those. What a loop pays in life ends it soon: it is none. One that uses up our library, or has us draw it in the
    next upkeep, is the last choice. ``spared``: of those the cards that it is played for, which it may not give up.
    ``wants``: what a search on the way may bring from the library."""
    w = wishes(state, only, avoid, wants)
    if only is None or not any(_rests(t, only) for t in state.me.battlefield):
        return _search(state, w, nodes, wanted, spared)
    alone: Endless | None = None
    for awake in dict.fromkeys((frozenset(), _few(state, only))):           # one that needs no other mana is found much sooner, and pays for itself; then one that needs little
        asleep = state.with_me(battlefield=tuple(replace(t, tapped=True) if _rests(t, only) and t.id not in awake else t for t in state.me.battlefield))
        found = _search(asleep, w, nodes, wanted, spared)
        alone = found or alone
        if found is not None and (found.wins or _brings(found.gives)):
            break
    else:
        return _search(state, w, nodes, wanted, spared) or alone
    after = state
    for a in (*found.start, *found.turn):
        after = apply(after, a)
    return replace(found, after=after)


def _few(state: State, only: frozenset[str]) -> frozenset[str]:
    """Lands that pay for the first play: each that is there is one more thing to do at every step, and a dozen of them hide the loop."""
    asked, had, few = _asked_for(state, only), "", list[str]()
    for t in sorted((t for t in state.me.battlefield if _rests(t, only)), key=lambda t: (len(t.card.abilities), t.card.name)):
        makes = {c for s in sources(state) if s.ref.id == t.id and not s.gone for m in s.makes for c in m}
        if makes and len(few) < FEW and (not few or makes & asked - set(had)):
            few.append(t.id)
            had += "".join(makes)
    return frozenset(few)


def _rests(t: Thing, only: frozenset[str]) -> bool:
    return t.card.is_land and not t.tapped and t.card.name not in only


def _brings(gives: tuple[tuple[str, int], ...]) -> bool:
    return any(k not in ("casts", "graveyard") for k, _ in gives)


def _search(state: State, w: Wishes, nodes: int, wanted: Callable[[Endless], bool], spared: frozenset[str]) -> Endless | None:
    only, n = w.only, count()
    todo: list[tuple[float, int, tuple[State, ...], tuple[Action, ...]]] = [(0.0, next(n), (state,), ())]
    seen: set[tuple] = set()
    idle: Endless | None = None
    dear: Endless | None = None
    with part(0.9):
        while todo and nodes > 0:
            _, _, way, steps = heappop(todo)
            here = way[-1]
            if here.key in seen:
                continue
            seen.add(here.key)
            nodes -= 1
            for a in plays(here, w, spared):
                after = apply(here, a)
                line = (*steps, a)
                if after.won and after.chance == state.chance and wanted(won := Endless(line, (), (("win", 1),), (), after, True)):
                    return won
                if after.over or after.stopped:
                    continue
                for k in range(len(way) - 1, -1, -1):                       # any place on the way may be where the turn began
                    if len(line) - k < 2 or not no_worse(after, way[k], only):
                        continue
                    turn = line[k:]
                    gives, eats = gained(after, way[k])
                    if not gives and idle is not None or any(x == "life" for x, _ in eats):
                        break
                    if not goes_on(after, turn, w, gives):
                        continue
                    found = Endless(line[:k], turn, gives, eats, after)
                    if not wanted(found):
                        break
                    if _brings(gives) and (not any(x == "library" for x, _ in eats) or any(x == "cards" for x, _ in gives)):
                        return found
                    if _brings(gives):
                        dear = dear or found
                        break
                    idle = idle or found
                    break
                if len(line) < LONGEST and after.key not in seen:
                    heappush(todo, (len(line) - 0.3 * len(after.pool) - 0.2 * sum(not t.tapped for t in after.me.battlefield), next(n), (*way, after), line))
    return dear or idle


def line_of(e: Endless) -> Line:
    return Line((*e.start, *e.turn), e.after)


__all__ = ["Endless", "again", "find", "gained", "goes_on", "line_of", "no_worse", "plays", "walked", "wishes"]
