"""Fits all weights to all recorded pairs together: "this plan is better than that one, here" (docs/architecture-review/DESIGN.md, 9a).

Numbers in, numbers out: who turns pairs into numbers is scripts/fit_weights.py. The worth of a plan is that of tactics/plan.py, with its
gain taken apart into the features of the position, so that both kinds of weight move at once. Where the pairs are silent a weight stays
as it is, and one whose sign follows from its meaning never changes sign. Nothing here writes weights.toml."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import partial

FREE = frozenset({"position.graveyard", "position.hand_land_use", "plan.idle"})      # may as well be good as bad: the pairs say
UNIT = "plan.gain"                                    # the unit of all others: fitting it too would only stretch the scale
CLEAR = 0.4                                           # strategy/choose.py, NEARLY: closer than this the draw decides, so the better plan must lead by more
FURTHEST = 3.0                                        # a weight moves by at most so many times itself
ROUNDS, STILL = 1500, 1e-9


@dataclass(frozen=True)
class Choice:
    """One plan in numbers. ``position``: features of the position after it less those before."""
    name: str
    terms: Mapping[str, float]                        # Features.terms() without the three that multiply the gain
    position: Mapping[str, float] = field(default_factory=dict)
    saved: float = 0.0                                # gain that is no position: what an answer saves
    unknown: float = 0.0                              # chance that somebody stops it, where that is a guess
    known: float = 0.0


@dataclass(frozen=True)
class Pair:
    id: str
    group: str                                        # its game: pairs of one game are left out together
    family: str
    better: tuple[Choice, ...]                        # any of these will do
    worse: tuple[Choice, ...]                         # and it must beat every one of these
    style: Mapping[str, float] = field(default_factory=dict)          # the deck's factors on the weights of [plan]


Weights = dict[str, float]                            # "position.life", "plan.wins", ...
Slope = dict[str, float]


def worth(c: Choice, w: Mapping[str, float], style: Mapping[str, float]) -> tuple[float, Slope]:
    """The worth of a plan and how it changes with each weight."""
    f = lambda k: style.get(k, 1.0)                                                                                    # noqa: E731
    gain = c.saved + sum(w["position." + k] * n for k, n in c.position.items())
    share = {"gain": f("gain"), "risk_gain": f("risk_gain") * c.unknown, "known_gain": f("known_gain") * c.known}
    times = sum(w["plan." + k] * n for k, n in share.items())
    slope: Slope = {"plan." + k: n * gain for k, n in share.items()}
    slope |= {"plan." + k: f(k) * n for k, n in c.terms.items()}
    slope |= {"position." + k: times * n for k, n in c.position.items()}
    return times * gain + sum(w["plan." + k] * f(k) * n for k, n in c.terms.items()), slope


def lead(p: Pair, w: Mapping[str, float]) -> tuple[float, Slope]:
    """By how much the best of the better plans leads the best of the worse ones."""
    a, up = max((worth(c, w, p.style) for c in p.better), key=lambda x: x[0])
    b, down = max((worth(c, w, p.style) for c in p.worse), key=lambda x: x[0])
    return a - b, {k: up.get(k, 0.0) - down.get(k, 0.0) for k in {*up, *down}}


def loss(pairs: Sequence[Pair], w: Mapping[str, float], start: Mapping[str, float], pull: float) -> tuple[float, Slope]:
    """What is missing to a clear lead, squared but straight beyond one, so that one odd pair does not outweigh the rest; and the pull."""
    out, slope = 0.0, dict.fromkeys(w, 0.0)
    for p in pairs:
        d, by = lead(p, w)
        short = CLEAR - d
        if short > 0:
            out += short * short / 2 if short < 1 else short - 0.5
            for k, n in by.items():
                slope[k] -= min(short, 1.0) * n
    for k in w:
        z = (w[k] - start[k]) / _size(start[k])
        out += pull * z * z
        slope[k] += 2 * pull * z / _size(start[k])
    return out, slope


def _size(x: float) -> float:
    return abs(x) or 1.0


def _allowed(k: str, x: float, was: float) -> float:
    low, high = was - FURTHEST * _size(was), was + FURTHEST * _size(was)
    if k not in FREE and was > 0:
        low = 0.0
    if k not in FREE and was < 0:
        high = 0.0
    return min(high, max(low, x))


def fit(pairs: Sequence[Pair], start: Mapping[str, float], pull: float, begin: Mapping[str, float] | None = None) -> Weights:
    """Downhill in units of each weight's own size, within what each may be."""
    w = dict(begin or start)
    now, slope = loss(pairs, w, start, pull)
    step, still = 1.0, 0
    for _ in range(ROUNDS):
        while step > 1e-9:
            to = {k: x if k == UNIT else _allowed(k, x - step * _size(start[k]) ** 2 * slope[k], start[k]) for k, x in w.items()}
            then, more = loss(pairs, to, start, pull)
            if then <= now:
                break
            step /= 2
        else:
            break
        still = still + 1 if now - then < STILL * (1 + now) else 0
        w, now, slope, step = to, then, more, step * 1.5
        if still > 5:
            break
    return w


def held(pairs: Sequence[Pair], w: Mapping[str, float], by: float = 0.0) -> list[bool]:
    return [lead(p, w)[0] > by for p in pairs]


def left_out(pairs: Sequence[Pair], start: Mapping[str, float], pull: float, over: Callable[..., Iterable[dict[str, float]]] = map) -> list[float]:
    """The lead in each pair under weights fitted without its whole game. Each fit begins at the present weights: begun at the fit to all, it
    would remember what it is to be tested on. ``over``: a map that may work on several at once."""
    out: dict[str, float] = {}
    for some in over(partial(_without, pairs, start, pull), dict.fromkeys(p.group for p in pairs)):
        out |= some
    return [out[p.id] for p in pairs]


def _without(pairs: Sequence[Pair], start: Mapping[str, float], pull: float, group: str) -> dict[str, float]:
    w = fit([p for p in pairs if p.group != group], start, pull)
    return {p.id: lead(p, w)[0] for p in pairs if p.group == group}


def beyond_weights(pairs: Sequence[Pair], start: Mapping[str, float], pull: float = 1e-4) -> dict[str, str]:
    """Pairs that stay unmet when the pull hardly counts. "alone": not even without all others; "with the others": only against them."""
    w = fit(pairs, start, pull)
    out = {}
    for p in pairs:
        if lead(p, w)[0] <= 0:
            alone = max(lead(p, fit([p], start, pull, b))[0] for b in (start, w))
            out[p.id] = "with the others" if alone > 0 else "alone"
    return out


def spoken_of(pairs: Sequence[Pair], start: Mapping[str, float]) -> dict[str, int]:
    """In how many pairs the two sides differ in what this weight multiplies."""
    leads = [lead(p, start)[1] for p in pairs]
    return {k: sum(abs(x.get(k, 0.0)) > 1e-9 for x in leads) for k in start}


def by_family(pairs: Sequence[Pair], right: Sequence[bool]) -> dict[str, tuple[int, int]]:
    out: dict[str, tuple[int, int]] = {}
    for p, ok in zip(pairs, right):
        good, all_ = out.get(p.family, (0, 0))
        out[p.family] = good + ok, all_ + 1
    return dict(sorted(out.items()))


def taken(right: Mapping[float, int], n: int) -> float:
    """Of the pulls (those that drive no weight to its limit) the strongest one that is as good, within one standard error, as the best on games left out: what the pairs do not
    clearly ask for is not changed."""
    best = max(right.values())
    return max(k for k, x in right.items() if x >= best - n * standard_error(best / n, n))


def at_the_edge(w: Mapping[str, float], start: Mapping[str, float]) -> list[str]:
    """Weights driven as far as they may go: the pairs speak from one side only, or a feature is missing."""
    return [k for k in w if k != UNIT and w[k] != start[k] and any(abs(w[k] - _allowed(k, x, start[k])) < 1e-9 for x in (-math.inf, math.inf))]


def standard_error(share: float, n: int) -> float:
    return math.sqrt(share * (1 - share) / n) if n else math.nan


