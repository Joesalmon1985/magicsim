"""Who stays home from an attack, for the attack that comes back.

Two things are certain and no matter of taste (F-329, tr-r23 ia-fresh-05 Blue Farm rows 399 and 478): an attacker that a kill does not need gains nothing
there, and at home it blocks; and an attack that kills nobody does not leave us open to an attack that takes our life, where blockers at home would
prevent it. How much we attack otherwise is the attack adviser's.
"""

from __future__ import annotations

import re
from typing import Any

from ...generalist.core import Context, Recommendation, choice_key
from ..arbiter import level_of
from ..combat import _dmg, blockers_of, life_to_kill, through
from .brink import deadly
from .lines import clean

GAINS = re.compile(r"\bwhenever (?:\{this\}|equipped creature|enchanted creature|(?:a|one or more) creatures? you control)[^|,]*(?:attacks?|deals? combat damage)")
PURPOSE = "blockers at home"


class Home:
    def blockers_home(self, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
        plan = ctx.memory.attack_plan or {}
        if self.player.goldfish or ctx.kind != "attackers" or plan.get("turn") != ctx.view.turn or plan.get("declared") or not plan.get("order"):
            return []
        lead = max((r for r in recs if r.score > 0), key=lambda r: (-level_of(r), r.score), default=None)
        if lead is None or level_of(lead) < 6 or not lead.action.get("attackers"):
            return []
        v, to = ctx.view, plan.get("defender_by_attacker") or {}
        mine = {str(p.id): p for p in v.me.battlefield}
        order = [i for i in plan["order"] if i in mine]
        foe = next((o for o in v.opponents if o.name == plan.get("primary")), None)
        sent = [mine[i] for i in order if to.get(i, plan.get("primary")) == plan.get("primary")]
        if foe is None or not sent:
            return []
        kill = through(sent, blockers_of(foe)) >= life_to_kill(foe)
        left = [o for o in v.opponents if getattr(o, "alive", True) and (o is not foe or not kill)]
        idle = [p for p in v.me.battlefield if p.is_creature and not p.tapped and not p.has("can't block") and (str(p.id) not in order or p.has("vigilance"))]
        back = {o.name: [p for p in o.creatures if _dmg(p) > 0 and not p.has("defender")] for o in left}

        def gains(p: Any) -> bool:
            return GAINS.search(" | ".join(clean(tuple(p.rules or ())))) is not None

        def blocks(p: Any) -> bool:
            return not p.has("can't block") and not p.has("vigilance")
        stay: list = []
        if kill:
            go = [p for p in sent if gains(p) or not blocks(p)]
            rest = sorted((p for p in sent if p not in go), key=_dmg, reverse=True)
            while rest and through(sorted(go, key=_dmg, reverse=True)[1:], blockers_of(foe)) < life_to_kill(foe):
                go.append(rest.pop(0))          # still a kill without the biggest of them
            if rest and any(through(b, [*idle, *rest]) < through(b, idle) for b in back.values()):
                stay = rest
            why = f"{foe.name} dies without them, and at home they block"
        else:
            who = {n: b for n, b in back.items() if deadly(v.me.name, int(v.me.life or 0), b, idle)}
            for p in sorted((p for p in sent if blocks(p)), key=lambda p: (gains(p), _dmg(p), str(p.id))) if who else ():
                stay.append(p)
                if not any(deadly(v.me.name, int(v.me.life or 0), b, [*idle, *stay]) for b in who.values()):
                    break
            else:
                stay = []
            why = f"without them {' and '.join(who)} can take our {v.me.life} life next turn"
        if not stay:
            return []
        home = {str(p.id) for p in stay}
        plan["order"] = [i for i in plan["order"] if i not in home]
        offered = {str(choice_key(c)) for c in ctx.choices}
        now = {"attackers": ",".join(i for i in plan["order"] if i in offered)} if plan["order"] else {"choice": "no"}
        names = ", ".join(p.name for p in stay)
        return [Recommendation(lead.action, -150.0, f"not everybody attacks: {why}", lead.specialist, features={"part": "interact", "purpose": PURPOSE, "csi_level": 4}),
                self.rec(now, max(lead.score, 3.0), f"attack, {names} at home: {why}", purpose=PURPOSE, csi_level=6)]


__all__ = ["Home"]
