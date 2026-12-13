"""Bounded combat search for attacking and blocking.

The engine decides combat legality and resolution. This module only predicts outcomes
from observable facts (power, toughness, keywords, tapped state) so the attack and
block specialists can rank options. The search is bounded: a few candidate attack
sets per defender, greedy block assignment with limited double blocks.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .valuation import Valuer
from .view import GameView, Perm, PlayerView

EVASIVE = {"flying", "menace", "trample", "can't be blocked", "shadow"}


@dataclass
class Fighter:
    id: str
    name: str
    power: int
    toughness: int
    keywords: set[str]
    value: float
    controller: str
    commander: bool = False
    triggers: int = 0              # attack / combat-damage triggers worth getting
    commander_damage: dict[str, int] = field(default_factory=dict)
    vigilance: bool = False

    @property
    def first_strike(self) -> bool:
        return "first strike" in self.keywords or "double strike" in self.keywords

    @property
    def damage(self) -> int:
        return self.power * (2 if "double strike" in self.keywords else 1)

    @property
    def indestructible(self) -> bool:
        return "indestructible" in self.keywords


def fighter_from(perm: Perm | None, choice: dict[str, Any], valuer: Valuer, view: GameView) -> Fighter:
    def num(v: Any, d: int) -> int:
        try:
            return int(str(v))
        except (TypeError, ValueError):
            return d
    if perm is not None:
        trig = len(perm.classes & {"attack_trigger", "combat_damage_trigger"})
        return Fighter(perm.id, perm.name, num(choice.get("power"), perm.power), num(choice.get("toughness"), perm.toughness),
                       set(perm.keywords), valuer.permanent(perm, view), perm.controller, perm.is_commander, trig,
                       dict(perm.commander_damage), perm.has("vigilance"))
    return Fighter(str(choice.get("id")), choice.get("name", "?"), num(choice.get("power"), 0),
                   num(choice.get("toughness"), 1), set(), 1.0, "?")


def can_block(blocker: Fighter, attacker: Fighter) -> bool:
    if {"can't block", "decayed"} & blocker.keywords or "can't be blocked" in attacker.keywords:
        return False
    if "flying" in attacker.keywords and not ({"flying", "reach"} & blocker.keywords):
        return False
    return True


def kills(src: Fighter, dst: Fighter) -> bool:
    if src.power <= 0 or dst.indestructible:
        return False
    return "deathtouch" in src.keywords or src.damage >= dst.toughness


def duel(attacker: Fighter, blocker: Fighter) -> tuple[bool, bool]:
    """(attacker dies, blocker dies) for a one-on-one block, honouring first strike."""
    a_kills = kills(attacker, blocker)
    b_kills = kills(blocker, attacker)
    if attacker.first_strike and not blocker.first_strike and a_kills:
        return False, True
    if blocker.first_strike and not attacker.first_strike and b_kills:
        return True, False
    return b_kills, a_kills


@dataclass
class BlockOutcome:
    blocks: dict[str, list[str]]          # attacker id -> blocker ids
    damage_through: int
    attacker_losses: float
    defender_losses: float
    attackers_lost: list[str]
    unblocked: list[str]


def predict_blocks(attackers: list[Fighter], blockers: list[Fighter], defender_life: int,
                   max_double: int = 2) -> BlockOutcome:
    """A plausible defender response: kill attackers with blockers that survive, trade upward,
    and chump only when the attack would otherwise be lethal."""
    free = sorted(blockers, key=lambda b: b.value)
    blocks: dict[str, list[str]] = {}
    att_sorted = sorted(attackers, key=lambda a: -a.value)
    for a in att_sorted:
        if "menace" in a.keywords:
            continue  # handled below with pairs
        for b in free:
            if not can_block(b, a):
                continue
            a_dies, b_dies = duel(a, b)
            if a_dies and not b_dies:
                blocks[a.id] = [b.id]
                free.remove(b)
                break
    for a in att_sorted:  # upward trades
        if a.id in blocks or "menace" in a.keywords:
            continue
        for b in free:
            if not can_block(b, a):
                continue
            a_dies, b_dies = duel(a, b)
            if a_dies and b.value < a.value:
                blocks[a.id] = [b.id]
                free.remove(b)
                break
    # menace: two blockers that together kill it
    for a in att_sorted:
        if "menace" not in a.keywords or a.id in blocks:
            continue
        pair = [b for b in free if can_block(b, a)][:2]
        if len(pair) == 2 and sum(b.power for b in pair) >= a.toughness and not a.indestructible:
            if min(b.value for b in pair) < a.value:
                blocks[a.id] = [b.id for b in pair]
                for b in pair:
                    free.remove(b)
    through = sum(a.damage for a in attackers if a.id not in blocks)
    trample_extra = 0
    for a in attackers:
        if a.id in blocks and "trample" in a.keywords:
            tough = sum(b.toughness for b in blockers if b.id in blocks[a.id])
            trample_extra += max(0, a.damage - tough)
    if through + trample_extra >= defender_life:  # chump to survive, biggest first
        for a in sorted([x for x in attackers if x.id not in blocks], key=lambda x: -x.damage):
            if through + trample_extra < defender_life:
                break
            cands = [b for b in free if can_block(b, a)]
            if "menace" in a.keywords:
                if len(cands) >= 2:
                    blocks[a.id] = [cands[0].id, cands[1].id]
                    free.remove(cands[0]); free.remove(cands[1])
                    through -= a.damage
                continue
            if cands:
                b = cands[0]
                blocks[a.id] = [b.id]
                free.remove(b)
                through -= a.damage
                if "trample" in a.keywords:
                    trample_extra += max(0, a.damage - b.toughness)
    by_id = {b.id: b for b in blockers}
    att_loss = 0.0
    def_loss = 0.0
    lost: list[str] = []
    for a in attackers:
        if a.id not in blocks:
            continue
        bs = [by_id[i] for i in blocks[a.id]]
        if len(bs) == 1:
            a_dies, b_dies = duel(a, bs[0])
            if a_dies:
                att_loss += a.value
                lost.append(a.id)
            if b_dies:
                def_loss += bs[0].value
        else:
            if sum(b.power for b in bs) >= a.toughness and not a.indestructible:
                att_loss += a.value
                lost.append(a.id)
            # attacker kills the most valuable blocker it can
            for b in sorted(bs, key=lambda x: -x.value):
                if kills(a, b):
                    def_loss += b.value
                    break
    return BlockOutcome(blocks, max(0, through) + trample_extra, att_loss, def_loss, lost,
                        [a.id for a in attackers if a.id not in blocks])


def defenders_blockers(opp: PlayerView, valuer: Valuer, view: GameView) -> list[Fighter]:
    out = []
    for p in opp.creatures:
        if p.tapped:
            continue
        out.append(fighter_from(p, {}, valuer, view))
    return out


@dataclass
class AttackPlan:
    defender: str | None
    attackers: list[str]
    defender_by_attacker: dict[str, str]
    score: float
    expected_damage: int
    lethal: bool
    features: dict[str, Any]
    reason: str


def crackback_risk(view: GameView, attacking: set[str], my_fighters: dict[str, Fighter], valuer: Valuer,
                   multi_share: float = 0.6) -> int:
    """Damage the strongest opponent could swing back at us next turn past our remaining blockers.
    With several opponents alive, an opponent rarely sends everything at one player: only
    `multi_share` of its power is counted (1.0 when one opponent is left)."""
    worst = 0
    share = 1.0 if len(view.opponents) <= 1 else multi_share
    for opp in view.opponents:
        power = sum(p.power * (2 if p.has("double strike") else 1) for p in opp.creatures if not p.has("defender"))
        worst = max(worst, int(power * share))
    blockers_left = [f for i, f in my_fighters.items() if i not in attacking or f.vigilance]
    absorb = sum(min(f.toughness, 6) for f in blockers_left)
    return max(0, worst - absorb)


def plan_attack(view: GameView, attackers: list[Fighter], valuer: Valuer, params: dict[str, float],
                aggression: float, all_my_creatures: dict[str, Fighter]) -> AttackPlan:
    """Pick a defender and a set of attackers. Bounded: at most a handful of candidate sets per defender."""
    if not attackers or not view.opponents:
        return AttackPlan(None, [], {}, 0.0, 0, False, {}, "no attackers or no opponents")
    avg_life = sum(o.life for o in view.opponents) / len(view.opponents)
    best: AttackPlan | None = None
    keep_life = params.get("attack_keep_blockers_life", 12)
    trade_tol = params.get("attack_trade_tolerance", 0.0)
    max_n = int(params.get("max_attack_search", 6))
    ranked = sorted(attackers, key=lambda f: -(f.damage + f.value * 0.1))
    for opp in view.opponents:
        blockers = defenders_blockers(opp, valuer, view)
        # candidate sets: everyone; safe ones; evasive ones; top-k by power
        def safe(a: Fighter) -> bool:
            for b in blockers:
                if not can_block(b, a):
                    continue
                a_dies, b_dies = duel(a, b)
                if a_dies and not (b_dies and b.value - a.value >= trade_tol):
                    return False
            return True
        cands: list[list[Fighter]] = [list(attackers), [a for a in attackers if safe(a)],
                                      [a for a in attackers if a.keywords & EVASIVE]]
        for k in range(1, min(max_n, len(ranked)) + 1):
            cands.append(ranked[:k])
        seen: set[tuple[str, ...]] = set()
        for cand in cands:
            key = tuple(sorted(a.id for a in cand))
            if not cand or key in seen:
                continue
            seen.add(key)
            out = predict_blocks(cand, blockers, opp.life)
            dmg = out.damage_through
            lethal = dmg >= opp.life
            # commander damage lethal
            for a in cand:
                if a.commander and a.id in out.unblocked and a.commander_damage.get(opp.name, 0) + a.damage >= 21:
                    lethal = True
            trig = sum(a.triggers for a in cand if a.id in out.unblocked)
            score = dmg * (1.0 + aggression) + (out.defender_losses - out.attacker_losses) * 1.0
            score += params.get("attack_trigger_bonus", 1.5) * trig
            if lethal:
                score += params.get("attack_lethal_bonus", 50.0) + params.get("attack_elimination_bonus", 30.0)
            elif opp.life - dmg <= 10:
                score += dmg * 0.5
            score += params.get("leader_tiebreak", 0.05) * (opp.life - avg_life)
            risk = crackback_risk(view, {a.id for a in cand}, all_my_creatures, valuer, params.get("crackback_multi_share", 0.6))
            if not lethal and view.me.life - risk <= keep_life:
                score -= (keep_life - (view.me.life - risk)) * params.get("crackback_weight", 1.0)
            if not lethal and out.attacker_losses > out.defender_losses + 2 and dmg < 4:
                score -= out.attacker_losses
            plan = AttackPlan(opp.name, [a.id for a in cand], {a.id: opp.name for a in cand}, round(score, 2), dmg, lethal,
                              {"defender_life": opp.life, "predicted_blocks": out.blocks, "my_losses": round(out.attacker_losses, 2),
                               "their_losses": round(out.defender_losses, 2), "crackback": risk, "aggression": round(aggression, 2)},
                              f"attack {opp.name} with {len(cand)} for ~{dmg}" + (" (lethal)" if lethal else ""))
            if best is None or plan.score > best.score or (plan.score == best.score and len(plan.attackers) < len(best.attackers)):
                best = plan
    assert best is not None
    # Spread: attackers left out that are safe against some other opponent hit that opponent.
    if best.attackers:
        used = set(best.attackers)
        for a in attackers:
            if a.id in used:
                continue
            for opp in sorted(view.opponents, key=lambda o: o.life):
                if opp.name == best.defender:
                    continue
                bl = defenders_blockers(opp, valuer, view)
                if all(not can_block(b, a) or not duel(a, b)[0] for b in bl):
                    risk = crackback_risk(view, used | {a.id}, all_my_creatures, valuer, params.get("crackback_multi_share", 0.6))
                    if best.lethal or view.me.life - risk > keep_life:
                        best.attackers.append(a.id)
                        best.defender_by_attacker[a.id] = opp.name
                        used.add(a.id)
                    break
    return best


@dataclass
class BlockPlan:
    pairs: list[tuple[str, str]]       # (blocker id, attacker id)
    score: float
    features: dict[str, Any]
    reason: str


def plan_blocks(view: GameView, attackers: list[Fighter], blockers: list[Fighter], params: dict[str, float]) -> BlockPlan:
    life = view.me.life
    free = sorted(blockers, key=lambda b: b.value)
    pairs: list[tuple[str, str]] = []
    blocked: set[str] = set()
    tol = params.get("block_trade_tolerance", 0.5)
    att = sorted(attackers, key=lambda a: -(a.value + a.damage))
    notes = []
    # 1. kill attackers without losing the blocker
    for a in att:
        need = 2 if "menace" in a.keywords else 1
        if need == 1:
            for b in free:
                if can_block(b, a):
                    a_dies, b_dies = duel(a, b)
                    if a_dies and not b_dies:
                        pairs.append((b.id, a.id)); blocked.add(a.id); free.remove(b); notes.append(f"{b.name} eats {a.name}")
                        break
    # 2. favourable trades
    for a in att:
        if a.id in blocked or "menace" in a.keywords:
            continue
        for b in free:
            if can_block(b, a):
                a_dies, b_dies = duel(a, b)
                if a_dies and b.value + tol < a.value:
                    pairs.append((b.id, a.id)); blocked.add(a.id); free.remove(b); notes.append(f"{b.name} trades with {a.name}")
                    break
    # 3. double blocks on big attackers that would otherwise get through
    for a in att:
        if a.id in blocked or a.indestructible:
            continue
        cands = [b for b in free if can_block(b, a)]
        best_pair = None
        for i in range(min(len(cands), int(params.get("max_block_search", 5)))):
            for j in range(i + 1, min(len(cands), int(params.get("max_block_search", 5)))):
                b1, b2 = cands[i], cands[j]
                if b1.power + b2.power < a.toughness and not ({"deathtouch"} & (b1.keywords | b2.keywords)):
                    continue
                # attacker kills at most the bigger one it can
                lost = max((b.value for b in (b1, b2) if kills(a, b)), default=0.0)
                if lost < a.value and (best_pair is None or lost < best_pair[0]):
                    best_pair = (lost, b1, b2)
        if best_pair:
            _, b1, b2 = best_pair
            pairs += [(b1.id, a.id), (b2.id, a.id)]
            blocked.add(a.id); free.remove(b1); free.remove(b2); notes.append(f"double block on {a.name}")
    # 4. survive: lethal or commander-lethal damage must be stopped, chumping with the cheapest blockers
    def incoming() -> int:
        dmg = 0
        for a in attackers:
            if a.id not in blocked:
                dmg += a.damage
            elif "trample" in a.keywords:
                tough = sum(b.toughness for b in blockers if (b.id, a.id) in pairs)
                dmg += max(0, a.damage - tough)
        return dmg
    chump_floor = params.get("chump_life_threshold", 10)
    for a in sorted(att, key=lambda x: -x.damage):
        cmd_lethal = a.commander and a.commander_damage.get(view.me.name, 0) + a.damage >= 21
        if a.id in blocked:
            continue
        if not cmd_lethal and life - incoming() > 0 and life - incoming() > chump_floor:
            continue
        if not cmd_lethal and life - incoming() > chump_floor:
            continue
        cands = [b for b in free if can_block(b, a)]
        if "menace" in a.keywords:
            if len(cands) >= 2:
                pairs += [(cands[0].id, a.id), (cands[1].id, a.id)]
                blocked.add(a.id); free.remove(cands[0]); free.remove(cands[1]); notes.append(f"double chump {a.name}")
            continue
        if cands:
            b = cands[0]
            pairs.append((b.id, a.id)); blocked.add(a.id); free.remove(b)
            notes.append(f"chump {a.name} with {b.name}" + (" (commander damage)" if cmd_lethal else ""))
    # 5. dangerous combat-damage triggers: block with a blocker that survives, or a near-worthless one
    for a in att:
        if a.id in blocked or a.triggers == 0:
            continue
        for b in free:
            if can_block(b, a) and (not duel(a, b)[1] or b.value <= 1.5):
                pairs.append((b.id, a.id)); blocked.add(a.id); free.remove(b); notes.append(f"stop {a.name}'s trigger")
                break
    dmg_after = incoming()
    return BlockPlan(pairs, float(len(pairs)), {"incoming_after": dmg_after, "life": life,
                                                "attackers": [a.name for a in attackers]},
                     "; ".join(notes) or "no good blocks")
