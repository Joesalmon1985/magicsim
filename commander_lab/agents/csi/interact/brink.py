"""The moment we would lose: a card after which we cannot lose this turn is cast then, and not before.

The loss is read where nothing of ours can come between it and us any more: blocks are made and what comes through takes our life, the
ability that wins an opponent the game is on top of the stack with its condition met, or a spell or ability there deals us as much as we have.
Where such a card covers a win of our own, the line names its moment (win_enters).
"""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

from ...generalist.combat import fighter_from
from ...generalist.core import Context, Recommendation, choice_key
from ..blocks import fatal
from ..specialist import _name, _ours_item
from ..stackread import handled
from .abilities import wins_as_it_resolves
from .lines import clean

KEEPS = "you can't lose the game this turn"
DENIES = "your opponents can't win the game this turn"
HITS = re.compile(r"\bdeals (\d+) damage to (any target|target (?:player|opponent|creature or player)|each (?:opponent|player))")
PURPOSE = "we cannot lose this turn"
AFTER_BLOCKS = ("DECLARE_BLOCKERS", "FIRST_COMBAT_DAMAGE")


class Brink:
    def hold_on(self, ctx: Context) -> list[Recommendation]:
        """Angel's Grace in the attack that kills us, once blocks are made (F-260, tr-r22 ia-seen-05 Hashaton row 177: 27 damage against 27 life and
        {W} up), or in answer to what else ends the game this moment. An answer to it that we hold goes first: its score is higher."""
        if self.player.goldfish or ctx.kind != "priority":
            return []
        cards = [(c, text) for c in ctx.choices if c.get("action") == "cast" for text in [self._rules(ctx, _name(c))] if KEEPS in text]
        why = (self._struck(ctx) or self._beaten(ctx, any(DENIES in t for _c, t in cards))) if cards else ""
        return [self.rec({"choice": choice_key(c)}, 300.0, f"{_name(c)}: {why}, and after it we cannot lose this turn", purpose=PURPOSE, csi_level=2)
                for c, _t in cards[:1] if why]

    @staticmethod
    def _struck(ctx: Any) -> str:
        """The attack as it stands after blocks takes our life."""
        v = ctx.view
        if v.my_turn or v.stack or v.step not in AFTER_BLOCKS:
            return ""
        foes, blocks = [], {}
        for g in v.combat or []:
            for a in (g.get("attackers") or []) if g.get("defending") == v.me.name else []:
                f = fighter_from(v.perms_by_id.get(str(a.get("id"))), a, ctx.valuer, v)
                if v.step == "FIRST_COMBAT_DAMAGE":         # its first strike is done
                    if "first strike" in f.keywords and "double strike" not in f.keywords:
                        continue
                    f = replace(f, keywords=f.keywords - {"double strike"})
                by = [fighter_from(v.perms_by_id.get(str(b.get("id"))), b, ctx.valuer, v) for b in g.get("blockers") or []]
                if g.get("blocked") and not by and "trample" not in f.keywords:
                    continue                                # what blocked it is gone, and it stays blocked
                foes.append(f)
                blocks[f.id] = by
        life = int(v.me.life or 0)
        dies, dealt = fatal(v.me.name, life, foes, blocks) if foes and life > 0 else (False, 0)
        return f"{dealt} damage comes through against {life} life" if dies else ""

    def _beaten(self, ctx: Any, denies: bool) -> str:
        """What is on top of the stack ends the game for us as it resolves."""
        v = ctx.view
        stack = list(v.stack or [])
        if not stack or _ours_item(ctx, stack[-1]) or handled(len(stack) - 1, stack):
            return ""
        top, life = stack[-1], int(v.me.life or 0)
        opp = next((o for o in v.opponents if o.name == (top.get("controller") or top.get("owner"))), None)
        said = clean((str(top.get("ability_text") or ""),))[0]
        if denies and opp is not None and wins_as_it_resolves(said, opp):
            return f"{top.get('name')} wins the game for {opp.name} as it resolves"
        m = HITS.search(said or self._rules(ctx, str(top.get("name"))))
        at_us = m is not None and (m.group(2).startswith("each") or any(str(t.get("name")) == v.me.name for t in top.get("targets") or [] if isinstance(t, dict)))
        return f"{top.get('name')} deals {m.group(1)} damage against {life} life" if at_us and 0 < life <= int(m.group(1)) else ""
