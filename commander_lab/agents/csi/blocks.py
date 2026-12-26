"""Blocks that keep us alive (CSI layer; the frozen reference block planner is untouched).

The reference planner (generalist/combat.plan_blocks) first gives a blocker to any attacker it can kill for nothing, and looks at
our life only afterwards, with the blockers that are left. tr-r13 ia-fresh-01: at 5 life the one blocker, Thassa's Oracle, "ate"
Lotho (2 damage) and the 7/7 beside it killed us; blocking the 7/7 left us at 3.

Here the reference's blocks are kept whenever we live through them. When we would not (life, or 21 from one commander), every way to
give our blockers to the attackers is looked at, and among those we survive the one that costs least is made: what dies on either
side, and the damage taken, which weighs more near the end. When none is found the reason says so and the reference's blocks
stand: no creature more is thrown away. The engine's combat rules as seen on the board: menace needs two blockers, trample goes over what blocks it
(deathtouch counts one for each blocker), flying, shadow, fear, intimidate and skulk are heeded. Tricks are not predicted."""

from __future__ import annotations

from typing import Any

from ..generalist.combat import Fighter, can_block, duel, fighter_from, kills, plan_blocks
from ..generalist.core import Context, Recommendation, choice_key

NODES = 40000                   # assignments looked at (a count, not a time: the same board gives the same blocks)
NEAR = 10                       # life at or below which damage weighs like a card
COMMANDER = 21


def _colours(ctx: Context, f: Fighter) -> set[str]:
    p = ctx.view.perms_by_id.get(f.id)
    return set(str(((p.card if p is not None else None) or {}).get("mana_cost") or "")) & set("WUBRG")


def may_block(ctx: Context, b: Fighter, a: Fighter) -> bool:
    if not can_block(b, a) or ("shadow" in a.keywords) != ("shadow" in b.keywords) or "skulk" in a.keywords and b.power > a.power:
        return False
    if a.keywords & {"fear", "intimidate"}:
        p = ctx.view.perms_by_id.get(b.id)
        artifact = "Artifact" in (((p.card if p is not None else None) or {}).get("types") or [])
        return artifact or ("B" in _colours(ctx, b) if "fear" in a.keywords else bool(_colours(ctx, a) & _colours(ctx, b)))
    return True


def goes_through(a: Fighter, blockers: list[Fighter]) -> int:
    if not blockers:
        return a.damage
    if "trample" not in a.keywords:
        return 0
    return max(0, a.damage - sum(1 if "deathtouch" in a.keywords else max(0, b.toughness) for b in blockers))


def fatal(me: str, life: int, attackers: list[Fighter], blocks: dict[str, list[Fighter]]) -> tuple[bool, int]:
    """(we die, the damage that comes through) with these blocks."""
    dmg = {a.id: goes_through(a, blocks.get(a.id) or []) for a in attackers}
    total = sum(dmg.values())
    return total >= life or any(a.commander and dmg[a.id] and a.commander_damage.get(me, 0) + dmg[a.id] >= COMMANDER for a in attackers), total


def _exchange(a: Fighter, bs: list[Fighter]) -> float:
    """What the block wins less what it loses, in card value."""
    if len(bs) == 1:
        a_dies, b_dies = duel(a, bs[0])
        return a.value * a_dies - bs[0].value * b_dies
    a_dies = not a.indestructible and (sum(b.damage for b in bs) >= a.toughness or any("deathtouch" in b.keywords for b in bs))
    lost, left = 0.0, a.damage
    for b in sorted(bs, key=lambda b: -b.value):
        need = 1 if "deathtouch" in a.keywords else b.toughness
        if kills(a, b) and left >= need:
            lost, left = lost + b.value, left - need
    return a.value * a_dies - lost


def best_blocks(ctx: Context, attackers: list[Fighter], blockers: list[Fighter]) -> tuple[dict[str, list[Fighter]], bool, bool]:
    """(blocks by attacker, we survive them, every assignment was looked at)."""
    me, life = ctx.view.me.name, int(ctx.view.me.life)

    def last(a: Fighter) -> bool:
        return a.commander and a.commander_damage.get(me, 0) + a.damage >= COMMANDER
    order = sorted(attackers, key=lambda a: (not last(a), -a.damage, a.id))
    can = {a.id: [b for b in sorted(blockers, key=lambda b: (b.value, b.id)) if may_block(ctx, b, a)] for a in order}
    alike = {b.id: (b.power, b.toughness, frozenset(b.keywords), round(b.value, 3)) for b in blockers}
    nodes = [0]
    best: list = []

    def ways(a: Fighter, used: frozenset) -> list[list[Fighter]]:
        free, seen, out = [b for b in can[a.id] if b.id not in used], set(), []
        for i, b in enumerate(free):
            one = (alike[b.id],)
            if "menace" not in a.keywords and one not in seen:
                seen.add(one)
                out.append([b])
            for c in free[i + 1:]:
                two = tuple(sorted((alike[b.id], alike[c.id]), key=str))
                if two not in seen:
                    seen.add(two)
                    out.append([b, c])
        if "trample" in a.keywords and len(free) > 2:
            out.append(free)
        return sorted(out, key=lambda bs: (goes_through(a, bs), len(bs), -_exchange(a, bs)))

    def look(i: int, used: frozenset, got: dict, dealt: int, dead: bool, worth: float) -> None:
        nodes[0] += 1
        if nodes[0] > NODES:
            return
        if dealt >= life or dead:
            return
        if i == len(order):
            score = (worth - dealt * (1.0 if life - dealt <= NEAR else 0.25), -len(used))
            if not best or score > best[0]:
                best[:] = score, dict(got)
            return
        a = order[i]
        for bs in ways(a, used) + [[]]:
            d = goes_through(a, bs)
            look(i + 1, used | {b.id for b in bs}, {**got, a.id: bs} if bs else got, dealt + d,
                 dead or bool(a.commander and d and a.commander_damage.get(me, 0) + d >= COMMANDER), worth + (_exchange(a, bs) if bs else 0.0))
    look(0, frozenset(), {}, 0, False, 0.0)
    return best[1] if best else {}, bool(best), nodes[0] <= NODES


def fighters(ctx: Context) -> tuple[list[Fighter], list[Fighter]]:
    """Who attacks us, and who the engine lets block: as the reference block specialist reads the prompt."""
    view = ctx.view
    foes: dict[str, Fighter] = {}
    for a in [a for g in view.combat if g.get("defending") in (view.me.name, None) for a in g.get("attackers") or []] or view.incoming:
        foes.setdefault(str(a.get("id")), fighter_from(view.perms_by_id.get(str(a.get("id"))), a, ctx.valuer, view))
    mine: dict[str, Fighter] = {}
    for c in ctx.choices:
        i = choice_key(c)
        p = view.perms_by_id.get(i)
        if (p is not None and not p.is_creature) or (p is None and c.get("power") is None) or i in ctx.memory.bad_blockers.get(view.turn, set()):
            continue
        mine.setdefault(i, fighter_from(p, c, ctx.valuer, view))
    return list(foes.values()), list(mine.values())


def only_blockers(ctx: Context) -> None:
    """The engine's list for "Select blockers" also holds what may be cast or activated now (Endurance in hand); a creature that may block is marked. The
    rest was named as a blocker all the same, and the engine refused the whole block (tr-r22 ia-seen-02 Kinnan row 73, ia-seen-04 BlueFarm row 267).
    What cannot block is remembered for this attack alone: a creature tapped now may block the next opponent's."""
    if ctx.kind != "blockers":
        return
    attack = (ctx.view.turn, ctx.view.active_player)
    if ctx.memory.__dict__.get("csi_attack") != attack:
        ctx.memory.__dict__["csi_attack"] = attack
        ctx.memory.bad_blockers.pop(ctx.view.turn, None)
    may = {choice_key(c) for c in ctx.choices if c.get("choice_type") == "blocker"}
    ctx.memory.bad_blockers.setdefault(ctx.view.turn, set()).update(choice_key(c) for c in ctx.choices if c.get("action") and choice_key(c) not in may)


def survive(spec: Any, ctx: Context) -> list[Recommendation]:
    """The blocks we live through, when the reference's are not among them."""
    view = ctx.view
    if ctx.kind != "blockers" or not ctx.choices:
        return []
    foes, mine = fighters(ctx)
    if not foes or not mine or ctx.memory.block_prompts.get((view.turn, view.active_player, frozenset(f.id for f in foes)), 0) > \
            int(ctx.p("max_same_block_prompt", 2)):
        return []                               # the same prompt keeps coming back: the reference's loop guard answers
    by = {f.id: f for f in mine}
    usual: dict[str, list[Fighter]] = {}
    taken: set[str] = set()
    for b, a in plan_blocks(view, foes, mine, {**ctx.config.params, **ctx.profile.params}).pairs:
        if b not in taken:
            taken.add(b)
            usual.setdefault(a, []).append(by[b])
    usual = {a.id: usual[a.id] for a in foes if a.id in usual and not ("menace" in a.keywords and len(usual[a.id]) < 2)}
    life = int(view.me.life)
    dies, dealt = fatal(view.me.name, life, foes, usual)
    if not dies:
        return []
    blocks, lives, whole = best_blocks(ctx, foes, mine)
    blocks = blocks if lives else usual
    _d, left = fatal(view.me.name, life, foes, blocks)
    names = {f.id: f.name for f in foes}
    said = ", ".join(f"{' and '.join(b.name for b in bs)} on {names[a]}" for a, bs in blocks.items()) or "no block"
    if lives:
        why = f"survive first: {said} lets {left} of {life} life through (the usual blocks let {dealt} through)"
    else:
        why = f"no block survives this attack{'' if whole else ' that was found'}: {left} comes through against {life} life; the usual: {said}"
    act = {"blockers": ",".join(f"{b.id}:{a}" for a, bs in blocks.items() for b in bs)} if blocks else {"choice": "no"}
    return [spec.rec(act, 100.0, why, csi_level=2)]


__all__ = ["survive", "only_blockers", "best_blocks", "fatal", "goes_through", "may_block", "fighters"]
