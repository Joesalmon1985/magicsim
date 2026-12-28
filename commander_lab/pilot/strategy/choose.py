"""Which plan. It sees numbers, never cards. A trained network may replace this one function."""

from __future__ import annotations

from collections.abc import Sequence

from ..tactics.plan import Aim, Plan
from .attributes import Attributes

NEARLY = 0.4                                          # plans this close in worth are a matter of taste: the draw decides


def worth(plan: Plan, a: Attributes) -> float:
    """The success of a plan, weighed with its risk, against what is lost if it is stopped."""
    f = plan.features
    if plan.aim is Aim.HOLD:
        return a.patience * f.answers
    if plan.aim in (Aim.ANSWER, Aim.PROTECT):
        return a.readiness * f.gain * (1.0 - 0.5 * f.risk) + a.patience * f.answers
    risk = f.risk * (1.0 - a.daring) if not f.known_answer else 1.0
    good = a.commitment * f.gain + a.aggression * 12.0 * f.wins + a.patience * f.answers
    return (1.0 - risk) * good - risk * 1.2 * f.spent - 4.0 * max(0.0, 0.12 - f.life)


def choose(plans: Sequence[Plan], a: Attributes, draw: float, aim: Aim | None = None) -> int:
    """The index of the plan to play. ``draw`` from 0 to 1, by the seed of the game. ``aim``: forced, for tests and lessons."""
    if aim is not None:
        plans_of = [i for i, p in enumerate(plans) if p.aim is aim]
        if plans_of:
            return max(plans_of, key=lambda i: worth(plans[i], a))
    safe = [i for i, p in enumerate(plans) if p.certain and p.features.wins == 1.0 and p.features.risk == 0.0]
    if safe:                                                                       # never left to taste
        return min(safe, key=lambda i: len(plans[i].steps))
    saving = [i for i, p in enumerate(plans) if p.aim in (Aim.ANSWER, Aim.PROTECT) and p.features.danger >= 0.9]
    if saving:
        return max(saving, key=lambda i: worth(plans[i], a))
    ranked = sorted(range(len(plans)), key=lambda i: (-worth(plans[i], a), i))
    close = [i for i in ranked if worth(plans[ranked[0]], a) - worth(plans[i], a) <= NEARLY]
    return close[min(len(close) - 1, int(draw * len(close)))]
