"""Attacks on planeswalkers (CSI layer; interactive play only; the frozen reference attack planner is untouched).

The reference planner sends every attacker at a player: tr-r13 ia-seen-03, Teferi, Time Raveler stood at one loyalty through two of
RogThras's attacks and two of Kinnan's while the same creatures took two or three of an opponent's 30 life. The engine offers the
planeswalker as something to attack beside the players.

A planeswalker is attacked when a few of our attackers kill it past every untapped creature of its controller. First come the
creatures the usual attack sends anyway, those with no trigger for hitting a player before the others; one that would have stayed at home goes only
when it cannot die and the life left against the strongest swing back stays above the reference's own floor. Nothing is sent
elsewhere while the attack kills a player (by damage or by a commander's 21), and no engine piece goes where a blocker kills it. The
rest of the attack goes on as planned. Combat tricks and flash blockers are not predicted.

One that lives through our attack is attacked as well, by those that would only take life nobody misses, when the table can bring it down
before our next turn is over (``_worn``). A person's Tevesh Szat, Doom of Fools drew three cards a turn from game turn 8 to the end, at five
loyalty while Kinnan took two and Sisay four of 40 life (26 Dec 2026, a game against a list of the owner's).

A planeswalker is known by its loyalty, also where the card is none of the catalogue's."""

from __future__ import annotations

import re
from itertools import combinations
from typing import Any

from ..generalist.combat import crackback_risk, defenders_blockers, fighter_from, predict_blocks
from ..generalist.core import Context, Recommendation, choice_key

GROUP = 3                       # attackers sent at one planeswalker
POOL = 12                       # attackers looked at
MEM = "csi_walkers"
PLUS = re.compile(r"^\+(\d+):")
REWARDS = re.compile(r"combat damage to (?:a|an|one or more) (?:player|opponent)|dealt combat damage", re.I)      # Tymna, Derevi: a hit on a player pays
NOT_NEAR = 3                    # attacks like this one that a player's life stands: fewer, and it is hurt by them
FREE_PLUS = re.compile(r"\+\d+: ((?:untap up to|you gain|draw a card|scry|surveil)[^.]*)", re.I)


def loyalty(p: Any) -> int:
    return int((p.counters or {}).get("loyalty", 0) or 0)


def targets(ctx: Context) -> list[tuple[Any, Any]]:
    """(opponent, planeswalker) for each one that attackers could kill, the most valuable first."""
    out = [(o, p) for o in ctx.view.opponents if o.alive for p in o.battlefield
           if (p.card is None or "Planeswalker" in (p.card.get("types") or [])) and not p.is_creature and loyalty(p) > 0]
    return sorted(out, key=lambda t: (-ctx.valuer.permanent(t[1], ctx.view), loyalty(t[1]), str(t[1].id)))


def spare_loyalty(spec: Any, ctx: Context) -> list[Recommendation]:
    """The loyalty ability no plan of this turn used, when it costs nothing and gives something: at the end of the main phase after combat
    (F-100: Tyvar, Jubilant Brawler stood at three loyalty with his +1 unused, tr-r20 ia-seen-07 s1 row 79)."""
    from ..competitive.combo import intent
    if not ctx.view.my_turn or ctx.view.stack or "POSTCOMBAT" not in str(ctx.view.step or "").upper():
        return []
    for c in ctx.choices:
        text = next((str(t) for t in c.get("playable_abilities") or [] if FREE_PLUS.match(str(t))), "")
        if not text or c.get("action") != "activate":
            continue
        kind = "artifact" if "artifact" in text.lower() else "creature"
        mine = [p for p in ctx.view.me.battlefield if p.tapped and (p.is_creature if kind == "creature" else p.name in _artifacts(ctx))]
        mine.sort(key=lambda p: -ctx.valuer.permanent(p, ctx.view))
        name = str(c.get("name"))
        return [spec.rec({"choice": choice_key(c)}, 1.0, f"{name}: its loyalty ability is free, and nothing else used it", csi_level=6,
                         combo_intent=intent(name, FREE_PLUS.match(text)[1], targets=[p.name for p in mine[:2]]))]
    return []


def _artifacts(ctx: Context) -> set[str]:
    return {p.name for p in ctx.view.me.battlefield if "Artifact" in ((p.card or {}).get("types") or [])}


def _kills_a_player(ctx: Context, sent: dict[str, str]) -> bool:
    from .combat import life_to_kill, through
    perms = ctx.view.perms_by_id
    for o in ctx.view.opponents:
        mine = [perms[a] for a, to in sent.items() if to == o.name and a in perms]
        if not o.alive or o.life <= 0 or not mine:
            continue
        blockers = [b for b in o.creatures if not b.tapped and not b.has("can't block")]
        if through(mine, blockers) >= life_to_kill(o) or any(
                p.is_commander and p.commander_damage.get(o.name, 0) + max(0, int(p.power or 0)) >= 21 for p in mine):
            return True
    return False


def _worn(ctx: Context, sent: dict[str, str], fight: dict[str, Any], walkers: list) -> dict[str, Any]:
    """The attackers sent at a planeswalker that outlives them: what they take is missing when the next one attacks it, we or another player.
    Only those that attack a player anyway, for life that decides nothing, and that no blocker kills."""
    from .combat import through
    view = ctx.view
    if any(REWARDS.search(str(r)) for p in view.me.battlefield for r in p.rules or (p.card or {}).get("rules") or ()):
        return {}
    perms, life, hurt = view.perms_by_id, {o.name: o.life for o in view.opponents if o.alive}, {}
    for a, to in sent.items():
        hurt[to] = hurt.get(to, 0) + max(0, int(getattr(perms.get(a), "power", 0) or 0))
    free = [perms[a] for a, to in sent.items() if a in perms and a in fight and not fight[a].triggers and int(perms[a].power or 0) > 0
            and life.get(to, 0) > NOT_NEAR * hurt[to] and not (perms[a].is_commander and perms[a].commander_damage.get(to, 0) + 2 * int(perms[a].power or 0) >= 21)]
    for o, w in walkers:
        blockers = [b for b in o.creatures if not b.tapped and not b.has("can't block")]
        now = through(free, blockers)
        others = sum(through([c for c in x.creatures if int(c.power or 0) > 0 and not c.has("defender")], blockers) for x in view.opponents if x.alive and x is not o)
        grows = max((int(m[1]) for r in w.rules or (w.card or {}).get("rules") or () if (m := PLUS.match(str(r)))), default=1)
        if now <= 0 or 2 * now + others < loyalty(w) + grows or predict_blocks([fight[p.id] for p in free], defenders_blockers(o, ctx.valuer, view), loyalty(w)).attacker_losses > 0:
            continue
        out: dict[str, Any] = {}
        for p in sorted(free, key=lambda p: (-int(p.power or 0), str(p.id))):
            if sum(int(perms[a].power or 0) for a in out) < loyalty(w):
                out[str(p.id)] = w
        return out
    return {}


def plan(ctx: Context) -> tuple[list[str], dict[str, str], dict[str, Any]] | None:
    """(attackers in the order they are declared, the player or planeswalker of each by name, the planeswalker of those sent at one)."""
    from .combat import table_lethal, through
    from .engine_guard import can_kill, is_piece
    view = ctx.view
    walkers = targets(ctx)
    keys = [choice_key(c) for c in ctx.choices if c.get("choice_type") != "special" and choice_key(c) != "all"]
    usual = ctx.memory.attack_plan
    planned = [a for a in usual.get("order") or [] if a in keys] if usual.get("turn") == view.turn and not usual.get("declared") else []
    sent = {a: (usual.get("defender_by_attacker") or {}).get(a) or usual.get("primary") for a in planned}
    if not walkers or usual.get("turn") == view.turn and (usual.get("declared") or usual.get("split")) or \
            _kills_a_player(ctx, sent) or table_lethal(view, set(keys)):
        return None
    params = {**ctx.config.params, **ctx.profile.params}
    fight = {p.id: fighter_from(p, {}, ctx.valuer, view) for p in view.me.creatures}
    floor = params.get("attack_keep_blockers_life", 12)
    at: dict[str, Any] = {}
    for o, w in walkers:
        blockers = [b for b in o.creatures if not b.tapped and not b.has("can't block")]
        pool = []
        for a in keys:
            p = view.perms_by_id.get(a)
            if p is None or a in at or a not in fight or p.has("defender") or int(p.power or 0) <= 0 or is_piece(p) and can_kill(ctx, p, o.name):
                continue
            if a not in sent and can_kill(ctx, p, o.name):
                continue
            pool.append(p)
        pool.sort(key=lambda p: (str(p.id) not in sent, fight[p.id].triggers, int(p.power or 0), str(p.id)))
        best = None
        for n in range(1, GROUP + 1):
            for group in combinations(pool[:POOL], n):
                if through(list(group), blockers) < loyalty(w):
                    continue
                ids = {str(p.id) for p in group}
                stay = ids - set(sent)
                if stay and view.me.life - crackback_risk(view, set(sent) | set(at) | ids, fight, ctx.valuer,
                                                          params.get("crackback_multi_share", 0.6)) <= floor:
                    continue
                lost = predict_blocks([fight[p.id] for p in group], defenders_blockers(o, ctx.valuer, view), loyalty(w)).attacker_losses
                if lost > ctx.valuer.permanent(w, view):
                    continue
                key = (len(stay), sum(fight[p.id].triggers for p in group), lost, sum(int(p.power or 0) for p in group), sorted(ids))
                if best is None or key < best[0]:
                    best = (key, ids)
            if best is not None:
                break
        if best is not None:
            at.update({a: w for a in sorted(best[1])})
    at = at or _worn(ctx, sent, fight, walkers)
    if not at:
        return None
    order = list(at) + [a for a in planned if a not in at]
    return order, {**{a: to for a, to in sent.items() if to}, **{a: w.name for a, w in at.items()}}, at


def evaluate(spec: Any, ctx: Context) -> list[Recommendation]:
    view = ctx.view
    if ctx.p("csi_goldfish", 0) or not ctx.p("csi_attack_walkers", 1) or not view.my_turn or not ctx.choices:
        return []
    mem = ctx.memory.__dict__
    if ctx.kind == "attackers":
        if ctx.req.legal.response_type == "boolean" or (mem.get(MEM) or {}).get("turn") == view.turn:
            return []                           # planned this turn: the reference declares the order it was given
        got = plan(ctx)
        if got is None:
            return []
        order, to, at = got
        mem[MEM] = {"turn": view.turn, "at": {a: str(w.id) for a, w in at.items()}}
        old = ctx.memory.attack_plan if ctx.memory.attack_plan.get("turn") == view.turn else {}
        ctx.memory.attack_plan = {"turn": view.turn, "order": order, "declared": [], "defender_by_attacker": to,
                                  "primary": old.get("primary") or next(iter(to.values()))}
        ctx.memory.attack_turns.add(view.turn)
        names = {w.name: [view.perms_by_id[a].name for a in at if at[a] is w] for w in at.values()}
        return [spec.rec({"attackers": ",".join(order)}, 60.0, "; ".join(f"{' and '.join(n)} at {w} (loyalty "
                         f"{next(loyalty(x) for x in at.values() if x.name == w)})" for w, n in names.items()) +
                         f"; {len(order) - len(at)} attacker(s) as planned", csi_level=5)]
    if ctx.kind == "attack_target" and (mem.get(MEM) or {}).get("turn") == view.turn:
        declared = ctx.memory.attack_plan.get("declared") or []
        want = mem[MEM]["at"].get(declared[-1]) if declared else None       # the reference has just noted who is being declared
        return [spec.rec({"choice": choice_key(c)}, 60.0, f"{c.get('name')}: this attacker goes at it", csi_level=5)
                for c in ctx.choices if want and choice_key(c) == want]
    return []


__all__ = ["evaluate", "plan", "targets", "loyalty"]
