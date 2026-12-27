"""A search at instant speed that brings the answer to what is on the stack now (Wishclaw Talisman, Sisay, Eladamri's Call).

Two things on the stack are worth it: an opposing answer to a spell of ours that wins the game, and a spell or an ability that wins it for an
opponent on this turn. Nothing we hold may stop it, and what the search finds must be payable at once from what is left, or answer as it enters
the battlefield. A line of ours that has its next step goes on, and one item is searched for once. For anything less the search keeps its card for our own line (fetch.py weighs that on our own turn).
"""

from __future__ import annotations

import re
from types import SimpleNamespace
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from .. import elsewhere
from ..cardfacts import ABILITY_COUNTERS, COUNTER_BODIES, REDIRECTS, stops_spells
from ..model import card_cost, parse, pay
from ..specialist import _name, _ours_item
from .answers import answer_options, applies, free_now, simply_paid
from .lines import activated, clean
from .protect import our_win_under_counter
from .resolve import Search

REPLY = "fetch the answer to the stack"
MEM = "csi_reply"                # (turn, the item it is for, whether that is aimed at a win of ours)
SEARCH = re.compile(r"^search your library for (.+?),? (?:and )?(?:reveal (?:it|that card), )?put (?:it|that card) (into your hand|onto the battlefield)")


def ability_search(rules: Any) -> tuple[str, Search, bool] | None:
    """(mana of the cost, search, whether the card enters the battlefield) of an activated ability that finds one card of our choice."""
    for cost, effect in activated(clean(tuple(str(r) for r in rules or ()))):
        m = SEARCH.match(effect)
        if m and "land card" not in m.group(1) and "sacrifice {this}" not in cost:
            return "".join(re.findall(r"\{[0-9wubrgc]\}", cost)).upper(), Search(m.group(1)), m.group(2).startswith("onto")
    return None


class Replying:
    def _for_what(self, ctx: Any) -> tuple[dict, bool] | None:
        """(the stack item to be answered, whether it is aimed at a win of ours)."""
        stack = list(ctx.view.stack or [])
        hit = our_win_under_counter(ctx.view, ctx.choices, ctx.catalogue)
        if hit is not None:
            return next((it for it in reversed(stack) if str(it.get("name")) == hit[1] and not _ours_item(ctx, it)), {}), True
        if ctx.view.my_turn:
            return None
        case = next((c for c in self.cases(ctx, True) if not c.ours and (c.finish or c.now and c.turns < 0)), None)
        return (case.item, False) if case is not None else None

    def _found(self, ctx: Any, names: set[str], item: dict, ours: bool, state: Any, play: bool) -> str:
        """The card among these that answers the item: a free one first, then the cheapest. Pact of Negation only where the win ends the game."""
        v, cat = ctx.view, ctx.catalogue
        if play:
            return min((n for n in names if n in COUNTER_BODIES and applies(ctx, n, item)), default="")
        got = []
        who = next((o for o in v.opponents if o.name == (item.get("controller") or item.get("owner"))), None)
        for n in names:
            if simply_paid(ctx, n, who) or not (stops_spells(n) or n in ABILITY_COUNTERS) or n in REDIRECTS or n in COUNTER_BODIES or not applies(ctx, n, item) or n == "Pact of Negation" and not ours:
                continue
            free = free_now(SimpleNamespace(view=v, catalogue=cat), n)
            if free or state is not None and pay(state, card_cost(n, cat)) is not None:
                got.append((not free, int((cat.get(n) or {}).get("mana_value") or 0), n))
        return min(got)[2] if got else ""

    def _runs(self, recs: Any) -> bool:
        """A line of ours is under way and has its next step: a plan of this turn, or an executor's move (levels 1 to 3) other than waiting."""
        plan = getattr(self.player, "turn_plan", None)
        return plan is not None or any(r.score > 0 and (r.features or {}).get("part") != "interact" and int((r.features or {}).get("csi_level") or 9) <= 3
                                       and str(r.action.get("choice")) != "no" for r in recs or [])

    def reply(self, ctx: Context, recs: Any = ()) -> list[Recommendation]:
        if self.player.goldfish or ctx.kind not in ("priority", "target") or not ctx.view.stack:
            return []
        v, cat, mem = ctx.view, ctx.catalogue, ctx.memory.__dict__
        if ctx.kind == "target":
            turn, for_, ours = mem.get(MEM) or (None, "", False)
            top = v.stack[-1]                                  # top last
            item = next((it for it in reversed(v.stack) if not _ours_item(ctx, it) and str(it.get("name")) == for_), None)
            rules = (cat.get(str(top.get("source_card") or top.get("name"))) or {}).get("rules")
            s = ability_search(rules) if top.get("ability_text") else None
            if turn != v.turn or item is None or not _ours_item(ctx, top) or s is None and self._to_hand(str(top.get("name")), cat) is None:
                return []
            play = s is not None and s[2]
            name = self._found(ctx, {_name(c) for c in ctx.choices if c.get("target_type") != "permanent"}, item, ours, self.player._plan_state(ctx), play)
            c = next((c for c in ctx.choices if _name(c) == name), None)
            if c is None:
                return []
            if play:                                           # it answers as it enters: its mode and target prompts follow the same object
                mem["csi_answer_intent"] = {"turn": v.turn, "card": name, "target": for_, "at": self.place(ctx, item), "redirect": False, "copy": False, "picked": False}
            return [self.rec({"choice": choice_key(c)}, 1000.0, f"fetch {name}: it answers {for_}", purpose=REPLY, csi_level=2, target=name)]
        offered = []
        for c in ctx.choices:
            if c.get("action") == "activate":
                p = next((p for p in v.me.battlefield if p.name == _name(c)), None)
                s = ability_search(p.rules or (p.card or {}).get("rules")) if p is not None else None
                if s is not None:
                    most = int(p.power or 0) - 1 if "less than {this}'s power" in s[1].what else 99
                    offered.append((c, parse(s[0]), Search(s[1].what, most), s[2]))
            elif c.get("action") == "cast" and "Instant" in ((cat.get(_name(c)) or {}).get("types") or []) and (s := self._to_hand(_name(c), cat)) is not None:
                offered.append((c, card_cost(_name(c), cat), s, False))
        what = self._for_what(ctx) if offered and not (v.my_turn and self._runs(recs)) else None
        if what is None or what[0] is not v.stack[-1] or (mem.get(MEM) or ())[:2] == (v.turn, str(what[0].get("name"))) \
                or answer_options(ctx, what[0], what[1], pieces=True):
            return []                      # nothing to stop, not yet (what lies over it resolves first), searched for already, or one we hold will do
        state = self.player._plan_state(ctx)
        raw = next((b for b in (getattr(ctx.req, "observation", None) or {}).get("board") or [] if b.get("is_you")), {})
        deck = set(self.player.deck_cards) - elsewhere.away(ctx) - {str(g.get("name") if isinstance(g, dict) else g) for g in raw.get("exile") or []} - {h.name for h in v.hand} - {p.name for p in v.me.battlefield} \
            - {str(g.get("name")) for g in v.me.graveyard or [] if isinstance(g, dict)} - {str(it.get("name")) for it in v.stack}
        for c, cost, s, play in offered:
            left = pay(state, cost) if state is not None else None
            name = self._found(ctx, {n for n in deck if s.finds(cat.get(n))}, what[0], what[1], left, play) if left is not None else ""
            if name:
                mem[MEM] = (v.turn, str(what[0].get("name")), what[1])
                return [self.rec({"choice": choice_key(c)}, 470.0, f"{_name(c)} for {name}: it answers {what[0].get('name')}, "
                                 + ("aimed at our win" if what[1] else f"with which {what[0].get('controller') or what[0].get('owner')} wins this turn"),
                                 purpose=REPLY, csi_level=2, target=name)]
        return []
