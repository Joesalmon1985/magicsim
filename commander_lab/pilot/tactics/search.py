"""One search over our own actions, for every deck and aim. Best first, a table of visited positions, a limit of plays tried."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import count

from ..cards import find
from ..cards.card import FREE
from ..cards.vocabulary import DiscardCost
from ..model.actions import Wishes, actions
from ..model.apply import apply
from ..model.mana import outside, sources
from ..model.rules import castable
from ..model.state import Action, Kind, PASS, State, replace


@dataclass(frozen=True)
class Goal:
    done: Callable[[State], bool]
    left: Callable[[State], float]                    # how far it still is, 0 when there; orders the search
    wishes: Wishes
    pieces: tuple[tuple[str, ...], ...] = ()          # one of each group is still to be paid for: what pays one leaves the others payable


@dataclass(frozen=True)
class Line:
    steps: tuple[Action, ...]
    after: State


def successors(state: State, w: Wishes, pieces: tuple[tuple[str, ...], ...] = ()) -> Iterable[Action]:
    """With our own play on the stack we let it resolve, break what must be used before it does, or answer it ourselves with a piece that
    can be played now, and the mana that is only there now: what it waits for may be just that."""
    if not state.stack:
        return _sparing(state, w, pieces)
    out = [PASS]
    for t, a, s in outside(state):
        if any(isinstance(c, DiscardCost) and c.what == "hand" for c in a.extra):
            out += [m for m in actions(state, w) if m.kind is Kind.MANA and m.source == t.ref]
            break
    now = {t.card.name for t in (*state.hand, *state.me.graveyard) if any(t.card.name in g for g in pieces) and (t.card.instant_speed or castable(state, t))}
    if now and state.stack[0].mine:
        burnt = {t.card.name for t, _, _ in outside(state)}
        only = now | burnt if w.only is None else (now | burnt) & w.only
        out += [a for a in actions(state, replace(w, only=only)) if a.kind is not Kind.PASS and a not in out]
    return out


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


NODES = 400                                           # positions one search looks at, at most
TRIES = 600                                           # and plays it tries: they are what costs time


def search(start: State, goal: Goal, *, nodes: int = NODES, tries: int = TRIES, lines: int = 6) -> list[Line]:
    """Ways to reach the goal, the first found first."""
    n = count()
    todo: list[tuple[float, int, State, tuple[Action, ...]]] = [(0.0, next(n), start, ())]
    seen: set[tuple] = set()
    far: dict[tuple, float] = {}                                  # how far each position is, measured once
    soonest: dict[tuple, int] = {}                                # in how many plays it waits already: a longer way there is never looked at
    found: list[Line] = []
    while todo and nodes > 0 and tries > 0 and len(found) < lines:
        _, _, state, steps = heappop(todo)
        if state.key in seen:
            continue
        seen.add(state.key)
        nodes -= 1
        for a in successors(state, goal.wishes, goal.pieces):
            tries -= 1
            after = _after(state, a)
            if goal.done(after):
                found.append(Line((*steps, a), after))
            elif not after.over and after.key not in seen:
                played, key = len(steps) + 1, after.key
                if soonest.get(key, played + 1) <= played:
                    continue
                soonest[key] = played
                if key not in far:
                    far[key] = goal.left(after)
                heappush(todo, (far[key] + 0.15 * played, next(n), after, (*steps, a)))
    return found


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
            best[s.ref.id] = max(best.get(s.ref.id, 0), max(map(len, s.makes)) - s.cost.value)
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


__all__ = ["NODES", "TRIES", "Goal", "Line", "colours_at_hand", "mana_at_hand", "search", "successors"]
