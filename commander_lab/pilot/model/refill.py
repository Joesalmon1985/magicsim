"""New hands for all (Windfall, Time Spiral): what is given up, and how many cards come.

Which cards come nobody knows, but how many, what the rest of the spell does and whose library runs out are known: a turn goes on with
the mana that is left, and who has to draw more than there is has lost."""

from __future__ import annotations

from collections import Counter as Bag
from collections.abc import Callable

from ..cards import vocabulary as v
from .move import hand_gone, move
from .state import State, replace


def given_up(state: State, e: v.NewHands, count: Callable[[object], int]) -> tuple[State, int]:
    """The hands go, and how many cards are drawn for them."""
    ours = len(state.hand) + state.drawn
    all_do = e.who == v.EACH and not e.may
    n = max([ours, *(o.hand_size for o in state.others if not o.lost and all_do)]) if e.n == "most" else max(0, count(e.n))
    if all_do:
        state = replace(state, others=tuple(replace(o, hand_size=0, known_hand=(), library_size=o.library_size + o.hand_size + len(o.graveyard), graveyard=())
                                            if e.shuffle else replace(o, hand_size=0, known_hand=()) for o in state.others))
    if not e.shuffle:
        return hand_gone(move(state, tuple(t.ref for t in state.hand), "graveyard")), n
    gone = [t.card.name for t in (*state.hand, *state.me.graveyard) if not t.token]
    left = Bag(dict(state.more))
    for name in gone:
        if name in state.unseen:
            left[name] += 1
        state = replace(state, unseen=state.unseen | {name})
    return replace(state, hand=(), top=(), drawn=0, milled=0, guessed=False, more=tuple(sorted((k, c) for k, c in left.items() if c)),
                   me=replace(state.me, graveyard=(), library_size=state.me.library_size + len(gone) + state.drawn + state.milled)), n


def held_back(state: State) -> bool:
    """A permanent of ours keeps opponents from drawing more than a card: none of them draws an empty library then, as far as we know."""
    return any(isinstance(s, v.Forbid) and s.action == v.DRAW_CARDS and s.who == v.OPPONENTS and who == state.me.name for s, who in state.statics)


__all__ = ["given_up", "held_back"]
