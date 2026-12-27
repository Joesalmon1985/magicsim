"""One card lies on top of the library: the best search that puts it there goes, and what pays for it is counted as gone.

Every further search shuffles that card away, so two searches that put their card on top are worth one (tr-r19 ia-seen-03 seat 0 rows 7
to 12: Enlightened Tutor for Wishclaw Talisman, then Lotus Petal and Vampiric Tutor for the better card). The better one may only be
payable with a mana source that is still in the hand.
"""

from __future__ import annotations

import re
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


PUT = "csi_put_on_top"
TOP = re.compile(r"search(?:es)? (?:your|their) library for (?:a|an|up to one) [^.]*cards?[^.]*,? (?:and )?(?:then )?shuffles?,? (?:and |then )*puts? (?:that|the|it)[^.]* on top", re.I)
SEARCHES = re.compile(r"\bsearch(?:es)? (?:your|their) library\b", re.I)


def puts(ctx: Any, name: str) -> str | None:
    """What a search that the card model does not list does with our library, by its text: "top" where the card found lies on it afterwards, "shuffles" for any other
    (F-055, tr-r24 gf-fresh-08 s3 row 14: Scheming Symmetry put Reanimate there, nobody noted it, and Polluted Delta shuffled it away). None: no search."""
    text = " | ".join(re.sub(r"<[^>]+>", "", str(r)) for r in ((ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}).get("rules") or ())
    return "top" if TOP.search(text) else "shuffles" if SEARCHES.search(text) else None


def shuffled_away(spec: Any, ctx: Any) -> list:
    """The general adviser cracks a fetch land to thin the deck, or searches again, with the card we put on top still there: it says so in its own level, so that a
    plan that needs that mana still has its way. The land can be cracked once the card is drawn."""
    from ..generalist.core import choice_key
    name, size = ctx.memory.__dict__.get(PUT) or ("", None)
    if ctx.kind != "priority" or not name or size is None or size != getattr(ctx.view.me, "library_size", None):
        return []                               # drawn, or milled
    return [spec.rec({"choice": choice_key(c)}, -20.0, f"{c.get('name')} would shuffle {name} away from the top of our library", csi_level=6)
            for c in ctx.choices or [] if c.get("action") in ("activate", "cast") and puts(ctx, str(c.get("name")))]


def best(pos: E.Table, worth: Any) -> tuple[float, str, tuple[str, ...]] | None:
    """(how far the win is after it, the search, the sources cast first) of the best search in hand that puts its card on top.
    ``worth(position after it, name)``: that distance."""
    out = []
    for n in sorted(set(pos.hand)):
        if E.role(pos.card(n)).kind == "top" and (got := paid(pos, n)) is not None:
            out.append((worth(got[0], n), len(got[1]), n, got[1]))
    return min(((d, n, first) for d, _, n, first in sorted(out)), key=lambda x: x[0], default=None)


__all__ = ["best", "paid", "puts", "shuffled_away"]
