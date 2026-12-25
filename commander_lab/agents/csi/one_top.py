"""One card lies on top of the library: the best search that puts it there goes, and what pays for it is counted as gone.

Every further search shuffles that card away, so two searches that put their card on top are worth one (tr-r19 ia-seen-03 seat 0 rows 7
to 12: Enlightened Tutor for Wishclaw Talisman, then Lotus Petal and Vampiric Tutor for the better card). The better one may only be
payable with a mana source that is still in the hand.
"""

from __future__ import annotations

from typing import Any

from . import win_enters as E

DEEP = 2                # mana sources cast before the search
PARTS = ("raise", "raise_top", "exiler", "diamond", "copy", "outlet", "bury", "tutor", "top", "pile", "tokens")
NEARER = 0.4            # hashaton_dev's step: less than a colour is no difference


def paid(pos: E.Table, name: str) -> tuple[E.Table, tuple[str, ...]] | None:
    """The position once ``name`` is cast, with the sources of mana that were cast for it; None when this turn cannot pay for it."""
    rows = [(pos, ())]
    keep = {n for n in pos.hand if n == name or E.role(pos.card(n)).enters or E.role(pos.card(n)).kind in PARTS}
    colours = {c for p in E.R.parse(E.W.cost_of(pos, name)).pips for c in p} or {"U"}
    for deep in range(DEEP + 1):
        for q, before in rows:
            for _step, after in E._cast(q, name)[:1]:
                return after, before
        if deep < DEEP:
            rows = [(q, (*before, st.name)) for p, before in rows for st, q in E._mana_moves(p, keep, bool(p.main and not p.stack), colours) if st.kind == "cast"]
    return None


def best(pos: E.Table, worth: Any) -> tuple[float, str, tuple[str, ...]] | None:
    """(how far the win is after it, the search, the sources cast first) of the best search in hand that puts its card on top.
    ``worth(position after it, name)``: that distance."""
    out = []
    for n in sorted(set(pos.hand)):
        if E.role(pos.card(n)).kind == "top" and (got := paid(pos, n)) is not None:
            out.append((worth(got[0], n), len(got[1]), n, got[1]))
    return min(((d, n, first) for d, _, n, first in sorted(out)), key=lambda x: x[0], default=None)


__all__ = ["best", "paid"]
