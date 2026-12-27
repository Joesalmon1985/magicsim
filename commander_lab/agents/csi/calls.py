"""The strategy calls between finished proposals, just before the controller picks one (choice.py; docs/cedh/architecture/TACTICS-AND-STRATEGY.md, "Wiring"):
``attack`` (go or stay home).

Asked only under a policy that chooses. What a line of ours, a veto or the defence has decided (level 4 and above) is no question here, and an answer is carried
out by taking the proposals of the other ways away: no move is made that no part proposed."""
from __future__ import annotations

from typing import Any

from ..generalist.combat import crackback_risk, defenders_blockers, fighter_from, predict_blocks
from ..generalist.core import Recommendation, choice_key
from ..generalist.specialists import PASS, AttackSpecialist
from . import choice
from .arbiter import arbitrate_levels, decided_level
from .combat import table_lethal

PROGRESS = 5                        # from this level on a proposal is progress or development, not a line, a veto or a defence


def settle(player: Any, ctx: Any, recs: list[Recommendation], weights: dict[str, float], legal: Any) -> list[Recommendation]:
    """The proposals that are left once the seat has made its call; all of them where there is none to make."""
    if choice.policy() == "baseline":
        return recs
    v = ctx.view
    if ctx.kind == "attackers" and v.my_turn and not player.goldfish:
        return attack(ctx, recs, weights, legal)
    return recs


# ---- the attack --------------------------------------------------------------------------------------------------------------------
def figures(ctx: Any, ids: list[str]) -> dict[str, float] | None:
    """What the attack brings and what staying home saves, both in damage: what goes through and the bodies lost on both sides, as the attack planner counts
    them, against what the strongest opponent hits us for because the attackers are tapped. None: no call. It ends a player, it would let us be killed, or a
    creature does something as it connects, whose worth is not counted in damage."""
    v, plan = ctx.view, ctx.memory.attack_plan or {}
    p = {**ctx.config.params, **ctx.profile.params}
    mine = {str(x.id): fighter_from(x, {}, ctx.valuer, v) for x in v.me.creatures}
    if not ids or any(i not in mine or mine[i].triggers or mine[i].commander for i in ids) or table_lethal(v, set(ids)) is not None:
        return None
    to, gain = plan.get("defender_by_attacker") or {}, 0.0
    for o in v.opponents:
        going = [mine[i] for i in ids if to.get(i, plan.get("primary")) == o.name]
        if not going:
            continue
        out = predict_blocks(going, defenders_blockers(o, ctx.valuer, v), o.life)
        if out.damage_through >= o.life:
            return None
        gain += out.damage_through * (1.0 + AttackSpecialist.aggression(None, ctx)) + out.defender_losses - out.attacker_losses
    share, keep, weight = p.get("crackback_multi_share", .6), p.get("attack_keep_blockers_life", 12), p.get("crackback_weight", 1.0)
    open_, shut = (crackback_risk(v, x, mine, ctx.valuer, share) for x in (set(ids), set()))
    if open_ >= v.me.life:
        return None

    def low(risk: int) -> float:
        return max(0.0, keep - (v.me.life - risk)) * weight
    return {"attack": gain, "home": open_ - shut + low(open_) - low(shut)}


def attack(ctx: Any, recs: list[Recommendation], weights: dict[str, float], legal: Any) -> list[Recommendation]:
    v, plan = ctx.view, ctx.memory.attack_plan or {}
    verdict = arbitrate_levels(recs, weights, legal)
    said = str(verdict.action.get("attackers") or "")
    if verdict.fallback or decided_level(verdict) < PROGRESS or not said or plan.get("declared") or not legal.can_pass:
        return recs
    ids = [str(choice_key(c)) for c in ctx.choices if c.get("choice_type") != "special" and choice_key(c) != "all"] if said == "all" else said.split(",")
    worth = figures(ctx, ids)
    ways = choice.sound("attack", **worth) if worth is not None else []
    if len(ways) < 2 or choice.put(ctx, "attack", "attack", lambda: ways, about={"home": ",".join(sorted(p.name for p in v.me.creatures if str(p.id) in ids))}) == "attack":
        return recs
    ctx.memory.attack_plan = {}                                 # nothing of it is declared later
    ctx.memory.attack_turns.discard(v.turn)
    home = Recommendation(dict(PASS), 20.0, f"no attack: worth {worth['attack']:.1f}, and {worth['home']:.1f} more comes back at us; this seat stays home", "csi",
                          features={"csi_level": PROGRESS})
    return [r for r in recs if r.score <= 0 or not r.action.get("attackers")] + [home]


__all__ = ["attack", "figures", "settle"]
