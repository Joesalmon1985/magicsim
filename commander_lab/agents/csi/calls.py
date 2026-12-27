"""The strategy calls between finished proposals, just before the controller picks one (choice.py; docs/cedh/architecture/TACTICS-AND-STRATEGY.md, "Wiring"):
``attack`` (go or stay home) and ``build`` (mana, a card engine, the commander or a body where only one of them can be paid for).

Asked only under a policy that chooses. What a line of ours, a veto or the defence has decided (level 4 and above) is no question here, and an answer is carried
out by taking the proposals of the other ways away: no move is made that no part proposed."""
from __future__ import annotations

from typing import Any

from ..generalist.combat import crackback_risk, defenders_blockers, fighter_from, predict_blocks
from ..generalist.core import Recommendation, choice_key
from ..generalist.specialists import PASS, AttackSpecialist
from . import choice, ledger
from .arbiter import arbitrate_levels, decided_level, level_of
from .combat import table_lethal

PROGRESS = 5                        # from this level on a proposal is progress or development, not a line, a veto or a defence
BUILDS = ("mana", "cards", "commander", "body")


def settle(player: Any, ctx: Any, recs: list[Recommendation], weights: dict[str, float], legal: Any) -> list[Recommendation]:
    """The proposals that are left once the seat has made its call; all of them where there is none to make."""
    if choice.policy() == "baseline":
        return recs
    v = ctx.view
    if ctx.kind == "attackers" and v.my_turn and not player.goldfish:
        return attack(ctx, recs, weights, legal)
    if ctx.kind == "priority" and v.my_turn and v.is_main_phase and not v.stack:
        return build(player, ctx, recs, weights, legal)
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


# ---- what to build -----------------------------------------------------------------------------------------------------------------
def build(player: Any, ctx: Any, recs: list[Recommendation], weights: dict[str, float], legal: Any) -> list[Recommendation]:
    """The best cast of each kind at the level that decides. A call only between casts that cannot both be paid for this turn: of two that can, the order is
    a matter of tactics and stays the pilot's."""
    from .proposals import kind_of
    from .specialist import _casts_commander, _commander_cost
    verdict = arbitrate_levels(recs, weights, legal)
    level = decided_level(verdict)
    if verdict.fallback or level < PROGRESS:
        return recs
    by: dict[str, list[Recommendation]] = {}
    for r in recs:
        by.setdefault(str(r.action.get("choice")), []).append(r)
    chosen, best, values = str(verdict.action.get("choice")), {}, getattr(ctx, "csi_values", None) or {}
    now = getattr(ctx, "csi_baseline", None)
    for c in ctx.choices:
        key, name, said = str(choice_key(c)), str(c.get("name") or ""), by.get(str(choice_key(c))) or []
        casts = _casts_commander(c)
        good = [r for r in said if r.score > 0]
        if c.get("action") != "cast" and not casts or not good or any(r.score < 0 and level_of(r) <= 4 for r in said) or min(map(level_of, good)) != level:
            continue
        kind = kind_of(ctx.catalogue.get(name), casts)
        cost = _commander_cost(ctx, name) if casts else str((ctx.catalogue.get(name) or {}).get("mana_cost") or "")
        if kind not in BUILDS or not cost or "{X}" in cost:
            continue
        support = sum(float(weights.get(r.specialist, 1.0)) * r.score for r in said if level > PROGRESS or level_of(r) == level and r.score > 0)
        if kind not in best or key == chosen or best[kind][0] != chosen and support > best[kind][1]:
            best[kind] = (key, support, name, cost)
    today = next((k for k, b in best.items() if b[0] == chosen), None)
    if today is None or len(best) < 2:
        return recs
    mana, (_k, _s, name, cost) = ledger.mana_of(ctx), best[today]
    rivals = {k: b for k, b in best.items() if k == today or ledger.can_pay(mana, b[3], b[2])
              and not ledger.beside(mana, cost, name, b[3], b[2]) and not ledger.beside(mana, b[3], b[2], cost, name)}
    valued = now is not None and all(b[0] in values for b in rivals.values())
    ways = choice.sound("build", **{k: values[b[0]][0] - now if valued else b[1] for k, b in rivals.items()}) if len(rivals) > 1 else []
    if len(ways) < 2 or today not in {w.name for w in ways}:
        return recs
    casts_so_far = ctx.memory.__dict__.get("csi_casts") or (None, 0)
    said = choice.put(ctx, "build", today, lambda: ways, casts_so_far[1] if casts_so_far[0] == ctx.view.turn else 0, about={w.name: rivals[w.name][2] for w in ways})
    if said == today or said not in {w.name for w in ways}:
        return recs
    return [r for r in recs if r.score <= 0 or level_of(r) < PROGRESS or str(r.action.get("choice")) == rivals[said][0]]


__all__ = ["attack", "build", "figures", "settle"]
