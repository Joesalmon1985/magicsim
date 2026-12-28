"""Where chance decides: the one way to say it, for whatever word of a card brings it about.

The model follows one branch: that it goes as the plan wants it. ``State.chance`` is how likely that is, all such moments so far
multiplied, and ``State.luck`` says what they were. A position with luck in it is never certain; ``tactics/proof.py`` sees to that.

Two kinds. Where a card lies in the library, or whether it is there at all: every order is as likely as every other. And which card
of our hand was given up at random: that is not decided at once, for only the plan knows which cards it needs. The hand keeps them
all as a ``Lot``, and each one that is used takes the chance that it was not the one."""

from __future__ import annotations

from .state import Lot, State, replace

GIVEN_UP = "which card is discarded at random"
MAYBE_DRAWN = "whether it is among the cards just drawn"
HOW_MANY = "how many cards are left in the library"
DEPTH = "how deep the wanted card lies"
MILLED = "whether it was among the cards milled"


def happens(state: State, p: float, why: str) -> State:
    """The branch in which it comes as wanted. Certain: nothing to say. Impossible: the model stops."""
    if p >= 1:
        return state
    if p <= 0:
        return replace(state, chance=0.0, stopped=why)
    return guess(replace(state, chance=state.chance * p), why)


def guess(state: State, why: str) -> State:
    """An average was put in place of what we cannot know."""
    return state if why in state.luck else replace(state, luck=(*state.luck, why))


# ---- the library -------------------------------------------------------------------------------------------------
def hidden(state: State) -> int:
    """Cards of ours without a name that we know of: in the library, drawn, or in the graveyard."""
    return state.me.library_size + state.drawn + max(0, state.milled - state.given_up)


def in_library(state: State, name: str) -> float:
    """That this card we have not seen is in the library, and not drawn, milled or face down somewhere."""
    if name not in state.unseen:
        return 0.0
    if name in state.top:
        return 1.0
    known = len(state.top)
    return max(0, state.me.library_size - known) / max(1, max(hidden(state), len(state.unseen)) - known)


def below(state: State, name: str, depth: int) -> float:
    """That it is in the library and not among the first ``depth`` cards."""
    if name in state.top:
        return float(state.top.index(name) >= depth)
    unknown = state.me.library_size - len(state.top)
    return in_library(state, name) * max(0, state.me.library_size - max(depth, len(state.top))) / max(1, unknown)


def within(state: State, name: str, depth: int) -> float:
    """That it is among the first ``depth`` cards."""
    return in_library(state, name) - below(state, name, depth)


def at_least(state: State, n: int) -> float:
    """That so many cards are left. After a dig for one card any number up to ``library_size`` is as likely as another, and still is
    when ``n`` more have been drawn."""
    size = state.me.library_size
    return max(0, size + 1 - n) / (size + 1) if state.unsure else float(n <= size)


# ---- our hand ----------------------------------------------------------------------------------------------------
def at_random(state: State, n: int) -> State:
    """So many cards of the hand are given up at random, fewer than it holds."""
    return replace(state, lots=(*state.lots, Lot(frozenset(t.id for t in state.hand), state.held, n)))


def used(state: State, ids: set[str]) -> State:
    """These leave the hand as we want it: none of them was given up at random before."""
    if not any(ids & lot.ids for lot in state.lots):
        return state
    left = []
    for lot in state.lots:
        for id in ids & lot.ids:
            state = happens(state, lot.stays(id), GIVEN_UP)
            lot = replace(lot, ids=lot.ids - {id}, size=lot.size - 1)
        left.append(lot)
    return replace(state, lots=tuple(left))


def spared(state: State, id: str) -> State:
    """It leaves the hand, or the graveyard if it was given up: that it was there says nothing about the others."""
    return replace(state, lots=tuple(replace(lot, ids=lot.ids - {id}) for lot in state.lots))


def all_goes(state: State) -> State:
    """The whole hand goes to the graveyard: then it no longer matters which of it lies there already."""
    return replace(state, lots=(), milled=max(0, state.milled - state.given_up)) if state.lots else state


__all__ = ["all_goes", "at_least", "at_random", "below", "guess", "happens", "hidden", "in_library", "spared", "used", "within"]
