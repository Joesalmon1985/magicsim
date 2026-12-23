"""CSI-001 precedence arbiter (brief section 14).

Every recommendation is placed on one level of an explicit hierarchy:

  1  mandatory rules and legality      the engine's legal choices; an invalid action is never chosen
  2  immediate victory / defeat         a winning action now, or stopping an opposing win
  3  execution of a winning sequence    a step of a verified win (this turn, or a verified line into next turn)
  4  protection of strategic resources  vetoes on actions that would destroy a viable plan; the most
                                        expendable card when one must be lost
  5  progress towards victory           CSI's planner: the action that most improves the best route
  6  general development                everything else (the reference specialists' ordinary scores)

The action chosen is the valid action supported at the highest level (lowest number); within a level, weighted
scores decide, then the full weighted sum, then the engine's order (deterministic). An action vetoed at level 4
is skipped unless something at level 2 or 3 supports it (a veto marked any_payment: however the action is paid
for). With no support above level 6 this is exactly the reference arbiter's weighted sum.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from ...decisions import LegalSpec, fallback_decision, validate
from ..generalist.arbiter import Verdict
from ..generalist.core import Recommendation

LEVEL_NAMES = {1: "legality", 2: "victory", 3: "execution", 4: "protection", 5: "progress", 6: "general"}
EXECUTORS = {"win_planner", "breach_loop", "loop", "stack"}
SCS_BANDS = {"victory": 2, "combo": 3, "reservation": 4}


def level_of(r: Recommendation) -> int:
    f = r.features or {}
    if "csi_level" in f:
        return int(f["csi_level"])
    band = f.get("band")
    if r.specialist == "staple" and band in SCS_BANDS:
        return SCS_BANDS[band]
    if r.specialist in EXECUTORS:
        if r.score >= 100:
            return 2
        if r.score >= 40:
            return 3
    if r.score <= -60:
        return 4
    return 6


def arbitrate_levels(recs: list[Recommendation], weights: dict[str, float], legal: LegalSpec) -> Verdict:
    totals: dict[str, float] = defaultdict(float)
    by_key: dict[str, list[Recommendation]] = defaultdict(list)
    order: dict[str, int] = {}
    support: dict[str, int] = {}
    level_score: dict[tuple[str, int], float] = defaultdict(float)
    vetoed: dict[str, str] = {}
    hard: dict[str, str] = {}
    hard2: dict[str, str] = {}
    for i, r in enumerate(recs):
        w = float(weights.get(r.specialist, 1.0))
        k = r.key
        totals[k] += w * r.score
        by_key[k].append(r)
        order.setdefault(k, i)
        lv = level_of(r)
        if r.score > 0 and lv <= 5:
            support[k] = min(support.get(k, 9), lv)
            level_score[(k, lv)] += w * r.score
        elif r.score < 0 and lv == 4:
            vetoed.setdefault(k, f"[{r.specialist}] {r.reason}")
        elif r.score < 0 and lv == 2:
            # a level-2 veto ('never'): overrides level-2 support too (only level-1 legality stands)
            hard2[k] = f"[{r.specialist}] {r.reason}"
            vetoed.setdefault(k, hard2[k])
        elif r.score < 0 and lv == 3:
            # a level-3 veto: overrides level-3 support too (only a level 1-2 victory stands)
            hard[k] = f"[{r.specialist}] {r.reason}"
            vetoed.setdefault(k, hard[k])
    # A payment plan makes another action of the same cast. A veto on the choice alone leaves it open, for a plan with a use
    # of its own for the card ("no interaction in goldfish" is no word against Snap on our Eternal Witness), unless the veto
    # says that it holds however the cast is paid for.
    every = [r for r in recs if r.score < 0 and r.features.get("any_payment")]
    for ways, levels in ((vetoed, (2, 3, 4)), (hard, (3,)), (hard2, (2,))):
        said = {r.action.get("choice"): f"[{r.specialist}] {r.reason}" for r in every if level_of(r) in levels}
        ways.update({k: said[c] for k in by_key if k not in ways and (c := by_key[k][0].action.get("choice")) in said})
    rejected = []
    valid = []
    for k in totals:
        action = by_key[k][0].action
        problem = validate(action, legal)
        if problem:
            rejected.append({"action": action, "problem": problem})
        else:
            valid.append(k)
    if not valid:
        fb = fallback_decision(legal)
        return Verdict(action=fb, total=0.0, contributions=[], lead="fallback",
                       reason="no specialist recommended a valid action; conservative default", fallback=True,
                       rejected=rejected)
    open_keys = [k for k in valid if k not in vetoed or support.get(k, 9) <= (1 if k in hard2 else 2 if k in hard else 3)]
    if not open_keys:
        open_keys = valid
    level = min((support.get(k, 9) for k in open_keys), default=9)
    if level <= 5:
        pool = [k for k in open_keys if support.get(k, 9) == level]
        ranked = sorted(pool, key=lambda k: (-level_score[(k, level)], -totals[k], order[k]))
    else:
        level = 6
        ranked = sorted(open_keys, key=lambda k: (-totals[k], order[k]))
    k = ranked[0]
    for other in ranked[1:3]:
        rejected.append({"action": by_key[other][0].action, "problem": f"lower at level {level}"})
    for vk, why in list(vetoed.items())[:3]:
        if vk != k:
            rejected.append({"action": by_key[vk][0].action, "problem": f"vetoed (protection): {why}"[:160]})
    contribs = sorted(({"specialist": r.specialist, "score": r.score,
                        "weighted": round(float(weights.get(r.specialist, 1.0)) * r.score, 3),
                        "reason": r.reason, "features": r.features, "level": level_of(r)} for r in by_key[k]),
                      key=lambda c: (c["level"], -abs(c["weighted"])))
    lead = contribs[0]["specialist"] if contribs else "none"
    reason = f"L{level} {LEVEL_NAMES[level]}: " + "; ".join(f"[{c['specialist']}] {c['reason']}" for c in contribs[:3])
    return Verdict(action=by_key[k][0].action, total=round(totals[k], 3), contributions=contribs, lead=lead,
                   reason=reason, rejected=rejected)


def decided_level(v: Verdict) -> int:
    try:
        return int(v.reason.split(" ", 1)[0][1:])
    except (ValueError, IndexError):
        return 6


__all__ = ["LEVEL_NAMES", "arbitrate_levels", "decided_level", "level_of", "Any"]
