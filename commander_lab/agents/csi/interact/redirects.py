"""A new target for an opposing ability (Deflecting Swat, Redirect Lightning): an answer to the step of a line that is aimed at a permanent of
its own, when another legal target leaves the line without that step.

What the step brings is ``abilities.ability_worth``'s to say. Which targets there are is read from the ability's words, and what it would do
to each from the same words: untap it, take it, or send it away and back.
"""

from __future__ import annotations

import re
from typing import Any

from ...generalist.core import Recommendation, choice_key
from ..cardfacts import REDIRECTS
from ..specialist import _name, _ours_item
from . import clock, tonight
from .aim import card_effect, may_hit
from .lines import clean

AIMED = re.compile(r"\b(?P<other>another |other )?target (?P<legend>legendary )?(?P<kind>creature|permanent|artifact|enchantment|land)s?(?P<whose> you control| you don't control| an opponent controls)?")
BLINK = re.compile(r"\bexile\b[^|]*\breturn (?:it|that card|them) to the battlefield")
ENTERS = re.compile(r"\bwhen(?:ever)? \{?this\}?[^|,]* enters|\benters?\b[^|]* as a copy")
AIM = "aim an answer"
USELESS = 1.0                    # below it the new target leaves the line without its step


def turns_abilities(name: str, catalogue: Any) -> bool:
    text = " ".join(clean(tuple(str(r) for r in ((catalogue.get(name) if catalogue is not None else None) or {}).get("rules") or ())))
    return name in REDIRECTS and "target spell or ability" in text


class Redirecting:
    def redirects_offered(self, ctx: Any) -> bool:
        return any(c.get("action") == "cast" and turns_abilities(_name(c), ctx.catalogue) for c in ctx.choices)

    def elsewhere(self, ctx: Any, it: dict[str, Any]) -> list[tuple[float, str, str]]:
        """(what it brings its controller there, id, name) of every other target the ability could have, the most useless first. Empty for
        one that is not aimed at its controller's permanents alone, or at several in different words."""
        text = clean((str(it.get("ability_text") or ""),))[0]
        m, aimed = AIMED.search(text), {str(t.get("id")) for t in it.get("targets") or []}
        who = str(it.get("controller") or it.get("owner"))
        owner = next((o for o in ctx.view.opponents if o.name == who), None)
        if m is None or not aimed or len(aimed) > 1 and len(AIMED.findall(text)) > 1 or owner is None or not aimed <= {str(p.id) for p in owner.battlefield}:
            return []
        blink, steals = bool(BLINK.search(text)), "gain control of" in text
        if not blink and "untap" not in text:
            return []
        source = str(it.get("source_card") or it.get("name"))
        worth = self._values(ctx, clock.GONE)
        haste = tonight._haste(clock.seat_of(owner, ctx.catalogue, self.commanders().get(owner.name, ())))
        out = []
        for o in [*ctx.view.opponents, *([] if blink or steals else [ctx.view.me])]:          # one of ours may be untapped
            for p in o.battlefield:
                own = o is owner
                kinds = {t.lower() for t in (p.card or {}).get("types") or []} | {"permanent"} | ({"creature"} if p.is_creature else set())
                if str(p.id) in aimed or m["kind"] not in kinds or m["other"] and p.name == source or m["whose"] and (m["whose"] == " you control") != own \
                        or m["legend"] and "Legendary" not in ((p.card or {}).get("supertypes") or ()):
                    continue
                if o is ctx.view.me:                # what is tapped of ours first
                    out.append((0.0, -1.0 - bool(clock._piece(p, set(), ctx.catalogue).card.output) if p.tapped else 0.0, str(p.id), p.name))
                    continue
                piece = clock._piece(p, set(), ctx.catalogue)
                rules = " | ".join(clean(tuple(str(r) for r in p.rules or (p.card or {}).get("rules") or ())))
                if blink:
                    # a creature that comes back is untapped, but cannot be tapped this turn
                    use = 1.0 if ENTERS.search(rules) or haste and piece.card.output else 0.0
                elif piece.card.output or p.is_land:
                    use = (1.0 if own or steals else 0.2) if p.tapped or steals else 0.0
                else:
                    use = 0.5 if steals and not own else 0.4 if p.tapped else 0.0
                danger = worth.get(str(p.id), 0.0)
                out.append((use, -danger if blink else danger, str(p.id), p.name))
        return [(use, i, n) for use, _d, i, n in sorted(out)]

    def turns_away(self, ctx: Any, it: dict[str, Any]) -> bool:
        """Other targets, one for each it has, make the ability useless to its controller, and it is the only one of its source: a target prompt does
        not say which of two it means."""
        source = str(it.get("source_card") or it.get("name"))
        same = [o for o in ctx.view.stack or [] if o.get("ability_text") and not _ours_item(ctx, o) and str(o.get("source_card") or o.get("name")) == source]
        there, many = self.elsewhere(ctx, it), len(it.get("targets") or [])
        return len(same) == 1 and len(there) >= many > 0 and there[many - 1][0] < USELESS

    def hits_instead(self, ctx: Any, card: str, case: Any) -> tuple[float, str]:
        """(the pressure that goes, the permanent) where a redirect gives the removal aimed at a permanent of ours to the opposing permanent that is
        worth the most: that is where its target prompt sends it (F-278, tr-r22 ia-fresh-08 RogThras row 49)."""
        it = case.item
        if card not in REDIRECTS or not case.ours or it.get("ability_text") or not {str(t.get("id")) for t in it.get("targets") or []} & {str(p.id) for p in ctx.view.me.battlefield}:
            return 0.0, ""
        e = card_effect(str(it.get("name")), ctx.catalogue)
        if e is None or e.damage:
            return 0.0, ""
        worth = self._values(ctx, e.to)
        return max(((worth.get(str(p.id), 0.0), p.name) for o in ctx.view.opponents for p in o.battlefield if may_hit(e, p)), default=(0.0, ""))

    def new_target(self, ctx: Any, card: str, source: str) -> list[Recommendation]:
        """The target our redirect gives the ability it took: the next one, where it has several (``turned``: those given)."""
        it = next((it for it in reversed(ctx.view.stack or []) if it.get("ability_text") and not _ours_item(ctx, it)
                   and source in (it.get("name"), it.get("source_card"))), None)
        offered = {str(choice_key(c)): c for c in ctx.choices}
        mem = ctx.memory.__dict__.get("csi_answer_intent") or {}
        for use, i, name in self.elsewhere(ctx, it) if it is not None else []:
            if i in offered and use < USELESS and i not in mem.get("turned", ()):
                mem["turned"] = (*mem.get("turned", ()), i)
                return [self.rec({"choice": choice_key(offered[i])}, 800.0, f"{card}: {source}'s ability goes to {name}, where it does least",
                                 purpose=AIM, csi_level=2)]
        return []
