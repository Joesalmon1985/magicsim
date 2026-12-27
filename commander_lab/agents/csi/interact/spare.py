"""An answer spent as something else: discarded, exiled for a free spell, imprinted, played as a land or cast as a mere creature.

What each card is worth to us is counted in turns by one clock: what our own win loses without it, and what it takes from the
opponent nearest to winning, by the chance that they win on their next turn at all. The part does not say what to give up: when the
pick is an answer, or pays for one, it leaves only the cards that cost less and that nobody asks to keep, and the planners' order stands among them.
A redirect is never offered instead: the clock has no price for it. Opening hands, a verified win and a planned payment are none of its business.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import replace
from typing import Any

from ...competitive.combo import hand_cost_prompt
from ...competitive.roles import role_of
from ...generalist.core import Context, Recommendation, choice_key
from ...generalist.specialists import pending_source, target_intent
from ..arbiter import level_of
from ..capability import facts
from ..cardfacts import REDIRECTS, can_counter, combo_lines, hushes, stops_spells
from ..given_up import ANSWER, FROM_HAND
from ..decks import COLOURS_ALONE          # Silas Renn beside RogSi is no use for a land (tr-r24 ia-seen-05 s1 row 159)
from ..model import Src, card_cost, parse, pay
from ..own_pieces import _already
from ..pact import payable as debt_paid
from ..specialist import _commander_cost, _name, _ours_item
from ..win_search import grants_mana
from . import clock
from .aim import card_effect
from .answers import price
from .fetch import WORKS
from .keep import DEVELOPS, both, mana_of, permanent, with_creatures
from .lines import clean
from .resolve import arrive

SPARE = "keep the answer card"
LIKE = 0.05                      # turns by which another answer must cost less: there the clock compares like with like
LESS = 0.1                      # turns by which another card must cost less
WHOLE = 1.0                     # and an answer, before it goes in the place of a card that is none
SMALL_X = 2                     # an X spell cast for less is no use for the mana of a land
ANY = 0.5                       # turns, for each unit of its price (answers.py), that a counterspell is worth while nobody is near: some win is stopped with it
LANDS = 3                       # a deck of cheap spells plays from three
AGAIN = 0.5                      # a second answer to the same win is worth half of the first, and so on


_LATE = re.compile(r"if an opponent cast (?:two|three|four) or more spells this turn, you may pay \{0\}", re.I)


def silences(name: str, cat: Any) -> bool:
    """An instant after which they, or the one it names, cast nothing more this turn."""
    card = (cat.get(name) if cat is not None else None) or {}
    return "Instant" in (card.get("types") or ()) and hushes(clean(tuple(str(r) for r in card.get("rules") or ())))


def is_answer(name: str, cat: Any) -> bool:
    return stops_spells(name) or card_effect(name, cat, hand=True) is not None or silences(name, cat)


def _pays(ctx: Any) -> bool:
    """The prompt asks for the card of our hand that a spell exiles instead of its mana (Force of Will)."""
    return FROM_HAND.match(str(getattr(ctx.req, "message", "") or "")) is not None


def free_late(name: str, cat: Any) -> bool:
    """A trap that costs nothing once an opponent has cast its number of spells in the turn: a win is such a turn, whatever our lands (Kinnan
    exiled Mindbreak Trap for Force of Negation with two lands, and lost to a win of a dozen spells, tr-r20 ia-fresh-07 row 40)."""
    return any(_LATE.search(str(r)) for r in ((cat.get(name) if cat is not None else None) or {}).get("rules") or ())


IDLE = 0.4                      # of an answer that nothing can pay for before our sources untap
_BACK = re.compile(r"put (?:a|two|three|\w+) cards? from your hand on (?:the )?(?:top|bottom) of your library")
_SHOCK = re.compile(r"as \{this\} enters, you may pay 2 life\. if you don't, it enters tapped\.?")


def makes(name: str, cat: Any, many: bool = False) -> frozenset[str] | None:
    """The colours a land in the hand taps for at once; None when it enters tapped, needs a condition or is no plain mana land. ``many``: two or more
    opponents are left, which is the condition of Sea of Clouds."""
    card = (cat.get(name) if cat is not None else None) or {}
    text = " | ".join(clean(tuple(str(r) for r in card.get("rules") or ())))
    text = _SHOCK.sub("", text)             # a shockland comes untapped for its 2 life
    text = text.replace("{this} enters tapped unless you have two or more opponents", "") if many else text
    if "Land" not in (card.get("types") or []) or "Creature" in card["types"] or "enters tapped" in text:
        return None
    if any(re.match(r"\{t\}(?:, pay 1 life)?: add one mana of any color(?: in your commander's color identity)?\.?$", r) for r in text.split(" | ")):
        return frozenset("wubrg")           # City of Brass, Command Tower (tr-r20 ia-seen-05 row 37)
    got = frozenset(x for x in "wubrg" for r in text.split(" | ") if r.startswith("{t}: add") and "{" + x + "}" in r.split("add", 1)[1])
    return got or None


class Sparing:
    def _untapped(self, ctx: Any) -> Any:
        """Our mana with every source of ours up again."""
        s = self.player._plan_state(ctx)
        return None if s is None else replace(s, sources=(*s.sources, *(x for x in s.tapped if not x.one_shot)), tapped=(), pool=())

    def _ready(self, ctx: Any) -> Any:
        """Our mana as it is now, without what floats: what the opponents' next turns leave us."""
        s = self.player._plan_state(ctx)
        return None if s is None else replace(s, pool=())

    def _answer_worth(self, ctx: Any, names: list[str], race: list, taken: tuple = ()) -> dict[str, float]:
        """The turns each answer in the hand takes from the nearest win, by its chance: the best in full, the next for half, and one whose debt
        loses us the game (Pact of Negation) for the turns to come alone. ``taken``: the cards that leave the hand with this one. A Silence stops some win as a
        counterspell does (F-130, tr-r24 ia-fresh-21 s3 row 123: the one card of eight without a worth, it was discarded)."""
        if not race:
            return {}
        state, odds = self._untapped(ctx), clock.chance(race[0][2].turns)
        got = sorted(((self._works(ctx, n, race) * (1.0 if debt_paid(ctx, n) else IDLE), n) for n in names
                      if is_answer(n, ctx.catalogue) and (self._payable(ctx, state, n, taken) or free_late(n, ctx.catalogue))),
                     key=lambda x: (-x[0], x[1]))
        return {n: w for i, (b, n) in enumerate(got) if (w := odds * b * AGAIN ** i + (ANY * price(n, "") if stops_spells(n) or silences(n, ctx.catalogue) else 0.0)) > 0}

    def _feeds(self, ctx: Any, name: str, worth: dict[str, float], taken: tuple = ()) -> float:
        """What the answers lose that nothing pays for any more without this card: the last blue one beside Force of Negation. Our sources
        untap only after the turns in which the others can win (tr-r22 ia-seen-16 BlueFarm row 259: the free counterspell stayed alone, F-153).
        Not all of it: the next blue card we draw pays for it again. IDLE is what such an answer is worth everywhere on this page; counted as worth
        nothing, Force of Will went for Snapback and a Brain Freeze of no line stayed (F-065 again, tr-r20 ia-seen-07 Blue Farm row 58)."""
        now = self._ready(ctx)
        return (1.0 - IDLE) * sum(w for n, w in worth.items() if n != name and not free_late(n, ctx.catalogue) and self._payable(ctx, now, n, taken)
                   and not self._payable(ctx, now, n, (*taken, name)))

    def reserves(self, ctx: Any, names: list[str], held: bool = True) -> dict[str, float]:
        """For card_worth.py: what each card takes from the nearest win, itself and as the last fuel of an answer. ``held``: they are our hand's, valued
        together; else each is a card we would draw, valued beside the hand."""
        race, taken = self._race(ctx) if not self.player.goldfish else [], _already(ctx)
        if not race:
            return {}
        hand = sorted((Counter(h.name for h in ctx.view.hand) - Counter(taken)).elements())
        if held:
            worth = self._answer_worth(ctx, hand, race, taken)
            # an answer, or a search that finds one, is there for the turns after this one too: WHOLE, as wherever a card that is none could go in its place
            left = {n for n in (getattr(ctx, "csi_deck", None) or ([],))[0] if n not in hand and is_answer(n, ctx.catalogue)}
            later = {n for n in names if worth.get(n) or any(facts(n, ctx.catalogue).finds(facts(x, ctx.catalogue)) for x in left)}
            return {n: worth.get(n, 0.0) + self._feeds(ctx, n, worth, taken) + WHOLE * (n in later) for n in names}
        return {n: self._answer_worth(ctx, [*hand, n], race, taken).get(n, 0.0) for n in names if is_answer(n, ctx.catalogue)}

    def _our_loss(self, ctx: Any, name: str) -> float:
        """The turns our own win moves away without this card in the hand, or that a search or a draw brings it nearer once cast. Where it is the price
        of a spell, for the part of that time which is left once our mana can cast it: a creature for six does nothing yet on turn 2."""
        seat, locked = self._our_seat(ctx), clock._locked(ctx.view)
        gone = replace(seat, known=seat.known - {name}, hand=max(0, seat.hand - 1))
        without = clock.read_seat(gone, ctx.catalogue, locked).turns
        there = arrive(gone, name, ctx.catalogue)
        cast = clock.read_seat(there, ctx.catalogue, locked).turns if there.found != gone.found or there.hand != gone.hand else without
        if cast < without and _pays(ctx):
            cast = without - (without - cast) * max(0.0, 1.0 - self._wait(ctx, name) / max(without, 1.0))
        return max(0.0, without - min(cast, clock.read_seat(seat, ctx.catalogue, locked).turns))

    def _wait(self, ctx: Any, name: str) -> int:
        """The turns after our next one until our mana can cast the card: a land a turn from the hand, then one every other turn."""
        state = self._untapped(ctx)
        short = card_cost(name, ctx.catalogue).total - (sum(x.amount for x in state.sources) if state is not None else 0)
        lands = sum(1 for h in ctx.view.hand if h.is_land)
        return max(0, (short if short <= lands else lands + 2 * (short - lands)) - 1)

    def spare_answer(self, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
        """A card of ours has to go."""
        if self.player.goldfish or ctx.kind != "target" or int(ctx.view.turn or 0) < 1 or not ctx.view.step:
            return []
        hand = {str(h.id): h.name for h in ctx.view.hand}
        keys, source = [choice_key(c) for c in ctx.choices], pending_source(ctx)
        if not keys or not all(k in hand for k in keys) or not (
                target_intent(ctx)[0] == "discard" or hand_cost_prompt(ctx, set(hand)) or source == "Mox Diamond"):
            return []
        never = {str(r.action.get("choice")) for r in recs if r.score <= -100}
        said = {k: [r for r in recs if str(r.action.get("choice")) == k] for k in keys if k not in never}
        liked = {k: (min(level_of(r) for r in rs if r.score > 0), -sum(r.score for r in rs)) for k, rs in said.items() if any(r.score > 0 for r in rs)}
        if not liked or min(liked.values())[0] <= 3:
            return []
        race, taken = self._race(ctx), _already(ctx)
        left = Counter(hand.values()) - Counter(taken)
        worth = self._answer_worth(ctx, sorted(left.elements()), race, taken)
        # What a spell of ours exiles instead of its mana (Force of Will) is weighed whatever it is: the shared rule goes by the kind of card alone, a
        # draw engine as "a spare card" before anything "useful" (tr-r22 ia-seen-13 Sisay row 38: Rhystic Study went and Lavinia stayed). Where it
        # names no answer, one goes instead only if it is worth a whole turn less. The clock has no price for what a stax piece keeps the others from:
        # the one of the opening turns
        pays = bool(race) and _pays(ctx)
        stops = {k: worth.get(hand[k], 0.0) + self._feeds(ctx, hand[k], worth, taken) for k in said}
        if not pays and max(stops.values()) <= LIKE:
            return []
        price = {k: w + self._our_loss(ctx, hand[k]) + ANSWER * (pays and role_of(hand[k], ctx.catalogue).adviser == "stax") for k, w in stops.items()}

        def cheaper(pick: str, among: set) -> set:
            also = {r.specialist: r.score for r in said[pick]}
            asks = [r for r in recs if r.score < min(0.0, also.get(r.specialist, 0.0))]      # who asks to keep a card rather than the pick

            def less(kept: set) -> set:
                return {k for k in among - kept if hand[k] not in REDIRECTS
                        and price[k] < price[pick] - (LESS if not is_answer(hand[k], ctx.catalogue) else LIKE if stops[pick] > LIKE else WHOLE)}
            # as a price "a combination piece" of no line that lives may go then: the clock has priced what we lose with it (F-065)
            return less({str(r.action.get("choice")) for r in asks}) or (
                less({str(r.action.get("choice")) for r in asks if (r.features or {}).get("keep") != "piece"}) if hand_cost_prompt(ctx, set(hand)) else set())

        # As the arbiter weighs them: the sum of what is said for a card. The one it takes next is weighed as the first was: with a redirect kept
        # Swan Song went, and beside it a creature that cost less (tr-r22 ia-fresh-03 BlueFarm row 116, F-130)
        go = set(price)
        while (pick := min((k for k in liked if k in go), key=liked.get, default=None)) is not None and (pays or stops[pick] > LIKE):
            if not (less := cheaper(pick, go)):
                break
            go = less
        return [self.rec({"choice": k}, -150.0, f"keep {hand[k]}: worth {p:.2f} turns, {race[0][0].name} wins in {race[0][2].turns:.1f}",
                         purpose=SPARE, csi_level=4) for k, p in price.items() if k not in go]

    def spare_free(self, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
        """A free counterspell is not discarded to a spell of ours while a land past the third lies beside it, nor the one that stops more of the known
        wins before the one that stops less. A deck's own search counts what its win needs, not what the opponents do (F-051, tr-r18 ia-fresh-05
        Hashaton rows 6 and 7: Careful Study on turn 1 discarded Force of Will and Mental Misstep with three more lands in hand)."""
        if self.player.goldfish or ctx.kind != "target" or not ctx.view.my_turn or ctx.view.step == "CLEANUP" or target_intent(ctx)[0] != "discard":
            return []
        cat, hand = ctx.catalogue, {str(h.id): h for h in ctx.view.hand}
        keys = [choice_key(c) for c in ctx.choices]
        said = [r for r in recs if r.score > 0 and str(r.action.get("choice")) in keys]
        if not said or not all(k in hand for k in keys):
            return []
        top = min(said, key=lambda r: (level_of(r), -r.score))
        name = hand[str(top.action.get("choice"))].name

        def free(n: str) -> bool:
            return stops_spells(n) and self._payable(ctx, None, n, _already(ctx))
        if not free(name):
            return []
        lands = sum(1 for p in ctx.view.me.battlefield if p.is_land) + sum(1 for k in keys if hand[k].is_land)      # offered: not chosen already
        go = {k for k in keys if hand[k].is_land and card_effect(hand[k].name, cat, hand=True) is None} if lands > LANDS else set()
        if not go:
            wins = {n for _lid, pieces, out in combo_lines() if out == "win" for n in pieces if cat.get(n)}
            wide = {k: sum(can_counter(hand[k].name, n, cat) for n in wins) for k in keys if free(hand[k].name)}
            least = min(wide.values())
            go = {k for k, n in wide.items() if n == least}
            if str(top.action.get("choice")) in go:
                return []
        least = max(sorted(go), key=lambda k: sum(r.score for r in recs if str(r.action.get("choice")) == k and level_of(r) > 1))
        return [self.rec({"choice": least}, 2 * sum(r.score for r in said) + 1.0, f"discard {hand[least].name}: it is missed less than {name}, a free counterspell",
                         purpose=SPARE, csi_level=level_of(top))]

    def spare_channel(self, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
        """A land goes from the hand (a discard, a cost): one that is no answer goes before one that is, where our lands make that one's mana
        without it (tr-r20 ia-fresh-01 RogThras row 87: Boseiju was discarded to Formidable Speaker, Gemstone Caverns stayed)."""
        if self.player.goldfish or ctx.kind != "target":
            return []
        cat, hand = ctx.catalogue, {str(h.id): h.name for h in ctx.view.hand}
        keys = [choice_key(c) for c in ctx.choices]
        if not keys or not all(k in hand for k in keys) or not (target_intent(ctx)[0] == "discard" or hand_cost_prompt(ctx, set(hand))
                                                               or pending_source(ctx) == "Mox Diamond"):
            return []
        land = {k for k in keys if "Land" in ((cat.get(hand[k]) if cat is not None else None) or {}).get("types", [])}
        said = {k: [r for r in recs if str(r.action.get("choice")) == k] for k in keys}
        liked = {k: (min(level_of(r) for r in rs if r.score > 0), -sum(r.score for r in rs)) for k, rs in said.items()
                 if any(r.score > 0 for r in rs) and not any(r.score <= -100 for r in rs)}
        pick = min(liked, key=liked.get, default=None)
        if pick not in land or card_effect(hand[pick], cat, hand=True) is None or self.spare_answer(ctx, recs):
            return []
        made = frozenset().union(*(makes(p.name, cat) or frozenset() for p in ctx.view.me.battlefield if p.is_land))
        other = min((k for k in land if card_effect(hand[k], cat, hand=True) is None and k in liked
                     and (makes(hand[pick], cat) or frozenset()) <= made),
                    key=lambda k: (len(makes(hand[k], cat) or ()), hand[k]), default=None)
        if other is None:
            return []
        level, score = liked[pick]
        return [self.rec({"choice": other}, 1.0 - score - sum(r.score for r in said[other] if r.score < 0), f"{hand[pick]} is an answer too: {hand[other]} goes instead",
                         purpose=SPARE, csi_level=level)]

    def _puts_back(self, ctx: Context) -> bool:
        """Our own spell asks for cards of the hand to go back on the library (Brainstorm)."""
        top = next(iter(reversed(ctx.view.stack or [])), None)
        return top is not None and _ours_item(ctx, top) and bool(_BACK.search(" | ".join(clean((self._rules(ctx, str(top.get("name"))),)))))

    def spare_cleanup(self, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
        """The discard to hand size: an opponent's turn comes next, with our sources as they are now. Where the plan parts with an answer that
        can be used then, one that cannot, or that stops less, goes instead: which answers stay is no matter of the plan's (tr-r20 ia-seen-07
        RogSi row 137: Daze went and Flusterstorm stayed, every land tapped; ia-seen-02 Hashaton row 142: Commandeer went, Dispel stayed).
        The same for the cards Brainstorm puts back (ia-fresh-08 Hashaton row 109: Force of Will, with Sisay a turn from its win)."""
        if self.player.goldfish or ctx.kind != "target":
            return []
        back = self._puts_back(ctx)
        if not back and (ctx.view.step != "CLEANUP" or "discard" not in str(ctx.req.message or "").lower()):
            return []
        hand = {str(h.id): h.name for h in ctx.view.hand}
        keys = [choice_key(c) for c in ctx.choices]
        if len(keys) < 2 or not all(k in hand for k in keys):
            return []
        kept = {str(r.action.get("choice")) for r in recs if r.score <= -100}
        liked = {k: (min(level_of(r) for r in rs), -sum(r.score for r in rs)) for k in keys if k not in kept or kept >= set(keys)
                 if (rs := [r for r in recs if r.score > 0 and str(r.action.get("choice")) == k])}
        pick = min(liked, key=liked.get, default=None)
        race, state, cat = self._race(ctx), self.player._plan_state(ctx), ctx.catalogue
        answers = [k for k in keys if is_answer(hand[k], cat)]
        near = bool(back and race and race[0][2].turns < clock.NEAR)       # then a card of ours goes back before the answer to their win
        if pick not in answers or len(answers) < 2 and not near or not race or self.spare_answer(ctx, recs):
            return []                                   # spare_answer has a cheaper card
        state, odds, taken = replace(state, pool=()) if state is not None else None, clock.chance(race[0][2].turns), _already(ctx)

        def stays(n: str) -> float:
            got = odds * self._works(ctx, n, race) + ANY * (price(n, "") if stops_spells(n) or silences(n, cat) else 0.0)
            return got if self._payable(ctx, state, n, taken) and debt_paid(ctx, n) or free_late(n, cat) else IDLE * got
        alone = {hand[k]: stays(hand[k]) for k in answers}
        worth = {k: alone[hand[k]] + self._feeds(ctx, hand[k], alone, taken) for k in answers}
        if near:
            worth |= {k: LESS + self._our_loss(ctx, hand[k]) + self._feeds(ctx, hand[k], alone, taken) for k in keys if k not in worth}
        least = min(worth, key=lambda k: (worth[k], hand[k]))
        if worth[least] + LIKE >= worth[pick] or any(level_of(r) <= 2 and r.score < 0 for r in recs if str(r.action.get("choice")) == least):
            return []
        level = min(liked[pick][0], 3)
        return [self.rec({"choice": least}, 1.0 - 2 * liked[pick][1], f"{'put back' if back else 'discard'} {hand[least]}, not {hand[pick]}: worth {worth[least]:.2f} against {worth[pick]:.2f} "
                         f"until our next turn, {race[0][0].name} wins in {race[0][2].turns:.1f}", purpose=SPARE, csi_level=level)]

    def waiting_land(self, ctx: Context) -> dict[str, str]:
        """The only land in hand is an answer (Boseiju, Otawara): it stays there while an opponent is about to win, it stops that win, what is
        in play pays for its channel, and no play that its mana is for this turn is worth more (F-080: tr-r16 ia-fresh-03 s1 row
        74, Boseiju for idle mana with Basalt Monolith in play across the table). With no win near, a land drop missed costs more."""
        cat = ctx.catalogue
        lands = {_name(c) for c in ctx.choices if c.get("action") == "land"}
        if self.player.goldfish or not lands or any(card_effect(n, cat, hand=True) is None for n in lands):
            return {}
        race, state = self._race(ctx), self.player._plan_state(ctx)
        if not race or race[0][2].turns >= clock.NEAR or state is None:
            return {}
        lands = {n for n in lands if self._works(ctx, n, race) >= WORKS and self._payable(ctx, state, n)}
        costs = {h.name: card_cost(h.name, cat) for h in ctx.view.hand if "Land" not in (cat.get(h.name) or {}).get("types", ())}
        mana = sum(x.amount for x in state.sources) + len(state.pool) + 1
        costs = {n: k for n, k in costs.items() if "{X}" not in str((cat.get(n) or {}).get("mana_cost") or "") or mana - k.total >= SMALL_X}
        costs |= {n: parse(_commander_cost(ctx, n)) for n in ctx.view.me.commanders or [] if n not in COLOURS_ALONE and all(p.name != n for p in ctx.view.me.battlefield)}
        out = {}
        for x in lands:
            made = makes(x, cat, sum(bool(getattr(o, "alive", True)) for o in ctx.view.opponents) > 1)
            with_it = replace(state, sources=(*state.sources, Src(x, "".join(sorted(made)).upper(), land=True))) if made else state
            if not self._land_wanted(ctx, x, state, with_it, costs, clock.chance(race[0][2].turns) * self._works(ctx, x, race), race):
                out[x] = race[0][0].name
        return out

    def _land_wanted(self, ctx: Context, land: str, state: Any, with_it: Any, costs: dict[str, Any], hold: float, race: list) -> bool:
        """A play that this land pays for this turn, or that leaves its ability unpaid, goes before the answer. Each is weighed as every play that would take an
        answer's mana (keep.py): by the turns it brings our win nearer or its share of the turn, against what the answer is worth; the seat's call decides
        where these are near each other (tr-r24 ia-seen-05 s3 row 119: "answer" was drawn, and Otawara went down for the fifth mana of Kraum).
        Where another answer of the hand is still paid for beside the play, only what the land's takes beyond it is lost (tr-r20 ia-fresh-02 Hashaton row 89:
        Necropotence and the land drop both waited, with Force of Will in hand)."""
        cat, weighed, beside, odds = ctx.catalogue, [], False, clock.chance(race[0][2].turns)
        for n, k in costs.items():
            types = (cat.get(n) or {}).get("types") or ()
            grants = grants_mana((cat.get(n) or {}).get("rules"))
            now, then = self._payable(ctx, state, n), self._payable(ctx, with_it, n) or pay(with_it, k) is not None
            if not then or now and "Instant" in types:
                continue
            left = pay(state, k)
            if now and (left is None or pay(state, both(k, mana_of(ctx.view, land, cat))) is not None or grants and self._payable(ctx, with_creatures(left, ctx.view.me), land)):
                continue                                    # cast without the land, and the ability can still be paid
            c = next((c for c in ctx.choices if _name(c) == n and c.get("action") != "land"), {"action": "cast", "name": n})
            turn = sum(s.amount for s in with_it.sources) + len(with_it.pool)
            gains = max(self._gains(ctx, c), DEVELOPS * min(1.0, k.total / max(1, turn)) if permanent(n, cat) else 0.0)
            after = pay(with_it, k)
            beside = beside or gains > 0 and after is not None and any((w := self._works(ctx, o, race)) >= WORKS and gains >= hold - odds * w and self._payable(ctx, after, o, n)
                                                       for o in sorted({h.name for h in ctx.view.hand} - {n, land}))
            weighed.append((c, gains))
        call = self._open_mana(ctx, land, weighed, hold)
        return any(self._goes_first(call, g, hold) for _c, g in weighed) or beside and call in ("", "play")       # a call to hold the answer stands

    def spare_land(self, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
        """The land drop: an answer that is also a land waits while another land in the hand taps for the same mana, and that one
        takes over what was said for it."""
        if self.player.goldfish or ctx.kind != "priority":
            return []
        cat = ctx.catalogue
        lands = [(c, makes(_name(c), cat)) for c in ctx.choices if c.get("action") == "land"]
        planned = {str(r.action.get("choice")) for r in recs if r.score > 0 and level_of(r) <= 5}
        if lands and not planned & {str(choice_key(c)) for c, _m in lands} and (stay := self.waiting_land(ctx)):
            return [self.rec({"choice": choice_key(c)}, -150.0, f"{_name(c)} stays in hand: it is an answer to {stay[_name(c)]}'s win, and its "
                             "mana has no use this turn", purpose=SPARE, csi_level=4) for c, _m in lands if _name(c) in stay]
        out, by = [], {choice_key(c): [r for r in recs if r.action.get("choice") == choice_key(c)] for c, _m in lands}
        first = min(((min(map(level_of, rs), default=9), -sum(r.score for r in rs)) for rs in by.values()), default=None)
        for c, m in lands:
            other = min((d for d, k in lands if m and k and k >= m and card_effect(_name(d), cat, hand=True) is None),
                        key=lambda d: (bool(_SHOCK.search(" | ".join(clean(tuple(str(r) for r in (cat.get(_name(d)) or {}).get("rules") or ()))))), len(makes(_name(d), cat))),
                        default=None)
            if other is None or card_effect(_name(c), cat, hand=True) is None:
                continue
            said = [r for r in recs if r.action.get("choice") == choice_key(c)]
            if (min(map(level_of, said), default=9), -sum(r.score for r in said)) != first:
                continue                                 # another land goes anyway
            if any(level_of(r) <= 3 for r in said) or any(r.score <= -100 for r in recs if r.action.get("choice") == choice_key(other)):
                continue                                 # a step of a win, or a land that must not be played
            why = f"{_name(c)} is an answer too: {_name(other)} makes the same mana"
            out.append(self.rec({"choice": choice_key(c)}, -150.0, why, purpose=SPARE, csi_level=4))
            best = min((r for r in said if r.score > 0), key=lambda r: (level_of(r), -r.score), default=None)
            if best is not None:
                out.append(self.rec({"choice": choice_key(other)}, best.score, why, purpose=SPARE, csi_level=level_of(best)))
        return out
