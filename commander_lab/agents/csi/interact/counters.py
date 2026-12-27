"""When a spell on the stack is worth an answer of ours: what it brings its caster (resolve.py) against what the answer costs us.

An opponent's spell counts by the pressure it adds to their lines. One aimed at ours counts by what we would lose: the pressure our
own spell brings, or the permanent it removes. A spell that wins or completes a line is ``Answers.stop_win``'s, and what is aimed at
a win of ours under way ``Protection.protect_win``'s: both go before this. Everything is read from the public board and our hand.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from ..cardfacts import ABILITY_COUNTERS, COPIES, COUNTER_BODIES, REDIRECTS, can_counter, hushes, stops_spells
from ..card_use import PACT
from ..specialist import _name, _ours_item
from ..stackread import handled, names_target
from .. import choice, pact, posture
from . import clock, onslaught, tonight
from ..answer_facts import free_beside, enters_and_takes, may_hit
from .aim import card_effect
from .answers import DISRUPT, PRICE, STOP, answer_options, fodder, price, stand_in, still_to_come, storm_share, tax_share
from .fetch import WORKS
from .graves import PRICE as GRAVE
from .lines import read
from .redirects import turns_abilities
from .resolve import FINISH, worth
from .shut import SILENCED

KEEP = "keep an answer"
WINS_NOW = 1 / 3                 # of an answer's later use when a spell wins this turn unless it is stopped: two of three such did
COMES = 0.5                      # of `clock.chance`: 23 of 100 clocks below half a turn won on the next turn (1,348 looks, rounds 14 to 17)
ESCAPE = 3                       # other cards a spell cast from the graveyard under Underworld Breach exiles
LOST = 0.5                       # of the price of an answer that is free beside our commander, when that commander is what would go
STEP = 1.0                       # what a spell of ours is worth that carries out a line under way: half a win of this turn, for one not proved
LIKELY = 0.5                     # our own chance to win on our next turn from which an answer in hand is the guard of it
FIRM = 0.2                       # the price of a card that makes our spells uncounterable for the turn: it stops nothing of theirs, and mostly draws a card
FIRM_TURN = re.compile(r"spells you control can't be countered this turn")
SOME = 0.34                      # of a storm: with three or more of its kind on the stack one counterspell stops nothing
LATER = 0.25                     # of the nearest other opponent's pressure: what our last answer is kept for


@dataclass(frozen=True)
class Case:
    """One opposing spell on the stack and what stopping it is worth."""
    item: dict
    gain: float
    why: str
    ours: bool = False           # it is aimed at something of ours
    turns: float = 99.0          # its caster's clock once it resolves
    before: float = 99.0         # and if it does not
    missing: tuple[str, ...] = ()     # the pieces the caster's line still needs then
    finish: bool = False         # its caster means to win with it this turn
    now: bool = False            # the caster's own turn runs: below 0 it wins this turn
    own: float = -1.0            # our own clock once our spell it is aimed at resolves: below 0 that spell wins, or is a step of a win
    frees: bool = False          # an opposing answer: stopping it lets another answer through to the spell it guards
    last: bool = False           # once it has resolved we cannot pay for an answer this turn (shut.py)


class Countering:
    def replaces(self) -> frozenset:
        """The stack adviser counters by a fixed danger for each card; counter_by_clock and protect_win answer the same question."""
        return frozenset() if self.player.goldfish else frozenset({"stack"})

    def _our_seat(self, ctx: Any) -> clock.Seat:
        return replace(clock.seat_of(ctx.view.me, ctx.catalogue, self.our_commanders(ctx), taken=clock.away(ctx.view, ctx.view.me)), known=frozenset(h.name for h in ctx.view.hand))

    def our_commanders(self, ctx: Any) -> tuple[str, ...]:
        """As announced before the game: the board lists those in the command zone only, and with both in play we read as a player with no line at
        all (F-053, tr-r22 ia-seen-08 Sisay row 168: nothing was gained by the end of a Cursed Totem that shut Sisay)."""
        said = tuple(n for n in str(getattr(getattr(self.player, "info", None), "commander", None) or "").split(" + ") if n and n != "unknown")
        return said or tuple(ctx.view.me.commanders or ())

    def meets_all(self, ctx: Any, name: str) -> bool:
        """The answer deals with a storm spell and its copies together: it has storm itself, takes any number of spells, or stops the storm while
        that is still to resolve."""
        text = self._rules(ctx, name).lower()
        return "any number of target spells" in text or re.search(r"(?:^|\| )storm\b|\b(?:counter|exile) all\b", text) is not None or name in ABILITY_COUNTERS and any(
            str(it.get("ability_text") or "").lower().startswith("storm") and not _ours_item(ctx, it) for it in ctx.view.stack or [])

    def given_up(self, ctx: Any, name: str) -> float:
        """What our clock loses with the permanent it costs least to sacrifice for the answer (Louisoix's Sacrifice, Flare of Denial)."""
        ours = fodder(ctx.view, name, ctx.catalogue) or stand_in(ctx.view, name, ctx.catalogue)
        if not ours:
            return 0.0
        seat, locked = self._our_seat(ctx), clock._locked(ctx.view)
        now = clock.read_seat(seat, ctx.catalogue, locked).pressure
        from ..creature_price import note, price
        lost, _p, _i, gone = min((round(max(0.0, now - clock.read_seat(clock.without(seat, str(p.id)), ctx.catalogue, locked).pressure), 3), price(ctx, p), str(p.id), p) for p in ours)
        note(ctx, name, gone)           # the prompt after the cast takes this one (F-348)
        return lost

    def cases(self, ctx: Any, abilities: bool = False) -> list[Case]:
        """Every opposing spell on the stack that no answer stands against, the one most worth stopping first. ``abilities``: those too, whether
        or not an answer to one is offered."""
        v, cat = ctx.view, ctx.catalogue
        stack = list(v.stack or [])
        mine = {i for i, it in enumerate(stack) if _ours_item(ctx, it)}
        spells = [str(stack[i].get("name")) for i in mine if not stack[i].get("ability_text")]
        perms = {str(p.id): p for p in v.me.battlefield}
        locked, out, abilities = clock._locked(v), [], abilities or self.stops_abilities(ctx) or self.redirects_offered(ctx)
        for i, it in enumerate(stack):
            if i in mine or it.get("ability_text") and not abilities or handled(i, stack):
                continue
            if it.get("ability_text"):
                w = self.ability_worth(ctx, it, locked)
                if w is not None:
                    gain, turns, before, line, missing = w
                    out.append(Case(it, gain, f"{it.get('controller') or it.get('owner')} from {before:.1f} to {turns:.1f} turns ({line})", turns=turns,
                                    before=before, missing=missing, now=turns < 0 <= before))
                continue
            name = str(it.get("name"))
            guarded = self._guarded(ctx, i, stack, mine, locked)
            if guarded is not None:
                spell = guarded.item
                if storm_share(ctx, it) > 0.0:
                    out.append(replace(guarded, item=it))
                elif sum(names_target(o, str(spell.get("name"))) and stops_spells(str(o.get("name"))) for o in stack if not o.get("ability_text")) == 1:
                    # its copies beat the answer to that spell whatever we do with the original: the spell itself needs another
                    out.append(replace(guarded, frees=False, why=f"the answer to it falls to {it.get('name')}'s copies: {guarded.why.split(': ', 1)[-1]}"))
                continue
            kept = self._guards_ours(ctx, i, stack, mine)
            if kept is not None and kept.gain > 0:
                out.append(kept)
                continue
            hit = next((n for n in spells if names_target(it, n)), None)
            taken = next((perms[str(t.get("id"))] for t in it.get("targets") or [] if str(t.get("id")) in perms), None)
            if hit is not None:
                w = worth(v.me, hit, cat, self.our_commanders(ctx), frozenset(h.name for h in v.hand), locked)
                step = ctx.memory.__dict__.get("csi_steps")
                runs = v.my_turn and step is not None and step[0] == v.turn and hit in step[1]
                # of our own storm spell only the original goes (F-246, tr-r22 ia-fresh-08 row 235: Mental Misstep took one of ten Flusterstorms, and
                # the blue for Mindbreak Trap was the loop's)
                left = storm_share(ctx, next(stack[i2] for i2 in sorted(mine) if str(stack[i2].get("name")) == hit and not stack[i2].get("ability_text")))
                out.append(Case(it, round((max(w.gain, STEP) if runs else w.gain) * left, 3), f"our {hit} " + ("is a step of the line under way" if runs and w.gain < STEP else
                                                                                                f"brings us from {w.before:.1f} to {w.turns:.1f} turns"), True,
                                own=-1.0 if runs and w.gain < STEP else w.turns))
            elif taken is not None:
                e = card_effect(name, cat)
                if e is not None and (not e.damage or 0 < int(taken.toughness or 0) <= e.damage + int(getattr(taken, "damage", 0) or 0)):     # Dismember kills too
                    seat = self._our_seat(ctx)
                    now, then = clock.read_seat(seat, cat, locked), clock.read_seat(clock.without(seat, str(taken.id), e.to), cat, locked)
                    out.append(Case(it, round(now.pressure - then.pressure, 3), f"our {taken.name} goes: from {now.turns:.1f} to {then.turns:.1f} turns", True))
            elif not stops_spells(name) or name in COUNTER_BODIES:
                case, taking = self._opposing(ctx, it, locked), self._takes_on_entering(ctx, it, locked)
                case = taking if taking is not None and (case is None or taking.gain > case.gain) else case
                if case is not None:
                    out.append(case)
        out = [replace(c, gain=round(c.gain * share, 3)) if (share := storm_share(ctx, c.item)) < 1.0 else c for c in out]
        return sorted(out, key=lambda c: (-c.gain, c.frees, str(c.item.get("name"))))

    def _takes_on_entering(self, ctx: Any, it: dict, locked: Any) -> Case | None:
        """A permanent spell that takes a permanent away as it enters names no target yet: it is worth the best it can take from us, while
        nobody else at its caster's table is nearer to a win than we are, for that player it goes at first (tr-r23 ia-seen-24 Kinnan row 290:
        Deadpool, against Kinnan beside Basalt Monolith, was worth what his body does for Sisay)."""
        v, cat = ctx.view, ctx.catalogue
        e = enters_and_takes((cat.get(str(it.get("name"))) or {}).get("rules") or ())
        caster = it.get("controller") or it.get("owner")
        if e is None or caster in (None, v.me.name):
            return None
        seat = self._our_seat(ctx)
        now = clock.read_seat(seat, cat, locked)
        if any(c.turns < now.turns for c in clock.clocks(v, cat, self.commanders(), self.shown(ctx)) if c.opponent != caster):
            return None
        best = None
        for p in v.me.battlefield:
            if not may_hit(e, p):
                continue
            then = clock.read_seat(clock.without(seat, str(p.id), e.to), cat, locked)
            gain = round(now.pressure - then.pressure, 3)
            if gain > 0 and (best is None or gain > best.gain):
                best = Case(it, gain, f"it can take our {p.name}: from {now.turns:.1f} to {then.turns:.1f} turns", True)
        return best

    def _opposing(self, ctx: Any, it: dict, locked: Any, seen: Any = None) -> Case | None:
        """What the spell brings its caster: this turn, while that is the caster's own. ``seen``: the caster as it would be, with less."""
        v = ctx.view
        opp = next((o for o in v.opponents if o.name == (it.get("controller") or it.get("owner"))), None)
        if opp is None:
            return None
        board = (getattr(ctx.req, "observation", None) or {}).get("board") or []
        raw = tonight.still(next((b for b in board if b.get("name") == opp.name), {}), v) if v.active_player == opp.name else None
        w = worth(seen or opp, str(it.get("name")), ctx.catalogue, self.commanders().get(opp.name, ()), locked=locked, shown=self.shown(ctx).get(opp.name), raw=raw, taken=clock.away(v, opp),
                  back=next((str(t.get("name")) for t in it.get("targets") or [] if isinstance(t, dict)), ""))
        if raw is not None and w.gain < FINISH:
            seat = clock.seat_of(seen or opp, ctx.catalogue, self.commanders().get(opp.name, ()), self.shown(ctx).get(opp.name), clock.away(v, opp))
            if why := onslaught.kills(v, seen or opp, seat, raw, str(it.get("name")), ctx.catalogue):
                return Case(it, FINISH, f"{opp.name} wins this turn: {why}", turns=-1.0, before=max(0.0, w.before), now=True)
        if raw is not None and seen is None and w.turns >= 0 and (last := self.shut_out(ctx, it)) is not None:
            return Case(it, max(w.gain, last[2]), f"after it we cast nothing on {opp.name}'s turn" if last[1] >= SILENCED else f"with it each answer of ours costs {last[1]} more, too much for {opp.name}'s turn", turns=w.turns, before=w.before, now=True, last=True)
        return Case(it, w.gain, f"{opp.name} from {w.before:.1f} to {w.turns:.1f} turns ({w.line})", turns=w.turns, before=w.before, missing=w.missing, finish=w.finish, now=raw is not None)

    def _guarded(self, ctx: Any, i: int, stack: list[dict], mine: set[int], locked: Any) -> Case | None:
        """``stack[i]`` is an opposing answer to an answer: what it guards is an opposing spell, and worth what that spell is."""
        if not stops_spells(str(stack[i].get("name"))):
            return None
        for j, it in enumerate(stack[:i]):
            if it.get("ability_text") or not stops_spells(str(it.get("name"))) or not names_target(stack[i], str(it.get("name"))):
                continue
            for k, spell in enumerate(stack[:j]):
                if k not in mine and not spell.get("ability_text") and not stops_spells(str(spell.get("name"))) and names_target(it, str(spell.get("name"))):
                    if handled(k, stack):           # another answer stands against that spell, and this one guards nothing any more (tr-v9 ia-seen-08 RogSi
                        return None                 # row 160: Mindbreak Trap had Basalt Monolith, and Misdirection went at Force of Will)
                    case = self._opposing(ctx, spell, locked)
                    if case is not None and case.gain > 0:
                        whose = "our" if j in mine else f"{it.get('controller') or it.get('owner')}'s"
                        return replace(case, why=f"it guards {spell.get('name')} from {whose} {it.get('name')}: {case.why}", frees=True)
        return None

    def _guards_ours(self, ctx: Any, i: int, stack: list[dict], mine: set[int]) -> Case | None:
        """``stack[i]`` is an opposing answer to an answer of ours that is aimed at no spell: to a Silence on the turn of a player who wins with
        spells still to cast, or to a removal without whose target they do not win this turn. It is worth what ours stops (tr-v9 ia-fresh-14
        Sisay row 65: Sink into Stupor took Silence back, "the most on the stack is Thrasios", and Deflecting Swat was free)."""
        v = ctx.view
        opp = next((o for o in v.opponents if o.name == v.active_player), None)
        if opp is None or not stops_spells(str(stack[i].get("name"))):
            return None
        for j in sorted(mine):
            ours, name = stack[j], str(stack[j].get("name"))
            if j > i or ours.get("ability_text") or not names_target(stack[i], name):
                continue
            at = {str(t.get("id")) for t in ours.get("targets") or [] if isinstance(t, dict)}
            aimed = next((p for p in opp.battlefield if str(p.id) in at), None)
            if hushes((ctx.catalogue.get(name) or {}).get("rules") or ()):
                needs = self.needs_spells(ctx, opp, [it for k, it in enumerate(stack) if k != j and k != i])
                gain, why = (needs[1], needs[0]) if needs is not None else (0.0, "")
            elif aimed is not None and (e := card_effect(name, ctx.catalogue)) is not None:
                now, read = self.tonight(ctx, opp)
                wins, then = read(now), read(clock.without(now, str(aimed.id), e.to))
                holds = not e.damage and wins.turns < 0 <= then.turns and not wins.missing
                gain, why = (max(STEP, round(wins.pressure - then.pressure, 3)), f"without {aimed.name} {opp.name} does not win this turn") if holds else (0.0, "")
            else:
                continue
            if gain > 0:
                return Case(stack[i], gain, f"our {name} goes with it: {why}", turns=-1.0, now=True, frees=True)
        return None

    def _turns_on(self, ctx: Any, redirect: str, case: Case) -> bool:
        """The redirect has another target for the answer it takes: the spell it guards, or the redirect itself. Or it takes an ability that
        does nothing for its controller elsewhere (redirects.py)."""
        if case.item.get("ability_text"):
            return turns_abilities(redirect, ctx.catalogue) and self.turns_away(ctx, case.item)
        name = str(case.item.get("name"))
        return case.frees and any(can_counter(name, n, ctx.catalogue) for n in
                                  [redirect, *(str(it.get("name")) for it in ctx.view.stack or [] if not it.get("ability_text") and it is not case.item
                                               and not _ours_item(ctx, it) and not names_target(case.item, str(it.get("name"))))])

    def _options(self, ctx: Any, item: dict, pieces: bool = False) -> list[tuple[dict, str, str]]:
        """The offered answers to it; ``pieces``: also for a card of a line of ours, where the game ends otherwise. Pact of Negation is one when our next upkeep pays for it: every source of ours has untapped by then, or when we win before it."""
        out = answer_options(ctx, item, False, pieces)
        if item.get("ability_text") or any(cn == PACT for _c, cn, _how in out) or not can_counter(PACT, str(item.get("name")), ctx.catalogue):
            return out
        c = next((c for c in ctx.choices if c.get("action") == "cast" and _name(c) == PACT), None)
        return out + [(c, PACT, "pact")] if c is not None and (pact.payable(ctx, PACT) or pact.never_due(ctx, PACT)) else out

    def comes_back(self, ctx: Any, name: str, case: Case) -> bool:
        """Its caster can cast it again at once from the graveyard (Underworld Breach in play): the mana for it is left, three other cards are
        there to exile, or will be, and the answer does not exile the spell."""
        opp = next((o for o in ctx.view.opponents if o.name == (case.item.get("controller") or case.item.get("owner"))), None)
        if case.ours or case.item.get("ability_text") or opp is None or not any("escape" in read(tuple(p.rules or (p.card or {}).get("rules") or ())).jobs for p in opp.battlefield) \
                or re.search(r"exile (?:it instead|any number of target spells|target spell)", self._rules(ctx, name).lower()):
            return False
        card = (ctx.catalogue.get(str(case.item.get("name"))) if ctx.catalogue is not None else None) or {}
        raw = next((b for b in (getattr(ctx.req, "observation", None) or {}).get("board") or [] if b.get("name") == opp.name), {})
        seat = clock.seat_of(opp, ctx.catalogue, self.commanders().get(opp.name, ()), taken=clock.away(ctx.view, opp))
        if tonight.mana_left(seat, tonight.tonight_of(opp, seat, raw)) < int(card.get("mana_value") or 0):
            return False
        mills = sum(1 for it in ctx.view.stack or [] if it is not case.item and not it.get("ability_text") and (it.get("controller") or it.get("owner")) == opp.name
                    and re.search(r"\bmills? ", self._rules(ctx, str(it.get("name"))).lower()))
        return len(opp.graveyard or []) + ESCAPE * mills >= ESCAPE

    @staticmethod
    def later(ctx: Any, name: str, case: Case) -> float:
        """The part of an answer's price that is left when this spell may be its last use: nothing the line still needs could be
        stopped with it, and its caster wins this turn, or on its next as often as such clocks do. A caster who wins this
        turn without the spell as well is not stopped by the answer, so all of the price stays, but for the spell they finish with."""
        if case.finish or case.last:
            return WINS_NOW
        if case.ours or case.now and case.before < 0 or case.turns > clock.NEAR or any(can_counter(name, m, ctx.catalogue) for m in case.missing if not isinstance(m, clock.Fetched)):
            return 1.0
        return WINS_NOW if case.now and case.turns < 0 else 1.0 - clock.chance(case.turns)

    @staticmethod
    def wins_anyway(case: Case) -> bool:
        """Its caster stands before a win with the spell and without it, and does not finish with it: countering it changes nothing that counts, and the
        answer is wanted for what they win with (F-068, tr-r24 ia-seen-09 BlueFarm row 237: Pact of Negation at Green Sun's Zenith, "Sisay from -1.0 to
        -1.0 turns"; the upkeep took the turn, and Silence stayed in the hand)."""
        return not case.ours and not case.finish and not case.last and not case.frees and not case.item.get("ability_text") and case.now and case.before < 0 and case.turns < 0

    def past_countering(self, ctx: Any, name: str) -> set[str]:
        """The opponents whose engine is in play with an ability that wins with its mana: a counterspell stops nothing there and is not kept for
        them (tr-r20 ia-seen-08 RogSi row 126: An Offer waited for Kinnan beside Basalt Monolith while Squirrel Girl was fetched)."""
        if card_effect(name, ctx.catalogue, hand=True) is not None or name in ABILITY_COUNTERS:
            return set()
        return {o.name for o, seat, c in self._race(ctx) if c.turns < 0 and any(ln.id == c.line and ln.outcome != "win" for ln in clock.lines(ctx.catalogue))
                and tonight.quiet_outlet(seat, ctx.catalogue, tonight.Tonight(frozenset(p.id for p in seat.pieces)))}

    def only_stop(self, ctx: Any, name: str, race: list | None = None) -> float:
        """The chance of the win that comes next at the table, where this answer is all we hold against it; 0 where it does not stop that one, or
        another does (tr-r20 ia-seen-07 Blue Farm row 179: Red Elemental Blast saved Necropotence with Sisay's engine in play, Derevi blue)."""
        race = self._race(ctx) if race is None else race
        if not race or race[0][2].turns >= clock.NEAR or self._works(ctx, name, race) < WORKS:
            return 0.0
        state = self.player._plan_state(ctx)
        if any(h.name != name and (stops_spells(h.name) or card_effect(h.name, ctx.catalogue, hand=True) is not None)
               and self._works(ctx, h.name, race) >= WORKS and (self._payable(ctx, state, h.name) or free_beside(ctx, h.name)) for h in ctx.view.hand):
            return 0.0
        return min(1.0, clock.chance(race[0][2].turns))

    @staticmethod
    def _sure_next(ctx: Any) -> float:
        """Our chance to win on our next turn by the card model, where it is the likely course."""
        p = float(getattr(getattr(getattr(ctx, "csi", None), "base", None), "p_next", 0.0) or 0.0)
        return p if p >= LIKELY else 0.0

    def note_step(self, ctx: Any, verdict: Any) -> None:
        """Remember this turn's casts that a line of ours carries out (levels 1 to 3 of the decision)."""
        from ..arbiter import decided_level
        ch = next((c for c in ctx.choices if choice_key(c) == str(verdict.action.get("choice"))), None)
        if self.player.goldfish or ch is None or ch.get("action") != "cast" or verdict.lead != "csi" or not ctx.view.my_turn or decided_level(verdict) not in (1, 3):
            return
        mem = ctx.memory.__dict__
        if (mem.get("csi_steps") or (None,))[0] != ctx.view.turn:
            mem["csi_steps"] = (ctx.view.turn, set())
        mem["csi_steps"][1].add(_name(ch))

    def _answer_call(self, ctx: Any, case: Case, card: str, cost: float) -> bool:
        """Whether the answer goes at a spell that wins nothing this turn: where what it stops and what the card is worth later stand near each other, both are
        sound, and the seat's strategy says (choice.py). A step of a win of ours is guarded whatever it says; and a card that stops nothing of what its
        caster still needs, on the last turn before the win, has no later to be kept for."""
        today = case.gain >= cost
        if choice.policy() == "baseline" or case.ours and case.own < 0 or self.later(ctx, card, case) < 1.0:
            return today
        ways = choice.sound("answer", spend=case.gain, keep=cost)
        base = getattr(getattr(ctx, "csi", None), "base", None)
        if len(ways) == 2 and not case.ours and base is not None and base.p_next >= choice.LEAST_CHANCE:
            # a win of our own is likely enough for the card to stand behind it: whom our answers are for is one call for the whole game
            return choice.put(ctx, "reserve", "anybody" if today else "own_win", lambda: choice.options("reserve", "own_win", "anybody"), game=True,
                              about={"own_win": card, "anybody": card, "at": str(case.item.get("name"))}) == "anybody"
        at = str(case.item.get("id") or case.item.get("name"))
        return choice.put(ctx, "answer", "spend" if today else "keep", lambda: ways, (at, card, *(w.name for w in ways)),
                          about={"spend": card, "keep": card, "at": str(case.item.get("name"))}) == "spend"

    @staticmethod
    def _takes_commander(ctx: Any, case: Case) -> bool:
        """The spell is aimed at the one commander of ours in play: the answer that is free beside it costs its mana from then on, until the
        commander has been paid for again (F-333, tr-r23 ia-fresh-05 Kinnan rows 33 and 112: Deadly Rollick and Dismember at Kinnan, Fierce
        Guardianship free, and it was kept for later)."""
        ours = {str(p.id) for p in ctx.view.me.battlefield if p.is_commander or p.name in (ctx.view.me.commanders or ())}
        return case.ours and len(ours) == 1 and any(isinstance(t, dict) and str(t.get("id")) in ours for t in case.item.get("targets") or [])

    def wins_tonight(self, ctx: Any) -> bool:
        """The opponent whose turn runs wins on it with what is in play and the mana that is left."""
        opp = next((o for o in ctx.view.opponents if o.name == ctx.view.active_player), None)
        if opp is None or str(ctx.view.step) in ("END_TURN", "CLEANUP"):
            return False
        seat, read = self.tonight(ctx, opp)
        return read(seat).turns < 0

    def wins_this_turn(self, ctx: Any) -> bool:
        """``wins_tonight``, or with an opposing spell or ability on the stack that nothing stands against."""
        return self.wins_tonight(ctx) or any(c.now and c.turns < 0 and not c.ours for c in self.cases(ctx, abilities=True))

    def counter_by_clock(self, ctx: Context) -> list[Recommendation]:
        """The cheapest answer that is worth less than what it stops, and a veto on every other. Our last answer is kept for the
        nearest other opponent unless this spell is worth a good part of what they have. A win, or the defence of
        one, goes first (level 2 and above)."""
        if ctx.kind != "priority" or self.player.goldfish or not ctx.view.stack:
            return []
        abilities, turns = self.stops_abilities(ctx), self.redirects_offered(ctx)
        offered = [c for c in ctx.choices if c.get("action") == "cast" and (stops_spells(_name(c)) or _name(c) in ABILITY_COUNTERS
                                                                                      or self.takes_from_graveyard(ctx, _name(c)))]
        copies = any(c.get("action") == "cast" and _name(c) in COPIES for c in ctx.choices)
        firm = [c for c in ctx.choices if c.get("action") == "cast" and "Instant" in ((ctx.catalogue.get(_name(c)) or {}).get("types") or [])
                and FIRM_TURN.search(self._rules(ctx, _name(c)).lower())]
        if not offered and not copies and not firm or not any(not _ours_item(ctx, it) and (abilities or turns or not it.get("ability_text")) for it in ctx.view.stack):
            return []
        out, best, cases = [], "", self.cases(ctx)
        if cases:
            top = cases[0]
            best = f"the most on the stack is {top.item.get('name')} ({top.gain:.2f}: {top.why})"
        turn_of = next((c.turns for o, _s, c in self._race(ctx) if o.name == ctx.view.active_player), 9.0) if cases else 9.0
        wins_now = bool(cases) and self.wins_tonight(ctx)
        let_go = False                                          # a call of the seat let a spell go that was worth more than the answer: none goes at a smaller one
        for case in cases:
            # a piece of our own win is given up only for a spell whose loss takes this turn's win away: RogThras read as near without Kinnan, and Thassa's
            # Oracle went for him (tr-r21 ia-seen-16 BlueFarm, played on: branch-v13-ia-oracle row 202)
            stops = not case.ours and (case.finish or case.now and case.turns < 0 <= case.before)
            if not case.ours and not case.finish and (turn_of < min(clock.NEAR, case.turns) or wins_now and case.turns >= 0) and ctx.view.active_player != (
                    case.item.get("controller") or case.item.get("owner")):
                # another player's spell on the turn of the one who may win on it: it digs for an answer, and what we hold is for that turn (F-069,
                # tr-r21 ia-seen-08 Kinnan row 110: Mental Misstep at Hashaton's Brainstorm, with Sisay's win under way). A win on the turn under way
                # comes before any on its caster's next, however near that one reads (F-327, tr-r23 ia-fresh-02 Hashaton row 126: An Offer You Can't Refuse
                # took RogSi's Demonic Consultation, cast against Sisay's win)
                continue
            if self.wins_anyway(case):
                continue
            opts = [(price(cn, how, self._rules(ctx, cn)) / tax_share(ctx, cn, case.item), i, c, cn, how)
                    for i, (c, cn, how) in enumerate(self._options(ctx, case.item, stops)) if case.ours or cn not in REDIRECTS or self._turns_on(ctx, cn, case)]
            opts = [(p * (LOST if how == "commander" and self._takes_commander(ctx, case) else 1.0), i, c, cn, how) for p, i, c, cn, how in opts
                    if not self.comes_back(ctx, cn, case)]
            for c in offered:
                if self.takes_from_graveyard(ctx, _name(c)) and (hit := self.grave_answer(ctx, case)):
                    ctx.memory.__dict__["csi_grave_target"] = (ctx.view.turn, hit, case.item.get("controller") or case.item.get("owner"))
                    opts.append((GRAVE, len(opts), c, _name(c), f"exiles {hit}"))
            if case.ours and not case.item.get("ability_text") and stops_spells(str(case.item.get("name"))):
                # our spells can't be countered this turn (Veil of Summer): the counterspell resolves and does nothing (F-206, tr-r21 ia-fresh-05 RogThras
                # row 66: Fierce Guardianship took Green Sun's Zenith, and Veil was cast for its card a moment later)
                opts += [(FIRM, len(opts), c, _name(c), "our spells can't be countered") for c in firm]
            if not opts:
                continue
            if not case.finish and not (case.now and case.turns < 0):          # the creature given up for it is a piece of ours too
                opts = [(p + (self.given_up(ctx, cn) if how == "sacrifice" else 0.0), i, c, cn, how) for p, i, c, cn, how in opts]
            # what meets every copy is worth the whole storm, any other answer the one part of it that it stops
            part = storm_share(ctx, case.item)
            hits = {o[3]: self.hits_instead(ctx, o[3], case) for o in opts}
            cost, _i, c, cn, how = min(opts, key=lambda o: (o[0] * (part if self.meets_all(ctx, o[3]) else 1.0) - hits[o[3]][0], o[1]))
            if hits[cn][0] > 0:
                case = replace(case, gain=round(case.gain + hits[cn][0], 3), why=f"{case.why}, and {hits[cn][1]} instead")
            if 0.0 < part < 1.0 and self.meets_all(ctx, cn):
                case = replace(case, gain=round(case.gain / part, 3))
            if case.now and not case.ours and not case.finish and not case.last and case.turns >= clock.NEAR:
                # it wins neither on this turn nor on its caster's next, which comes after ours, and we win on ours as often as a win that is there is won: the answer
                # guards that one (tr-v9 ia-fresh-09 RogSi row 190: Fierce Guardianship at Demonic Tutor, our own win known for the turn after)
                case = replace(case, gain=round(case.gain * (1.0 - clock.chance(0.0) * self._sure_next(ctx)), 3))
            caster = case.item.get("controller") or case.item.get("owner")
            wide = [h.name for h in ctx.view.hand if h.name != cn and stops_spells(h.name) and price(h.name, "") >= PRICE and h.name not in REDIRECTS]
            if not case.ours and not wide and cost >= PRICE:
                past = self.past_countering(ctx, cn)
                others = max((r["pressure"] for r in self.read_clock(ctx) if r["seat"] != caster and r["seat"] not in past), default=0.0)
                cost = max(cost, LATER * others)
            cost *= self.later(ctx, cn, case)
            if case.ours and case.own >= 0 and (soon := self.only_stop(ctx, cn)) > 0:
                case = replace(case, gain=round(case.gain * (1.0 - soon), 3))          # our spell brings nothing in a game that ends before
                cost = max(cost, LATER * max((r["pressure"] for r in self.read_clock(ctx)), default=0.0))
            if not case.ours and not case.finish and not case.last and not (case.now and case.turns < 0):
                cost = max(cost, still_to_come(cn, how, self._rules(ctx, cn), len(wide)) / tax_share(ctx, cn, case.item)
                           * (1.0 - COMES * (1.0 - self.later(ctx, cn, case))))
            if not case.finish and not case.last and not (case.now and case.turns < 0):       # (what stops a win of this turn is no matter of taste)
                cost *= posture.f(ctx, "expenditure", -1) * posture.f(ctx, "disruption", 1 if case.ours else -1)
                # a card that its own rules refuse here is no way to draw: the record named a "spend" that was not played (tr-r24 ia-fresh-23 RogSi row 214)
                if let_go or any(r.action.get("choice") == choice_key(c) for r in self.pact_guard(ctx)):
                    continue
                if not self._answer_call(ctx, case, cn, cost):
                    let_go = case.gain >= cost
                    continue
            elif case.gain < cost:
                continue
            name = str(case.item.get("name"))
            # an answer reserved for our own line stays so only while that line wins no later than theirs
            wins = case.now and case.turns < 0
            first = case.ours or case.turns < clock.read_seat(self._our_seat(ctx), ctx.catalogue, clock._locked(ctx.view)).turns
            out = [self.rec({"choice": choice_key(c)}, 30.0 + 5.0 * min(case.gain, 3.0), f"counter {name} with {cn} ({how}): {case.why}, worth "
                             f"{case.gain:.2f} against {cost:.2f}", purpose=STOP if wins else DISRUPT, csi_level=2 if wins else 3 if first else 6, target=name, at=self.place(ctx, case.item))]
            ctx.memory.__dict__["csi_counter_target"] = (ctx.view.turn, name)
            offered = [o for o in offered if o is not c]
            break
        if not copies and not abilities and all(it.get("ability_text") or _ours_item(ctx, it) for it in ctx.view.stack):
            return out                                      # only a redirect could answer here: what else it is cast for is for its own rules
        useless = {_name(c) for c in offered if cases and all(self.comes_back(ctx, _name(c), case) for case in cases)}
        # one of many copies is no answer to a storm: whatever calls the original a win, the rest of them do its work (F-135, tr-r22 ia-seen-02 Kinnan row
        # 363: Pact of Negation at one Brain Freeze of ten)
        opposing = [it for it in ctx.view.stack if not _ours_item(ctx, it) and not it.get("ability_text")]
        many = bool(opposing) and all(storm_share(ctx, it) < SOME for it in opposing) and not any(r.score > 0 for r in out)
        why = {_name(c): "they cast it again from the graveyard" if _name(c) in useless else "its copies do the work without it" for c in offered
               if _name(c) in useless or many and not self.meets_all(ctx, _name(c))}
        return out + [self.rec({"choice": choice_key(c)}, -1000.0, f"{_name(c)} waits: {why.get(_name(c)) or best or 'nothing here needs an answer'}", purpose=KEEP,
                               csi_level=2 if _name(c) in why else 6)
                for c in offered if _name(c) not in COUNTER_BODIES]            # one may be cast as the creature it is
