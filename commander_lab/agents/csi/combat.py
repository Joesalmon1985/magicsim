"""Kill-the-table attack allocation (CSI layer; the frozen reference attack planners are untouched).

The defect (training round 1, Kinnan g03-ba10 rows 398-399; RogThras a509 and 4c45): the reference attack planner
scores ONE defender per attacking set, so an army big enough to kill several opponents in one combat goes at one of
them and the rest survive. The frozen SplitAttackSpecialist (competitive/combo.py) splits only when its greedy
'lowest life first' pass reaches two kills, and that pass stops at the first opponent it cannot afford: with a
cheap kill further up the list it never finds the two kills that exist.

This module: when it is our declare-attackers step and at least two opponents can be killed outright, it assigns
attackers per opponent so each chosen opponent takes lethal even after blocks, preferring the most kills (ties: the
lowest summed life), and answers every defender prompt from that assignment. With fewer than two kills available
it returns nothing and the existing behaviour is unchanged.

Assumptions (seat-visible information only: our attackers, every battlefield, life totals; commander damage is
ignored):
  * every untapped creature an opponent controls (without 'can't block') can block, and a blocker only stops the
    attacker it blocks; it absorbs one attacker, the biggest the blocker can legally block, biggest attackers first;
  * flying attackers can only be blocked by flying or reach creatures; 'can't be blocked' attackers by none;
    menace attackers need two blockers; a trampler passes its power minus the blocker's toughness;
    double strike counts double;
  * combat tricks, removal, fogs and flash blockers are not predicted.
Declaring costs two engine prompts per attacker (select + defender, 3-5 s each), so the plan is built to be short
(training round 4: 500-token turns of 160 attackers per opponent ran 17 minutes and were killed): each chosen
opponent gets the FEWEST attackers that are lethal after blocks (biggest power first is not needed: smallest run of
the power-sorted pool); the opponent needing the most is not declared at all: after the others are declared one by
one, a single "All attack" sends every remaining untapped creature at that opponent (HumanPlayer.java 1888: it
declares every untapped creature that can attack; attackers already declared are tapped, so only the rest move).
Creatures not needed simply ride along with that sweep. With a vigilance attacker among the individual ones the
sweep would declare it twice, so then every attacker is declared one by one. If the individual declarations would
exceed the budget (csi_split_budget, default 40) the plan falls back to the most kills that fit (down to one kill
with a bare All attack, zero individual declarations) and says so in the rationale.
Attackers are assigned in contiguous runs of the power-sorted pool (the smallest run that is lethal for that
opponent), a heuristic, not an exhaustive search; leftover attackers go as margin at the lowest-life survivor, or,
when every living opponent is a kill, as extra margin over the kills.
"""

from __future__ import annotations

from itertools import combinations, permutations
from typing import Any

from ..generalist.core import Recommendation, choice_key

MAX_OPPONENTS = 5          # opponents considered (lowest life first)
START_STEPS = 16           # candidate window starts per opponent
SCORE = 60.0


def _dmg(p) -> int:
    return max(0, int(p.power or 0)) * (2 if p.has("double strike") else 1)


def _can_block(b, a) -> bool:
    if a.has("can't be blocked"):
        return False
    if a.has("flying") or a.has("shadow"):
        return b.has("flying") or b.has("reach")
    return True


def blockers_of(opp) -> list:
    return [p for p in opp.creatures if not p.tapped and not p.has("can't block")]


def through(attackers: list, blockers: list) -> int:
    """Damage that reaches the player when each blocker stops the biggest attacker it legally can."""
    if not any(a.has("flying") or a.has("shadow") or a.has("menace") or a.has("trample") or a.has("can't be blocked")
               for a in attackers):
        d = sorted((_dmg(a) for a in attackers), reverse=True)        # plain ground attackers: any blocker stops any
        return sum(d[len(blockers):])
    free = sorted(blockers, key=lambda b: (b.has("flying") or b.has("reach"), -int(b.toughness or 0)))
    total = 0
    for a in sorted(attackers, key=_dmg, reverse=True):
        d = _dmg(a)
        need = 2 if a.has("menace") else 1
        elig = [b for b in free if _can_block(b, a)]
        if len(elig) < need:
            total += d
            continue
        used = elig[:need]
        for b in used:
            free.remove(b)
        if a.has("trample"):
            total += max(0, d - sum(max(0, int(b.toughness or 0)) for b in used))
    return total


def _window(pool: list, opp) -> list | None:
    """The smallest run of the power-sorted pool that is lethal on ``opp`` after blocks (the smallest attackers
    that work among runs of that size), or None."""
    blockers = blockers_of(opp)
    n_all = len(pool)
    best: tuple[int, int] | None = None
    step = max(1, n_all // START_STEPS)
    for i in sorted(set(list(range(0, n_all, step)) + [n_all - 1])):
        lo, hi = 1, n_all - i
        if through(pool[i:i + hi], blockers) < opp.life:
            continue
        while lo < hi:
            mid = (lo + hi) // 2
            if through(pool[i:i + mid], blockers) >= opp.life:
                hi = mid
            else:
                lo = mid + 1
        if best is None or lo < best[0] or (lo == best[0] and i > best[1]):
            best = (lo, i)
    if best is None:
        return None
    n, i = best
    return pool[i:i + n]


def _allocate(pool: list, group: tuple) -> dict[str, list] | None:
    for perm in permutations(group):
        left = list(pool)
        out: dict[str, list] = {}
        ok = True
        for opp in perm:
            w = _window(left, opp)
            if w is None:
                ok = False
                break
            out[opp.name] = w
            ids = {id(p) for p in w}
            left = [p for p in left if id(p) not in ids]
        if ok:
            out["__left__"] = left
            return out
    return None


def _finish(group: tuple, alloc: dict[str, list]) -> dict[str, Any]:
    """Which opponent takes the All attack sweep and how many individual declarations the allocation costs."""
    counts = {o.name: len(alloc[o.name]) for o in group}
    sweep = None
    for o in sorted(group, key=lambda o: (-counts[o.name], -o.life)):
        if not any(p.has("vigilance") for x in group if x.name != o.name for p in alloc[x.name]):
            sweep = o.name
            break
    individual = sum(c for n, c in counts.items() if n != sweep)
    return {"group": group, "alloc": alloc, "counts": counts, "sweep": sweep, "cost": individual}


def plan_split(ctx, budget: int = 40) -> dict[str, Any] | None:
    """{"order": [individually declared attacker ids], "assign": {id: opponent}, "sweep": opponent taking All attack
    or None, "kills": [names], "text": str, "all": bool, "cost": int} or None (fewer than two kills possible)."""
    view = ctx.view
    pool = []
    for c in ctx.choices:
        if c.get("choice_type") == "special" or choice_key(c) == "all":
            continue
        p = view.perms_by_id.get(choice_key(c))
        if p is None or p.has("defender") or _dmg(p) <= 0:
            continue
        pool.append(p)
    opps = sorted((o for o in view.opponents if o.alive and o.life > 0), key=lambda o: o.life)
    if len(opps) < 2 or len(pool) < 2:
        return None
    pool.sort(key=_dmg, reverse=True)
    cand = opps[:MAX_OPPONENTS]
    plans: list[dict[str, Any]] = []
    for size in range(len(cand), 0, -1):
        for group in combinations(cand, size):
            alloc = _allocate(pool, group)
            if alloc is not None:
                alloc.pop("__left__")
                plans.append(_finish(group, alloc))
    multi = [x for x in plans if len(x["group"]) >= 2]
    if not multi:
        return None
    top = max(len(x["group"]) for x in multi)
    best_all = min((x for x in multi if len(x["group"]) == top), key=lambda x: sum(o.life for o in x["group"]))
    note = ""
    chosen = best_all
    if best_all["cost"] > budget:
        fit = [x for x in plans if x["cost"] <= budget]
        chosen = max(fit, key=lambda x: (len(x["group"]), -sum(o.life for o in x["group"]) )) if fit else None
        if chosen is None:
            return None
        note = (f"; budget: {top} kills need {best_all['cost']} individual declarations (csi_split_budget {budget}), "
                f"so {len(chosen['group'])} kill{'s' if len(chosen['group']) != 1 else ''} with {chosen['cost']}")
    group, alloc, counts, sweep = chosen["group"], chosen["alloc"], chosen["counts"], chosen["sweep"]
    assign: dict[str, str] = {}
    order: list[str] = []
    by_name = {o.name: o for o in opps}
    for o in sorted(group, key=lambda o: o.life):
        if o.name == sweep:
            continue
        for p in alloc[o.name]:
            assign[p.id] = o.name
            order.append(p.id)
    killed = [o.name for o in group]
    alive_all = len(group) == len(opps)
    parts = []
    for o in sorted(group, key=lambda o: o.life):
        parts.append(f"All attack at {o.name} ({o.life}, needs {counts[o.name]})" if o.name == sweep
                     else f"{counts[o.name]} at {o.name} ({o.life})")
    tail = "kills every living opponent" if alive_all else \
        f"kills {len(group)} of {len(opps)} ({', '.join(o.name for o in opps if o.name not in killed)} survives)"
    return {"order": order, "assign": assign, "sweep": sweep, "kills": killed, "all": alive_all, "cost": chosen["cost"],
            "text": f"lethal split: {', '.join(parts)}; {tail} after blocks; {chosen['cost']} individual declarations{note}"}


def _state(ctx) -> dict[str, Any]:
    return ctx.memory.__dict__.setdefault("csi_split", {})


def evaluate(spec, ctx) -> list[Recommendation]:
    st = _state(ctx)
    view = ctx.view
    if ctx.kind == "attackers":
        if ctx.req.legal.response_type == "boolean" or not ctx.choices or not view.my_turn:
            return []
        if st.get("turn") == view.turn:
            # planned this turn: after the individual declarations, one All attack at the sweep opponent
            if st.get("sweep") and not st.get("swept") and st["asked"] >= len(st["order"]) \
                    and any(choice_key(c) == "all" for c in ctx.choices):
                st["swept"] = True
                return [spec.rec({"attackers": "all"}, SCORE, f"lethal split: All attack at {st['sweep']} for the rest",
                                 csi_level=2 if st.get("all") else 5)]
            return []
        plan = plan_split(ctx, int(spec.p("csi_split_budget", 40)))
        if plan is None:
            return []
        st.clear()
        st.update(turn=view.turn, order=list(plan["order"]), assign=dict(plan["assign"]), asked=0, all=plan["all"],
                  sweep=plan["sweep"], swept=False)
        ctx.memory.attack_plan = {"turn": view.turn, "order": list(plan["order"]), "declared": [],
                                  "defender_by_attacker": dict(plan["assign"]), "primary": plan["sweep"] or plan["kills"][0],
                                  "split": True}
        ctx.memory.attack_turns.add(view.turn)
        level = 2 if plan["all"] else 5
        if plan["order"]:
            return [spec.rec({"attackers": ",".join(plan["order"])}, SCORE, plan["text"], csi_level=level)]
        st["swept"] = True
        return [spec.rec({"attackers": "all"}, SCORE, plan["text"], csi_level=level)]
    if ctx.kind == "attack_target":
        if st.get("turn") != view.turn:
            return []
        order = st.get("order", [])
        if st["asked"] < len(order):
            want = st["assign"].get(order[st["asked"]])
        elif st.get("swept"):
            want = st.get("sweep")
        else:
            return []
        st["asked"] += 1
        out = []
        for c in ctx.choices:
            if c.get("name") == want and c.get("target_type", "player") == "player":
                out.append(spec.rec({"choice": choice_key(c)}, SCORE, f"lethal split: {want} takes this attacker",
                                    csi_level=2 if st.get("all") else 5))
        return out
    return []
