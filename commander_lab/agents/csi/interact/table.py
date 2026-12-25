"""Cards whose worth is another moment or another player: a tax on everybody's answers, a hand that is about to be taken, and the free mana
that would pay for our answer on their turns.
"""

from __future__ import annotations

import re
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from ..arbiter import level_of
from ..cardfacts import hushes, stops_spells
from ..card_use import _name
from ..model import ANY, Src, pay, replace
from ..specialist import _ours_item
from ..stackread import handled
from . import clock
from .aim import SEEN, card_effect, effect_of, may_hit
from .keep import NEW_HAND, mana_of, permanent
from .lines import activated, clean

OPEN = "keep the table's answers"
READY = "mana for an answer"
LAST = "before the hand goes"
# what stands in the way of a spell cast on another player's turn, or of one no mana was spent on: answers, ours and theirs alike. What asks it
# of the opponents only (Lavinia, Azorius Renegade) shields nobody from us
SHUTS = re.compile(r"spells? costs? \{\d+\} more to cast except during (?:its|their) controller's turn"
                   r"|(?:^|\| )(?!whenever an opponent)[^|]*if no mana was spent to cast (?:it|that spell), counter that spell")
HURT = "damage for their draws"
HURTS = re.compile(r"whenever an opponent draws a card\b[^|]*?\bdeals (\d+) damage to (?:any target|that player|them)")
EACH = re.compile(r"\beach player (?:discards|shuffles) their hand\b[^|]*\bdraws (?:(seven) )?cards")
BURDEN = re.compile(r"\{t\}: put a (\w+) counter on [^|,]*, then draw a card for each \1 counter")
MANY_HITS = 9                    # three cards for each of three opponents


class Table:
    def shuts_all(self, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
        """Defense Grid or Vexing Bauble with no win of ours at hand shields the opponents' wins from the whole table: it waits until a plan
        asks for it (tr-r20 ia-fresh-01 row 11: on turn 1, and Force of Negation at the winner's Intuition cost three more). Our own clock is no
        such plan: it read 0.1 turns for Ad Nauseam with two lands, and the Grid cost us Mindbreak Trap on round 6 (tr-r21 ia-fresh-08 row 54)."""
        if self.player.goldfish or ctx.kind != "priority":
            return []
        cards = [c for c in ctx.choices if c.get("action") == "cast" and permanent(_name(c), ctx.catalogue) and SHUTS.search(self._rules(ctx, _name(c)))]
        if not cards:
            return []
        planned = {str(r.action.get("choice")) for r in recs if r.score > 0 and level_of(r) <= 5}
        return [self.rec({"choice": choice_key(c)}, -150.0, f"{_name(c)} waits: no win of ours is at hand, and until then it shields the opponents'",
                         purpose=OPEN, csi_level=4, any_payment=True) for c in cards if str(choice_key(c)) not in planned]

    def source_out(self, ctx: Context) -> list[Recommendation]:
        """The last main phase: a mana source that costs nothing goes into play where it pays for a counterspell we hold and nothing else does
        (tr-r20 ia-fresh-06 row 173: Lotus Petal beside An Offer You Can't Refuse, every land tapped, and the win came through)."""
        v, cat = ctx.view, ctx.catalogue
        if self.player.goldfish or ctx.kind != "priority" or not v.my_turn or v.stack or v.step != "POSTCOMBAT_MAIN":
            return []
        free = [c for c in ctx.choices if c.get("action") == "cast" and permanent(_name(c), cat) and not float((cat.get(_name(c)) or {}).get("mana_value") or 0)
                and clock._card(_name(c), cat).output and "discard your hand" not in self._rules(ctx, _name(c))]
        state = self.player._plan_state(ctx) if free else None
        held = [n for n in sorted({h.name for h in v.hand}) if stops_spells(n) and not self._payable(ctx, state, n)] if state is not None else []
        if not held:
            return []
        for c in free:
            made = {m.upper() for m in re.findall(r"add (?:\{([wubrg])\}|one mana of any colou?r)", self._rules(ctx, _name(c)).lower())}
            if not made:
                continue
            then = replace(state, sources=(*state.sources, Src(_name(c), ANY if "" in made else "".join(sorted(made)))))
            name = next((n for n in held if pay(then, mana_of(v, n, cat)) is not None), "")
            if name:
                return [self.rec({"choice": choice_key(c)}, 20.0, f"{_name(c)} now: it pays for {name} on their turns", purpose=READY, csi_level=3)]      # above "a line needs it": in play it still pays there
        return []

    def last_use(self, ctx: Context) -> list[Recommendation]:
        """A permanent of ours that an opposing spell or ability is about to take, and whose own ability gives it up: used in answer it costs
        nothing (F-084, tr-r16 ia-fresh-02 Blue Farm row 201: Ranger-Captain of Eos was exiled by Deadly Rollick with its Silence unused). What
        keeps opponents from casting is of use on their turn, a card always."""
        v, cat = ctx.view, ctx.catalogue
        stack = list(v.stack or [])
        if self.player.goldfish or ctx.kind != "priority" or not stack or _ours_item(ctx, stack[-1]) or handled(len(stack) - 1, stack):
            return []
        top = stack[-1]
        text = str(top.get("ability_text") or "")
        e = effect_of(text) if text else card_effect(str(top.get("name")), cat)
        hit = {str(t.get("id")) for t in top.get("targets") or []}
        if e is None or e.to == clock.HAND:
            return []
        for c in ctx.choices:
            p = next((p for p in v.me.battlefield if str(p.id) == str(choice_key(c)) and str(p.id) in hit), None)
            if c.get("action") != "activate" or p is None or e.damage and int(p.toughness or 0) > e.damage:
                continue
            for cost, effect in activated(clean(tuple(str(r) for r in p.rules or ()))):
                if "sacrifice {this}" in cost and "discard" not in cost and (hushes([effect]) and not v.my_turn or re.match(r"draw (?:a|two|three) cards?\b", effect)):
                    return [self.rec({"choice": choice_key(c)}, 45.0, f"{p.name} is about to go to {top.get('name')}: it is used first", purpose=LAST, csi_level=4)]
        return []

    def before_wheel(self, ctx: Context) -> list[Recommendation]:
        """An opponent's spell that takes our hand is on the stack and nothing answers it: an instant that would be lost is used now. Silence
        leaves its caster with seven cards and no spell this turn (tr-r20 ia-fresh-06 row 64), removal has any target that matters."""
        v, cat = ctx.view, ctx.catalogue
        if self.player.goldfish or ctx.kind != "priority" or v.my_turn or not v.stack:
            return []
        stack = list(v.stack)
        if _ours_item(ctx, stack[-1]) or not any(not _ours_item(ctx, it) and not it.get("ability_text") and NEW_HAND.search(self._rules(ctx, str(it.get("name"))))
                                                 and not handled(i, stack) for i, it in enumerate(stack)):
            return []
        wheel = next(str(it.get("name")) for it in reversed(stack) if NEW_HAND.search(self._rules(ctx, str(it.get("name")))))
        best: list[tuple[float, dict[str, Any], str]] = []
        for c in ctx.choices:
            if c.get("action") != "cast" or "Instant" not in ((cat.get(_name(c)) or {}).get("types") or []) or stops_spells(_name(c)):
                continue
            if hushes(self._rules(ctx, _name(c)).split(" | ")):
                best.append((3.0, c, f"{v.active_player} casts nothing with the new hand this turn"))
            elif (e := card_effect(_name(c), cat, hand=True)) is not None:
                worth = self._values(ctx, e.to)
                got = max(((worth.get(str(p.id), 0.0), p.name) for o in v.opponents for p in o.battlefield if may_hit(e, p)), default=(0.0, ""))
                if got[0] >= SEEN:
                    best.append((min(got[0], 2.0), c, f"{got[1]} is worth it now (danger {got[0]:.2f})"))
        if not best:
            return []
        worth, c, why = max(best, key=lambda x: (x[0], _name(x[1])))
        if worth == 3.0:
            self._waits(ctx, c, v.active_player, False)
        return [self.rec({"choice": choice_key(c)}, 20.0 + 5.0 * worth, f"{_name(c)} before {wheel} takes it: {why}", purpose=LAST, csi_level=5)]

    def our_wheel(self, ctx: Context) -> list[Recommendation]:
        """A new hand for each player while a permanent of ours deals damage for every card an opponent draws (Orcish Bowmasters): the hits clear
        their creatures or end a player, whatever the opponents find (tr-r20 ia-fresh-04 row 49: Wheel of Fortune, paid and passed over)."""
        v = ctx.view
        if self.player.goldfish or ctx.kind != "priority" or not v.my_turn or v.stack:
            return []
        there = sum(int(m.group(1)) for p in v.me.battlefield for m in [HURTS.search(" | ".join(str(r).lower() for r in p.rules or (p.card or {}).get("rules") or ()))] if m)
        if not there:
            return []
        alive = [o for o in v.opponents if getattr(o, "alive", True)]
        most = max([len(v.hand) - 1, *(int(o.hand_size or 0) for o in alive)], default=0)
        for c in ctx.choices:
            text = self._rules(ctx, _name(c)).lower()
            if c.get("action") != "cast" or not (m := EACH.search(text)):
                continue
            hits = there * len(alive) * (7 if m.group(1) else most)
            if hits >= MANY_HITS:
                return [self.rec({"choice": choice_key(c)}, 40.0, f"{_name(c)}: {hits} damage from what the opponents draw", purpose=HURT, csi_level=5)]
        return []

    def draws_for_life(self, ctx: Context) -> list[Recommendation]:
        """A permanent that draws for a tap and takes life each upkeep after (The One Ring) is used while we live through the next round: what
        the opponents' creatures get past our blockers counts, not their power on the table (tr-r20 ia-seen-08 RogSi row 246: 24 life, five
        blockers, and the Ring stood untapped for two rounds)."""
        v = ctx.view
        if self.player.goldfish or ctx.kind != "priority" or v.stack:
            return []
        from ..combat import through
        ours = {str(p.id): p for p in v.me.battlefield}
        for c in ctx.choices:
            p = ours.get(str(choice_key(c)))
            text = " | ".join(str(r).lower() for r in p.rules or (p.card or {}).get("rules") or ()) if p is not None and c.get("action") == "activate" else ""
            m = BURDEN.search(text)
            if m is None or not re.search(rf"upkeep, you lose 1 life for each {m.group(1)} counter", text):
                continue
            n = int((p.counters or {}).get(m.group(1), 0) or 0) + 1
            hurt = n * sum(int(h.group(1)) for o in v.opponents for q in o.battlefield
                           for h in [HURTS.search(" | ".join(str(r).lower() for r in q.rules or (q.card or {}).get("rules") or ()))] if h)
            block = [q for q in v.me.battlefield if q.is_creature and not q.tapped and not q.has("can't block")]
            hits = sum(through(crs, block) for o in v.opponents if (crs := [q for q in o.battlefield if q.is_creature and not q.has("defender") and int(q.power or 0) > 0]))
            left = int(v.me.life or 0) - hurt - hits - n - (n + 1)            # this upkeep, and the one after another use
            if left > 0 and int(v.me.library_size or 0) > n + 1:
                return [self.rec({"choice": choice_key(c)}, 30.0, f"{p.name}: {n} card{'s' * (n > 1)} for {n} life at our upkeep, their attacks take {hits} of {v.me.life}",
                                 purpose="cards for life", csi_level=5)]
        return []

    def gives_cards(self, ctx: Context) -> list[Recommendation]:
        """An ability of ours that draws for the others and not for us is no draw of ours (Deadpool's text: "each other player draws a card")."""
        if self.player.goldfish or ctx.kind != "priority":
            return []
        ours = {str(p.id): p for p in ctx.view.me.battlefield}
        out = []
        for c in ctx.choices:
            p = ours.get(str(choice_key(c))) if c.get("action") == "activate" else None
            uses = [e for _cost, e in activated(clean(tuple(str(r) for r in p.rules or ())))] if p is not None else []
            if uses and all(re.search(r"\beach (?:other player|opponent) draws\b", e) and "you draw" not in e for e in uses):
                out.append(self.rec({"choice": choice_key(c)}, -150.0, f"{p.name}: the cards go to the others", purpose=OPEN, csi_level=4, any_payment=True))
        return out
