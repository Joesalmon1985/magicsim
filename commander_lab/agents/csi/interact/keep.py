"""Mana for an answer we hold, while the clock has an opponent winning on their next turn.

What a play buys us and what the answer buys us are the same thing: turns. A cast or an ability that leaves no useful answer
payable waits, unless it brings our own win nearer by more turns than the answer takes from the opponent's, those counted by the
chance that the win comes at all: half of the opponents the clock says can win on their next turn do. Which source pays for a
play that leaves enough is the payment's business (csi/payment.py); it learns from ``keeps`` what must stay payable.
"""

from __future__ import annotations

import copy
import re
from collections import Counter
from itertools import combinations
from math import prod
from dataclasses import replace
from types import SimpleNamespace
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from ..arbiter import level_of
from ..bf_model import actions, apply
from ..cardfacts import ABILITY_COUNTERS, COUNTER_BODIES, REDIRECTS, hushes, stops_spells
from ..card_use import _name
from .. import choice, elsewhere, land_before, ledger, payment, posture, resources, spelltax
from ..model import Cost, Src, card_cost, parse, pay
from ..specialist import _acts_for_choice, _casts_commander, _commander_cost, _ours_item
from ..win_search import grants_mana
from . import clock
from .aim import card_effect, may_hit
from .answers import channel_cost, channel_price, full_cost, mana_answers, stand_in
from .fetch import WORKS
from .lines import clean, lines
from .rescue import NAMED
from .resolve import ANY, NUMBERS, Search, arrive

KEEP = "keep an answer"
ENTERS = re.compile(r"\bwhen(?:ever)? \{this\}[^|,]* enters\b")

WITH_COMMANDER = "if you control a commander, you may cast this spell without paying its mana cost"
FLASH = re.compile(r"flash\b(?!back)")
BODY = "csi_body_waits"         # (turn, the creatures that our plan asked for and that wait for the end step before our turn)
NEW_HAND = re.compile(r"\beach player (?:discards|shuffles) their hand\b|\b(?:discard|shuffle) your hand\b[^|:]*\bdraw")
EVERY_HAND = re.compile(r"\beach player (?P<may>may )?(?P<where>discard|shuffle)s? their hand\b[^|]*?\bdraws? (?:(?P<n>\w+) )?cards")
P_GAIN = 0.1                     # a step of our plan that adds less to our chance to win next turn is not worth an answer, or a new hand for everybody
DRAWN = {"four": 4, "five": 5, "six": 6, "seven": 7}
ATTACKS = re.compile(r"\bwhenever (?:\{this\}|equipped creature|enchanted creature) [^|,]*attacks?\b")
SILENT = re.compile(r"during your turn, your opponents can't cast|opponents can't cast spells during your turn")
PLANNED = 1.0                    # a step of our own plan that waits costs that plan a turn, whatever the clock reads in the card, while
                                 # our win is the nearer one: a win that comes after the opponent's is worth no turn
LACKS = re.compile(r"\bmissing [A-Z]")      # nor does a plan whose own words name pieces that are still to be found: what the step is worth is what the clock reads in it

DEVELOPS = 0.45                  # the turns that a whole turn's mana spent on permanents is worth, less for a part of it. An opponent the clock
                                 # calls next tried to win in 105 of 252 turns (rounds 16 to 20), and 102 of our 138 tap-outs met no attempt:
                                 # a certain answer is worth a turn unused, one that may miss is not (tr-r20 ia-fresh-04 s3 row 212)


def both(a: Cost, b: Cost) -> Cost:
    return Cost(a.pips + b.pips, a.generic + b.generic, a.life_pips + b.life_pips)


def grid(view: Any) -> int:
    """What a spell of ours costs more on an opponent's turn, where an answer is cast (Defense Grid, our own too: tr-r21 ia-fresh-08 s0 row 86,
    mana was kept for An Offer You Can't Refuse, which asked four)."""
    return spelltax.read((p.rules, i == 0) for i, seat in enumerate((view.me, *view.opponents)) for p in seat.battlefield).theirs


def mana_of(view: Any, name: str, cat: Any) -> Cost:
    """The mana of an answer from the hand: the price of its channel, where that is what answers."""
    if channel := channel_price(view, name, cat):
        return parse(channel)
    cost, more = card_cost(name, cat), grid(view)
    return both(cost, parse(f"{{{more}}}")) if more else cost


def permanent(name: str, cat: Any) -> bool:
    return not {"Instant", "Sorcery"} & set((cat.get(name) or {}).get("types") or ["Sorcery"])


def cost_of(view: Any, name: str, cat: Any) -> str:
    """``mana_of`` as text."""
    more = 0 if channel_price(view, name, cat) else grid(view)
    return (channel_price(view, name, cat) or str((cat.get(name) or {}).get("mana_cost") or "")) + f"{{{more}}}" * bool(more)


def spell(name: str, cat: Any) -> str:
    """The card its mana is spent on; '' for a channel, which is no spell."""
    return "" if channel_cost(name, cat) else name


def without_floating(state: Any) -> Any:
    return replace(state, pool=())


def with_creatures(state: Any, me: Any) -> Any:
    """The state with a mana of any colour from each creature of ours that can tap for it: one that came this turn cannot before our next."""
    up = [p for p in me.battlefield if p.is_creature and not p.tapped and not p.summoning_sick]
    return replace(state, sources=(*state.sources, *(Src(p.name, "WUBRG") for p in up)))


def stays(state: Any, cost: str, card: str, other: str, name: str) -> bool:
    """``ledger.beside`` for an answer that is cast on a later turn: a source that makes several mana and pays a part of the play has none left by then
    (F-074, tr-r23 ia-seen-08 RogThras row 159: three of the seven of Gaea's Cradle for Collector Ouphe, and a fourth was to pay for Snap)."""
    if not ledger.beside(state, cost, card, other, name):
        return False
    if not resources.parse(cost).total or all(s.amount < 2 for s in state.sources) or any(ledger.can_pay(m, other, name) for m in ledger.brought(state, cost, card)):
        return True
    legal = payment.legal_sources(state.ctx, payment._card(state.ctx, card), list(state.sources)) if card else [s for s in state.sources if not s.spend]
    keys = list(dict.fromkeys(s.key for s in legal))
    for out in (o for n in range(3) for o in combinations(keys, n)):
        p = resources.pay(cost, [s for s in legal if s.key not in out], Counter(dict(state.pool)))
        if p is not None and ledger.can_pay(replace(state, sources=tuple(s for s in state.sources if s.key not in p.used), pool=()), other, name):
            return True
    return False


def floats_for(state: Any, cost: str, card: str, other: str, name: str) -> bool:
    """What floats now, gone by their turn, pays for a part of the play, and the sources left over still pay for the answer then. (F-376, tr-r24 ia-seen-12 s0 row 72:
    {G} floated behind Earthcraft and Delighted Halfling was up; Thrasios left Tropical Island to Swan Song, and waited, for the lands alone paid for him too.)"""
    if not state.pool or not resources.parse(cost).total or "{X}" in cost:
        return False
    rows = list(state.sources) if card else [s for s in state.sources if not s.spend]
    if len({s.key for s in rows}) > land_before.MOST:
        return False
    return any(ledger.can_pay(replace(state, sources=tuple(s for s in state.sources if s.key not in gone), pool=()), other, name)
               for gone, _left in land_before._ways(state.ctx, cost, payment._card(state.ctx, card) if card else {}, rows, Counter(dict(state.pool))))


class Keeping:
    def _mana_state(self, ctx: Any) -> Any:
        """Our mana as the plans see it, and that of our creatures while a permanent of ours lets them tap for it: Kinnan and Sisay beside Enduring
        Vitality were the only two sources up, and both attacked (F-210, tr-r21 ia-fresh-09 Sisay row 226: An Offer You Can't Refuse)."""
        state, me = self.player._plan_state(ctx), ctx.view.me
        if state is None or not any(grants_mana(clean(tuple(p.rules or ()))) for p in me.battlefield):
            return state
        known = {x.name for x in (*state.sources, *state.tapped)}
        return with_creatures(state, SimpleNamespace(battlefield=[p for p in me.battlefield if p.name not in known]))

    def _held_mana(self, ctx: Any) -> Any:
        """The mana that the answers held are asked of: the exact payer's for the decks whose sources the card model does not know (ledger.exact)."""
        return ledger.mana_of(ctx) if ledger.exact(self.player) else self._mana_state(ctx)

    def _works(self, ctx: Any, name: str, race: list) -> float:
        """The turns this answer takes from the nearest win. While an engine runs, what wins with it is often a spell. Every opponent who is about to
        win counts, one that comes later by its smaller chance: the nearest may win with creatures while the next needs the spell that we counter
        (F-074, tr-r21 ia-fresh-16 Kinnan row 172: Swan Song, Sisay at 0.4 turns and RogSi at 0.6, who won with Demonic Consultation)."""
        buys, now = max(self._buys(ctx, name, race), self._hushed(ctx, name, race)), race[0][2]
        endless = now.turns < 0 and any(ln.id == now.line and ln.outcome != "win" for ln in lines(ctx.catalogue))
        best = max(buys, WORKS) if endless and stops_spells(name) and name not in REDIRECTS else buys
        odds = clock.chance(now.turns)
        for k, (_o, _s, c) in enumerate(race):
            if c.turns < clock.NEAR:
                at_once = max(self._buys(ctx, name, race[k:k + 1]), self._hushed(ctx, name, race[k:k + 1]))      # where it finds something, that reading stands (tr-r20: a weak answer holds no turn)
                best = max(best, (at_once if at_once >= WORKS else max(at_once, self._in_reply(ctx, name, race[k]))) * clock.chance(c.turns) / odds)
        return round(min(best, max(buys, clock.NEAR)), 2)

    def _hushed(self, ctx: Any, name: str, race: list) -> float:
        """The turn that a Silence held for it takes from this win: all of it while something is still to be cast, nothing where abilities alone bring the
        rest (F-210, tr-r23 ia-fresh-10 Hashaton row 162: Orim's Chant in hand, Sisay in her command zone, and the attack tapped the last white source;
        ia-fresh-17 Blue Farm row 125: Sisay in play finds the rest herself, and Silence does nothing). An endless engine in play still casts what wins."""
        if not self._silences(ctx, name):
            return 0.0
        now, cat = race[0][2], ctx.catalogue
        line = next((ln for ln in lines(cat) if ln.id == now.line), None)
        engine = now.turns < 0 and line is not None and line.outcome != "win"
        cast = [m for m in now.missing if not isinstance(m, clock.Fetched) and "Land" not in ((cat.get(m) or {}).get("types") or ())]
        return clock.NEAR if cast or engine else 0.0

    def _silences(self, ctx: Any, name: str) -> bool:
        """An instant after which they, or the one it names, cast nothing more this turn."""
        return "Instant" in ((ctx.catalogue.get(name) or {}).get("types") or ()) and hushes(self._rules(ctx, name).split(" | "))

    def _answers(self, ctx: Any, name: str) -> bool:
        """The card in hand answers on another player's turn: it stops a spell or an ability, hits a permanent, or lets nobody cast."""
        return stops_spells(name) or name in ABILITY_COUNTERS or card_effect(name, ctx.catalogue, hand=True) is not None or self._silences(ctx, name)

    def _in_reply(self, ctx: Any, name: str, who: tuple) -> float:
        """The turns that an instant removal or bounce takes from this opponent when it is kept for the turn they win on, and hits a piece of the line
        then: one that is there or one that is still to come, a commander cast again as well. What it is worth at once, in ``_buys``, is
        less: they have a turn to put the piece back (F-074, tr-r21 ia-fresh-06 rows 65 and 80: Dismember and Cyclonic Rift, read as worth nothing
        against Basalt Monolith in play and Kinnan in the command zone)."""
        o, seat, now = who
        cat = ctx.catalogue
        e = card_effect(name, cat, hand=True)
        line = next((ln for ln in lines(cat) if ln.id == now.line), None)
        if e is None or line is None:
            return 0.0

        def comes(n: str) -> bool:
            """A permanent that this may hit, and that does its work while it stays, not as it enters."""
            card = cat.get(n) or {}
            p = SimpleNamespace(card=card, is_creature="Creature" in (card.get("types") or ()), is_land=False,
                                toughness=int(card["toughness"]) if str(card.get("toughness") or "").isdigit() else 99)
            return not {"Instant", "Sorcery", "Land"} & set(card.get("types") or ["Land"]) and may_hit(e, p) and not ENTERS.search(" | ".join(clean(tuple(card.get("rules") or ()))))
        if any(comes(m) for m in now.missing):
            return clock.NEAR
        locked = clock._locked(ctx.view)
        gone = [clock.read_seat(clock.without(seat, str(p.id)), cat, locked).turns for p in o.battlefield
                if may_hit(e, p) and any(s.fits(p.name, clock._card(p.name, cat)) for s in line.slots)]
        return min(clock.NEAR, max(gone, default=now.turns) - now.turns)

    def _held(self, ctx: Any, state: Any, given: bool = True) -> tuple[list[tuple[float, str]], list]:
        """((turns bought, answer) of what we hold, can pay and need the mana for, the best first; the opponents by their clocks).
        Nothing when no opponent is about to win, or an answer that buys as much needs no mana. ``given``: a creature given up for it is no mana."""
        race = self._race(ctx)
        if not race or race[0][2].turns >= clock.NEAR or state is None:
            return [], race
        state = without_floating(state)                  # what floats now is gone by their turn
        got = []
        for n in sorted({h.name for h in ctx.view.hand}):
            if not self._answers(ctx, n):
                if (buys := self._finds_one(ctx, n, race, state)) >= WORKS:
                    got.append((buys, n))
                continue
            buys = self._works(ctx, n, race)
            if buys < WORKS or not self._payable(ctx, state, n):
                continue
            got.append((buys, n))
        # one that is cast without mana frees it where it buys as much as the best: Mental Misstep does not stop Kinnan's monolith, and Snap's mana
        # went on Silas Renn (tr-r22 ia-fresh-14 RogSi row 74)
        up = {n for _b, n in got if (ledger.can_pay(state, cost_of(ctx.view, n, ctx.catalogue), spell(n, ctx.catalogue)) if isinstance(state, ledger.Mana)
                                     else pay(state, mana_of(ctx.view, n, ctx.catalogue)) is not None)}
        free = {n for _b, n in got if self._payable(ctx, None, n) or self._answers(ctx, n) and n not in up}
        if not given:                                   # with its mana up too, Flare of Denial does not cost a commander
            free -= {n for n in up if stand_in(ctx.view, n, ctx.catalogue)}
        if any(n in free for b, n in got if b >= max(x[0] for x in got)):
            return [], race
        return sorted((x for x in got if x[1] not in free), key=lambda x: (-x[0], x[1])), race

    def _finds_one(self, ctx: Any, name: str, race: list, state: Any) -> float:
        """The turns that an instant which finds a card buys, by the answer that it finds and that we can still pay for: ``rescue`` casts it on their
        turn, if its mana is there (F-070, tr-r21 ia-seen-06 BlueFarm row 107: Valley Floodcaller for the mana of Demonic Consultation, with Nyxbloom
        Ancient and Kinnan across the table)."""
        cat, me = ctx.catalogue, ctx.view.me
        card = (cat.get(name) if cat is not None else None) or {}
        if "Instant" not in (card.get("types") or ()):
            return 0.0
        named = NAMED.search(" | ".join(clean(tuple(str(r) for r in card.get("rules") or ()))))
        search = None if named else self._to_hand(name, cat)
        left = None if not named and search is None else state.after(str(card.get("mana_cost") or ""), name) if isinstance(state, ledger.Mana) else \
            pay(state, card_cost(name, cat))
        if left is None:
            return 0.0
        deck = set(self.player.deck_cards) - {h.name for h in ctx.view.hand} - {p.name for p in me.battlefield} - {str(g.get("name")) for g in me.graveyard or [] if isinstance(g, dict)} - elsewhere.away(ctx)
        buys, _n = self._best(ctx, {n for n in deck if named or search.finds(cat.get(n))}, race, left, name)
        size = max(1, int(me.library_size or 0))
        return round(buys * (1.0 - min(1.0, NUMBERS.get(named.group(1), size) / size) if named else 1.0), 2)

    def keeps(self, ctx: Any) -> tuple[str, ...]:
        """The answers in hand whose mana should stay, the best first (for the payment)."""
        if self.player.goldfish:
            return ()
        held = self._held(ctx, self._held_mana(ctx), given=False)[0]
        ctx.csi_held_worth = {n: b for b, n in held}        # for the book (ledger.answers)
        return tuple(n for _b, n in held)

    def for_the_win(self, ctx: Any) -> tuple[str, ...]:
        """The counterspells in hand that need mana, while no free one is held: a win about to be cast leaves one of them payable."""
        return () if self.player.goldfish else tuple(mana_answers(ctx.view))

    def worth_keeping(self, ctx: Any, within: float = 2.0) -> tuple[tuple[float, str, str], ...]:
        """((worth, answer, its mana), ...) of what we hold and can pay now against the nearest opponent's win, the best first; worth: the turns it
        takes from that win times the chance that it comes on their next turn. For a plan that chooses among ways to the same end: the
        one that leaves the most worth payable costs nothing. Cards in hand only, castable on that opponent's turn, their mana with the
        taxes in play. () when an answer that buys as much needs no mana, or no win is ``within`` so many turns."""
        if self.player.goldfish:
            return ()
        try:
            state, race = self._held_mana(ctx), self._race(ctx)
            if state is None or not race or race[0][2].turns >= within:
                return ()
            from ..win_search import read_hate
            state, out, cat, hate, free = without_floating(state), [], ctx.catalogue, read_hate(ctx.view), 0.0
            theirs = grid(ctx.view) if ctx.view.my_turn else 0
            silent = any(SILENT.search(" | ".join(clean(tuple(p.rules or ())))) for p in race[0][0].battlefield)
            for n in sorted({h.name for h in ctx.view.hand}):
                if not self._answers(ctx, n) or (buys := self._works(ctx, n, race)) < WORKS:
                    continue
                text = full_cost(ctx.view, n, cat)
                if not channel_cost(n, cat):             # a channel is no spell: nothing taxes or forbids it
                    noncreature = "Creature" not in ((cat.get(n) or {}).get("types") or [])
                    if silent or noncreature and int((cat.get(n) or {}).get("mana_value") or 0) > hate.mv_cap:
                        continue
                    if self._payable(ctx, None, n):
                        free = max(free, buys)
                        continue
                    tax = theirs + int(hate.spell_tax or 0) + int(hate.noncreature_tax or 0) * noncreature
                    text += f"{{{tax}}}" * bool(tax)
                if ledger.can_pay(state, text, spell(n, cat)) if isinstance(state, ledger.Mana) else pay(state, parse(text)) is not None:
                    out.append((round(buys * clock.chance(race[0][2].turns), 3), n, text))
            if free and out and free * clock.chance(race[0][2].turns) >= max(x[0] for x in out) - 0.001:
                return ()                                # one that needs no mana does as much
            return tuple(sorted(out, key=lambda x: (-x[0], x[1])))
        except Exception as e:  # noqa: BLE001 - a reading never costs a decision
            ctx.memory.unsupported[f"worth_keeping_error:{type(e).__name__}"] += 1
            return ()

    def _gains(self, ctx: Any, c: dict[str, Any]) -> float:
        """The turns a cast or an ability brings our own win nearer."""
        cat, name = ctx.catalogue, _name(c)
        seat, locked = self._our_seat(ctx), clock._locked(ctx.view)
        now = clock.read_seat(seat, cat, locked).turns
        if c.get("action") == "cast" or _casts_commander(c):
            then = arrive(replace(seat, known=seat.known - {name}), name, cat)
            card = (cat.get(name) if cat is not None else None) or {}
            state = self._mana_state(ctx) if "{X}" in str(card.get("mana_cost") or "") and len(then.found) > len(seat.found) else None
            if state is not None:       # it finds what this turn's mana pays for, not the next one's (F-074, tr-r23 ia-seen-17 RogThras row 152: Nature's
                #                         Rhythm for X = 2 counted as any piece, 2.4 turns, and took the mana of Cyclonic Rift)
                x = max(0, sum(s.amount for s in state.sources) + len(state.pool) - int(card.get("mana_value") or 0))
                then = replace(then, found=(*seat.found, *((replace(w, most=min(w.most, x)), free) for w, free in then.found[len(seat.found):])))
        else:
            card = clock._card(name, cat)
            if card.fetch is not None:
                then = replace(seat, found=(*seat.found, (Search(card.fetch.what if "power" not in card.fetch.what else ANY), True)))
            elif card.dig is not None:
                then = replace(seat, hand=seat.hand + card.dig[1])
            else:
                return 0.0
        return now - clock.read_seat(then, cat, locked).turns

    def _shuts_out(self, ctx: Any, c: dict[str, Any], race: list) -> float:
        """The turns that a permanent which forbids abilities or searches takes from the nearest win while it stays, one at most as for any answer; 0 where
        it costs our own win time (F-395, tr-r23 ia-seen-23 Hashaton row 119: Cursed Totem waited for the mana of Mindbreak Trap, that no ability of
        Sisay asks about, and was then discarded)."""
        cat, name = ctx.catalogue, _name(c)
        rules = tuple(str(r) for r in ((cat.get(name) if cat is not None else None) or {}).get("rules") or ())
        if c.get("action") != "cast" or not permanent(name, cat):
            return 0.0
        now = clock._locked(ctx.view)
        then = now | clock.locks_of(SimpleNamespace(name=ctx.view.me.name, battlefield=[SimpleNamespace(id="cast", rules=rules)]))
        if then == now:
            return 0.0
        ours = self._our_seat(ctx)
        if clock.read_seat(ours, cat, then).turns > clock.read_seat(ours, cat, now).turns:
            return 0.0
        return max(0.0, min(clock.NEAR, clock.read_seat(race[0][1], cat, then).turns - race[0][2].turns))

    @staticmethod
    def _share(state: Any, left: list) -> float:
        """The share of this turn's mana that a cast uses, what was spent before it counted in (tr-r22 ia-fresh-13 RogThras row 168: Rograkh had
        taken half of it, and the other half was called the whole turn)."""
        def mana(x: Any) -> int:
            return sum(src.amount for src in x.sources) + len(x.pool)
        have = mana(state)
        turn = have + sum(src.amount for src in getattr(state, "tapped", ()))
        return max((have - mana(x) for x in left), default=0) / turn if turn else 0.0

    @staticmethod
    def _left(state: Any) -> float:
        """The share of this turn's mana that is not spent yet."""
        have = sum(src.amount for src in state.sources) + len(state.pool)
        turn = have + sum(src.amount for src in getattr(state, "tapped", ()))
        return have / turn if turn else 1.0

    @staticmethod
    def _crowded(ctx: Any, c: dict[str, Any], spend: list, state: Any, nexts: list, costs: list) -> str:
        """The permanent in hand that this turn's mana pays beside the answer, and no longer once a commander that costs nothing but its tax is
        cast ("" when there is none): Rograkh for {2} left Snap payable, and Springheart Nantuko then took it (F-074, tr-r22 ia-fresh-13 RogThras row
        166; without him the turn paid for both)."""
        cat = ctx.catalogue
        if not _casts_commander(c) or (cat.get(_name(c)) or {}).get("mana_value") != 0 or not parse(_commander_cost(ctx, _name(c))).total:
            return ""
        for o in spend:
            if o is c or o.get("action") != "cast" or _casts_commander(o) or not permanent(_name(o), cat):
                continue
            both_of = [both(card_cost(_name(o), cat), k) for k in costs]
            if any(pay(state, k) is not None for k in both_of) and not any(pay(x, k) is not None for x in nexts for k in both_of):
                return _name(o)
        return ""

    @staticmethod
    def _spends(ctx: Any, c: dict[str, Any]) -> bool:
        """The choice is no answer itself. A card with a channel answers from the hand, not as the creature it is cast as."""
        if c.get("action") not in ("cast", "activate") or stops_spells(_name(c)) or _name(c) in ABILITY_COUNTERS:
            return False
        card = ctx.catalogue.get(_name(c)) or {}
        if "Instant" in (card.get("types") or []) and hushes(card.get("rules") or ()):      # Silence does not wait for itself (F-184: a wheel was to take it)
            return False
        return card_effect(_name(c), ctx.catalogue, hand=True) is None or c["action"] == "cast" and "Instant" not in (card.get("types") or [])

    def keep_mana(self, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
        # a trigger or a spell of theirs on the stack changes nothing about the mana (F-074, tr-v9 ia-fresh-17 RogThras row 133: Borne Upon a Wind over
        # Ragavan's trigger, in the end step before the turn on which Cyclonic Rift was wanted); over one of ours a play goes on
        if self.player.goldfish or ctx.kind != "priority" or any(_ours_item(ctx, it) for it in ctx.view.stack or ()):
            return []
        csi = getattr(ctx, "csi", None)
        spend = [c for c in ctx.choices if self._spends(ctx, c)]
        if not spend or csi is not None and csi.base.win_now.won or self._ours_next(ctx):
            return []
        state = self._mana_state(ctx)
        mana = self._held_mana(ctx) if ledger.exact(self.player) else None
        held, race = self._held(ctx, mana or state)
        if not race or race[0][2].turns >= clock.NEAR:
            return []
        from ..planner import _tutor_relevance
        cat, out = ctx.catalogue, []
        # a step towards our win on the next turn stands at level 3: where the opponent's win comes first, so does the answer
        first = clock.read_seat(self._our_seat(ctx), cat, clock._locked(ctx.view)).turns < race[0][2].turns
        planned = {str(r.action.get("choice")) for r in recs if r.score > 0 and level_of(r) <= 5 and (r.features or {}).get("part") != "interact"
                   and not LACKS.search(str(r.reason))} if first else set()
        if not held:
            return [] if ctx.view.stack else self._keep_card(ctx, spend, race, planned, first)
        opts = actions(state, cat, _tutor_relevance(state, cat))
        costs = [mana_of(ctx.view, n, cat) for _b, n in held]
        buys, name = held[0]
        who, turns, blocked = race[0][0].name, race[0][2].turns, []
        # what brings our win nearer is worth that only in a game that goes on: they all have a turn before our next (F-074, tr-r21 ia-seen-16 Sisay
        # row 160: Selvala for the mana of Cyclonic Rift, with an endless engine in play across the table)
        lives = prod(1.0 - clock.chance(c.turns) for _o, _s, c in race if c.turns < clock.NEAR)
        for c in spend:
            if _casts_commander(c) and any(WITH_COMMANDER in self._rules(ctx, n) for _b, n in held):
                continue                                    # with it that answer costs nothing (F-074, tr-v9 ia-fresh-09 BlueFarm row 140: Tymna waited for the mana
                #                                             of Mindbreak Trap, Fierce Guardianship in hand, and Lotho then took both blue lands)
            if mana is not None and self._leaves(ctx, c, mana, held):
                if other := self._crowds(ctx, c, mana, spend, held):
                    out.append(self.rec({"choice": choice_key(c)}, -150.0, f"{_name(c)} for its tax alone waits: {other} and {name} need that mana", purpose=KEEP,
                                        csi_level=4 if first else 3, any_payment=True))
                continue
            # what the exact payer has refused is not allowed by the card model's own count of the same mana (tr-v9 ia-fresh-08 s0 row 451: Springleaf
            # Drum and its creature were two sources there); only what makes our creatures pay from now on is the card model's to say
            rite = grants_mana((cat.get(_name(c)) or {}).get("rules"))
            loose = mana is None or bool(rite)
            if loose and c["action"] == "cast" and not state.pool and any(pay(state, both(card_cost(_name(c), cat), k)) is not None for k in costs):
                continue
            nexts = [x for x in (apply(state, a, cat) for a in _acts_for_choice(c, opts, state)) if x is not None]
            if not nexts and _casts_commander(c):               # one the model does not play: its price with the tax
                nexts = [x for x in (pay(state, parse(_commander_cost(ctx, _name(c)))),) if x is not None]
            elif not nexts and c["action"] == "cast":           # a spell the model does not play: its price
                nexts = [x for x in (pay(state, card_cost(_name(c), cat)),) if x is not None]
            elif not nexts and c["action"] == "activate":       # an ability the model does not play: its price as printed
                prices = [parse(str(a).split(":")[0]) for a in c.get("playable_abilities") or [] if ":" in str(a)]
                nexts = [x for x in (pay(state, k) for k in prices if k.total) if x is not None]
                if not nexts and prices and all(k.total for k in prices):
                    # offered, so a source the model does not know pays a part (Shang-Chi's mana for abilities), and what it knows the rest
                    nexts = [replace(state, sources=(), pool=())]
            if c["action"] == "cast" and rite:      # Cryptolith Rite: our creatures pay from now on
                nexts = [with_creatures(x, ctx.view.me) for x in nexts]
            if loose and any(pay(without_floating(x), k) is not None for x in nexts for k in costs) or not nexts and c["action"] != "cast":
                if nexts and (other := self._crowded(ctx, c, spend, state, nexts, costs)):
                    out.append(self.rec({"choice": choice_key(c)}, -150.0, f"{_name(c)} for its tax alone waits: {other} and {name} need that mana", purpose=KEEP,
                                        csi_level=4 if first else 3, any_payment=True))
                continue
            if any(r.score > 0 and str(r.action.get("choice")) == str(choice_key(c)) and level_of(r) <= 3 for r in self.shelter(ctx)):
                continue
            # what it makes of the turn's mana is what it costs, without the tax on a commander: Rograkh for {2} is no turn's development (F-074,
            # tr-r21 ia-seen-04 RogThras row 183)
            taxed = (cat.get(_name(c)) or {}).get("mana_value") if _casts_commander(c) else None
            part = 1.0 if taxed is None else min(1.0, float(taxed) / max(1, parse(_commander_cost(ctx, _name(c))).total))
            grows = (c["action"] == "cast" or _casts_commander(c)) and permanent(_name(c), cat)
            blocked.append((c, max(lives * self._gains(ctx, c), clock.chance(turns) * self._shuts_out(ctx, c, race), PLANNED if choice_key(c) in planned else 0.0), part * self._share(state, nexts) if grows else 0.0))
        # holding costs what the permanents that wait would have made of the turn together, not each alone
        # (no more than the mana still there: F-074, tr-r23 ia-fresh-16 Sisay row 106: three of five were left, and Samut and The Cabbage Merchant, five mana
        # together, counted as the whole turn against Cyclonic Rift)
        # (a counterspell stops the win in whatever form it comes and is worth the turn: tr-r18 ia-seen-01 row 476, tr-r16 ia-fresh-04 row 73)
        turn = 0.0 if any(stops_spells(n) for _b, n in held) else DEVELOPS * min(self._left(state), sum(share for _c, _g, share in blocked))
        weighed, hold = [(c, max(gains, turn) if share else gains) for c, gains, share in blocked], clock.chance(turns) * buys
        call = self._open_mana(ctx, name, weighed, hold)
        for c, gains in weighed:
            if self._goes_first(call, gains * posture.f(ctx, "interaction", -1), hold):
                continue
            out.append(self.rec({"choice": choice_key(c)}, -150.0, f"{_name(c)} waits: {who} wins in {turns:.1f} turns, {name} buys {buys:.1f} and needs "
                                f"this mana, the play {gains:.1f}", purpose=KEEP, csi_level=4 if first else 3, any_payment=True))
        return out

    @staticmethod
    def _leaves(ctx: Any, c: dict[str, Any], mana: Any, held: list) -> bool:
        """The exact payer finds this play's price and an answer held paid together, with what the play brings. The card that is cast makes no mana from the
        hand any more (F-074, tr-r23 ia-fresh-01 RogThras row 75: Elvish Spirit Guide, cast for its body, was to pay for Snap)."""
        cat, name = ctx.catalogue, _name(c)
        if c["action"] == "cast":
            here = {str(p.id) for p in ctx.view.me.battlefield}
            mana = replace(mana, sources=tuple(s for s in mana.sources if s.name != name or s.id in here))
        if c["action"] == "cast" or _casts_commander(c):
            prices = [(str((cat.get(name) or {}).get("mana_cost") or "") if c["action"] == "cast" else _commander_cost(ctx, name), name)]
        else:
            prices = [(str(a).split(":")[0], "") for a in c.get("playable_abilities") or [] if ":" in str(a)]
        later = mana.without_floating()
        return any(stays(m, k, card, cost_of(ctx.view, n, cat), spell(n, cat)) for k, card in prices if "{X}" not in k for _b, n in held
                   for m in ((later, mana) if mana.pool else (later,)) if m is later or not ledger.can_pay(later, k, card)) or \
            any(floats_for(mana, k, card, cost_of(ctx.view, n, cat), spell(n, cat)) for k, card in prices for _b, n in held)

    @staticmethod
    def _crowds(ctx: Any, c: dict[str, Any], mana: Any, spend: list, held: list) -> str:
        """``_crowded``, asked of the exact payer."""
        cat, name = ctx.catalogue, _name(c)
        tax = _commander_cost(ctx, name) if _casts_commander(c) and (cat.get(name) or {}).get("mana_value") == 0 else ""
        after = mana.after(tax, name) if parse(tax).total else None
        for o in spend if after is not None else ():
            if o is c or o.get("action") != "cast" or _casts_commander(o) or not permanent(_name(o), cat):
                continue
            price = str((cat.get(_name(o)) or {}).get("mana_cost") or "")
            if any(ledger.beside(mana, price, _name(o), cost_of(ctx.view, n, cat), spell(n, cat)) for _b, n in held) and \
                    not any(ledger.beside(after, price, _name(o), cost_of(ctx.view, n, cat), spell(n, cat)) for _b, n in held):
                return _name(o)
        return ""

    def flash_waits(self, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
        """A creature with flash comes at the end step before our turn, ready for that turn all the same: while a win is within two turns it does not
        take the mana of an answer in our main phase (tr-r20 ia-seen-09 s1 row 31: Faerie Mastermind on the two lands that pay Boseiju's channel).
        Not a step of our own plan, and not a creature another card of ours waits for."""
        v, cat = ctx.view, ctx.catalogue
        theirs = any((x.get("controller") or x.get("owner")) != v.me.name for x in v.stack or ())
        if self.player.goldfish or ctx.kind != "priority" or theirs or not v.my_turn or not v.is_main_phase:
            return []
        quick = [c for c in ctx.choices if c.get("action") == "cast" and "Creature" in ((cat.get(_name(c)) or {}).get("types") or [])
                 and any(FLASH.match(str(r).strip().lower()) for r in (cat.get(_name(c)) or {}).get("rules") or ())]
        planned = {str(r.action.get("choice")) for r in recs if r.score > 0 and level_of(r) <= 5 and (r.features or {}).get("part") != "interact"}
        quick = [c for c in quick if str(choice_key(c)) not in planned]
        state = self._held_mana(ctx) if quick else None
        if state is None:
            return []
        whole, state = state, without_floating(state)
        kept = self.worth_keeping(ctx)
        helps = [n for _b, n in self._helps(ctx, self._race(ctx), state)] if not kept else []

        def with_it(c: dict, name: str, text: str) -> bool:
            if isinstance(state, ledger.Mana):
                price = str((cat.get(_name(c)) or {}).get("mana_cost") or "")
                return ledger.beside(state, price, _name(c), text, spell(name, cat)) or floats_for(whole, price, _name(c), text, spell(name, cat))
            return pay(state, both(card_cost(_name(c), cat), parse(text))) is not None
        out = []
        for c in quick:
            # nothing is lost by waiting: it takes the mana of none of them (F-074, tr-v9 ia-fresh-04 Kinnan row 108: Faerie Mastermind left Swan Song
            # payable, Sink into Stupor not, and Thassa's Oracle came on the next turn)
            short = next((n for n in helps if not with_it(c, n, full_cost(ctx.view, n, cat))), "") if not kept else \
                kept[0][1] if not any(with_it(c, n, text) for _w, n, text in kept) else ""
            if short:
                out.append(self.rec({"choice": choice_key(c)}, -150.0, f"{_name(c)} waits for the end step before our turn: {short} needs this mana", purpose=KEEP,
                                    csi_level=4, any_payment=True))
        return out

    def body_waits(self, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
        """A creature with flash that counters as it enters is an answer in hand (Ertai Resurrected, Subtlety): on an empty stack in our own turn, in its combat
        too (a game against a person on 26 Dec 2026, Kinnan row 97: Subtlety for four mana behind the attack), it is a body and no more. It waits for their turns, and comes at the end step before ours with the same mana, ready for the same turn of ours
        (F-258, tr-r22 ia-seen-04 Sisay row 199, ia-seen-09 Sisay row 305). A step of our plan that leaves mana for another play this turn may
        need the body now."""
        v, cat, mem = ctx.view, ctx.catalogue, ctx.memory.__dict__
        if self.player.goldfish or ctx.kind != "priority" or v.stack:
            return []
        bodies = [c for c in ctx.choices if c.get("action") == "cast" and _name(c) in COUNTER_BODIES
                  and any(FLASH.match(str(r).strip().lower()) for r in (cat.get(_name(c)) or {}).get("rules") or ())]
        if not bodies:
            return []
        if not v.my_turn:
            asked = mem.get(BODY) or (0, ())
            if v.step != "END_TURN" or self.ledger.after.get(v.active_player, v.me.name) != v.me.name:
                return []
            return [self.rec({"choice": choice_key(c)}, 20.0, f"{_name(c)} comes before our turn, as our plan asked: its mana comes back", purpose=KEEP, csi_level=5)
                    for c in bodies if _name(c) in asked[1] and v.turn - asked[0] < 1 + len(v.opponents)]
        csi, race = getattr(ctx, "csi", None), self._race(ctx)
        if not race or csi is not None and csi.base.win_now.won:
            return []
        state = without_floating(self._held_mana(ctx))
        steps = {str(r.action.get("choice")): level_of(r) for r in sorted(recs, key=level_of, reverse=True) if r.score > 0 and level_of(r) <= 5
                 and (r.features or {}).get("part") != "interact"}
        out = []
        for c in bodies:
            level = steps.get(str(choice_key(c)), 6)
            if level <= 3 or not self._payable(ctx, state, _name(c)) or self._works(ctx, _name(c), race) < WORKS or level == 5 and self._goes_on(ctx, c, state):
                continue
            if level == 5:
                mem[BODY] = (v.turn, (*(n for n in (mem.get(BODY) or (0, ()))[1] if n != _name(c)), _name(c)))
            out.append(self.rec({"choice": choice_key(c)}, -150.0, f"{_name(c)} counters as it enters: it waits for their turns, and comes at the end step before "
                                "ours", purpose=KEEP, csi_level=4, any_payment=True))
        return out

    def _goes_on(self, ctx: Any, c: dict[str, Any], state: Any) -> bool:
        """Another play on offer that costs mana is still payable after this cast."""
        cat = ctx.catalogue
        price = str((cat.get(_name(c)) or {}).get("mana_cost") or "")
        for o in ctx.choices:
            if o is c or o.get("action") not in ("cast", "activate") or stops_spells(_name(o)):
                continue
            costs = [str((cat.get(_name(o)) or {}).get("mana_cost") or "")] if o["action"] == "cast" and not _casts_commander(o) else \
                [_commander_cost(ctx, _name(o))] if _casts_commander(o) else [str(a).split(":")[0] for a in o.get("playable_abilities") or [] if ":" in str(a)]
            for k in costs:
                if parse(k).total and (ledger.beside(state, price, _name(c), k, _name(o)) if isinstance(state, ledger.Mana)
                                       else pay(state, both(parse(price), parse(k))) is not None):
                    return True
        return False

    def _keep_card(self, ctx: Context, spend: list[dict], race: list, planned: set[str], first: bool) -> list[Recommendation]:
        """An answer that needs no mana needs a card to exile with it (Force of Will): the cast that takes the last one waits."""
        free = [(b, n) for n in sorted({h.name for h in ctx.view.hand}) if (stops_spells(n) or card_effect(n, ctx.catalogue, hand=True) is not None)
                and self._payable(ctx, None, n) and (b := self._works(ctx, n, race)) >= WORKS]
        if not free:
            return []
        out, (buys, name) = [], max(free, key=lambda x: (x[0], x[1]))
        who, turns = race[0][0].name, race[0][2].turns
        weighed, hold = [(c, max(self._gains(ctx, c), PLANNED if choice_key(c) in planned else 0.0)) for c in spend
                         if c["action"] == "cast" and not any(self._payable(ctx, None, n, _name(c)) for _b, n in free)], clock.chance(turns) * buys
        call = self._open_mana(ctx, name, weighed, hold)
        for c, gains in weighed:
            if not self._goes_first(call, gains * posture.f(ctx, "interaction", -1), hold):
                out.append(self.rec({"choice": choice_key(c)}, -150.0, f"{_name(c)} waits: {who} wins in {turns:.1f} turns, {name} buys {buys:.1f} and "
                                    f"exiles this card, the play {gains:.1f}", purpose=KEEP, csi_level=4 if first else 3, any_payment=True))
        return out

    @staticmethod
    def _open_mana(ctx: Any, answer: str, weighed: list[tuple[dict, float]], hold: float) -> str:
        """Our own play or the answer that it would cost us: where the best play and the answer are worth nearly the same, the seat's strategy says
        (choice.py), once for all the plays of the turn. "": no call, each play stands by its own figure."""
        if not weighed or choice.policy() == "baseline":
            return ""
        gains, best = max((g * posture.f(ctx, "interaction", -1), _name(c)) for c, g in weighed)
        ways = choice.sound("open_mana", play=gains, answer=hold)
        return choice.put(ctx, "open_mana", "play" if gains >= hold else "answer", lambda: ways, (answer,), about={"play": best, "answer": answer}) if len(ways) == 2 else ""

    @staticmethod
    def _goes_first(call: str, gains: float, hold: float) -> bool:
        return gains >= hold if not call else call == "play" and gains >= choice.OUTWEIGHED * hold

    @staticmethod
    def _new_hand_goes(ctx: Any, recs: list[Recommendation], c: dict[str, Any], ours: float, other: float) -> bool:
        """The new hand goes ahead against what it costs us (``other``): by the figures, and where these are near each other by the seat's call, one a turn
        for the card whichever rule asks. What nobody proposes is no way."""
        today = ours >= other
        if choice.policy() == "baseline" or recs and not any(r.score > 0 and str(r.action.get("choice")) == str(choice_key(c)) for r in recs):
            return today
        ways = choice.sound("new_hand", wheel=ours, keep=other)
        return choice.put(ctx, "new_hand", "wheel" if today else "keep", lambda: ways, (_name(c),), about={"wheel": _name(c), "keep": _name(c)}) == "wheel" \
            if len(ways) == 2 else today

    def keep_hand(self, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
        """A spell that gives us a new hand throws the answer away: it waits, unless it brings our win nearer by more than the answer buys."""
        if self.player.goldfish or ctx.kind != "priority" or ctx.view.stack:
            return []
        cat = ctx.catalogue
        wheels = [c for c in ctx.choices if c.get("action") == "cast" and NEW_HAND.search(self._rules(ctx, _name(c)))]
        csi = getattr(ctx, "csi", None)
        if not wheels or csi is not None and csi.base.win_now.won or self._ours_next(ctx):
            return []
        race = self._race(ctx)
        if not race or race[0][2].turns >= clock.NEAR:
            return []
        state = self._mana_state(ctx)
        name_of = {_name(c) for c in wheels}
        buys, name = self._best(ctx, {h.name for h in ctx.view.hand} - name_of, race, without_floating(state) if state is not None else None)
        if not name:
            return []
        who, turns = race[0][0].name, race[0][2].turns
        out = []
        for c in wheels:
            step = any(r.score > 0 and level_of(r) <= 3 for r in recs if str(r.action.get("choice")) == str(choice_key(c)))
            gains = self._gains(ctx, c)
            if not step and not self._new_hand_goes(ctx, recs, c, gains * posture.f(ctx, "interaction", -1), clock.chance(turns) * buys):
                out.append(self.rec({"choice": choice_key(c)}, -150.0, f"{_name(c)} waits: {who} wins in {turns:.1f} turns, {name} in our hand buys "
                                    f"{buys:.1f}, the new hand {gains:.1f}", purpose=KEEP, csi_level=4, any_payment=True))
        return out

    def new_hands(self, ctx: Context, name: str) -> float:
        """How much nearer to their wins the wheel ``name`` brings the opponents, asked before the mana for it is made (exchange.py); without
        end where it throws away an answer that has to be kept, or that this decision's strategy holds for an opponent one piece from winning."""
        card = next((h for h in ctx.view.hand if h.name == name), None)
        m = EVERY_HAND.search(self._rules(ctx, name).lower())
        if self.player.goldfish or m is None:
            return 0.0
        then = copy.copy(ctx)
        then.req = replace(ctx.req, legal=replace(ctx.req.legal, choices=[{"action": "cast", "name": name, "id": getattr(card, "id", None) or name}]))
        st = getattr(ctx, "csi_strategy", None)
        waits = st is not None and st.name == "conserve" and any(h.name in st.answers for h in ctx.view.hand)
        return float("inf") if waits or self.keep_hand(then, []) else sum(g for g, _n in self._brought(ctx, name, m)[1])

    def _brought(self, ctx: Context, name: str, m: re.Match) -> tuple[float, list[tuple[float, str]]]:
        """(how much nearer the new hands bring our win, the same for each opponent)."""
        v, cat, held = ctx.view, ctx.catalogue, [h.name for h in ctx.view.hand]
        locked, ours = clock._locked(v), self._our_seat(ctx)
        seats = [clock.seat_of(o, cat, self.commanders().get(o.name, ()), self.shown(ctx).get(o.name), clock.away(v, o)) for o in v.opponents if getattr(o, "alive", True)]

        def reads(seat: clock.Seat) -> float:
            return clock.read_seat(seat, cat, locked).pressure

        held.remove(name) if name in held else None
        may, there, count = bool(m.group("may")), m.group("where") == "shuffle", DRAWN.get(m.group("n") or "", 0)
        count = count or max([len(held), *(s.hand for s in seats)])
        yard = (lambda s, cards: frozenset()) if there else (lambda s, cards: s.graveyard | set(cards))
        fresh = reads(replace(ours, hand=count, known=frozenset(), graveyard=yard(ours, held)))
        kept = replace(ours, hand=len(held), known=ours.known - {name})
        gain = (max(fresh, reads(kept)) if may else fresh) - reads(ours)
        return gain, [(reads(replace(s, hand=max(count, s.hand) if may else count, known=s.known if may else frozenset(), graveyard=s.graveyard if may else yard(s, ()))) - reads(s),
                       s.name) for s in seats]

    def dear_hand(self, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
        """A new hand for every player is no card advantage of ours (F-077): it waits where the opponents' lines gain more from what they draw
        than ours do, without the cards we throw away. One a plan of ours asks for, or that our own Bowmasters make good, is priced there."""
        if self.player.goldfish or ctx.kind != "priority" or ctx.view.stack:
            return []
        wheels = [(c, EVERY_HAND.search(self._rules(ctx, _name(c)).lower())) for c in ctx.choices if c.get("action") == "cast"]
        csi = getattr(ctx, "csi", None)
        # a step that hardly raises our chance to win next turn is no plan for it (tr-r22 ia-fresh-06 RogSi row 243: Windfall for 0.04 gave Sisay, with an
        # empty hand and Gleaming Splendor, nine cards)
        planned = {str(r.action.get("choice")) for r in [*recs, *self.our_wheel(ctx)] if r.score > 0 and level_of(r) <= 5
                   and float((r.features or {}).get("p_gain", 1.0)) >= P_GAIN}
        wheels = [(c, m) for c, m in wheels if m and str(choice_key(c)) not in planned]
        if not wheels or csi is not None and csi.base.win_now.won:
            return []
        out = []
        for c, m in wheels:
            name = _name(c)
            gain, theirs = self._brought(ctx, name, m)
            total = sum(g for g, _n in theirs)
            if not self._new_hand_goes(ctx, recs, c, gain, total):
                out.append(self.rec({"choice": choice_key(c)}, -150.0, f"{name} waits: the new hands bring the opponents {total:.2f} nearer ({max(theirs)[1]} the most) "
                                    f"and us {gain:.2f}", purpose=KEEP, csi_level=4, any_payment=True))
        return out

    def _helps(self, ctx: Any, race: list, state: Any) -> list[tuple[float, str]]:
        """((turns bought, answer), ...) of all that we can pay for and that helps at all against a win within two turns: what a play that loses nothing by
        waiting leaves payable."""
        if not race or race[0][2].turns >= 2 * clock.NEAR or state is None:
            return []
        answers = [(self._works(ctx, n, race), n) for n in sorted({h.name for h in ctx.view.hand})]
        return sorted((x for x in answers if x[0] > 0 and not self._payable(ctx, None, x[1]) and self._payable(ctx, state, x[1])), key=lambda x: (-x[0], x[1]))

    def keep_home(self, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
        """An attack that taps the creatures whose mana pays for the answer: they stay home. A lethal one is another level's. One that adds nothing to
        the attack stays home for a win that is further away too (F-210, tr-v9 ia-seen-09 Sisay row 155: "all", with Noble Hierarch, 0/1 and the only
        blue source up, An Offer You Can't Refuse and Flusterstorm in hand, and Blue Farm won on the next turn)."""
        if self.player.goldfish or ctx.kind != "attackers":
            return []
        state = self._held_mana(ctx)
        held, race = self._held(ctx, state)
        out = self._home_for(ctx, recs, state, held, race, set()) if held else []
        if out:
            return out
        idle = {str(p.id) for p in ctx.view.me.battlefield if not int(p.power or 0) and not ATTACKS.search(" | ".join(clean(tuple(p.rules or ()))))}
        helps = self._helps(ctx, race, state) if idle else []
        return self._home_for(ctx, recs, state, helps, race, idle) if helps else []

    def _home_for(self, ctx: Context, recs: list[Recommendation], state: Any, held: list, race: list, idle: set[str]) -> list[Recommendation]:
        """``keep_home`` for these answers. An ``idle`` creature costs the attack nothing: it stays for each of them, not only for the best."""
        mine, enough = {str(p.id): p for p in ctx.view.me.battlefield}, all if idle else any
        costs = [mana_of(ctx.view, n, ctx.catalogue) for _b, n in held]
        can = [i for c in ctx.choices for i in [str(choice_key(c))] if i in mine]

        def pays(ids: list[str]) -> bool:
            if isinstance(state, ledger.Mana):
                gone = {i for i in ids if (p := mine.get(i)) is not None and not any("vigilance" in str(r).lower() for r in p.rules or ())}
                left = replace(state, sources=tuple(s for s in state.sources if s.key.removeprefix("relic:") not in gone))
                return enough(ledger.can_pay(left, cost_of(ctx.view, n, ctx.catalogue), spell(n, ctx.catalogue)) for _b, n in held)
            left = list(state.sources)
            for i in ids:
                p = mine.get(i)
                if p is not None and not any("vigilance" in str(r).lower() for r in p.rules or ()):
                    k = next((k for k, x in enumerate(left) if x.name == p.name), None)
                    if k is not None:
                        left.pop(k)
            return enough(pay(replace(state, sources=tuple(left)), c) is not None for c in costs)

        out, why = [], f"{race[0][0].name} wins in {race[0][2].turns:.1f} turns, {held[0][1]} buys {held[0][0]:.1f} and needs their mana"
        for r in recs:
            ids = [i for i in str(r.action.get("attackers") or "").split(",") if i]
            ids = can if ids == ["all"] else ids
            if r.score <= 0 or not ids or not all(i in mine for i in ids) or pays(ids):
                continue
            going: list[str] = []
            for i in sorted(ids, key=lambda i: (-int(mine[i].power or 0), i)):
                if idle and i not in idle or pays([*going, i]):
                    going.append(i)
            if len(going) == len(ids):
                continue
            out.append(Recommendation(r.action, -150.0, f"the attack waits: {why}", r.specialist, features={"part": "interact", "purpose": KEEP, "csi_level": 4}))
            now = {"attackers": ",".join(i for i in ids if i in going)} if going else {"choice": "no"}
            out.append(self.rec(now, max(r.score, 3.0), f"attack without the creatures an answer needs: {why}", purpose=KEEP, csi_level=6))
        return out

    @staticmethod
    def _ours_next(ctx: Any) -> bool:
        """The last opponent's end step: what is untapped now untaps again before anybody else can win."""
        return False
