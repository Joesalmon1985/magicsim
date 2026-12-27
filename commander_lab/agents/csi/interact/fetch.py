"""Fetching an answer instead of a piece: an opponent is about to win, nothing we hold stops it, and a search of ours can.

Both sides are counted in turns by the same clock: what the answer adds to the time until somebody else wins, against what our own
plan loses when the search does not bring its best piece. The answer must reach the hand now and be payable on their turn from what
is left. A win of ours this turn goes first: a verified one, or a line in play or payable with the piece.
A permanent of ours that searches (Sisay) brings an answer into play: a creature that removes something as it enters.
"""

from __future__ import annotations

import re
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from .. import bound, elsewhere, ledger
from ..arbiter import level_of
from ..cardfacts import ABILITY_COUNTERS, REDIRECTS, can_counter, stops_spells
from ..model import Src, card_cost, parse, pay
from ..specialist import _name, _ours_item
from ..stackread import handled
from . import clock, tonight
from .aim import Effect, card_effect, effect_of, may_hit
from .answers import TAXES, channel_cost, free_now, full_cost, stand_in
from .lines import clean, lines, read
from .resolve import ANY, Search, arrive, delirious, read_spell

FETCH = "fetch an answer"
BASIC = {"Plains": "W", "Island": "U", "Swamp": "B", "Mountain": "R", "Forest": "G"}
STAYS_TAPPED = re.compile(r"\{this\} doesn.t untap during your untap step")
UNTAPS_BASIC = re.compile(r"tap an untapped creature you control: untap target basic land")
WORKS = 0.5                      # turns an answer must buy to be one
AHEAD = 2.0                      # turns: how far off a win may be that a search answers which our own plan has no use for
COUNTERED = 1.0                  # turns a countered piece costs its caster
SURE = -0.75                     # tonight's reading of a win whose mana is there: from -1.0 on for what the hand may add, 0.0 for one that needs twice as much


class Fetching:
    def _race(self, ctx: Any, stack: bool = False) -> list[tuple[Any, clock.Seat, clock.Clock]]:
        """Every opponent with their seat and clock, the first to win first. ``stack``: with their unanswered spells there resolved."""
        v, cat, com, shown = ctx.view, ctx.catalogue, self.commanders(), self.shown(ctx)
        out, items = [], list(v.stack or []) if stack else []
        for o in v.opponents:
            if getattr(o, "alive", True):
                seat = clock.seat_of(o, cat, com.get(o.name, ()), shown.get(o.name), clock.away(v, o))
                for i, it in enumerate(items):
                    if (it.get("controller") or it.get("owner")) == o.name and not it.get("ability_text") and not handled(i, items):
                        seat = arrive(seat, str(it.get("name")), cat)
                out.append((o, seat, clock.read_seat(seat, cat, clock._locked(v))))
        return sorted(out, key=lambda x: (x[2].turns, x[0].name))

    def helped(self, ctx: Any, names: Any, cost: int = 0) -> list[tuple[float, str]]:
        """(turns, opponent) of each of these with one more card of their choice from their library, who is furthest from winning first:
        whom a search of ours that serves an opponent too should serve. ``cost``: the mana they pay for it. A reading only, so goldfish
        has it as well (without what the others have shown, which is not followed there)."""
        try:
            v, cat, out = ctx.view, ctx.catalogue, []
            shown = {} if self.player.goldfish else self.shown(ctx)
            for o in v.opponents:
                if o.name in names and getattr(o, "alive", True):
                    seat = clock.seat_of(o, cat, self.commanders().get(o.name, ()), shown.get(o.name), clock.away(v, o))
                    more = replace(seat, found=(*seat.found, (Search(ANY, cost=cost), False)))
                    out.append((clock.read_seat(more, cat, clock._locked(v)).turns, o.name))
            return sorted(out, key=lambda x: (-x[0], x[1]))
        except Exception as e:  # noqa: BLE001 - a reading never costs a decision
            ctx.memory.unsupported[f"helped_error:{type(e).__name__}"] += 1
            return []

    @staticmethod
    def _enters(name: str, cat: Any) -> Effect | None:
        """What the card removes as it enters the battlefield."""
        return next((e for r in ((cat.get(name) if cat is not None else None) or {}).get("rules") or []
                     if str(r).lower().startswith("when {this} enters") and (e := effect_of(str(r))) is not None and not e.damage), None)

    @staticmethod
    def _searcher(ctx: Any, name: str) -> Search | None:
        """The search of a permanent of ours that puts what it finds into play."""
        p = next((p for p in ctx.view.me.battlefield if p.name == name), None)
        f = read(tuple(str(r) for r in p.rules or (p.card or {}).get("rules") or ())).fetch if p is not None else None
        return Search(f.what, int(p.power or 0) - 1 if f.below_power else 99, f.mana) if f is not None and f.mana else None

    def _buys(self, ctx: Any, name: str, race: list, play: bool = False) -> float:
        """How many turns later the first opponent win comes with this card used on the nearest. ``play``: it enters the battlefield now."""
        cat = ctx.catalogue
        o, seat, now = race[0]
        rest = min((c.turns for _o, _s, c in race[1:]), default=9.0)
        after = now.turns
        if not play and stops_spells(name) and name not in REDIRECTS and now.turns >= 0 and any(
                can_counter(name, m, cat) for m in now.missing if cat.get(m)):
            after = now.turns + COUNTERED
        if not play and name in ABILITY_COUNTERS and now.turns >= 0 and any(isinstance(m, clock.Fetched) for m in now.missing):
            # the search that brings the piece is stopped: its mana is gone, and it takes the turn as far as that mana is wanted for the next (F-270,
            # tr-r23 ia-fresh-13 RogThras row 65: Louisoix's Sacrifice read as no answer to Sisay, and her first search was the last moment)
            price = min((p.card.fetch.mana for p in seat.pieces if p.card.fetch), default=0)
            less = clock.read_seat(replace(seat, debt=seat.debt + price), cat, clock._locked(ctx.view))
            after = max(after, min(less.turns, now.turns + COUNTERED))
        e = self._enters(name, cat) if play else card_effect(name, cat, hand=True)
        if e is not None:
            # (not what enters on our own turn: F-001, tr-r23 ia-fresh-07 Sisay row 175: Ertai Resurrected was fetched for Hashaton, and Kraum was shot)
            if not play and any(ln.id == now.line and ln.hand and any(s.fits(p.name, clock._card(p.name, cat)) and may_hit(e, p) for s in ln.slots for p in o.battlefield)
                   for ln in lines(cat)):
                after = now.turns + 1.0     # used in their end step: a commander is not cast again before the discard to hand size
            after = max([after] + [clock.read_seat(clock.without(seat, str(p.id), e.to), cat, clock._locked(ctx.view)).turns
                                   for p in o.battlefield if may_hit(e, p)])
        return round(min(after, rest) - now.turns, 2)

    def _payable(self, ctx: Any, state: Any, name: str, less: str | tuple = "") -> bool:
        """On another player's turn, from what we have left; ``less``: a card that leaves the hand first, or several."""
        v = ctx.view
        hand = list(v.hand)
        for n in (less,) if isinstance(less, str) else less:
            gone = next((h for h in hand if h.name == n), None)
            if gone is not None:
                hand.remove(gone)
        later = SimpleNamespace(view=SimpleNamespace(hand=hand, me=v.me, my_turn=False), catalogue=ctx.catalogue)
        return free_now(later, name) or bool(stand_in(v, name, ctx.catalogue)) or state is not None and \
            (ledger.can_pay(state, full_cost(v, name, ctx.catalogue), "" if channel_cost(name, ctx.catalogue) else name) if isinstance(state, ledger.Mana)
             else pay(state, parse(full_cost(v, name, ctx.catalogue))) is not None)

    def _payable_at_all(self, ctx: Any, state: Any, name: str) -> bool:
        """``_payable``, with the basic land that Earthcraft untaps for each creature of ours that is up."""
        if self._payable(ctx, state, name):
            return True
        mine, price = ctx.view.me.battlefield, parse(full_cost(ctx.view, name, ctx.catalogue))
        if state is None:
            return False
        basics = [p for p in mine if p.is_land and "Basic" in ((p.card or {}).get("supertypes") or ())]
        if basics and any(UNTAPS_BASIC.search(" | ".join(clean(tuple(p.rules or ())))) for p in mine):
            up = sum(1 for p in mine if p.is_creature and not p.tapped)
            colours = "".join(sorted({BASIC[t] for p in basics for t in (p.card or {}).get("subtypes") or () if t in BASIC}))
            state = replace(state, sources=(*state.sources, *(Src("Earthcraft", colours, 1) for _ in range(up)))) if colours else state
        return pay(state, price) is not None

    def take_back(self, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
        """A card that comes back from our graveyard (Eternal Witness) with nothing of ours to ask for one: an answer that we cannot pay for before
        our next turn stays there while one that we can pay for, and that hits what the nearest win needs, lies beside it (F-143, tr-r18
        ia-fresh-05 RogThras row 206)."""
        if self.player.goldfish or ctx.kind != "target" or not ctx.view.my_turn or "card from your graveyard" not in str(getattr(ctx.req, "message", "") or ""):
            return []
        cat, by = ctx.catalogue, {_name(c): c for c in ctx.choices}
        lead = max((r for r in recs if r.score > 0), key=lambda r: r.score, default=None)
        want = next((n for n, c in by.items() if lead is not None and str(choice_key(c)) == str(lead.action.get("choice"))), "")

        def answers(n: str) -> bool:
            return stops_spells(n) or card_effect(n, cat, hand=True) is not None
        if not want or not answers(want) or any(r.score > 0 and level_of(r) <= 5 for r in recs):
            return []
        race, state = self._race(ctx), self.player._plan_state(ctx)
        if not race or race[0][2].turns >= 2 * clock.NEAR or self._payable_at_all(ctx, state, want):
            return []
        o, _seat, now = race[0]

        def hits(n: str) -> bool:
            e = card_effect(n, cat, hand=True)
            coming = [SimpleNamespace(card=cat.get(m) or {}, is_creature="Creature" in ((cat.get(m) or {}).get("types") or ()), is_land=False, toughness=9)
                      for m in now.missing if cat.get(m)]
            return stops_spells(n) and any(can_counter(n, m, cat) for m in now.missing) or e is not None and any(may_hit(e, p) for p in coming)
        for n in sorted(by):
            if n != want and answers(n) and hits(n) and self._payable_at_all(ctx, state, n):
                return [self.rec({"choice": choice_key(by[n])}, 60.0, f"{n} comes back: we can pay for it before our next turn, not for {want}, and {o.name} wins in "
                                 f"{now.turns:.1f} turns", purpose=FETCH, csi_level=4, target=n)]
        return []

    def _best(self, ctx: Any, names: set[str], race: list, state: Any, less: str = "") -> tuple[float, str]:
        """(turns bought, card) of the best answer among these."""
        got = [(self._buys(ctx, n, race), n) for n in sorted(names) if stops_spells(n) or n in ABILITY_COUNTERS or card_effect(n, ctx.catalogue, hand=True) is not None]
        return next(((b, n) for b, n in sorted(got, key=lambda x: (-x[0], bool(TAXES.search(self._rules(ctx, x[1]).lower())), x[1])) if b >= WORKS and self._payable(ctx, state, n, less)), (0.0, ""))

    def _best_lock(self, ctx: Any, names: set[str], race: list, state: Any) -> tuple[float, str]:
        """(turns bought, card) of the permanent that forbids what the nearest win needs, where this turn still pays for it: the land drop of an upkeep is
        still to come (F-089, tr-r23 ia-fresh-13 Hashaton row 93: Enlightened Tutor "for a win next turn", Sisay at 0.2, and Cursed Totem in the library)."""
        if state is None or not ctx.view.my_turn or race[0][2].turns >= clock.NEAR:
            return 0.0, ""
        from .spare import makes
        many = sum(bool(getattr(o, "alive", True)) for o in ctx.view.opponents) > 1
        lands = [Src(h.name, "".join(sorted(c)).upper(), land=True) for h in ctx.view.hand if (c := makes(h.name, ctx.catalogue, many))] if getattr(state, "land_drop", False) else []
        states = [state, *(replace(state, sources=(*state.sources, src)) for src in lands)]
        got = sorted((-b, n) for n in names if (b := self._shuts_out(ctx, {"action": "cast", "name": n}, race)) >= WORKS)
        return next(((-b, n) for b, n in got if any(pay(x, card_cost(n, ctx.catalogue)) is not None for x in states)), (0.0, ""))

    def _best_in_play(self, ctx: Any, names: set[str], race: list) -> tuple[float, str]:
        got = sorted(((-self._buys(ctx, n, race, True), n) for n in names if self._enters(n, ctx.catalogue) is not None))
        return (-got[0][0], got[0][1]) if got and -got[0][0] >= WORKS else (0.0, "")

    def _loses(self, ctx: Any, search: Search, less: str = "", play: bool = False) -> float:
        """The turns our own plan loses when the search does not bring its best piece; without end when that wins this turn."""
        me = ctx.view.me
        # a rock of ours that stays tapped gives nothing next turn (F-089, tr-r21 ia-fresh-14 RogSi row 84: Mana Vault and Grim Monolith tapped, and
        # Ad Nauseam read as a win next turn)
        dry = {str(p.id) for p in me.battlefield if p.tapped and STAYS_TAPPED.search(" | ".join(clean(tuple(p.rules or ()))))}
        seat = clock.seat_of(me, ctx.catalogue, self.our_commanders(ctx))
        seat = replace(seat, pieces=[p for p in seat.pieces if p.id not in dry], known=frozenset(h.name for h in ctx.view.hand if h.name != less))
        locked = clock._locked(ctx.view)
        with_it = replace(seat, found=((replace(search, cost=0), play),))
        best = clock.read_seat(with_it, ctx.catalogue, locked).turns
        # what is left after its price says whether we win this turn. A card for the hand has to be paid with that too: on our own turn a win "next turn"
        # is a round away, and no reason to let another win before it (tr-r16 ia-seen-04 RogSi row 98)
        board = (getattr(ctx.req, "observation", None) or {}).get("board") or []
        now = tonight.tonight_of(me, seat, next((b for b in board if b.get("is_you")), {}))
        if ctx.kind == "priority":
            now = replace(now, pool=now.pool - (int((ctx.catalogue.get(less) or {}).get("mana_value") or 0) if less else search.cost))
        out = not play or not tonight.endless(with_it, ctx.catalogue, locked) or tonight.outlet(with_it, ctx.catalogue, now, locked)
        wins = tonight.read_tonight(with_it, ctx.catalogue, now, locked, out).turns < (0.0 if play else SURE)
        return 99.0 if wins else max(0.0, clock.read_seat(seat, ctx.catalogue, locked).turns - best)

    @staticmethod
    def _to_hand(name: str, cat: Any, yard: Any = ()) -> Search | None:
        """The search of a card that puts one card of our choice into the hand as it resolves. ``yard``: the names in our graveyard."""
        card = (cat.get(name) if cat is not None else None) or {}
        if not {"Instant", "Sorcery"} & set(card.get("types") or []):
            return None
        rules = tuple(str(r) for r in card.get("rules") or ())
        text = " | ".join(clean(rules))
        s = read_spell(rules, False)
        if len(s.found) != 1 or s.found[0][1] or "into your hand" not in text or "opponent chooses" in text or "search your library" not in text:
            return None
        return Search(ANY) if delirious(rules, yard, cat) else s.found[0][0]

    def _on_top(self, name: str, cat: Any) -> Search | None:
        """The search of an instant that puts one card of our choice on top of the library (Vampiric Tutor): in our upkeep it is drawn next."""
        card = (cat.get(name) if cat is not None else None) or {}
        rules = tuple(str(r) for r in card.get("rules") or ())
        return self._to_top(" | ".join(clean(rules)), rules) if "Instant" in (card.get("types") or []) else None

    @staticmethod
    def _to_play(name: str, cat: Any) -> Search | None:
        """The search of a spell that puts one card of our choice onto the battlefield (Chord of Calling)."""
        card = (cat.get(name) if cat is not None else None) or {}
        if not {"Instant", "Sorcery"} & set(card.get("types") or []):
            return None
        s = read_spell(tuple(str(r) for r in card.get("rules") or ()), False)
        return s.found[0][0] if len(s.found) == 1 and s.found[0][1] else None

    def _asked(self, ctx: Any, recs: Any) -> float | None:
        """The turns that the card our plan asks for at this search brings our win nearer; None where a line of steps asks for it, or nothing does."""
        lead = max((r for r in recs if r.score > 0), key=lambda r: (-level_of(r), r.score), default=None)
        name = next((_name(c) for c in ctx.choices if lead is not None and str(choice_key(c)) == str(lead.action.get("choice"))), None)
        if name is None or level_of(lead) <= 3:
            return None
        me, locked = ctx.view.me, clock._locked(ctx.view)
        seat = replace(clock.seat_of(me, ctx.catalogue, self.our_commanders(ctx)), known=frozenset(h.name for h in ctx.view.hand))
        return max(0.0, clock.read_seat(seat, ctx.catalogue, locked).turns - clock.read_seat(arrive(seat, name, ctx.catalogue), ctx.catalogue, locked).turns)

    def fetch_answer(self, ctx: Context, recs: Any = ()) -> list[Recommendation]:
        """The cheapest search that finds an answer to the nearest win, and at its search that answer, where our own plan loses less by it than the
        answer buys: less than its best piece could bring, or, at a search into the hand, than the card it asks for does (F-089, tr-r21 ia-fresh-14 RogSi row 84: Diabolic
        Intent for City of Brass, Kinnan at 0.9 turns). Nothing in place of the piece of an engine that runs this turn: that is a win of ours, though the clock
        reads the engine as a line for the next one (tr-v9 ia-fresh-08 s0 row 152: Gilded Drake for Spellseeker, whose Snap, Eternal Witness and
        Gaea's Cradle drew the deck)."""
        if self.player.goldfish or ctx.kind not in ("priority", "target") or not ctx.view.my_turn or \
                any((r.features or {}).get("engine_now") and r.score > 0 for r in recs or ()):
            return []
        cat, stack = ctx.catalogue, ctx.view.stack or []
        yard = {str(g.get("name")) for g in ctx.view.me.graveyard or [] if isinstance(g, dict)}
        if ctx.kind == "priority":
            tutors = [(c, s) for c in ctx.choices if c.get("action") == "cast" and (s := self._to_hand(_name(c), cat, yard)) is not None] if not stack else []
            if not stack and str(ctx.view.step) == "UPKEEP":         # what goes on top is drawn at once, and can still be paid on their turn
                tutors += [(c, s) for c in ctx.choices if c.get("action") == "cast" and (s := self._on_top(_name(c), cat)) is not None]
            tutors += [(c, s) for c in ctx.choices if c.get("action") == "activate" and (s := self._searcher(ctx, _name(c))) is not None] if not stack else []
        else:
            top = next((it for it in reversed(stack) if _ours_item(ctx, it)), None)
            s = None if top is None else self._searcher(ctx, str(top.get("source_card") or top.get("name"))) if top.get("ability_text") else self._to_hand(str(top.get("name")), cat, yard)
            if s is None and top is not None and not top.get("ability_text") and str(ctx.view.step) == "UPKEEP":
                s = self._on_top(str(top.get("name")), cat)
            put = s is None and top is not None and not top.get("ability_text")
            s = self._to_play(str(top.get("name")), cat) if put else s          # what it puts into play answers as it enters (Gilded Drake)
            tutors = [(None, s)] if s is not None and not any(c.get("target_type") == "permanent" for c in ctx.choices) else []
        csi = getattr(ctx, "csi", None)
        if not tutors or csi is not None and csi.base.win_now.won:
            return []
        race = self._race(ctx)
        # a search our own plan has no use for costs it nothing: then a win a little further off is reason enough
        idle = {str(r.action.get("choice")) for r in recs or () if (r.features or {}).get("finds_nothing")}
        told = ctx.memory.__dict__.get("csi_fetch_for") or (None, "", "")
        free = bool(idle) if ctx.kind == "priority" else told[:2] == (ctx.view.turn, str(top.get("name")))
        if not race or race[0][2].turns >= (AHEAD if free else clock.NEAR):
            return []
        state = self.player._plan_state(ctx)
        if self._best(ctx, {h.name for h in ctx.view.hand}, race, state)[1]:
            return []                                    # one we hold will do
        who, turns = race[0][0].name, race[0][2].turns
        if ctx.kind == "target":
            names, play = {_name(c) for c in ctx.choices}, bool(top.get("ability_text")) or put
            buys, name = self._best_in_play(ctx, names, race) if play else max(self._best(ctx, names, race, state), self._best_lock(ctx, names, race, state), key=lambda x: x[0])
            loses = self._loses(ctx, tutors[0][1], play=play)
            if told == (ctx.view.turn, str(top.get("name")), name):
                loses = 0.0                              # it was cast for that
            if name and not play and buys <= loses and (asked := self._asked(ctx, recs)) is not None:
                loses = min(loses, asked)
            c = next((c for c in ctx.choices if _name(c) == name), None)
            return [self.rec({"choice": choice_key(c)}, 1000.0, f"fetch {name}: {who} wins in {turns:.1f} turns, it buys {buys:.1f} and our plan "
                             f"loses {loses:.1f}", purpose=FETCH, csi_level=2, target=name)] if c is not None and buys > loses else []
        deck = set(self.player.deck_cards) - {h.name for h in ctx.view.hand} - {p.name for p in ctx.view.me.battlefield} \
            - yard - elsewhere.away(ctx)
        found = []
        for c, s in tutors:
            if c.get("action") == "activate":
                if race[0][2].turns >= clock.NEAR:
                    continue
                buys, name = self._best_in_play(ctx, {n for n in deck if s.finds(cat.get(n))}, race)
                loses = self._loses(ctx, s, play=True) if name else 0.0
                if name and buys > loses:
                    found.append((buys - loses, _name(c), name, buys, loses, c))
                continue
            left = pay(state, card_cost(_name(c), cat)) if state is not None else None
            if left is None:
                continue
            there = {n for n in deck if s.finds(cat.get(n))}
            buys, name = max(self._best(ctx, there, race, left, _name(c)), self._best_lock(ctx, there, race, left), key=lambda x: x[0])
            loses = 0.0 if str(choice_key(c)) in idle else self._loses(ctx, s, _name(c))
            if loses and race[0][2].turns >= clock.NEAR:
                continue
            if name and buys > loses:
                found.append((buys - loses, _name(c), name, buys, loses, c))
        if not found:
            return []
        _net, tutor, name, buys, loses, c = max(found, key=lambda x: x[:3])
        if str(choice_key(c)) in idle:
            ctx.memory.__dict__["csi_fetch_for"] = (ctx.view.turn, tutor, name)
        return [self.rec({"choice": choice_key(c)}, 480.0, f"{tutor} for {name}: {who} wins in {turns:.1f} turns, it buys {buys:.1f} and our plan "
                         f"loses {loses:.1f}", purpose=FETCH, csi_level=2, target=name, aim=bound.Aim((name,), bound.CARD, "interact"))]
