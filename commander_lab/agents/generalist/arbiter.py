"""Deterministic arbiter: combine specialist recommendations into one legal decision."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from ...decisions import LegalSpec, fallback_decision, validate
from .core import Recommendation


@dataclass
class Verdict:
    action: dict[str, Any]
    total: float
    contributions: list[dict[str, Any]]
    lead: str                    # the specialist contributing most to the chosen action
    reason: str
    fallback: bool = False
    rejected: list[dict[str, Any]] = field(default_factory=list)


def arbitrate(recs: list[Recommendation], weights: dict[str, float], legal: LegalSpec) -> Verdict:
    """Sum weighted scores per distinct action; take the best valid one; ties go to the earlier-listed
    action (choice order from the engine), so the result is fully deterministic."""
    totals: dict[str, float] = defaultdict(float)
    by_key: dict[str, list[Recommendation]] = defaultdict(list)
    order: dict[str, int] = {}
    for i, r in enumerate(recs):
        w = float(weights.get(r.specialist, 1.0))
        totals[r.key] += w * r.score
        by_key[r.key].append(r)
        order.setdefault(r.key, i)
    rejected = []
    ranked = sorted(totals, key=lambda k: (-totals[k], order[k]))
    for k in ranked:
        action = by_key[k][0].action
        problem = validate(action, legal)
        if problem:
            rejected.append({"action": action, "problem": problem})
            continue
        contribs = sorted(({"specialist": r.specialist, "score": r.score, "weighted": round(float(weights.get(r.specialist, 1.0)) * r.score, 3),
                            "reason": r.reason, "features": r.features} for r in by_key[k]),
                          key=lambda c: -abs(c["weighted"]))
        lead = contribs[0]["specialist"] if contribs else "none"
        reason = "; ".join(f"[{c['specialist']}] {c['reason']}" for c in contribs[:3])
        return Verdict(action=action, total=round(totals[k], 3), contributions=contribs, lead=lead, reason=reason,
                       rejected=rejected)
    fb = fallback_decision(legal)
    return Verdict(action=fb, total=0.0, contributions=[], lead="fallback",
                   reason="no specialist recommended a valid action; conservative default", fallback=True,
                   rejected=rejected)
