"""Combinations without a recipe: when all the cards of one are at hand, the loop is looked for on the board as it is (endless.py), and
played as often as it takes. Which combinations are worth the look is known from the model's own proof of them (decks/made.py). A loop that
ends nothing by itself is given an outlet: a card of the deck that hurts for what the loop does (decks/outlets.py), played with its mana.
What ends the game comes as soon as it can: a plan is made anew at every step, and one that begins with another turn of the loop never ends."""

from __future__ import annotations

from collections.abc import Iterator
from itertools import islice

from ..budget import least, part
from ..cards import find
from ..decks.outlets import by_itself, piled
from ..decks.recipe import Deck
from ..model.actions import Refused, Wishes, actions
from ..model.apply import apply
from ..model.rules import matches
from ..model.state import Action, Kind, PASS, State, Thing, replace
from . import endless, facts, riches
from .proof import emptied
from .search import Line, mana_at_hand

TURNS = 260                                           # of one loop: three players of forty, one life each time, or their libraries card by card
RICH = 30                                             # mana that pays for the dearest use of it
CROWD = 20                                            # creatures that end a game when they attack
OUTLETS = 3                                           # tried with one loop
SPARE = 6                                             # mana left when the outlet is paid: the loop has to go on
FIRST = 2                                             # plays that hurt at once looked at
ENOUGH = 8_000                                        # units that one search for a loop with its outlet may need
LOOKS = 2                                             # combinations looked at in one decision


def at_hand(state: State, deck: Deck) -> Iterator[frozenset[str]]:
    here = {t.card.name for z in (state.hand, state.me.battlefield, state.me.graveyard, state.me.command, state.lent_cards) for t in z}
    return (names for names in deck.loops if names <= here and (names not in deck.bare or any(by_itself(find(o)) for o in (deck.outlets - names) & here)))


def within_reach(state: State, deck: Deck) -> Iterator[tuple[frozenset[str], str, frozenset[str]]]:
    """Loops whose missing cards something of ours on the battlefield brings when it dies, with an outlet: the cards, what dies, the missing ones.
    Those that lack least come first."""
    field, grave = ({t.card.name for t in z} for z in (state.me.battlefield, state.me.graveyard))
    found: dict[tuple[frozenset[str], str], frozenset[str]] = {}
    for t in state.me.battlefield:
        looks = piled(t.card)
        if not looks or t.card.known:
            continue
        brings = {n for n in state.unseen if any(matches(s.what, find(n), asker=t.card) for s in looks)}
        for names in deck.loops:
            here = field | {n for n in grave if any(facts.returns(find(m), n) for m in names)}              # what nothing in the loop brings back is gone
            ends = [frozenset({o}) for o in sorted(deck.outlets - names) if (o in here or o in brings) and by_itself(find(o))] if not names & deck.outlets else [frozenset[str]()]
            for more in sorted(ends, key=lambda o: (not o <= here, sorted(o)))[:1]:
                lacks = (names | more) - here
                if lacks and lacks <= brings:
                    found.setdefault((names | more, t.card.name), lacks)
    yield from ((names, by, lacks) for (names, by), lacks in sorted(found.items(), key=lambda x: (len(x[1]), sorted(x[0][0]))))


def line(state: State, deck: Deck, avoid: Refused = frozenset()) -> Line | None:
    """What wins now by such a loop; else what fills the board with creatures by it. A play that hurts somebody comes first if the loop
    wins after it too: whatever stops the plan and has it made anew, there is less left to do each time."""
    got = _line(state, deck, avoid)
    first = next(at_hand(state, deck), None)                                      # None: it has to be put together before anything hurts
    if got is None or first is None or not got.after.won or _hurt(_settled((), apply(state, got.steps[0]))[1]) > _hurt(state):
        return got
    chief = {t.id for t in state.me.battlefield if t.commander}                   # each new cast of it is dearer
    names = first | (deck.outlets & {t.card.name for t in state.me.battlefield})
    ways = (_settled((a,), apply(state, a)) for a in endless.plays(state, endless.wishes(state, names, avoid)) if a.kind is Kind.ACTIVATE and not {r.id for r in a.payment.sacrificed} & chief)
    hurting = (w for w in ways if not w[1].stopped and not w[1].over and _hurt(w[1]) > _hurt(state))
    for steps, after in islice(hurting, FIRST):
        with part(0.5):
            then = _line(after, deck, avoid)
        if then is not None and then.after.won:
            return Line(steps + then.steps, then.after)
    return got


def _line(state: State, deck: Deck, avoid: Refused) -> Line | None:
    crowd: Line | None = None
    if state.stack:
        return None
    for k, names in enumerate(at_hand(state, deck)):
        if k >= LOOKS:
            break
        spared: frozenset[str] = frozenset()
        with least(0.5, ENOUGH / 2):
            found = endless.find(state, names, avoid=avoid)
            if found is None and (there := (deck.outlets - names) & {t.card.name for t in state.me.battlefield}):        # what it sets off there belongs to it
                found, names, spared = endless.find(state, names | there, wanted=_hurts, avoid=avoid, spared=there), names | there, there
            if found is None and (first := _to_begin_with(state, names, deck)):
                found, names = endless.find(state, names | {first}, avoid=avoid, spared=spared, wanted=_hurts if spared else endless.any_), names | {first}
            if found is None:
                continue
            gives = dict(found.gives)
            if found.wins:
                return Line(found.start, found.after)
            got = _played_on(state, found, names, avoid, gives, deck, spared)
            if got is not None and got.after.won:
                return got
            if not _hurts(found) and (end := _ended(state, found, names, avoid, deck)) is not None:
                return end
            crowd = crowd or got
    return _fetched(state, deck, avoid) or crowd


def _fetched(state: State, deck: Deck, avoid: Refused) -> Line | None:
    """A loop put together by what dies first."""
    for names, by, lacks in islice(within_reach(state, deck), LOOKS):
        spared = deck.outlets & names
        with least(0.5, ENOUGH):
            found = endless.find(state, names | {by}, wanted=_hurts, avoid=avoid, spared=spared, wants=lacks)
            if found is None:
                continue
            got = Line(found.start, found.after) if found.wins else _played_on(state, found, names | {by}, avoid, dict(found.gives), deck, spared)
        if got is not None and got.after.won:
            return got
    return None


def _to_begin_with(state: State, names: frozenset[str], deck: Deck) -> str:
    """Something of ours to give up first, where a loop feeds itself only once it turns: a token or the cheapest creature, never a card of another loop."""
    dear = names.union(deck.outlets, *deck.loops)
    spare = [t for t in state.me.battlefield if t.card.is_creature and not t.commander and t.card.name not in dear]
    return min(spare, key=lambda t: (not t.token, t.card.value, t.card.name)).card.name if spare else ""


def _ended(state: State, e: endless.Endless, names: frozenset[str], avoid: Refused, deck: Deck) -> Line | None:
    """The loop with an outlet that lies there, or is in hand and can be paid with what the loop makes."""
    there = {t.card.name for t in state.me.battlefield}
    near = {t.card.name: t for t in (*state.me.command, *state.hand) if t.card.is_permanent and t.card.cost is not None}
    ours = sorted((deck.outlets - names) & (there | set(near)), key=lambda n: (n not in there, near[n].card.value if n in near else 0, n))
    for n in ours[:OUTLETS]:
        ways = (lambda: Line((), state),) if n in there else (lambda n=n: _put_down(state, near[n], names, avoid), lambda n=n: _paid_by(state, e, near[n], names, avoid))
        for way in ways:
            if (begun := way()) is None or (more := _with(begun.after, e, names | {n}, avoid, frozenset({n}))) is None:
                continue
            if more.wins:
                return Line(begun.steps + more.start, more.after)
            if (end := _played_on(begun.after, more, names | {n}, avoid, dict(more.gives), deck, frozenset({n}))) is not None and end.after.won:
                return Line(begun.steps + end.steps, end.after)
    return None


def _with(state: State, e: endless.Endless, names: frozenset[str], avoid: Refused, spared: frozenset[str]) -> endless.Endless | None:
    """The loop we know, now that the outlet lies there; if that hurts nobody as it is played, another one."""
    w = endless.wishes(state, names, avoid)
    for start in dict.fromkeys((e.start, ())):                    # it may have been begun to pay for the outlet
        before = _along(state, start, w)
        once = _along(before.after, e.turn, w) if before is not None else None
        more = _along(once.after, e.turn, w) if once is not None else None
        if before is None or once is None or more is None:
            continue
        steps = before.steps + once.steps + more.steps
        if more.after.won:
            return endless.Endless(steps, (), (), (), more.after, wins=True)
        known = endless.Endless(before.steps + once.steps, more.steps, *endless.gained(more.after, once.after), more.after)
        if _hurts(known) and endless.goes_on(known.after, known.turn, w, known.gives):
            return known
    return endless.find(state, names, wanted=_hurts, avoid=avoid, spared=spared)


def _along(state: State, turn: tuple[Action, ...], w: Wishes) -> Line | None:
    """The plays of the turn, each as soon as it can be made: what else has come on the stack resolves before it, and at the end."""
    steps: tuple[Action, ...] = ()
    for a in turn:
        while not state.over and not state.stopped:
            if a.kind is Kind.PASS and not state.stack:
                break
            done = endless.walked(state, (a,), w)
            if done is not None:
                steps, state = steps + done.steps, done.after
                break
            if not state.stack:
                return None
            steps, state = (*steps, PASS), apply(state, PASS)
    steps, state = _settled(steps, state)
    return None if state.stopped or state.lost else Line(steps, state)


def _hurts(e: endless.Endless) -> bool:
    return e.wins or bool({"damage", "mill"} & {k for k, _ in e.gives})


def _put_down(state: State, card: Thing, names: frozenset[str], avoid: Refused) -> Line | None:
    """Cast with what is there."""
    ways = [(a, apply(state, a)) for a in actions(state, replace(endless.wishes(state, names, avoid), only=frozenset({card.card.name}))) if a.kind is Kind.CAST]
    if not ways:
        return None
    a, after = max(ways, key=lambda x: (not x[1].stopped, mana_at_hand(x[1]), len(set(x[1].pool))))
    steps, after = _settled((a,), after)
    return None if after.stopped or after.over else Line(steps, after)


def _paid_by(state: State, e: endless.Endless, card: Thing, names: frozenset[str], avoid: Refused) -> Line | None:
    """Cast after turns of the loop that make its mana, and something to spare."""
    if "mana" not in dict(e.gives):
        return None
    steps, at, had, w = (*e.start, *e.turn), e.after, -1, endless.wishes(state, names, avoid)
    while (has := mana_at_hand(at)) < card.card.value + SPARE:
        if has <= had or (more := endless.walked(at, e.turn, w)) is None or more.after.over:
            return None
        had, steps, at = has, steps + more.steps, more.after
    steps, at = _settled(steps, at)
    cast = _put_down(at, card, names, avoid) if not at.stopped else None
    return Line(steps + cast.steps, cast.after) if cast is not None else None


def _played_on(state: State, e: endless.Endless, names: frozenset[str], avoid: Refused, gives: dict[str, int], deck: Deck,
               spared: frozenset[str] = frozenset()) -> Line | None:
    """The turn of the loop again until somebody has won, or there is mana for what wins, or creatures enough."""
    steps, at, turn, left = (*e.start, *e.turn), e.after, e.turn, len(state.others)
    w = endless.wishes(state, names, avoid)
    ends = bool({"damage", "mill"} & set(gives))
    rich = "mana" in gives
    if not ends and not rich and ("tokens" not in gives or _crowded(state)):
        return None
    if rich and not ends and mana_at_hand(state) >= RICH and (end := riches.finish(state, None, deck, avoid)) is not None and end.after.won:
        return end
    for _ in range(TURNS):
        if at.won:
            return Line(steps, at)
        if emptied(state, at):
            break
        if rich and not ends and mana_at_hand(at) >= RICH or not ends and not rich and _crowded(at):
            break
        more = endless.walked(at, turn, w)
        if ends and (more is None or _hurt(more.after) <= _hurt(at)):                     # whom it was aimed at is dead, or has no library left: the next one
            more, left = None, left - 1
            steps, at = _settled(steps, at)
            if at.won or emptied(state, at):
                break
            if left and (anew := endless.find(at, names, wanted=_hurts, avoid=avoid, spared=spared)) is not None:
                turn, more = anew.turn, Line((*anew.start, *anew.turn), anew.after)
        if more is None or more.after.lost:
            return None
        steps, at = steps + more.steps, more.after
    steps, at = _settled(steps, at)
    if rich and not ends:
        end = riches.finish(at, None, deck, avoid) if not at.stopped else None
        return Line(steps + end.steps, end.after) if end is not None and end.after.won else None
    if emptied(state, at) and not at.won and not at.stopped:
        return Line(steps, replace(at, won=True))
    return Line(steps, at) if at.won or not ends and not at.stopped else None


def _crowded(state: State) -> bool:
    return sum(t.token for t in state.me.battlefield) >= CROWD


def _hurt(state: State) -> int:
    return -sum(max(0, o.life) + o.library_size for o in state.others if not o.lost)


def _settled(steps: tuple[Action, ...], state: State) -> tuple[tuple[Action, ...], State]:
    while state.stack and not state.over and not state.stopped:
        steps, state = (*steps, PASS), apply(state, PASS)
    return steps, state


__all__ = ["at_hand", "line"]
