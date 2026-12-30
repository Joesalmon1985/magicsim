"""What an engine needs to win this very turn: mana made before something untaps its source, haste, and cards that pay for the next search."""

from __future__ import annotations

from collections.abc import Iterable, Iterator

from ..cards import find
from ..cards import vocabulary as v
from ..decks.recipe import Recipe
from ..model.actions import Wishes
from ..model.legal import plays
from ..model.mana import sources
from ..model.mana import abilities_of
from ..model.rules import matches
from ..model.state import Action, Kind, Payment, Pick, State, Thing, replace
from . import facts

COLOURS = 2                                           # of a source that makes any: those that are scarcest without it


def floats(state: State, w: Wishes) -> Iterator[Action]:
    """The sources that a play of ours could untap now if they were tapped, the best first: what is tapped already needs none of this."""
    seen: set[str] = set()
    for t, e in _untaps(state, w):
        fit = [b for b in state.me.battlefield if b.id != t.id and matches(e.what, b.card, thing=b)]
        n = e.count if isinstance(e.count, int) else 1
        if e.each or sum(b.tapped and facts.makes(b.card) > 0 for b in fit) >= n:
            continue
        ids = {b.id for b in fit if not b.tapped and b.ref not in w.avoid} - seen
        able = sorted((s for s in sources(state) if s.ref.id in ids and s.partner is None and not s.cost.value), key=lambda s: -s.most)
        for s in able[:n]:
            seen.add(s.ref.id)
            key = abilities_of(state, state.thing(s.ref.id))[s.index].key                                # type: ignore[arg-type]
            others = "".join(m for o in sources(state) if o.ref.id != s.ref.id for m in o.makes) + state.pool
            for made in sorted(s.makes, key=lambda m: min((others.count(c) for c in m), default=0))[:COLOURS]:
                yield Action(Kind.MANA, s.ref, key, payment=Payment(life=s.life), picks=(Pick("colour", word=made),))


def _untaps(state: State, w: Wishes) -> Iterable[tuple[Thing, v.Untap]]:
    """Every untap that a play open to us now brings at once: of an ability, a spell, or a permanent as it enters."""
    for t in (*state.me.battlefield, *state.hand, *state.me.command):
        if w.only is not None and t.card.name not in w.only or t.ref in w.avoid or not facts.untaps(t.card):
            continue
        for kind, how in plays(state, t):
            if kind is Kind.ACTIVATE:
                found = facts.words(how.effects)                                                         # type: ignore[union-attr]
            elif kind is Kind.CAST:
                found = (*facts.spell_words(t.card), *(e for x in t.card.triggers if x.when == v.ENTERS for e in facts.words(x.effects)))
            else:
                continue
            yield from ((t, e) for e in found if isinstance(e, v.Untap) and e.what.name != v.SELF)


def in_haste(state: State, r: Recipe) -> Recipe:
    """The same engine for this very turn: a creature that must tap and is not ready yet makes what gives haste one of the pieces."""
    if any(facts.hastens(t.card) for t in state.me.battlefield) or not r.loop:
        return r
    ready = {t.card.name for t in state.me.battlefield if not t.sick}
    late = any(not ready & set(g) and all((c := find(n)).is_creature and facts.taps(c) for n in g) for g in r.pieces)
    ours = [t.card for t in (*state.hand, *state.me.battlefield, *state.me.command)]
    quick = tuple(sorted({c.name for c in ours if facts.hastens(c)} | {n for n in state.unseen if facts.hastens(find(n)) and any(facts.finds(c, n) for c in ours)}))
    return replace(r, pieces=(quick, *r.pieces)) if late and quick and not any(set(quick) & set(g) for g in r.pieces) else r


def pays_its_way(state: State, r: Recipe) -> frozenset[str]:
    """What a permanent of ours that searches again and again can put into play and that pays for the next search at once: it makes mana as
    it comes, or untaps what did."""
    again = [t.card for t in (*state.me.battlefield, *state.me.command) if facts.searches_on(t.card)]
    pieces = {n for g in r.pieces for n in g}
    return frozenset(n for n in state.unseen - pieces if again and facts.ready_at_once(find(n)) and any(facts.finds(c, n) for c in again))


__all__ = ["floats", "in_haste", "pays_its_way"]
