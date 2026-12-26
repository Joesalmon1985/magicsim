"""The cards an opponent has searched for and we split (Intuition: one to the hand, the rest to the graveyard; Gifts Ungiven: two to the
graveyard, the rest to the hand): the split after which its caster is furthest from winning, by the clock with those cards known in the hand and
the graveyard. A graveyard is no place out of reach: what is cast from there, or brings a card back, counts.
"""

from __future__ import annotations

import re
from dataclasses import replace
from itertools import combinations
from types import SimpleNamespace
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from ..specialist import _name, _ours_item
from . import clock, tonight
from .answers import DISRUPT
from .lines import clean
from .open_hand import is_pile
from .resolve import NUMBERS
from .seen import Shown

SPLIT = re.compile(r"opponent chooses (\w+)(?: of (?:them|those cards))?\. put (?:that card|those cards|the chosen cards?) into your (hand|graveyard) and the rest into your (?:hand|graveyard)")


class Piles:
    def pile(self, ctx: Any) -> tuple[Any, str, int, str, tuple[str, ...]] | None:
        """(the opponent, the spell, how many cards we choose, where those go, those we have chosen) while a pile of theirs is what we are asked
        about: the spell is what resolves, and the cards lie neither in the open nor in our hand."""
        v = ctx.view
        top = next((it for it in reversed(v.stack or []) if not it.get("ability_text")), None)
        if ctx.kind != "target" or top is None or _ours_item(ctx, top) or not is_pile(str(top.get("name")), ctx.catalogue):
            return None
        opp = next((o for o in v.opponents if o.name == (top.get("controller") or top.get("owner"))), None)
        m = SPLIT.search(" ".join(clean(tuple(str(r) for r in (ctx.catalogue.get(str(top.get("name"))) or {}).get("rules") or ()))))
        there = {str(h.id) for h in v.hand} | {str(p.id) for s in (v.me, *v.opponents) for p in s.battlefield} | {
            str(g.get("id")) for s in (v.me, *v.opponents) for g in s.graveyard or [] if isinstance(g, dict)}
        if opp is None or m is None or not ctx.choices or any(not _name(c) or str(choice_key(c)) in there for c in ctx.choices):
            return None
        self.look(ctx)
        pile = self.ledger.open.pile
        left = {str(choice_key(c)) for c in ctx.choices}
        done = tuple(sorted(n for i, n in pile[2].items() if i not in left)) if pile is not None and pile[:2] == (opp.name, str(top.get("name"))) else ()
        return opp, str(top.get("name")), NUMBERS.get(m.group(1), 1), m.group(2), done

    def opp_choice(self, ctx: Context) -> list[Recommendation]:
        """The split after which its caster is furthest from winning; among equals the least dangerous cards go to the hand (Joe's human pod game 2,
        17 Dec: Sisay handed over Voice of Victory, which then shielded the Oracle win). F-257, tr-r22 ia-seen-02 Kinnan row 111: Sevinne's
        Reclamation, given for being the least of three, brought back the other two."""
        got = self.pile(ctx) if not self.player.goldfish else None
        if got is None:
            return []
        opp, spell, many, where, done = got
        by = {str(choice_key(c)): _name(c) for c in ctx.choices}
        need, best = many - len(done), None
        if not 0 < need < len(by):
            return []
        for some in combinations(sorted(by, key=lambda i: (by[i], i)), need):
            ours, rest = (*done, *(by[i] for i in some)), tuple(by[i] for i in by if i not in some)
            hand, yard = (ours, rest) if where == "hand" else (rest, ours)
            then = self.split(ctx, opp, hand, yard)
            key = (round(then.pressure, 2), sum(self.danger(n) for n in hand), some)
            if best is None or key < best[0]:
                best = (key, some[0], hand, yard, then)
        _key, first, hand, yard, then = best
        return [self.rec({"choice": first}, 650.0, f"{opp.name}'s {spell}: {', '.join(sorted(hand))} to the hand, {', '.join(sorted(yard))} to the graveyard leaves it "
                         f"{max(then.turns, 0.0):.1f} turns from winning (pressure {then.pressure:.2f})", purpose=DISRUPT, csi_level=2)]

    def split(self, ctx: Any, opp: Any, hand: tuple[str, ...], yard: tuple[str, ...]) -> clock.Clock:
        """The caster's clock with these cards in its hand and those in its graveyard."""
        v, cat = ctx.view, ctx.catalogue
        o = SimpleNamespace(**{k: getattr(opp, k, None) for k in ("name", "battlefield", "commanders", "library_size", "life")}, hand_size=int(opp.hand_size or 0) + len(hand),
                            graveyard=[*(opp.graveyard or []), *({"name": n} for n in yard)])
        shown = self.shown(ctx).get(opp.name) or Shown()
        seat = clock.seat_of(o, cat, self.commanders().get(opp.name, ()), replace(shown, known=shown.known | set(hand)), clock.away(v, opp))
        if v.active_player != opp.name:
            return clock.read_seat(seat, cat, clock._locked(v))
        raw = next((b for b in (getattr(ctx.req, "observation", None) or {}).get("board") or [] if b.get("name") == opp.name), {})
        return tonight.read_tonight(seat, cat, tonight.tonight_of(opp, seat, raw), clock._locked(v))
