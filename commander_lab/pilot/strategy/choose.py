"""Which plan. It sees numbers, never cards. A trained network may replace this one function."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from ..tactics.plan import Aim, Plan
from ..weights import WEIGHTS, total

AS_GOOD_AS_WON = 0.95                                 # a win that chance can hardly spoil is a win: nothing we may gain besides comes before it
NEARLY = 0.4                                          # plans this close in worth are a matter of taste: the draw decides


def inclined(style: str) -> Mapping[str, float]:
    """The weights of plans as this style sees them."""
    factors = WEIGHTS.style[style]
    return {k: n * factors.get(k, 1.0) for k, n in WEIGHTS.plan.items()}


def worth(plan: Plan, weights: Mapping[str, float]) -> float:
    return total(plan.features.terms(), weights)


def choose(plans: Sequence[Plan], weights: Mapping[str, float], draw: float, aim: Aim | None = None) -> int:
    """The index of the plan to play. ``draw`` from 0 to 1, by the seed of the game. ``aim``: forced, for tests and lessons."""
    forced = [i for i, p in enumerate(plans) if p.aim is aim]
    proven = [i for i, p in enumerate(plans) if p.certain and p.after.won and not p.features.known]     # to its end, and nobody is seen to stop it
    safe = [i for i, p in enumerate(plans) if p.features.wins >= AS_GOOD_AS_WON and p.features.risk == 0.0]
    saving = [i for i, p in enumerate(plans) if p.features.saves_game]
    for group in (forced, proven, safe, saving):                                   # the last three are never left to taste
        if group:
            return max(group, key=lambda i: (worth(plans[i], weights), -len(plans[i].steps)))
    ranked = sorted(range(len(plans)), key=lambda i: (-worth(plans[i], weights), i))
    close = [i for i in ranked if worth(plans[ranked[0]], weights) - worth(plans[i], weights) <= NEARLY]
    if plans[ranked[0]].aim is Aim.DEVELOP:                                        # we can still wait after it: to wait instead is no matter of taste
        close = [i for i in close if plans[i].aim is not Aim.HOLD]
    return close[min(len(close) - 1, int(draw * len(close)))]
