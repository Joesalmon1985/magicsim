"""The ways the engine may pay an optional {N}: it taps for it itself, and we are not asked with what.

It does not take the floating mana first. Of the recorded payments with mana in the pool about half came from an untapped source, a Treasure
among them (tr-r22 ia-seen-09 row 252: City of Brass paid Rhystic Study's {1} over a floating {C}, and Thassa's Oracle lacked its blue), and a
question cannot carry a payment plan. So a payment out of a win is safe only when the win survives every one of them.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import replace
from itertools import combinations
from typing import Any

from .model import HAND_GUIDES, SACRIFICE, AState, Cost, pay

WAYS = 24                # different payments looked at; beyond that the first ones, the fewest sources first, stand for the rest


def ways(s: AState, cost: Cost) -> list[AState]:
    """The states `cost` (generic mana only) can leave, one for each way to pay it; [] when it cannot be paid."""
    paid = pay(s, cost)
    if paid is None:
        return []
    out, seen = [paid], {(paid.sources, paid.pool)}
    srcs = [x for x in s.sources if x.name not in HAND_GUIDES and not x.name.endswith(SACRIFICE)]
    for size in range(1, cost.generic + 1):
        for pick in combinations(range(len(srcs)), size):
            use = [srcs[i] for i in pick]
            have = sum(u.amount for u in use)
            if have < cost.generic or any(have - u.amount >= cost.generic for u in use):
                continue
            rest = list(s.sources)
            for u in use:
                rest.remove(u)
            part = pay(replace(s, sources=tuple(use), pool=()), cost)
            if part is None:
                continue
            pool = Counter(dict(s.pool))
            pool.update(dict(part.pool))
            left = replace(part, sources=tuple(rest) + tuple(part.sources)).with_pool(pool)
            if (left.sources, left.pool) not in seen:
                seen.add((left.sources, left.pool))
                out.append(left)
            if len(out) >= WAYS:
                return out
    return out


def survives(s: AState, cost: Cost, wins: Any) -> bool:
    """Whether `wins` holds whichever way `cost` is paid."""
    left = ways(s, cost)
    return bool(left) and all(wins(x) for x in left)
