"""Going round and round: the same answer, the same offer taken, again and again in one turn, and nothing comes of it. The plans have their
own loops, which end in a win; this is for all that no plan asked for."""

from __future__ import annotations

from collections import Counter

from ..model.state import Ref, State

FULL = 15                                             # cards in hand with which more of the same is no gain
OFTEN = 12                                            # times an offer is taken in a turn with a hand so full
MOST = 40                                             # and with any hand
IN_VAIN = 3                                           # times one card of ours is used against things of one name in a turn
DRAWS = 4                                             # times we refuse to call a game drawn before we give in: a loop that nobody can end is a draw


class Rounds:
    def __init__(self) -> None:
        self.now: object = None
        self.taken: Counter[str] = Counter()
        self.used: Counter[tuple[str, Ref]] = Counter()
        self.asked = 0

    def _turn(self, state: State) -> None:
        if state.turn != self.now:
            self.now, self.asked = state.turn, 0
            self.taken.clear()
            self.used.clear()

    def agreed(self, state: State, yes: bool) -> None:
        self._turn(state)
        if yes and state.stack and state.stack[0].mine and not state.stack[0].is_spell:
            self.taken[state.stack[0].card.name] += 1

    def enough(self, state: State) -> bool:
        """An offer of the ability of ours on top, taken so often this turn that it is no gain any more: declining is what ends such a loop."""
        self._turn(state)
        top = state.stack[0] if state.stack else None
        if top is None or not top.mine or top.is_spell:
            return False
        n = self.taken[top.card.name]
        return n >= MOST or n >= OFTEN and len(state.hand) >= FULL or n > 0 and self.asked > 0

    def drawn(self, state: State) -> bool:
        """The engine asks whether the game is a draw, because the same thing resolves for ever."""
        self._turn(state)
        self.asked += 1
        return self.asked > DRAWS

    def answered(self, state: State, source: Ref) -> None:
        self._turn(state)
        if state.stack:
            self.used[state.stack[0].card.name, source] += 1

    def in_vain(self, state: State) -> frozenset[Ref]:
        self._turn(state)
        return frozenset(r for (name, r), n in self.used.items() if state.stack and name == state.stack[0].card.name and n >= IN_VAIN)


__all__ = ["Rounds"]
