"""Opponent card recognition and threat grading (brief section 9).

``assess`` grades every opposing PUBLIC card that has a staple adviser (battlefield, stack, graveyard, exile,
command zone). The grade separates:

* ``powerful``   a strong card that is not doing much right now (Rhystic Study when nobody is casting);
* ``useful``     a card actively working now (Rhystic Study taxing a pod that is casting spells);
* ``imminent``   a card that enables a combination whose OTHER pieces are visible too, or that wins on its own
                 given public facts (Thassa's Oracle on the stack while its controller's library is small);
* ``remove_now`` the combination is assembled, or the object on the stack wins if it resolves.

Cards without a ``threat`` hook fall back to CCA-001's ``danger_of`` (public card knowledge), so the two stay on
one scale. Only seen cards count: a combination is never assumed from a piece we cannot see.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .combos import combos_with, visible_progress
from .framework import THREAT_LEVELS, Threat

if TYPE_CHECKING:  # pragma: no cover
    from .state import StapleState

_PUBLIC_OPP = ("opp_battlefield", "opp_stack", "opp_graveyard", "opp_exile", "opp_command")


def _level_rank(level: str) -> int:
    return THREAT_LEVELS.index(level) if level in THREAT_LEVELS else 0


def opp_visible(s: "StapleState", controller: str) -> set[str]:
    return {x.name for x in s.seen if x.controller == controller and x.zone in _PUBLIC_OPP}


def assess(s: "StapleState") -> list[Threat]:
    reg = s.registry
    out: dict[tuple[str, str], Threat] = {}
    for seen in s.seen:
        if seen.zone not in _PUBLIC_OPP or seen.name not in reg:
            continue
        adv = reg.get(seen.name)
        t = None
        if reg.has_hook(seen.name, "threat"):
            try:
                t = adv.threat(s, seen.controller, seen.zone)
            except Exception:  # noqa: BLE001 - a broken threat hook must not break the decision
                s.notes.append(f"threat_error:{seen.name}")
                t = None
        if t is None:
            t = _combo_threat(s, seen.name, seen.controller, seen.zone)
        if t is None:
            continue
        key = (t.card, t.controller)
        if key not in out or _level_rank(t.level) > _level_rank(out[key].level):
            out[key] = t
    return sorted(out.values(), key=lambda t: (-_level_rank(t.level), -t.danger, t.card))


def _combo_threat(s: "StapleState", name: str, controller: str, zone: str) -> Threat | None:
    vis = opp_visible(s, controller)
    best: Threat | None = None
    for c in combos_with(name):
        have, missing = visible_progress(c, vis)
        if not missing:
            t = Threat(name, controller, "remove_now", 9.5, f"{c.id} assembled ({', '.join(c.pieces)})")
        elif len(missing) == 1 and have >= 1 and len(c.pieces) >= 2:
            t = Threat(name, controller, "imminent", 7.5, f"{c.id}: visible pieces, missing {missing[0]}")
        else:
            continue
        if best is None or _level_rank(t.level) > _level_rank(best.level):
            best = t
    if best is not None:
        return best
    if zone == "opp_battlefield" and combos_with(name):
        return Threat(name, controller, "powerful", 4.0, "combination piece; partners not visible")
    return None


def threat_for(s: "StapleState", name: str, controller: str | None = None) -> Threat | None:
    for t in s.threats:
        if t.card == name and (controller is None or t.controller == controller):
            return t
    return None


def worst(s: "StapleState") -> Threat | None:
    return s.threats[0] if s.threats else None


def opponent_win_imminent(s: "StapleState") -> Threat | None:
    """A visible opposing object that wins (or makes infinite) if it resolves or stays: overrides reservations."""
    for t in s.threats:
        if t.level == "remove_now":
            return t
    return None
