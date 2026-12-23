"""Fetching an answer instead of a piece: an opponent is about to win, nothing we hold stops it, and a search of ours can.

Both sides are counted in turns by the same clock: what the answer adds to the time until somebody else wins, against what our own
plan loses when the search does not bring its best piece. The answer must reach the hand now and be payable on their turn from what
is left. A win of ours this turn goes first: a verified one, or a line in play or payable with the piece.
"""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from ..cardfacts import REDIRECTS, can_counter, stops_spells
from ..model import card_cost, pay
from ..specialist import _name, _ours_item
from . import clock
from .aim import card_effect, may_hit
from .answers import free_now
from .lines import clean
from .resolve import Search, read_spell

FETCH = "fetch an answer"
WORKS = 0.5                      # turns an answer must buy to be one
COUNTERED = 1.0                  # turns a countered piece costs its caster


class Fetching:
    def _race(self, ctx: Any) -> list[tuple[Any, clock.Seat, clock.Clock]]:
        """Every opponent with their seat and clock, the first to win first."""
        v, cat, com, shown = ctx.view, ctx.catalogue, self.commanders(), self.shown(ctx)
        out = []
        for o in v.opponents:
            if getattr(o, "alive", True):
                seat = clock.seat_of(o, cat, com.get(o.name, ()), shown.get(o.name), clock.away(v, o))
                out.append((o, seat, clock.read_seat(seat, cat, clock._locked(v))))
        return sorted(out, key=lambda x: (x[2].turns, x[0].name))

    def _buys(self, ctx: Any, name: str, race: list) -> float:
        """How many turns later the first opponent win comes with this card used on the nearest."""
        cat = ctx.catalogue
        o, seat, now = race[0]
        rest = min((c.turns for _o, _s, c in race[1:]), default=9.0)
        after = now.turns
        if stops_spells(name) and name not in REDIRECTS and now.turns >= 0 and any(
                can_counter(name, m, cat) for m in now.missing if cat.get(m)):
            after = now.turns + COUNTERED
        e = card_effect(name, cat, hand=True)
        if e is not None:
            after = max([after] + [clock.read_seat(clock.without(seat, str(p.id), e.to), cat, clock._locked(ctx.view)).turns
                                   for p in o.battlefield if may_hit(e, p)])
        return round(min(after, rest) - now.turns, 2)

    def _payable(self, ctx: Any, state: Any, name: str, less: str = "") -> bool:
        """On another player's turn, from what we have left; ``less``: a card that leaves the hand first."""
        v = ctx.view
        hand = list(v.hand)
        gone = next((h for h in hand if h.name == less), None)
        if gone is not None:
            hand.remove(gone)
        later = SimpleNamespace(view=SimpleNamespace(hand=hand, me=v.me, my_turn=False), catalogue=ctx.catalogue)
        return free_now(later, name) or state is not None and pay(state, card_cost(name, ctx.catalogue)) is not None

    def _best(self, ctx: Any, names: set[str], race: list, state: Any, less: str = "") -> tuple[float, str]:
        """(turns bought, card) of the best answer among these."""
        got = [(self._buys(ctx, n, race), n) for n in sorted(names) if stops_spells(n) or card_effect(n, ctx.catalogue, hand=True) is not None]
        return next(((b, n) for b, n in sorted(got, key=lambda x: (-x[0], x[1])) if b >= WORKS and self._payable(ctx, state, n, less)), (0.0, ""))

    def _loses(self, ctx: Any, search: Search, less: str = "") -> float:
        """The turns our own plan loses when the search does not bring its best piece; without end when that wins this turn."""
        me = ctx.view.me
        seat = replace(clock.seat_of(me, ctx.catalogue, tuple(me.commanders or ())), known=frozenset(h.name for h in ctx.view.hand if h.name != less))
        locked = clock._locked(ctx.view)
        best = clock.read_seat(replace(seat, found=((search, False),)), ctx.catalogue, locked).turns
        return 99.0 if best <= 0 else max(0.0, clock.read_seat(seat, ctx.catalogue, locked).turns - best)

    @staticmethod
    def _to_hand(name: str, cat: Any) -> Search | None:
        """The search of a card that puts one card of our choice into the hand as it resolves."""
        card = (cat.get(name) if cat is not None else None) or {}
        if not {"Instant", "Sorcery"} & set(card.get("types") or []):
            return None
        rules = tuple(str(r) for r in card.get("rules") or ())
        text = " | ".join(clean(rules))
        s = read_spell(rules, False)
        if len(s.found) != 1 or s.found[0][1] or "into your hand" not in text or "opponent chooses" in text or "search your library" not in text:
            return None
        return s.found[0][0]

    def fetch_answer(self, ctx: Context) -> list[Recommendation]:
        if self.player.goldfish or ctx.kind not in ("priority", "target") or not ctx.view.my_turn:
            return []
        cat, stack = ctx.catalogue, ctx.view.stack or []
        if ctx.kind == "priority":
            tutors = [(c, s) for c in ctx.choices if c.get("action") == "cast" and (s := self._to_hand(_name(c), cat)) is not None] if not stack else []
        else:
            top = next((it for it in reversed(stack) if _ours_item(ctx, it)), None)
            s = self._to_hand(str(top.get("name")), cat) if top is not None and not top.get("ability_text") else None
            tutors = [(None, s)] if s is not None and not any(c.get("target_type") == "permanent" for c in ctx.choices) else []
        csi = getattr(ctx, "csi", None)
        if not tutors or csi is not None and csi.base.win_now.won:
            return []
        race = self._race(ctx)
        if not race or race[0][2].turns >= clock.NEAR:
            return []
        state = self.player._plan_state(ctx)
        if self._best(ctx, {h.name for h in ctx.view.hand}, race, state)[1]:
            return []                                    # one we hold will do
        who, turns = race[0][0].name, race[0][2].turns
        if ctx.kind == "target":
            buys, name = self._best(ctx, {_name(c) for c in ctx.choices}, race, state)
            loses = self._loses(ctx, tutors[0][1])
            c = next((c for c in ctx.choices if _name(c) == name), None)
            return [self.rec({"choice": choice_key(c)}, 1000.0, f"fetch {name}: {who} wins in {turns:.1f} turns, it buys {buys:.1f} and our plan "
                             f"loses {loses:.1f}", purpose=FETCH, csi_level=2, target=name)] if c is not None and buys > loses else []
        deck = set(self.player.deck_cards) - {h.name for h in ctx.view.hand} - {p.name for p in ctx.view.me.battlefield} \
            - {str(g.get("name")) for g in ctx.view.me.graveyard or [] if isinstance(g, dict)}
        found = []
        for c, s in tutors:
            left = pay(state, card_cost(_name(c), cat)) if state is not None else None
            if left is None:
                continue
            buys, name = self._best(ctx, {n for n in deck if s.finds(cat.get(n))}, race, left, _name(c))
            loses = self._loses(ctx, s, _name(c))
            if name and buys > loses:
                found.append((buys - loses, _name(c), name, buys, loses, c))
        if not found:
            return []
        _net, tutor, name, buys, loses, c = max(found, key=lambda x: x[:3])
        return [self.rec({"choice": choice_key(c)}, 480.0, f"{tutor} for {name}: {who} wins in {turns:.1f} turns, it buys {buys:.1f} and our plan "
                         f"loses {loses:.1f}", purpose=FETCH, csi_level=2, target=name)]
