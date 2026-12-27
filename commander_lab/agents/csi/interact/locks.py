"""What a lock on the table costs a spell of ours, where the general adviser prices it wrongly.

Under a card that allows each player one noncreature spell a turn (Deafening Silence), nothing is taxed and creature spells are free of
it. The price of a noncreature spell is the turn's one place: the best other one we could cast instead (resolve.py). While a line of
ours runs, the place is its finisher's: an answer takes it only to save the line or to stop a spell that wins as it resolves.
"""

from __future__ import annotations

import re
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from ..arbiter import level_of
from ..coordinator import live_step
from ..cardfacts import REDIRECTS
from ..specialist import _name, _ours_item
from . import clock
from .clock import ONE_A_TURN
from .keep import NEW_HAND
from .lines import clean
from .resolve import worth
from .threats import stack_threats

THEIR_TOKEN = re.compile(r"(?:its controller|that player|they|target opponent) creates? (?:a|two)\b[^.]*\btokens?\b")
MARGIN = 0.1                     # the pressure by which another spell must be better


def one_a_turn(view: Any) -> str:
    """The card in play that allows one noncreature spell a turn, or ''. ("your opponents": an opponent's only.)"""
    for owner in [view.me, *view.opponents]:
        for p in owner.battlefield:
            m = ONE_A_TURN.search(" | ".join(clean(tuple(p.rules or ()))))
            if m and not (owner is view.me and m.group(0).startswith("your")):
                return p.name
    return ""


class Locks:
    def misread(self, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
        """And an instant whose token is an opponent's (Into the Flood Maw, Strix Serenade) is no creature of ours to develop (F-156, F-048), nor is
        there anything to turn where nothing of theirs on the stack has a target: the engine lists the cards Necropotence's trigger exiles as
        its "targets" (F-068, tr-r21 ia-fresh-09 RogSi row 135: Deflecting Swat for nothing)."""
        if self.player.goldfish:
            return []
        lock, name = one_a_turn(ctx.view), {str(choice_key(c)): _name(c) for c in ctx.choices}
        cat = ctx.catalogue
        theirs = {k for k, n in name.items() if {"Instant", "Sorcery"} & set((cat.get(n) or {}).get("types") or ()) and THEIR_TOKEN.search(self._rules(ctx, n).lower())}
        turns = {k for k, n in name.items() if n in REDIRECTS} if any(c.get("action") == "cast" for c in ctx.choices) else set()
        if turns and any(not _ours_item(ctx, it) and self.aims(ctx, it) for it in ctx.view.stack or []):
            turns = set()
        return [r for r in recs if r.score > 0 and str(r.action.get("choice")) in turns or lock and r.specialist == "staple" and (r.features or {}).get("restricted_by") == lock
                or r.specialist == "creature" and str(r.action.get("choice")) in theirs]

    def aims(self, ctx: Any, it: dict) -> bool:
        """The spell or the ability has a target, by its own words."""
        text = clean((str(it.get("ability_text") or "") or self._rules(ctx, str(it.get("name"))),))[0]
        return bool(re.search(r"\btarget\b|(?:^|\| )enchant ", text)) or not text

    def one_spell(self, ctx: Context, recs: list[Recommendation] = ()) -> list[Recommendation]:
        """On our turn the one noncreature spell is the one that brings our win nearest; the others wait. ``recs``: what the parts
        want: a running line's own next step is no answer of ours."""
        if self.player.goldfish or ctx.kind != "priority" or not ctx.view.my_turn or not one_a_turn(ctx.view):
            return []
        cat, me = ctx.catalogue, ctx.view.me
        live = live_step(ctx, getattr(self.player, "turn_plan", None))
        if live is None and ctx.view.stack:
            return []
        casts = [c for c in ctx.choices if c.get("action") == "cast"
                 and not {"Creature", "Land"} & set((cat.get(_name(c)) or {}).get("types") or ["Land"])]
        if live is not None:
            defend = ctx.memory.__dict__.get("csi_defend")
            if defend and defend[0] == ctx.view.turn or any(t.on_stack and t.score >= 1.0 for t in stack_threats(ctx.view)) \
                    or any(case.ours for case in self.cases(ctx)):
                return []
            steps = {r.key for r in recs if r.score > 0 and level_of(r) <= 3 and (r.features or {}).get("part") != "interact"}
            return [self.rec({"choice": choice_key(c)}, -1000.0, f"one noncreature spell this turn: it is kept for the running line ({live[0]})",
                             purpose="one spell a turn", csi_level=2)
                    for c in casts if Recommendation({"choice": choice_key(c)}, 0.0, "", "").key not in steps]
        if len({_name(c) for c in casts}) < 2:
            return []
        # one that another rule holds back does not take the place (F-207, tr-r24 ia-seen-09 RogSi row 275: Imperial Seal, whose card Necropotence would
        # have left on the library, kept Timetwister in the hand)
        held = {str(r.action.get("choice")) for r in recs if r.score <= -100 and level_of(r) <= 4}
        casts = [c for c in casts if str(choice_key(c)) not in held]
        if len({_name(c) for c in casts}) < 2:
            return []
        # with no turn of ours to come, what may still change the game this turn is a new hand, and nothing that pays later takes its place (F-207)
        new = [_name(c) for c in casts if NEW_HAND.search(self._rules(ctx, _name(c)))]
        if new and (end := self.no_more_turn(ctx)):
            why = f"one noncreature spell this turn, and no other turn of ours comes ({end}): {new[0]} may still find something"
            return [self.rec({"choice": choice_key(c)}, 30.0 if _name(c) == new[0] else -1000.0, why, purpose="one spell a turn", csi_level=4) for c in casts]
        hand, locked = frozenset(h.name for h in ctx.view.hand), clock._locked(ctx.view)
        gain = {n: worth(me, n, cat, self.our_commanders(ctx), hand - {n}, locked).gain for n in sorted({_name(c) for c in casts})}
        best = max(gain, key=lambda n: (gain[n], n))
        return [self.rec({"choice": choice_key(c)}, -1000.0, f"one noncreature spell this turn: {best} brings us nearer ({gain[best]:.2f}) than "
                         f"{_name(c)} ({gain[_name(c)]:.2f})", purpose="one spell a turn", csi_level=6)
                for c in casts if gain[_name(c)] + MARGIN < gain[best]]
