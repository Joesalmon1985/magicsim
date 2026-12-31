"""Combinations without a recipe: when all the cards of one are at hand, the loop is looked for on the board as it is (endless.py), and
played as often as it takes. Which combinations are worth the look is known from the model's own proof of them (decks/made.py). A loop that
ends nothing by itself is given an outlet: a card of the deck that hurts for what the loop does (decks/outlets.py), played with its mana."""

from __future__ import annotations

from collections.abc import Iterator

from ..budget import part
from ..decks.recipe import Deck
from ..model.actions import Refused, actions
from ..model.apply import apply
from ..model.state import Action, Kind, PASS, State, Thing, replace
from . import endless, riches
from .search import Line, mana_at_hand

TURNS = 130                                           # of one loop: three players of forty, one life each time
RICH = 30                                             # mana that pays for the dearest use of it
CROWD = 20                                            # creatures that end a game when they attack
OUTLETS = 3                                           # tried with one loop
SPARE = 6                                             # mana left when the outlet is paid: the loop has to go on
LOOKS = 2                                             # combinations looked at in one decision


def at_hand(state: State, deck: Deck) -> Iterator[frozenset[str]]:
    here = {t.card.name for z in (state.hand, state.me.battlefield, state.me.graveyard, state.me.command, state.lent_cards) for t in z}
    return (names for names in deck.loops if names <= here)


def line(state: State, deck: Deck, avoid: Refused = frozenset()) -> Line | None:
    """What wins now by such a loop; else what fills the board with creatures by it."""
    crowd: Line | None = None
    if state.stack:
        return None
    for k, names in enumerate(at_hand(state, deck)):
        if k >= LOOKS:
            break
        with part(0.5):
            found = endless.find(state, names, avoid=avoid)
            if found is None:
                continue
            gives = dict(found.gives)
            if found.wins:
                return Line(found.start, found.after)
            got = _played_on(state, found, names, avoid, gives, deck)
            if got is not None and got.after.won:
                return got
            if not _hurts(found) and (end := _ended(state, found, names, avoid, deck)) is not None:
                return end
            crowd = crowd or got
    return crowd


def _ended(state: State, e: endless.Endless, names: frozenset[str], avoid: Refused, deck: Deck) -> Line | None:
    """The loop with an outlet that lies there, or is in hand and can be paid with what the loop makes."""
    there = {t.card.name for t in state.me.battlefield}
    near = {t.card.name: t for t in (*state.me.command, *state.hand) if t.card.is_permanent and t.card.cost is not None}
    ours = sorted((deck.outlets - names) & (there | set(near)), key=lambda n: (n not in there, near[n].card.value if n in near else 0, n))
    for n in ours[:OUTLETS]:
        begun = Line((), state) if n in there else _put_down(state, e, near[n], names, avoid)
        if begun is None:
            continue
        more = endless.find(begun.after, names | {n}, wanted=_hurts, avoid=avoid)
        if more is None:
            continue
        if more.wins:
            return Line(begun.steps + more.start, more.after)
        if (end := _played_on(begun.after, more, names | {n}, avoid, dict(more.gives), deck)) is not None and end.after.won:
            return Line(begun.steps + end.steps, end.after)
    return None


def _hurts(e: endless.Endless) -> bool:
    return e.wins or bool({"damage", "mill"} & {k for k, _ in e.gives})


def _put_down(state: State, e: endless.Endless, card: Thing, names: frozenset[str], avoid: Refused) -> Line | None:
    """Cast at once if the pool pays for it with something to spare, else after enough turns of the loop."""
    steps: tuple[Action, ...] = ()
    at, w = state, endless.wishes(state, names, avoid)
    if "mana" in dict(e.gives):
        steps, at = (*e.start, *e.turn), e.after
        had = -1
        while (has := mana_at_hand(at)) < card.card.value + SPARE:
            if has <= had or (more := endless.walked(at, e.turn, w)) is None or more.after.over:
                return None
            had, steps, at = has, steps + more.steps, more.after
        steps, at = _settled(steps, at)
    ways = [(a, apply(at, a)) for a in actions(at, replace(w, only=frozenset({card.card.name}))) if a.kind is Kind.CAST]
    if not ways:
        return None
    a, after = max(ways, key=lambda x: (not x[1].stopped, mana_at_hand(x[1]), len(set(x[1].pool))))
    steps, after = _settled((*steps, a), after)
    return None if after.stopped or after.over else Line(steps, after)


def _played_on(state: State, e: endless.Endless, names: frozenset[str], avoid: Refused, gives: dict[str, int], deck: Deck) -> Line | None:
    """The turn of the loop again until somebody has won, or there is mana for what wins, or creatures enough."""
    steps, at, turn, alive = (*e.start, *e.turn), e.after, e.turn, _alive(state)
    w = endless.wishes(state, names, avoid)
    ends = bool({"damage", "mill"} & set(gives))
    rich = "mana" in gives
    if not ends and not rich and "tokens" not in gives:
        return None
    for _ in range(TURNS):
        if at.won:
            return Line(steps, at)
        if rich and not ends and mana_at_hand(at) >= RICH or not ends and not rich and sum(t.token for t in at.me.battlefield) >= CROWD:
            break
        more = endless.walked(at, turn, w)
        if more is None and ends:
            steps, at = _settled(steps, at)
            if at.won:
                break
            if alive > (alive := _alive(at)) and (anew := endless.find(at, names, wanted=_hurts, avoid=avoid)) is not None:      # who it was aimed at is dead: the next one
                turn, more = anew.turn, Line((*anew.start, *anew.turn), anew.after)
        if more is None or more.after.lost:
            return None
        steps, at = steps + more.steps, more.after
    steps, at = _settled(steps, at)
    if rich and not ends:
        end = riches.finish(at, None, deck, avoid) if not at.stopped else None
        return Line(steps + end.steps, end.after) if end is not None and end.after.won else None
    return Line(steps, at) if at.won or not ends and not at.stopped else None


def _alive(state: State) -> int:
    return sum(o.life > 0 and not o.lost for o in state.others)


def _settled(steps: tuple[Action, ...], state: State) -> tuple[tuple[Action, ...], State]:
    while state.stack and not state.over and not state.stopped:
        steps, state = (*steps, PASS), apply(state, PASS)
    return steps, state


__all__ = ["at_hand", "line"]
