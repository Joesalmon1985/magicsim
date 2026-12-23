"""How soon the cards we can name win: the turns after the next one (Blue Farm).

``Valuer.p_next`` looks one turn ahead, so on the first turns every tutor target reads zero and the count of route pieces
decides: Thassa's Oracle, whatever the hand (tr-r10b fresh-08 and seen-12, tr-r11 fresh-05 and seen-08). ``far`` plays our
next one or two turns with the cards we know (hand, a card put on top; an unknown draw is a blank), over every sensible
development in them, and asks the win search for the turn after. Necropotence counts by what its cards win
(model.dig_probability). The results are lower bounds: nothing here knows a draw.

The work is counted in nodes. A comparison that runs out of them is no comparison: ``Far.fair`` turns false, and the caller
leaves the far turns out for every candidate alike."""
from __future__ import annotations

from typing import Any

from .bf_board import fodder
from .bf_model import actions, apply
from .knowledge import knowledge
from .model import AState, BREACH, CONSULT, FREEZE, LED, ORACLE, PACT, STATION, discards, next_turn, pending, pile_in

NECRO = "Necropotence"
# what a development turn may fetch: the pieces, the draw engines and the mana that casts them
TARGETS = frozenset({ORACLE, CONSULT, PACT, BREACH, LED, FREEZE, STATION, NECRO, "Ad Nauseam", "Lotus Petal", "Dark Ritual",
                     "Mana Vault", "Sol Ring"})
DEVELOP = frozenset({"rock", "mox_opal", "mox_chrome", "mox_diamond", "station", "necro", "tutor"})
RITUALS = frozenset({"ritual", "ritual_cabal", "ritual_culling"})
ENDS, ENDS_LATER = 40, 16       # positions a development turn may end in
LATER = 3                       # of them, how many are played a turn further
SEARCH = 200                    # nodes of one win search
BUDGET = 24000                  # nodes of one decision
WEIGHT = (0.6, 0.35)            # a win in two turns, in three, against one next turn


class Far:
    def __init__(self, V: Any, budget: int = BUDGET):
        self.V, self.left, self.fair, self.memo = V, budget, True, {}

    def _win(self, s: AState) -> float:
        from .planner import search_win
        k = (s.key(), s.library_size, pending(s))
        if k not in self.memo:
            if self.left <= 0:
                self.fair = False
                return 0.0
            r = search_win(s, self.V.catalogue, self.V.p, SEARCH, sure=True)
            self.left -= r.nodes
            self.memo[k] = 1.0 - r.risk if r.won else 0.0
        return self.memo[k]

    def ends(self, s: AState, limit: int) -> list[AState]:
        """The positions our turn can end in, breadth first: lands, permanent mana, Grinding Station, Necropotence with the
        rituals that pay for it, tutors."""
        cat = self.V.catalogue
        seen, out, queue = {s.key()}, [s], [s]
        while queue and len(out) < limit:
            cur = queue.pop(0)
            for a in actions(cur, cat, TARGETS):
                k = knowledge(a.card)
                fx = k.fx if k is not None else ""
                if a.kind == "cast" and (pile_in(a) is not None or not (fx in DEVELOP or fx in RITUALS and NECRO in cur.hand)) \
                        or a.kind not in ("land", "fetch", "cast"):
                    continue
                if cur.top and (a.kind == "fetch" or fx in ("tutor", "fetch")):
                    continue                    # it would shuffle away the card on top
                nxt = apply(cur, a, cat)
                self.left -= 1
                if nxt is None or nxt.won or nxt.key() in seen:
                    continue
                seen.add(nxt.key())
                out.append(nxt)
                queue.append(nxt)
                if len(out) >= limit:
                    break
            for nxt in fodder(cur, cat):
                if nxt.key() not in seen and len(out) < limit:
                    seen.add(nxt.key())
                    out.append(nxt)
                    queue.append(nxt)
        return out

    def chance(self, end: AState) -> float:
        """A win on the turn after `end`."""
        p = self._win(next_turn(end))
        if NECRO in end.battlefield:
            p = max(p, (self.V._dig(end) or 0.0) * (1.0 - end.risk))
        return p

    def turns(self, s: AState) -> tuple[float, float]:
        """(the chance to win in two turns, in three) from `s`, the end of this one."""
        first = self.ends(next_turn(s), ENDS)
        two = max(map(self.chance, first))
        three = 0.0
        if two < 0.5:
            first.sort(key=lambda e: -self.V.progress(e))
            for e in first[:LATER]:
                three = max([three, *map(self.chance, self.ends(next_turn(e), ENDS_LATER))])
        return two, three

    def worth(self, s: AState, p_next: float) -> float:
        """What the turns after the next add to the value of `s`, in the units of a win next turn."""
        if pending(s):
            # the random discard comes first: the mean over what it may take
            return sum(q * self.worth(x, self.V.p_next(self.V._end_of_turn(x))[0]) for q, x in discards(s))
        s = self.V._end_of_turn(s)
        two, three = self.turns(s)
        return self.V.p.win_next * (WEIGHT[0] * max(0.0, two - p_next) + WEIGHT[1] * max(0.0, three - max(two, p_next)))

    def opening(self, s: AState) -> float:
        """The same worth for a hand before our first turn: a win on it, or on the two after, with what may be cast at instant
        speed before it (a tutor to the top from Gemstone Caverns)."""
        before = [s] + [e for e in self.ends(s, ENDS_LATER) if e is not s]
        first = max(self._win(next_turn(e)) for e in before)
        if first >= 0.5:
            return self.V.p.win_next * first
        before.sort(key=lambda e: -self.V.progress(e))
        return self.V.p.win_next * first + max(self.worth(e, first) for e in before[:LATER])


__all__ = ["Far"]
