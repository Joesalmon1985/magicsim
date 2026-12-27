"""The turn an opponent wins, and nothing we hold stops it: every instant tutor, dig and draw we can use now, by the chance that it brings
an answer in time that we can then pay.

``reply.py`` has the search of our own choice for one winning spell. This has the rest: a pile an opponent splits (Intuition, Gifts
Ungiven), a card put on top with a draw behind it (Vampiric Tutor), plain draws (Thrasios, Brainstorm, The One Ring), and all of them
against a line that stands complete in play, where no one spell is the win. What they cost our own plan does not count here: that plan has
no next turn. Demonic Consultation names an answer when nothing surer is there: all but a few cards of the library may hold it. Tainted Pact
goes on until we take a card: the first answer that is still payable, wherever in the library it lies.
"""

from __future__ import annotations

import re
from math import comb
from types import SimpleNamespace
from typing import Any

from ...competitive.roles import role_of
from ...generalist.core import Context, Recommendation, choice_key
from ..arbiter import level_of
from ..card_use import PACT
from ..cardfacts import COUNTER_BODIES, ORACLE, REDIRECTS, hushes, stops_spells
from ..model import SACRIFICE, card_cost, parse, pay, replace
from ..specialist import _name, _ours_item
from .. import elsewhere, pact
from . import clock, tonight
from .abilities import _devotion, wins_as_it_resolves
from .aim import card_effect, may_hit
from .answers import TAXES, applies, payable_tax, simply_paid
from .lines import activated, clean
from .resolve import ANY, NUMBERS, Search, arrive, read_spell
from .threats import _untapped_mana

RESCUE = "find an answer in time"
MEM = "csi_rescue"               # (turn, our card, the names it is for)
ONCE = "csi_rescue_for"          # (turn, player, spell) of the last search
TOP = "csi_rescue_top"           # (turn, the card we put on top)
PILE = re.compile(r"search your library for (?:up to )?(three|four) cards\b.*opponent chooses")
DRAW = re.compile(r"(?:^|[,.] |then |may |otherwise, )draw (\w+) cards?\b(?! if)")
TAX = re.compile(r"unless that player pays \{(\d+)\}")
FEEDS = re.compile(r"^whenever an opponent casts a (?:noncreature )?spell, (?:you may )?draw a card")
NAMED = re.compile(r"choose a card name\. exile the top (\w+) cards of your library, then reveal .*put that card into your hand")
ONE_COST = re.compile(r"counter target (?:[\w-]+ )?spell with mana value \d+\b(?! or)")    # Mental Misstep, Spell Snare: no answer to a spell we do not see yet
REVEALS = re.compile(r"reveals? cards from the top of (?:your|their) library until")
MILLS = re.compile(r"(?:^|\| )target player mills (\w+) cards?")
DIGS = re.compile(r"exile the top card of your library\. you may put that card into your hand .*repeat this process until")
TAKES = re.compile(r"^put (.+?) into your hand\?", re.I)
DEEP = 30                        # cards in our library from which a draw on another player's turn is no danger to it
DRAWN_AT = re.compile(r"whenever an opponent draws a card|opponent draws a card except")       # Orcish Bowmasters, Sheoldred
MILL = "csi_mill"                # (turn, our card, the player)
RISK = 0.2                       # below this chance a card of our hand is kept: one in three of these wins is not one (resolve.DOUBT)


class Rescuing:
    def _danger(self, ctx: Any) -> tuple[Any, dict | None, clock.Seat, Any, bool] | None:
        """(the player who wins on this turn of theirs, the spell on the stack it takes, their seat, the reading, whether they still
        have to cast something)."""
        v, cat = ctx.view, ctx.catalogue
        opp = next((o for o in v.opponents if o.name == v.active_player and getattr(o, "alive", True)), None)
        if opp is None:
            return None
        seat, read = self.tonight(ctx, opp)
        case = next((c for c in self.cases(ctx) if not c.ours and c.now and (c.finish or c.turns < 0 or self._oracle_now(opp, c.item))), None)
        wins = read(seat)
        # they win without that spell too, with what abilities in play fetch: what is in play must go (F-326, tr-r23 ia-fresh-02 RogSi row 143: Demonic
        # Consultation for Mental Misstep, at Esper Sentinel, beside Bloom Tender and Sisay)
        fetched = case is not None and not case.finish and case.before < 0 and wins.turns < 0 and all(isinstance(m, clock.Fetched) for m in wins.missing)
        if fetched:
            case = None
        if case is not None:
            if not case.item.get("ability_text"):
                seat = arrive(seat, str(case.item.get("name")), cat)
            return opp, case.item, seat, read, True
        if wins.turns >= 0 or wins.missing and not fetched:
            return None
        raw = next((b for b in (getattr(ctx.req, "observation", None) or {}).get("board") or [] if b.get("name") == opp.name), {})
        again = any(ln.id == wins.line and ln.from_graveyard for ln in clock.lines(cat))
        return opp, None, seat, read, again or not tonight.quiet_outlet(seat, cat, tonight.tonight_of(opp, seat, raw))

    @staticmethod
    def _oracle_now(opp: Any, item: dict) -> bool:
        """Thassa's Oracle cast into a full library with cards left in the hand: what exiles that library follows in the same turn (F-335, tr-r23
        ia-fresh-06 RogSi row 399). The Silence rule reads her the same way (moment.needs_spells)."""
        return not item.get("ability_text") and str(item.get("name")) == ORACLE and (item.get("controller") or item.get("owner")) == opp.name \
            and bool(opp.hand_size) and int(opp.library_size or 0) > _devotion(opp) + 2

    def _saves(self, ctx: Any, name: str, danger: tuple, state: Any, less: str = "") -> bool:
        """This card in our hand stops them, paid from what is left (``state``; None: the engine offers it, so it can be paid)."""
        opp, item, seat, read, casts = danger
        cat, card = ctx.catalogue, ctx.catalogue.get(name) or {}
        text = " | ".join(clean(tuple(str(r) for r in card.get("rules") or ())))
        if "Instant" not in (card.get("types") or []) and not re.search(r"(?:^|\| )(?:flash\b|channel\b)", text) \
                or not (state is None or self._sprung(ctx, name) or self._payable(ctx, state, name, less)):
            return False
        if stops_spells(name) and name not in REDIRECTS and name not in COUNTER_BODIES and (name != PACT or self._debt(ctx, state)) and not simply_paid(ctx, name, opp) \
                and (applies(ctx, name, item) if item is not None else casts and not ONE_COST.search(text)):
            return True
        if item is None and casts and hushes(card.get("rules")):
            return True
        e = card_effect(name, cat, hand=True)
        if e is not None and item is not None and wins_as_it_resolves(clean((str(item.get("ability_text") or ""),))[0], opp):
            # the trigger resolves whatever becomes of its source: only the devotion it counts may fall short (F-068, tr-r21 ia-seen-07 RogSi
            # row 264: Demonic Consultation for Otawara, with their library empty)
            return any(may_hit(e, p) and not wins_as_it_resolves(clean((str(item.get("ability_text")),))[0], SimpleNamespace(
                library_size=opp.library_size, battlefield=[x for x in opp.battlefield if x is not p])) for p in opp.battlefield)
        return e is not None and not e.damage and any(may_hit(e, p) and read(clock.without(seat, str(p.id), e.to)).turns >= 0 for p in opp.battlefield)

    @staticmethod
    def _debt(ctx: Any, state: Any) -> bool:
        """Our next upkeep pays for Pact of Negation, also without the Treasures that the search itself takes (``state``: what is left)."""
        if state is not None:
            untaps = tuple(x for x in state.tapped if not x.one_shot and not x.name.endswith(SACRIFICE))
            state = replace(state, sources=tuple(x for x in state.sources if not x.name.endswith(SACRIFICE)) + untaps, tapped=(), pool=())
        return pact.payable(ctx, PACT) and (state is None or pay(state, parse(pact._card_price(ctx, PACT))) is not None)

    def _sprung(self, ctx: Any, name: str) -> bool:
        """A trap whose condition we have seen met: it costs nothing this turn (Mindbreak Trap: three spells of one opponent)."""
        return role_of(name, ctx.catalogue).get("free") == "trap" and self.ledger.cast_now(ctx.view) >= 3

    def _draws(self, ctx: Any, state: Any, less: str = "") -> list[tuple[dict, int, Any]]:
        """(choice, cards, what is left to pay with) of each draw we can use at once. Not Ad Nauseam: it stops by its next card's cost,
        not by the damage that can still come before our turn."""
        v, cat, out = ctx.view, ctx.catalogue, []
        for c in ctx.choices:
            name = _name(c)
            if name == less or c.get("action") not in ("cast", "activate"):
                continue
            if c["action"] == "cast":
                rules = clean(tuple(str(r) for r in (cat.get(name) or {}).get("rules") or ()))
                if "Instant" not in ((cat.get(name) or {}).get("types") or []):
                    continue
                n = max([NUMBERS.get(m.group(1), 0) for r in rules if not r.startswith("when") for m in [DRAW.search(r)] if m] or [0])
                uses = [(n, card_cost(name, cat))]
            else:
                p = next((p for p in v.me.battlefield if p.name == name), None)
                if p is None:                                   # an ability from the hand or the graveyard
                    continue
                uses = [(NUMBERS.get(m.group(1), 0), parse("".join(re.findall(r"\{[0-9wubrgc]\}", cost)).upper()))
                        for cost, effect in activated(clean(tuple(str(r) for r in (p.rules or (p.card or {}).get("rules") or ()))))
                        for m in [DRAW.search(effect)] if m and "activate only" not in effect]
            for n, cost in uses:
                left = pay(state, cost) if n and state is not None else None
                if left is not None:
                    out.append((c, n, left))
        return out

    def _fed(self, ctx: Any, danger: tuple) -> bool:
        """A card comes to us without mana of ours: a draw of ours waits on the stack, or their next spell gives one and they cannot pay."""
        opp, _item, _seat, _read, casts = danger
        raw = next((b for b in (getattr(ctx.req, "observation", None) or {}).get("board") or [] if b.get("name") == opp.name), {})
        mana = _untapped_mana(opp) + sum(int(n or 0) for n in (raw.get("mana_pool") or {}).values())

        def free(text: str) -> bool:
            m = TAX.search(text)
            return m is None or int(m.group(1)) > mana
        waits = [clean((str(it.get("ability_text") or ""),))[0] for it in ctx.view.stack or [] if _ours_item(ctx, it) and it.get("ability_text")]
        feeds = [r for p in ctx.view.me.battlefield for r in clean(tuple(str(r) for r in p.rules or (p.card or {}).get("rules") or ()))] if casts else []
        return any(re.search(r"\bdraw a card", t) and free(t) for t in waits) or any(FEEDS.search(r) and free(r) for r in feeds)

    def _chance(self, k: int, n: int, size: int) -> float:
        return 1.0 - comb(max(0, size - k), n) / comb(size, n) if 0 < n <= size else 0.0

    def rescue(self, ctx: Context, recs: list[Recommendation], out: list[Recommendation]) -> list[Recommendation]:
        """``out``: what this part has said so far. An answer it already gives goes first, and so does a line of ours that has its next step
        (``recs``). One tutor or dig for each threat; a draw may follow a draw."""
        if self.player.goldfish or ctx.view.my_turn:
            return []
        if ctx.kind == "target":
            return self.together_target(ctx) or self._rescue_picks(ctx)
        if ctx.kind == "ask":
            return self._rescue_dig(ctx) or self._full_hand(ctx)
        v, cat, mem, stack = ctx.view, ctx.catalogue, ctx.memory.__dict__, list(ctx.view.stack or [])
        if ctx.kind != "priority" or stack and _ours_item(ctx, stack[-1]) and not stack[-1].get("ability_text") \
                or any(r.score > 0 and int((r.features or {}).get("csi_level") or 9) <= 2 for r in out) or self._runs(recs):
            return []
        offered = [c for c in ctx.choices if c.get("action") in ("cast", "activate") and self._brings(ctx, c)]
        removal = [c for c in ctx.choices if c.get("action") == "cast" and (e := card_effect(_name(c), cat, hand=True)) is not None and not e.damage]
        danger = self._danger(ctx) if offered or removal else None
        state = self.player._plan_state(ctx) if danger is not None else None
        if state is None:
            return []
        now = {_name(c) for c in ctx.choices if c.get("action") == "cast"}
        # removal that does not stop them is not spent on somebody else while they win
        idle = [self.rec({"choice": choice_key(c)}, -150.0, f"{_name(c)} does not stop {danger[0].name}, who wins this turn", purpose=RESCUE, csi_level=4,
                         any_payment=True) for c in removal if not self._saves(ctx, _name(c), danger, None)]
        if any(self._saves(ctx, h.name, danger, None if h.name in now else state) for h in v.hand):
            return idle
        if both := self.together(ctx, danger, state) if removal else []:
            return both + [r for r in idle if r.action != both[0].action]
        if not offered:
            return idle
        raw = next((b for b in (getattr(ctx.req, "observation", None) or {}).get("board") or [] if b.get("is_you")), {})
        deck = set(self.player.deck_cards) - {str(g.get("name") if isinstance(g, dict) else g) for g in raw.get("exile") or []} - {h.name for h in v.hand} \
            - {p.name for p in v.me.battlefield} - {str(g.get("name")) for g in v.me.graveyard or [] if isinstance(g, dict)} - {str(it.get("name")) for it in stack} - elsewhere.away(ctx)
        size = max(1, int(v.me.library_size or 0))

        def saving(left: Any, less: str) -> list[str]:
            def order(n: str) -> tuple:
                text = " | ".join(clean(tuple(str(r) for r in (cat.get(n) or {}).get("rules") or ())))
                # A spell to stop is countered: to a bounce they make their endless mana in reply. With none to see, the counter that stops any of
                # them first: many of these wins end on a creature. One that pays them comes late: two Treasures are the colours that endless
                # colourless mana still wants (An Offer You Can't Refuse); and one that only taxes them
                late = stops_spells(n) and "counter target spell" not in text if danger[1] is None else not stops_spells(n) or not applies(ctx, n, danger[1])
                return late, n == PACT, "its controller creates two treasure" in text, bool(TAXES.search(text)), int((cat.get(n) or {}).get("mana_value") or 0), n
            return sorted((n for n in deck if self._saves(ctx, n, danger, left, less)), key=order)
        top = mem.get(TOP) or (None, "")
        threat = (v.turn, danger[0].name, str(danger[1].get("name")) if danger[1] else "")
        spent = mem.get(ONCE) == threat
        ways: list[tuple[float, float, str, dict, tuple[str, ...], str]] = []
        for c in offered:
            name = _name(c)
            if c["action"] == "cast" and not spent:
                left = pay(state, card_cost(name, cat))
                if left is None:
                    continue
                cost = float((cat.get(name) or {}).get("mana_value") or 0)
                rules = tuple(str(r) for r in (cat.get(name) or {}).get("rules") or ())
                text = " | ".join(clean(rules))
                good = saving(left, name)
                if PILE.search(text):
                    if len(good) >= 3:
                        ways.append((1.0, -cost, name, c, tuple(good[:4]), "whichever card we are left with"))
                elif m := NAMED.search(text):
                    if good:                    # lost only when it is among the cards exiled first (tr-r20 ia-seen-04 Hashaton row 108)
                        ways.append((1.0 - min(1.0, NUMBERS.get(m.group(1), size) / size), -cost, name, c, (good[0],), good[0]))
                elif DIGS.search(text) and (danger[1] is not None and self._oracle_now(danger[0], danger[1]) or not danger[3](danger[2]).missing):
                    # it costs a good part of our library, our own win with it: not where they still have to find a piece of theirs. Card after card until we take one, and no two of ours have a name in common: it ends at an answer that the library holds
                    twice = any(re.match(r"(?:[2-9]|\d\d)", str(line).strip()) for line in getattr(getattr(self.player, "info", None), "decklist", None) or ())
                    firm = [n for n in good if danger[1] is None or not payable_tax(ctx, n, danger[1])] or good
                    if firm and not twice and (p := self._chance(len(firm), size, max(size, len(deck)))) >= RISK:
                        ways.append((p, -cost, name, c, tuple(firm), f"{firm[0]} or another answer" if len(firm) > 1 else firm[0]))
                elif (s := self._to_hand(name, cat)) is not None:
                    if got := [n for n in good if s.finds(cat.get(n))]:
                        ways.append((1.0, -cost, name, c, tuple(got), got[0]))
                elif (s := self._to_top(text, rules)) is not None and top[0] != v.turn:
                    got = [n for n in good if s.finds(cat.get(n))] if self._fed(ctx, danger) else []
                    for _c, _n, rest in [] if got else self._draws(ctx, left, name):
                        got = got or [n for n in saving(rest, name) if s.finds(cat.get(n))]
                    if got:
                        ways.append((1.0, -cost, name, c, tuple(got), f"{got[0]}, drawn at once"))
        for c, n, left in self._draws(ctx, state):
            good = saving(left, _name(c))
            known = top[0] == v.turn and top[1] in good
            p = 1.0 if known else self._chance(len(good), min(n, size - 1), size)
            if p >= (RISK if c["action"] == "cast" else 0.001):
                ways.append((p, 0.0, _name(c), c, (), f"{top[1]} on top" if known else f"one of {len(good)} answers in {size} cards"))
        if not ways:
            return idle
        p, _cost, name, c, names, what = max(ways, key=lambda w: w[:3])
        mem[MEM] = (v.turn, name, names)
        if names:
            mem[ONCE] = threat
            if p < 1.0:
                mem.setdefault("csi_pending", {})[name] = (v.turn, names[0])          # what the prompt will name (specialist._consultation_name)
        # the guard on our library knows this card as what exiles all of it: no word against a dig for a card we name (F-070, tr-r22 ia-fresh-18
        # RogSi row 72: Demonic Consultation waited under Tezzeret, the spell that won)
        never = [r for r in recs if r.score < 0 and level_of(r) == 2 and str(r.action.get("choice")) == str(choice_key(c))]
        over = bool(never) and (p < 1.0 or bool(DIGS.search(self._rules(ctx, name).lower()))) and all((r.features or {}).get("unless_named") for r in never)
        return [self.rec({"choice": choice_key(c)}, 460.0, f"{name} for {what} ({p:.0%}): {danger[0].name} wins this turn"
                         + (f" with {danger[1].get('name')}" if danger[1] else "") + " and nothing we hold stops it", purpose=RESCUE, csi_level=1 if over else 2, target=what)] + idle

    def mill_reply(self, ctx: Context) -> list[Recommendation]:
        """An opponent wins with the cards that a trigger of theirs reveals from the top of their library (Dack Fayden, Helping Hand), and nothing we hold
        stops it: a spell that mills them takes one of those cards away by the share of the library that goes (F-171, tr-r19
        play-20261224-230553 RogSi rows 90-94: Brain Freeze stayed in the hand). There is no next turn to keep it for."""
        v, stack = ctx.view, list(ctx.view.stack or [])
        mem = ctx.memory.__dict__
        if self.player.goldfish or ctx.kind not in ("priority", "target") or not stack or v.my_turn:
            return []
        if ctx.kind == "target":
            mine = mem.get(MILL) or (None, "", "")
            c = next((c for c in ctx.choices if mine[0] == v.turn and _ours_item(ctx, stack[-1]) and str(stack[-1].get("name")) == mine[1] and _name(c) == mine[2]), None)
            return [self.rec({"choice": choice_key(c)}, 460.0, f"{mine[1]} mills {mine[2]}", purpose=RESCUE, csi_level=2)] if c is not None else []
        if _ours_item(ctx, stack[-1]) or not REVEALS.search(str(stack[-1].get("ability_text") or "").lower()):
            return []
        mills = [(c, m, text) for c in ctx.choices if c.get("action") == "cast"
                 for text in [" | ".join(clean(tuple(str(r) for r in (ctx.catalogue.get(_name(c)) or {}).get("rules") or ())))] for m in [MILLS.search(text)] if m]
        danger = self._danger(ctx) if mills else None
        if danger is None:
            return []
        if any(self._saves(ctx, _name(c), danger, None) for c in ctx.choices):
            return []
        turn, active, cast = mem.get("csi_storm") or (None, "", 0)
        before = max(cast if (turn, active) == (v.turn, v.active_player) else 0, self.ledger.cast_now(v))
        n, c = max(((NUMBERS.get(m.group(1), 0) * (1 + before * bool(re.search(r"(?:^|\| )storm\b", text))), c) for c, m, text in mills), key=lambda x: x[0])
        opp = danger[0]
        if not n:
            return []
        mem[MILL] = (v.turn, _name(c), opp.name)
        return [self.rec({"choice": choice_key(c)}, 460.0, f"{_name(c)} at {opp.name}: {n} of {opp.library_size} cards go before {stack[-1].get('name')} reveals what wins, "
                         "and nothing we hold stops it", purpose=RESCUE, csi_level=2, target=opp.name)]

    def _brings(self, ctx: Any, c: dict) -> bool:
        """The choice looks at or moves cards of our library: worth the reading that follows."""
        if c["action"] == "cast" and "Instant" not in ((ctx.catalogue.get(_name(c)) or {}).get("types") or []):
            return False
        return bool(re.search(r"\bdraw |your library", self._rules(ctx, _name(c)).lower()))

    @staticmethod
    def _to_top(text: str, rules: tuple[str, ...]) -> Search | None:
        """The search of a card that puts what it finds on top of the library."""
        if not re.search(r"search your library for .*put (?:it|that card) on top", text):
            return None
        s = read_spell(rules, False)
        return s.found[0][0] if s.found else Search(ANY)

    def _full_hand(self, ctx: Context) -> list[Recommendation]:
        """A card offered on another player's turn is taken with a full hand too: we keep the best seven at our own cleanup, and one of them may stop
        what is happening now (F-107, tr-r23 ia-seen-06 Kinnan rows 207 to 244: Mystic Remora's cards declined seven times on the turn RogThras won,
        "library 69, hand 11"). Not where the library runs low, nor where a draw costs life that we lack."""
        v = ctx.view
        if v.my_turn or not re.match(r"(?:you may )?draw (?:a|one|two) cards?\b", str(ctx.req.message or "").lower()) or int(v.me.library_size or 0) < DEEP \
                or any(DRAWN_AT.search(" | ".join(clean(tuple(str(r) for r in p.rules or (p.card or {}).get("rules") or ())))) for o in v.opponents for p in o.battlefield):
            return []
        return [self.rec({"choice": "yes"}, 60.0, f"a card for nothing on their turn: {v.me.library_size} are left, and the best of the hand stay", purpose=RESCUE, csi_level=4)]

    def _rescue_dig(self, ctx: Context) -> list[Recommendation]:
        """Tainted Pact cast for an answer: the first one is taken, what comes before it is not."""
        turn, card, names = ctx.memory.__dict__.get(MEM) or (None, "", ())
        top = next((it for it in reversed(ctx.view.stack or []) if _ours_item(ctx, it)), None)
        m = TAKES.match(re.sub(r"<[^>]+>", "", str(ctx.req.message or "")).strip())
        if m is None or turn != ctx.view.turn or not names or top is None or str(top.get("name")) != card or not DIGS.search(self._rules(ctx, card).lower()):
            return []
        take = m[1].strip() in names
        return [self.rec({"choice": "yes" if take else "no"}, 1100.0, f"{card}: {m[1]} " + ("stops the win of this turn" if take else "stops no win of this turn"),
                         purpose=RESCUE, csi_level=1, target=m[1])]

    def _rescue_picks(self, ctx: Context) -> list[Recommendation]:
        """The prompts of a card cast for this carry it out: a piece for a win on our next turn is no use (level 1)."""
        turn, card, names = ctx.memory.__dict__.get(MEM) or (None, "", ())
        top = next((it for it in reversed(ctx.view.stack or []) if _ours_item(ctx, it)), None)
        if turn != ctx.view.turn or not names or top is None or str(top.get("name")) != card:
            return []
        by = {_name(c): c for c in ctx.choices if c.get("target_type") == "card"}
        name = next((n for n in names if n in by), None)
        if name is None:
            return []
        text = " | ".join(clean(tuple(str(r) for r in (ctx.catalogue.get(card) or {}).get("rules") or ())))
        if self._to_top(text, ()) is not None:
            ctx.memory.__dict__[TOP] = (turn, name)
        return [self.rec({"choice": choice_key(by[name])}, 1100.0, f"{card} finds {name}: it stops the win of this turn", purpose=RESCUE, csi_level=1, target=name)]
