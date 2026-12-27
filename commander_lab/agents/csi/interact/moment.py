"""The last useful moment for removal: the turn an opponent wins on, in answer to the first thing it does once every
piece of its line is there; and for a Silence: that turn, while a spell it needs is still to be cast. The engine gives no priority with an empty stack in an upkeep, so that is the latest sure moment."""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from .. import choice, parts
from ..arbiter import level_of
from ..cardfacts import LIBRARY_EXILERS, ORACLE, hushes, stops_spells
from ..model import card_cost, parse, pay
from ..plan import RANK, only_our_main
from ..port import WIN_LINE
from ..specialist import _name, _ours_item
from ..stackread import handled
from . import clock, tonight
from .abilities import _devotion
from .aim import STOPS, WORTH, Effect, card_effect, effect_of, killers, may_hit
from .answers import HASTENS, PRICE, STILL, STOP, price, used_from_hand
from .counters import WINS_NOW
from .fetch import WORKS
from .keep import P_GAIN, both
from .lines import clean, lines
from .resolve import ability_found, arrive, read_spell, turns_hand
from .threats import combat_threats


HAND_SIZE = 7
DEAR = 5                         # the mana value from which casting a returned permanent again takes most of a turn
HUSH = "no more spells"
RETURNS = re.compile(r"return target [^|.]*\bfrom your graveyard to the battlefield")
ENDS = re.compile(r"at the beginning of the end step, sacrifice \{this\}")
LESSER = 0.4                     # the share of its best target's worth for which an answer goes at another now
AT_ONCE = 1 / 3                  # turns: a win whose pieces a searcher in play brings is one of the next turn below it: the hand may add what little lacks
OF_A_TURN = 1.0                  # what it is worth at least that they do not win this turn
CALMS = "creatures can't attack this turn"
FROM_HAND = re.compile(r"^(?:[^:]*: )?put (?!a |an |up to |any )[^.]+ from your hand onto the battlefield")
ENTERS = re.compile(r"when(?:ever)? [^,.]{1,40} enters\b", re.I)


def _with_its_land(seat: Any, wins: clock.Clock, catalogue: Any) -> float:
    """The turns to a win whose pieces a searcher in play brings, where one of them may be a land: it comes untapped, and its mana pays for the next search
    (Gaea's Cradle in Bloom Tender's place: seven mana do for two searches of five; for two creatures they do not, tests/test_plan_rank.py)."""
    slots = [s for ln in lines(catalogue) if ln.id == wins.line for s in ln.slots if s.name in wins.missing]
    more = 0.0
    for s in slots:
        for n, c in clock.fillers(catalogue, s, seat.colours):
            if "Land" in (c.get("types") or ()) and any(p.card.fetch is not None and p.card.fetch.finds(c) for p in seat.pieces):
                land = clock.Piece("found", n, clock._card(n, catalogue), 0, 0, False, False, False, True)
                more = max(more, sum(k for k, p in clock.produced(replace(seat, pieces=[*seat.pieces, land]), True) if p is land))
    m = clock.mana(seat)
    return (wins.turns + 1.0) * m / (m + more) - 1.0 if more else wins.turns


class Moment:
    def hush(self, ctx: Context) -> list[Recommendation]:
        """Silence and the like, in the active opponent's main phase: with the spells it can still cast it wins this turn, with what is in
        play and on the stack it does not. Nothing on the stack is stopped by it, so what wins as it resolves is too late for this."""
        v, cat = ctx.view, ctx.catalogue
        if self.player.goldfish or ctx.kind != "priority" or v.my_turn or "MAIN" not in str(v.step):
            return []
        opp = next((o for o in v.opponents if o.name == v.active_player), None)
        cards = [c for c in ctx.choices if c.get("action") in ("cast", "activate") and hushes(self._rules(ctx, _name(c)).split(" | "))
                 and (c["action"] == "activate" or hushes(r for r in self._rules(ctx, _name(c)).split(" | ") if not r.lower().startswith("sacrifice")))]
        if opp is None or not cards:
            return []
        stack = list(v.stack or [])
        if any(_ours_item(ctx, it) and hushes([self._rules(ctx, str(it.get("name")))]) for it in stack):
            return []
        c = min(cards, key=lambda c: (c["action"] != "cast", _name(c)))
        needs = self.needs_spells(ctx, opp, stack)
        if needs is None:
            return []
        self._waits(ctx, c, opp.name, False)
        return [self.rec({"choice": choice_key(c)}, 32.0, f"{_name(c)}: {needs[0]}", purpose=HUSH, csi_level=2, target=opp.name)]

    def _for_this_turn(self, ctx: Context, opp: Any, stack: list[dict]) -> str:
        """The permanent of this player, in play or about to be, that lets it cast from the graveyard and is sacrificed at the end step (Underworld
        Breach): it is there to win now. In rounds 20 to 22 and tr-v9 16 of 24 such turns with a card in hand were won, and what was missing was in that hand
        (F-256, tr-v9 ia-seen-09 Sisay row 166: Sevinne's Reclamation returned it, no Thassa's Oracle in sight, and Silence waited for her)."""
        if not opp.hand_size:
            return ""
        names = [p.name for p in opp.battlefield]
        for i, it in enumerate(stack):
            if (it.get("controller") or it.get("owner")) == opp.name and not it.get("ability_text") and not handled(i, stack):
                name = str(it.get("name"))
                names += [name] + [str(t.get("name")) for t in it.get("targets") or [] if isinstance(t, dict) and RETURNS.search(self._rules(ctx, name).lower())]
        return next((n for n in names if "escape" in clock._card(n, ctx.catalogue).jobs and ENDS.search(self._rules(ctx, n).lower())), "")

    def needs_spells(self, ctx: Context, opp: Any, stack: list[dict]) -> tuple[str, float] | None:
        """(why, the pressure that goes) when the player whose turn it is wins on it with spells it has still to cast, and does not without them,
        after what is on this stack. None: it does not win, or a Silence comes too late."""
        v, cat = ctx.view, ctx.catalogue
        theirs = {str(it.get("name")) for i, it in enumerate(stack) if (it.get("controller") or it.get("owner")) == opp.name and not handled(i, stack)}
        if ORACLE in theirs:
            # it wins with an empty library: the spell that exiles it is still to be cast, or already on the stack and past stopping by this
            if theirs & set(LIBRARY_EXILERS) or int(opp.library_size or 0) <= _devotion(opp) + 2 or not (opp.hand_size or any(
                    "escape" in clock._card(p.name, cat).jobs for p in opp.battlefield)):
                return None
            return f"{opp.name}'s {ORACLE} still needs a spell that exiles the library", OF_A_TURN
        locked = clock._locked(v)
        raw = next((b for b in (getattr(ctx.req, "observation", None) or {}).get("board") or [] if b.get("name") == opp.name), {})
        seat = clock.seat_of(opp, cat, self.commanders().get(opp.name, ()), self.shown(ctx).get(opp.name), clock.away(v, opp))
        # a search in play (Wishclaw Talisman) is no win yet, and its ability goes on under a Silence: the moment is when it is used
        now, casts = tonight.tonight_of(opp, seat, raw), tuple(f for f in seat.found if not f[0].by)
        seat = replace(seat, found=casts)
        for i, it in enumerate(stack):
            if (it.get("controller") or it.get("owner")) != opp.name or handled(i, stack):
                continue
            if FROM_HAND.search(str(it.get("ability_text") or "").lower()):      # the card is not cast: it comes whatever a Silence says (F-342, tr-r24
                seat = arrive(replace(seat, hand=max(0, seat.hand - 1)), str(it.get("source_card") or it.get("name")), cat)      # ia-seen-14 BlueFarm row 174: Talon Gates of Madara)
            elif it.get("ability_text"):                    # a search in play (Wishclaw Talisman) brings its card like a tutor's
                seat = replace(seat, found=seat.found + ability_found(str(it["ability_text"]), str(it.get("source_card") or it.get("name")), cat))
            else:
                seat = arrive(seat, str(it.get("name")), cat)
        seat = replace(seat, found=tuple(f for f in seat.found if not f[0].by))

        graves = [ln for ln in clock.lines(cat) if ln.from_graveyard]

        def read(s: clock.Seat) -> clock.Clock:
            # an engine that casts from the graveyard mills its own library into it: what ends the game lies there
            return tonight.read_tonight(s, cat, now, locked, not tonight.endless(s, cat, locked) or tonight.outlet(s, cat, now, locked)
                                        or any(tonight._in_play(s, ln) for ln in graves))
        wins = read(seat)
        steps = frozenset(str(it.get("name")) for i, it in enumerate(stack) if it.get("ability_text") and (it.get("controller") or it.get("owner")) == opp.name and not handled(i, stack))
        if wins.turns >= 0:
            if not wins.missing and opp.hand_size and tonight.endless(seat, cat, locked) and tonight.turning(seat, cat, now, steps) and not tonight.quiet_outlet(seat, cat, now) \
                    and tonight.colours_left(seat, cat, now):              # colourless mana alone casts next to nothing
                return f"{opp.name} makes mana without end this turn, and what it pays for is still to be cast ({wins.line})", OF_A_TURN
            card = self._for_this_turn(ctx, opp, stack)
            return (f"{card} stays for this turn alone, and {opp.name} casts from the graveyard with it", OF_A_TURN) if card else None
        # an endless engine whose outlet only draws: what kills is still to be cast, unless it is on the stack
        ends = not wins.missing and any(case is not None and case.finish for i, it in enumerate(stack) if not it.get("ability_text") and not handled(i, stack)
                                        for case in [self._opposing(ctx, it, locked)])
        digs = not wins.missing and not ends and tonight.turning(seat, cat, now, steps) and not tonight.quiet_outlet(seat, cat, now)
        # under Underworld Breach every step of the line is a cast from the graveyard, with all of its pieces in play too
        again = not wins.missing and not ends and any(ln.id == wins.line for ln in graves)
        # an army made this turn attacks on the next one, unless a spell still to come gives it haste (F-058, tr-r23 ia-fresh-18 Sisay rows 213 to 223: The
        # Unbeatable Squirrel Girl made a hundred of them, Thrasios dug for Samut, and Silence waited)
        if not wins.missing and not digs and not again and opp.hand_size and "PRECOMBAT" in str(v.step) and self._army_waits(ctx, opp, stack, wins.line):
            return f"{opp.name}'s army has no haste yet, and what gives it is still to be cast ({wins.line})", OF_A_TURN
        if not wins.missing and not digs and not again:
            return None
        # what it still finds without casting: a search that puts the card into play, an ability of a permanent. What it casts from its
        # graveyard (flashback, escape) is cast too
        still = read(replace(seat, hand=0, command=[], pieces=[p for p in seat.pieces if "escape" not in p.card.jobs],
                             found=tuple(f for f in seat.found[len(casts):] if f[1])))
        if not digs and still.turns < 0 and not (still.missing and "to find" in still.why):
            return None
        # a land is played, not cast, unless a search is to bring it (F-342)
        if wins.missing and not digs and all("Land" in ((cat.get(m) or {}).get("types") or ()) and not isinstance(m, clock.Fetched) for m in wins.missing):
            return None
        return f"{opp.name} wins this turn with {', '.join(wins.missing) or ('its graveyard' if again else 'what it draws')} still to be cast ({wins.line}; {wins.why})", \
            max(OF_A_TURN, round(wins.pressure - still.pressure, 3))

    def _army_waits(self, ctx: Context, opp: Any, stack: list[dict], line: str) -> bool:
        """The line in play wins with tokens that one of its permanents doubles, and nothing gives creatures haste, on the battlefield or on the stack."""
        maker = any(clock._card(p.name, ctx.catalogue).doubles is not None for p in opp.battlefield)
        if not maker or line != "army" and not any(clock._card(s.name, ctx.catalogue).doubles is not None for ln in lines(ctx.catalogue) if ln.id == line for s in ln.slots):
            return False
        theirs = [p.name for p in opp.battlefield] + [str(it.get("name")) for it in stack if (it.get("controller") or it.get("owner")) == opp.name]
        return not any(HASTENS.search(self._rules(ctx, n)) for n in theirs)

    def calm(self, ctx: Context) -> list[Recommendation]:
        """An instant that keeps every creature from attacking (Orim's Chant, kicked), at the last look before attackers are declared: the
        active opponent's untapped creatures are lethal for us, the stack is empty, and the kicker can be paid too (tr-r16 ia-seen-05
        row 392: 4 life, two white sources and five Treasures up, and the Chant stayed in the hand)."""
        v, cat = ctx.view, ctx.catalogue
        if self.player.goldfish or ctx.kind != "priority" or v.my_turn or v.stack or v.step not in ("PRECOMBAT_MAIN", "BEGIN_COMBAT"):
            return []
        cards = [c for c in ctx.choices if c.get("action") == "cast" and CALMS in self._rules(ctx, _name(c)).lower()]
        t = next((t for t in combat_threats(v) if t.score >= 0.9 and t.opponent == v.active_player), None) if cards else None
        if t is None:
            return []
        state = self.player._plan_state(ctx)
        for c in cards:
            text = self._rules(ctx, _name(c)).lower()
            kick = re.search(r"\bkicker ((?:\{[^}]+\})+)", text) if "kicked" in text else None
            cost = card_cost(_name(c), cat)
            if state is None or pay(state, both(cost, parse(kick.group(1).upper())) if kick else cost) is None:
                continue
            self._waits(ctx, c, t.opponent, kick is not None)
            return [self.rec({"choice": choice_key(c)}, 410.0, f"{_name(c)}: no creature attacks this turn, {t.opponent}'s {t.why}", purpose=STOP, csi_level=2,
                             target=t.opponent)]
        return []

    @staticmethod
    def _waits(ctx: Context, c: dict, who: str, kicked: bool) -> None:
        """What the prompts after the cast read: whom it names, and whether the reason needs the kicker (True), does without it (False)."""
        ctx.memory.__dict__["csi_hush"] = (ctx.view.turn, _name(c), who)
        ctx.memory.__dict__["csi_kicker"] = (ctx.view.turn, _name(c), kicked)

    def hush_target(self, ctx: Context) -> list[Recommendation]:
        """Orim's Chant names its player."""
        turn, card, who = ctx.memory.__dict__.get("csi_hush") or (None, "", "")
        top = next((it for it in reversed(ctx.view.stack or []) if _ours_item(ctx, it)), None)
        if self.player.goldfish or turn != ctx.view.turn or top is None or top.get("name") != card or top.get("targets"):
            return []
        return [self.rec({"choice": choice_key(c)}, 800.0, f"{card} at {who}: it is their turn", purpose=HUSH, csi_level=2) for c in ctx.choices if _name(c) == who][:1]

    def tonight(self, ctx: Any, opp: Any) -> tuple[clock.Seat, Any]:
        """(the active opponent's seat, what it does this turn with a seat of these pieces)."""
        v, cat = ctx.view, ctx.catalogue
        locked = clock._locked(v)
        raw = next((b for b in (getattr(ctx.req, "observation", None) or {}).get("board") or [] if b.get("name") == opp.name), {})
        seat = clock.seat_of(opp, cat, self.commanders().get(opp.name, ()), self.shown(ctx).get(opp.name), clock.away(v, opp))
        now = tonight.tonight_of(opp, seat, tonight.still(raw, v))

        graves = [ln for ln in clock.lines(cat) if ln.from_graveyard]

        def read(s: clock.Seat) -> clock.Clock:
            # an engine that casts from the graveyard mills its own library into it: what ends the game lies there
            return tonight.read_tonight(s, cat, now, locked, not tonight.endless(s, cat, locked) or tonight.outlet(s, cat, now, locked)
                                        or any(tonight._in_play(s, ln) for ln in graves))
        return seat, read

    def early(self, ctx: Context) -> list[Recommendation]:
        """A permanent in play that searches for the piece the win still needs (Wishclaw Talisman) is used at its owner's first priority: the last
        moment for our removal is before, in that turn's upkeep if we are asked there, or as the turn before it ends."""
        v, cat = ctx.view, ctx.catalogue
        if self.player.goldfish or ctx.kind != "priority" or v.my_turn and v.step != "POSTCOMBAT_MAIN":
            return []
        ends = v.step == "POSTCOMBAT_MAIN" and not v.stack
        opp = next((o for o in v.opponents if o.name == (self.ledger.after.get(v.active_player) if ends else v.active_player)), None)
        if opp is None or not getattr(opp, "alive", True) or not ends and v.my_turn:
            return []
        seat = clock.seat_of(opp, cat, self.commanders().get(opp.name, ()), self.shown(ctx).get(opp.name), clock.away(v, opp))
        by = {f[0].by for f in seat.found if f[0].by}
        spots = [p for p in opp.battlefield if str(p.id) in by and (ends or not p.tapped)]
        shots = [(c, e) for c in ctx.choices if (c.get("action") == "cast" or any("hannel" in str(a) for a in c.get("playable_abilities") or []))
                 and (e := card_effect(_name(c), cat, hand=True)) is not None and not e.damage] if spots else []
        if not shots:
            return []
        if ends:
            locked = clock._locked(v)

            def read(s: clock.Seat) -> clock.Clock:
                return clock.read_seat(s, cat, locked)
        else:
            seat, read = self.tonight(ctx, opp)
        wins, best = read(seat), None
        for c, e in shots:
            for p in spots:
                if may_hit(e, p):
                    then = read(clock.without(seat, str(p.id), e.to))
                    gain = wins.pressure - then.pressure
                    if wins.turns < clock.NEAR <= then.turns - wins.turns + clock.NEAR / 2 and gain >= STILL + self._exiles(ctx, _name(c)) and (best is None or gain > best[0]):
                        best = (gain, c, p, then)
        if best is None:
            return []
        gain, c, p, then = best
        ctx.memory.__dict__["csi_moment"] = (v.turn, _name(c), str(p.id))
        return [self.rec(used_from_hand(c), 30.0 + 5.0 * min(gain, 3.0), f"{_name(c)} at {p.name}: it finds {opp.name}'s last piece as its turn begins "
                         f"({wins.line}: {wins.turns:.1f} turns, {then.turns:.1f} without it)", purpose=STOP, csi_level=2, target=p.name)]

    def comes_again(self, ctx: Any, name: str, who: str) -> bool:
        """Our answer only returns its target to a hand, it is not that player's turn, and they win on it with any one of their permanents cast
        again: the mana it costs them is lost only when it goes on their turn (``strike``)."""
        v, cat = ctx.view, ctx.catalogue
        e, opp = card_effect(name, cat, hand=True), next((o for o in v.opponents if o.name == who), None)
        if e is None or e.to != clock.HAND or opp is None or v.active_player == who:
            return False
        seat = clock.seat_of(opp, cat, self.commanders().get(who, ()), self.shown(ctx).get(who), clock.away(v, opp))
        return all(clock.read_seat(clock.without(seat, str(p.id), e.to), cat, clock._locked(v)).turns < clock.NEAR for p in opp.battlefield if may_hit(e, p))

    def engine_out(self, ctx: Context) -> list[Recommendation]:
        """An opposing permanent that draws cards on every player's turn (Consecrated Sphinx) goes on ours, where its loss is worth more than the answer:
        each turn that we wait brings its cards. One that is only returned must be dear enough to cost its owner a turn (F-131, tr-r18
        ia-fresh-02 RogThras row 45: Snap stayed in the hand and a clone was cast)."""
        v, best, calls = ctx.view, None, choice.policy() != "baseline"
        if self.player.goldfish or ctx.kind != "priority" or not v.my_turn or v.stack or not v.is_main_phase:
            return []
        csi = getattr(ctx, "csi", None)
        if csi is not None and csi.base.win_now.won or clock.read_seat(self._our_seat(ctx), ctx.catalogue, clock._locked(v)).turns < clock.NEAR:
            return []
        for c in ctx.choices:
            name = _name(c)
            e = card_effect(name, ctx.catalogue, hand=True) if c.get("action") == "cast" else None
            if e is None or e.damage:
                continue
            cost = price(name, "", self._rules(ctx, name)) + self._exiles(ctx, name)
            for o in v.opponents:
                for p in o.battlefield:
                    dear = int((p.card or {}).get("mana_value") or 0) >= DEAR
                    if clock._card(p.name, ctx.catalogue).draws and may_hit(e, p) and (e.to != clock.HAND or dear):
                        gain = self._values(ctx, e.to).get(str(p.id), 0.0)
                        if (gain >= cost or calls) and (best is None or gain - cost > best[0]):
                            best = (gain - cost, c, p, o, gain, cost)
        if best is None or calls and not self._goes_now(ctx, best[1], best[2], best[3], best[4], best[0] >= 0):
            return []
        _net, c, p, o, gain, cost = best
        ctx.memory.__dict__["csi_moment"] = (v.turn, _name(c), str(p.id))
        return [self.rec({"choice": choice_key(c)}, 62.0, f"{_name(c)} at {p.name} ({o.name}): it draws on every turn, worth {gain:.2f} against {cost:.2f}",
                         purpose=STOP, csi_level=5, target=p.name)]

    def _goes_now(self, ctx: Any, c: dict[str, Any], p: Any, o: Any, gain: float, today: bool) -> bool:
        """The best shot of the prompt, asked once: by the seat's call where there is one, by its figures otherwise."""
        call = self.removal_call(ctx, _name(c), "land" if c.get("action") != "cast" else "", p.name, o.name, gain)
        return call == "now" if call else today

    def not_yet(self, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
        """On our own turn nobody else can win: an instant that returns an opponent's permanent to a hand does more on its owner's turn, against the
        win or before it is cast again (F-142, F-156: Into the Flood Maw at a tapped Sisay, Chain of Vapor at Kinnan). What stops our own
        plays goes now, and so does an overload that is worth it: the mana for one alone does not send the card at one permanent (tr-r21 ia-fresh-07
        Sisay row 163: Cyclonic Rift at Rhystic Study). Our own spell on the stack is no reason either, nor a step of a plan that hardly raises our
        chance to win next turn (tr-r22 ia-seen-06 RogSi row 69), nor the general adviser's level for a danger: it is stopped on their turn."""
        v = ctx.view
        if self.player.goldfish or ctx.kind != "priority" or not v.my_turn \
                or any(not _ours_item(ctx, it) and not it.get("ability_text") for it in v.stack or []):       # a trigger of theirs is no reason
            return []
        out, now = [], {str(r.action.get("choice")) for r in self.engine_out(ctx)}
        for c in ctx.choices:
            name = _name(c)
            if str(choice_key(c)) in now or c.get("action") == "land":      # Otawara as the land of the turn, its channel only listed with it
                continue
            e = card_effect(name, ctx.catalogue, hand=True) if c.get("action") == "cast" or any("hannel" in str(a) for a in c.get("playable_abilities") or []) else None
            asks = [r for r in recs if str(r.action.get("choice")) == str(choice_key(c)) and r.score > 0 and r.specialist != "land"]
            strong = [r for r in asks if level_of(r) <= 5 and float((r.features or {}).get("p_gain", 1.0)) >= P_GAIN]
            if e is None or e.to != clock.HAND or not asks or any(r.specialist != "staple" for r in strong) or "overload" in self._rules(ctx, name) and self.overload(ctx, recs, []) \
                    or any(may_hit(e, p) and STOPS.search(" | ".join(clean(tuple(p.rules or ())))) for o in v.opponents for p in o.battlefield):
                continue
            out.append(self.rec({"choice": choice_key(c)}, -1000.0, f"{name} waits for the turn of whose permanent it returns", purpose="keep an answer",
                                csi_level=2 if strong else 4))
        return out

    def no_slower(self, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
        """Removal asked for by its general value alone, on an opponent's turn, waits where the opponent it would hit is as near a win without that
        permanent, what they have on the stack counted (F-072, tr-r17 ia-fresh-06 row 80: Chain of Vapor, our only answer, at a copy of Sisay in
        reply to Gamble, which finds another way in the same time) and its owner has no mana left to use it this turn. It is still there for the turn somebody wins on (``strike``)."""
        v, cat = ctx.view, ctx.catalogue
        if self.player.goldfish or ctx.kind != "priority" or v.my_turn:
            return []
        out, stack, killing = [], list(v.stack or []), None
        for c in ctx.choices:
            name = _name(c)
            e = card_effect(name, cat, hand=True) if c.get("action") == "cast" or any("hannel" in str(a) for a in c.get("playable_abilities") or []) else None
            asks = [r for r in recs if str(r.action.get("choice")) == str(choice_key(c)) and r.score > 0]
            if e is None or e.damage or not asks or any(level_of(r) <= 5 for r in asks) or stops_spells(name) and any(not _ours_item(ctx, it) for it in stack):
                continue
            worth = self._values(ctx, e.to)
            spots = [(worth.get(str(p.id), 0.0), p.name, p, o) for o in v.opponents for p in o.battlefield if may_hit(e, p)]
            if not spots:
                continue
            _w, _n, p, o = max(spots, key=lambda x: x[:2])                 # where ``aim`` sends it
            killing = killers(ctx) if killing is None else killing
            if str(p.id) in killing or STOPS.search(" | ".join(clean(tuple(p.rules or ())))):
                continue
            # at a permanent of a player whose turn it is not: it answers nothing now, whatever lies on the stack (tr-r22 ia-seen-15 row 92: Snapback
            # at Kinnan in Hashaton's upkeep). The player whose turn it is may have one worth it too, and nearly as much: then it is aimed there (F-001,
            # tr-r23 ia-fresh-20 RogThras row 53: Cyclonic Rift, held for Wishclaw Talisman, went at Kraum of a player three turns from a win)
            if e.to == clock.HAND and o.name != v.active_player and not any(str(r.action.get("choice")) == str(choice_key(c)) for r in self.last_call(ctx)):
                here = [x for x in spots if x[3].name == v.active_player and x[0] >= max(WORTH + self._exiles(ctx, name), LESSER * _w)]
                if not here:
                    out.append(self.rec({"choice": choice_key(c)}, -150.0, f"{name} waits for the turn of {o.name}, whose {p.name} it returns", purpose="keep an answer",
                                        csi_level=4))
                    continue
                _w, _n, p, o = max(here, key=lambda x: x[:2])
                ctx.memory.__dict__["csi_moment"] = (v.turn, name, str(p.id))
            seat = clock.seat_of(o, cat, self.commanders().get(o.name, ()), self.shown(ctx).get(o.name), clock.away(v, o))
            for i, it in enumerate(stack):
                if (it.get("controller") or it.get("owner")) == o.name and not it.get("ability_text") and not handled(i, stack):
                    seat = arrive(seat, str(it.get("name")), cat)
            raw = next((b for b in (getattr(ctx.req, "observation", None) or {}).get("board") or [] if b.get("name") == o.name), {})
            if o.name == v.active_player and tonight.mana_left(seat, tonight.tonight_of(o, seat, raw)) >= clock.FIND_COST:
                continue                                    # it still has a turn to lose with it (tr-r20 ia-fresh-05 row 144: Sisay, six mana up)
            now, then = (clock.read_seat(s, cat, clock._locked(v)).turns for s in (seat, clock.without(seat, str(p.id), e.to)))
            if now < clock.NEAR and then - now < WORKS and not any(str(r.action.get("choice")) == str(choice_key(c)) for r in self.last_call(ctx)):
                out.append(self.rec({"choice": choice_key(c)}, -150.0, f"{name} waits: without {p.name} {o.name} wins in {max(then, 0.0):.1f} turns, with it in "
                                    f"{max(now, 0.0):.1f}", purpose="keep an answer", csi_level=4))
        return out

    def before_discard(self, ctx: Context) -> list[Recommendation]:
        """The end of the turn of an opponent who is about to discard down to seven with the permanent in play that makes a win of it, and the
        mana for it untapped (Hashaton, Scarab's Fist and {2}{U}): it leaves now, and is not back before the discard (tr-r20 ia-seen-06)."""
        v, cat = ctx.view, ctx.catalogue
        opp = next((o for o in v.opponents if o.name == v.active_player), None)
        if self.player.goldfish or ctx.kind != "priority" or opp is None or v.stack or v.step != "END_TURN" or int(opp.hand_size or 0) <= HAND_SIZE:
            return []
        seat = clock.seat_of(opp, cat, self.commanders().get(opp.name, ()), self.shown(ctx).get(opp.name), clock.away(v, opp))
        up = sum(n for n, p in clock.produced(replace(seat, pieces=[p for p in seat.pieces if not next(x for x in opp.battlefield if str(x.id) == p.id).tapped])))
        spots = [p for ln in lines(cat) if ln.hand and ln.only and ln.deck == seat.deck and up >= ln.mana for p in opp.battlefield if any(s.name == p.name for s in ln.slots)]
        shots = [(c, p) for c in ctx.choices if (c.get("action") == "cast" or any("hannel" in str(a) for a in c.get("playable_abilities") or []))
                 and (e := card_effect(_name(c), cat, hand=True)) is not None and not e.damage for p in spots if may_hit(e, p)]
        if not shots:
            return []
        c, p = min(shots, key=lambda x: (price(_name(x[0]), "land" if x[0].get("action") != "cast" else "", self._rules(ctx, _name(x[0]))), _name(x[0])))
        ctx.memory.__dict__["csi_moment"] = (v.turn, _name(c), str(p.id))
        return [self.rec(used_from_hand(c), 30.0, f"{_name(c)} at {p.name}: {opp.name} discards to hand size with the mana for its ability up",
                         purpose=STOP, csi_level=2, target=p.name)]

    def last_call(self, ctx: Context) -> list[Recommendation]:
        """The end of the turn before ours: our mana comes back before anyone else acts, so removal costs its card alone. It goes to the permanent
        whose loss slows the opponents the most, where that is worth more than the card."""
        v = ctx.view
        if self.player.goldfish or ctx.kind != "priority" or v.my_turn or v.stack or v.step != "END_TURN" \
                or self.ledger.after.get(v.active_player, v.me.name) != v.me.name:
            return []
        best, calls = None, choice.policy() != "baseline"
        for c in ctx.choices:
            e = card_effect(_name(c), ctx.catalogue, hand=True) if c.get("action") == "cast" or any(
                "hannel" in str(a) for a in c.get("playable_abilities") or []) else None
            if e is None or e.damage:
                continue
            worth = self._values(ctx, e.to)
            cost = price(_name(c), "land" if c.get("action") != "cast" else "", self._rules(ctx, _name(c))) + self._exiles(ctx, _name(c))
            for o in v.opponents:
                for p in o.battlefield:
                    gain = worth.get(str(p.id), 0.0) - cost
                    if (gain > 0 or calls) and may_hit(e, p) and (best is None or (gain, p.name) > (best[0], best[2].name)):
                        best = (gain, c, p, o, cost)
        if best is None or calls and not self._goes_now(ctx, best[1], best[2], best[3], best[0] + best[4], best[0] > 0):
            return []
        gain, c, p, o, cost = best
        ctx.memory.__dict__["csi_moment"] = (v.turn, _name(c), str(p.id))
        return [self.rec(used_from_hand(c), 20.0 + 5.0 * min(gain, 3.0), f"{_name(c)} at {p.name} ({o.name}) before our turn begins: worth "
                         f"{gain + cost:.2f} against {cost:.2f}, and the mana comes back", purpose=STOP, csi_level=5, target=p.name)]

    @staticmethod
    def _only_now(ctx: Any, name: str) -> Effect | None:
        """What a card that can be cast in our own main phase alone does to an opposing permanent: a sorcery, or a permanent as it enters."""
        c = (ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}
        types, rules = set(c.get("types") or []), [str(r) for r in c.get("rules") or []]
        if "Land" in types or not only_our_main(name, ctx.catalogue):
            return None
        said = (effect_of(r) for r in rules if "Sorcery" in types or ENTERS.match(r))
        return next((e for e in said if e is not None and not e.damage), None)

    def before_theirs(self, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
        """Our main phase, and an opponent whose turn comes before our next one has a win in play. What answers it at instant speed waits for that
        turn (``strike``); a card that only our own main phase can cast (Gilded Drake) answers it now or never (F-270, tr-r22 ia-fresh-16
        Kinnan row 226: Sisay's Ioreth and Marvin in play, and a set-up took the mana). Not before a win of our own, nor before an engine of
        ours that runs from its next step on (Eternal Witness, Snap and Gaea's Cradle)."""
        v, cat = ctx.view, ctx.catalogue
        if not parts.on(RANK) or self.player.goldfish or ctx.kind != "priority" or not v.my_turn or v.stack or not v.is_main_phase:
            return []
        csi, line = getattr(ctx, "csi", None), ctx.memory.__dict__.get(WIN_LINE) or {}
        shots = [(c, e) for c in ctx.choices if c.get("action") == "cast" and (e := self._only_now(ctx, _name(c))) is not None]
        if not shots or csi is not None and csi.base.win_now.won or line.get("turn") == v.turn or \
                any((r.features or {}).get("engine_now") and r.score > 0 for r in recs):
            return []
        locked, best = clock._locked(v), None
        for o in v.opponents:
            if not getattr(o, "alive", True):
                continue
            seat = clock.seat_of(o, cat, self.commanders().get(o.name, ()), self.shown(ctx).get(o.name), clock.away(v, o))
            wins = clock.read_seat(seat, cat, locked)
            # a searcher in play brings the missing pieces itself on that turn (F-270, tr-r24 ia-fresh-11 Kinnan row 126: Sisay with eight mana, and
            # our set-up went on with Gilded Drake in hand)
            brought = bool(wins.missing) and all(isinstance(m, clock.Fetched) for m in wins.missing) and _with_its_land(seat, wins, cat) < AT_ONCE
            if not brought and (wins.turns >= 0 or wins.missing):
                continue
            for c, e in shots:
                for p in o.battlefield:
                    if not may_hit(e, p):
                        continue
                    then = clock.read_seat(clock.without(seat, str(p.id), e.to), cat, locked)
                    gain = wins.pressure - then.pressure
                    if then.turns >= (wins.turns + WORKS if brought else 0) and gain >= PRICE * WINS_NOW and (best is None or gain > best[0]):
                        best = (gain, c, p, o, wins, then)
        if best is None:
            return []
        gain, c, p, o, wins, then = best
        ctx.memory.__dict__["csi_moment"] = (v.turn, _name(c), str(p.id))
        return [self.rec({"choice": choice_key(c)}, 30.0 + 5.0 * min(gain, 3.0), f"{_name(c)} at {p.name}: {o.name} wins on its next turn ({wins.line}) and "
                         f"without it that line is broken; only our main phase can cast it", purpose=STOP, csi_level=2, target=p.name)]

    def strike(self, ctx: Context) -> list[Recommendation]:
        """Our removal at the piece without which the active opponent does not win this turn. The last card of a line that
        gives up its caster's hand for mana (Lion's Eye Diamond beside Hashaton, or Hashaton beside it) is met while it is on the stack: once it is in
        play nobody gets to act before the hand is gone (F-232, tr-r24 ia-seen-10 BlueFarm row 101: Chain of Vapor and Into the Flood Maw held)."""
        v, cat = ctx.view, ctx.catalogue
        if self.player.goldfish or ctx.kind != "priority":
            return []
        opp = next((o for o in v.opponents if o.name == v.active_player), None)
        shots = [(c, e) for c in ctx.choices if (c.get("action") == "cast" or any("hannel" in str(a) for a in c.get("playable_abilities") or []))
                 and (e := card_effect(_name(c), cat, hand=True)) is not None and not e.damage] if opp is not None else []
        stack = list(v.stack or [])
        if not shots or stack and (_ours_item(ctx, stack[-1]) or handled(len(stack) - 1, stack)):
            return []
        seat, read = self.tonight(ctx, opp)
        top = stack[-1] if stack and not stack[-1].get("ability_text") and (stack[-1].get("controller") or stack[-1].get("owner")) == opp.name else None
        if top is not None and turns_hand(str(top.get("name")), seat, cat):
            for c, e in shots:
                p = next((p for p in opp.battlefield if may_hit(e, p) and not turns_hand(str(top.get("name")), clock.without(seat, str(p.id), e.to), cat)), None)
                if p is not None:
                    ctx.memory.__dict__["csi_moment"] = (v.turn, _name(c), str(p.id))
                    return [self.rec(used_from_hand(c), 45.0, f"{_name(c)} at {p.name}: {opp.name} gives up the hand for the win as {top.get('name')} resolves, and "
                                     f"not without {p.name}", purpose=STOP, csi_level=2, target=p.name)]
        wins = read(seat)
        # not this turn, or a piece is still to come: its spell or its first use is a later moment. But where what is in play searches for each of them
        # and one search is on the stack, the next one's mana is what they win with: an untapped source of much of it goes now, or taps for it
        # (tr-v9 ia-fresh-06 Kinnan row 172: Sisay's second search and Gaea's Cradle, Boseiju kept because "only 2 lands in play")
        dry = wins.missing and wins.turns <= -1.0 and stack and stack[-1].get("ability_text") and read_spell((str(stack[-1]["ability_text"]),), False).found
        if wins.turns >= 0 or wins.missing and not dry:
            return []
        gives = {str(q.id) for n, q in clock.produced(seat) if n > 1} if dry else set()
        # what entered with an ability that is on the stack has done its part: the ability resolves without it (tr-r24 ia-seen-10 BlueFarm row 103)
        done = {str(it.get("source_card") or it.get("name")) for it in stack if re.match(r"when(?:ever)? .{1,60}? enters\b", str(it.get("ability_text") or "").lower())}
        best = None
        for c, e in shots:
            for p in opp.battlefield:
                if not may_hit(e, p) or p.name in done or dry and (p.tapped or str(p.id) not in gives):
                    continue
                then = read(clock.without(seat, str(p.id), e.to))
                gain = wins.pressure - then.pressure
                if (then.turns >= 0 or dry and then.turns - wins.turns >= clock.NEAR / 2) and gain >= PRICE * WINS_NOW and (best is None or gain > best[0]):
                    best = (gain, c, p, then)
        if best is None:
            return []
        gain, c, p, then = best
        ctx.memory.__dict__["csi_moment"] = (v.turn, _name(c), str(p.id))
        return [self.rec(used_from_hand(c), 30.0 + 5.0 * min(gain, 3.0), f"{_name(c)} at {p.name}: {opp.name} wins this turn ({wins.line}) "
                         + (f"and without it has not the mana for {' and '.join(wins.missing)}" if dry else f"and without it in {then.turns:.1f} turns"), purpose=STOP, csi_level=2, target=p.name)]
