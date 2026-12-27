"""The one card a loop still lacks, brought to hand first: found by a tutor in hand, or returned from our graveyard by the ability of one.

``win_loops`` puts an engine together from play, hand, the command zone and the legend search, and gives up where none of them holds a part. A tutor
(Sisay in exile, Demonic Tutor for Mount Doom) or Colossal Skyturtle's channel (Mount Doom or Derevi in the graveyard) is the step before: the
card comes to hand, and the win is proved from there with the mana that is left. Read from rules text; the search itself is not changed.
"""
from __future__ import annotations

from typing import Any, Callable, Iterable

from . import modules as M
from . import win_loops
from . import win_search as W

BOARDS = 4                      # boards the win is asked of
PARTS = ("outlet", "blinker", "untapper")


def lacks(pos: Any) -> set:
    """The parts of a blink engine and its kill that neither play, hand, the command zone nor the legend search has for us."""
    out = set()
    cards = [p.card for p in pos.bf] + [pos.card(n) for n in {*pos.hand, *pos.command}]
    have = set().union(*map(win_loops.roles, cards)) if cards else set()
    for role in PARTS:
        if role not in have and win_loops.Sim(pos, True).find(role) is None:
            out.add(role)
    return out


def first(pos: Any, prove: Callable[[Any], Any], banned: Iterable[tuple] = ()) -> tuple[list, Any] | None:
    """(the step that brings the card, the win ``prove`` finds with it in hand), or None."""
    if not pos.main or not pos.loops:
        return None
    channels = [(n, m) for n in sorted(set(pos.hand)) if pos.gy for m in [W.from_hand(pos.card(n))] if m is not None]
    tutors = [(n, t) for n in sorted(set(pos.hand)) if not pos.hate.no_search for t in M.tutors(pos.card(n))
              if t.mode == "spell" and t.dest == "hand" and not t.give and not t.difference and t.mv != "X"]
    if not channels and not tutors:
        return None
    lack, banned, boards = lacks(pos), set(banned), []
    if not lack:
        return None
    for n, m in channels:
        for x in sorted(c for c in pos.gy if win_loops.roles(pos.card(c)) & lack):
            for p in W.pays(pos, m[1], ability=True, keeps=("", "{G}{W}{U}"))[:2]:
                q = pos.copy()
                q.paid(p)
                q.drop(n)
                q.hand, q.gy = q.hand + (x,), (q.gy | {n}) - {x}
                boards.append((W.Step("transmute", n, cost=m[1], picks=(x,), pay=p, text=m[2]), q))
    for n, t in tutors:
        for x in sorted(c for c in pos.lib if win_loops.roles(pos.card(c)) & lack and t.finds(pos.card(c))) if W.castable_now(pos, n) else ():
            for st, q in W._cast(pos, n)[:2]:
                st.picks = (x,)
                q.gy, q.lib, q.lib_size, q.hand = q.gy | {n}, q.lib - {x}, max(0, q.lib_size - 1), q.hand + (x,)
                boards.append((st, q))
    for st, q in boards[:BOARDS]:
        q.items, q._src = win_loops.track(q.items, q.pool), None
        if st.key not in banned and not lacks(q) and (got := prove(q)) is not None:
            return [st], got
    return None


__all__ = ["first", "lacks"]
