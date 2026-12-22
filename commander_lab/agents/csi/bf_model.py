"""What Blue Farm's planner adds to the card model (model.py): the same ``actions``, ``apply`` and ``may_win``, with the
piles worth offering an opponent, the Breach loop that still mills its own Oracle, and the Station route a tutor away.

**Piles** (Intuition, Gifts Ungiven) are built by what each card does in a win. The model lists piles in one fixed order of pieces and stops at twenty, so with a full library every pile offered held
Demonic Consultation, and Underworld Breach with its recursion was never tried (tr-r10b seen-10, seen-05). Here a pile is
a package: whatever the opponent hands over, the rest is still of use, because it is castable from hand, escapes with
Breach, or comes back with Sevinne's Reclamation. The packages come first, the fixed order fills up what is left; which
pile wins is still the search's proof against every split (planner.search_win), never this list's opinion.

**The Breach loop** (Lion's Eye Diamond, Brain Freeze) mills the whole library, Thassa's Oracle with it: the model asked for
the Oracle in hand or graveyard before the first mill, the executor (competitive/breach.py) never did."""
from __future__ import annotations

from dataclasses import replace as _dc_replace
from itertools import combinations, zip_longest
from typing import Any, Iterator

from .knowledge import knowledge
from . import model
from .model import (BREACH, DIRECT_TUTOR_COST, CONSULT, FREEZE, LED, LOOP_ARTIFACTS, ORACLE, PACT, PARTNERS, NECRO, PILE_ORDER, RECLAIM,
                    STATION, Act, AState, max_mana, parse, pay, pile_splits, replace, tutor_can_find)

PETAL = "Lotus Petal"
MAX_PILES = 16
TO_HAND = ("Demonic Tutor", "Diabolic Intent", "Gamble")      # sorcery-speed tutors to hand, cheapest use first


def packages(s: AState) -> list[list[tuple[tuple[str, ...], tuple[str, ...]]]]:
    """For each way to win, (core, fillers) by role: a pile is the core and as many fillers as fit, in order."""
    held = set(s.hand) | s.battlefield
    reach = held | s.graveyard
    lib = s.library
    tutors = [t for t in TO_HAND if t in lib]
    breach = s.breach or BREACH in s.hand
    groups: list[list[tuple[tuple[str, ...], tuple[str, ...]]]] = []
    if ORACLE in s.hand and not any(p in s.hand for p in PARTNERS):
        # the Oracle waits for a partner: both, and a card that fetches or escapes the one that was binned
        groups.append([((CONSULT, PACT), (*tutors, BREACH, LED, RECLAIM))])
    elif ORACLE not in s.hand and ORACLE in lib and any(p in s.hand for p in PARTNERS):
        # a partner waits for the Oracle: from hand, returned by Reclamation, or escaped with Breach
        groups.append([((ORACLE, RECLAIM), (BREACH, *tutors)), ((ORACLE, BREACH), (*tutors, LED, PETAL))])
    mana = [c for c in (LED, PETAL) if c in lib]
    outlets = [c for c in (FREEZE, STATION) if c in lib and c not in reach]
    if breach:
        # everything in the pile is of use: from hand or by escape
        fill = (*mana, *outlets, ORACLE, *tutors)
        if any(o in reach for o in (FREEZE, STATION)):
            groups.append([((), fill)])
        else:
            groups.append([((o,), tuple(c for c in fill if c != o)) for o in outlets])
    elif BREACH in lib:
        # Breach itself may be binned: its recursion goes with it, and a card that starts the loop
        core = (BREACH,) if RECLAIM in s.hand or RECLAIM in s.graveyard else (BREACH, RECLAIM)
        loop = tuple(mana) + (() if any(o in reach for o in (FREEZE, STATION)) else tuple(outlets))
        if any(a in reach for a in LOOP_ARTIFACTS) and STATION in reach:
            loop = (*loop, *tutors)                  # only Breach is missing
        groups.append([(core, (*loop, ORACLE, *tutors, *outlets))])
    return groups


def piles(s: AState, size: int, can_find) -> list[tuple[str, ...]]:
    """At most MAX_PILES piles of `size`, the role packages of each win in turn first, then the pieces in order."""
    def of(group) -> Iterator[tuple[str, ...]]:
        for core, fillers in group:
            fill = [c for c in dict.fromkeys(fillers) if c not in core and c in s.library and can_find(c)]
            if len(core) <= size and all(c in s.library and can_find(c) for c in core):
                yield from (core + rest for rest in combinations(fill, size - len(core)))
    seen: dict[frozenset, tuple[str, ...]] = {}
    for row in zip_longest(*map(of, packages(s))):
        for p in row:
            if p is not None and len(seen) < MAX_PILES // 2:
                seen.setdefault(frozenset(p), p)
    for p in combinations([c for c in PILE_ORDER if c in s.library and can_find(c)], size):
        if len(seen) >= MAX_PILES:
            break
        seen.setdefault(frozenset(p), p)
    return list(seen.values())


def actions(s: AState, catalogue: Any, relevant: set[str] | None = None) -> list[Act]:
    """The model's actions, a pile tutor's piles replaced by the ones above."""
    acts = model.actions(s, catalogue, relevant)
    names = () if s.deck else dict.fromkeys(a.card for a in acts if a.target == "pile")
    if not names:
        return acts
    out = [a for a in acts if a.target != "pile"]
    for n in names:
        k = knowledge(n)
        size = int(k.params.get("pile", 3))
        sizes = [size] + ([2] if k.params.get("bin") and s.breach else [])
        got = [p for z in sizes for p in piles(s, z, lambda c: tutor_can_find(n, c, catalogue))]
        if not got:
            got = [a.extra for a in acts if a.target == "pile" and a.card == n]       # what the model could still build
        out += [Act("cast", n, "pile", p) for p in got]
    return out


def splits(s: AState, a: Act, catalogue: Any) -> list[AState]:
    """The states an opponent can leave us with once the pile tutor `a` has resolved; empty when it cannot be paid."""
    nxt = apply(s, _dc_replace(a, target="pile_any"), catalogue)
    return pile_splits(s, a, nxt) if nxt is not None else []


# never exiled by the loop's executor (competitive.breach.PROTECTED): no fuel
LOOP_KEEPS = frozenset({BREACH, LED, FREEZE, ORACLE, CONSULT, PACT, "Demonic Tutor"})


def led_loop(s: AState) -> bool:
    """Underworld Breach in play, Lion's Eye Diamond and Brain Freeze in reach, Thassa's Oracle still in the library:
    counted cycle by cycle as the executor plays it, until the library, the Oracle in it, is in the graveyard with enough
    left to escape the Diamond and the Oracle. Mana of ours counts only for a first Brain Freeze from hand."""
    reach = set(s.hand) | s.graveyard | s.battlefield
    if not s.breach or not s.main or s.teferi or s.artifact_lock or s.noncreature_left < 40 or s.noncreature_mv_cap < 99 \
            or not {LED, FREEZE} <= reach or ORACLE not in s.library or NECRO in s.battlefield or s.deck:
        return False
    fuel = len(s.graveyard - LOOP_KEEPS)
    held = sum(1 for h in s.hand if h not in LOOP_KEEPS)
    lib, storm, led_paid, fresh = s.library_size, s.storm, LED not in s.graveyard, True

    def freeze() -> None:
        nonlocal lib, storm, fuel, fresh
        storm += 1
        mill = min(lib, 3 * storm)
        lib -= mill
        fuel += mill - fresh                    # the Oracle is among the milled, and is not fuel
        fresh = False
    if FREEZE in s.hand and pay(s, parse("{1}{U}")) is not None:
        freeze()
    storm += LED in s.hand
    while lib:
        if not led_paid:
            fuel, storm = fuel - 3, storm + 1
            if fuel < 0:
                return False
        fuel += held                            # the crack discards the hand
        held, led_paid = 0, False
        fuel -= 3
        if fuel < 0:
            return False
        freeze()
    return fuel >= 6


def apply(s: AState, a: Act, catalogue: Any) -> AState | None:
    """The model's state after `a`; a Breach that starts the loop with the Oracle still in the library has won."""
    nxt = model.apply(s, a, catalogue)
    if nxt is not None and not nxt.won and nxt.breach and not s.breach and led_loop(nxt):
        return replace(nxt, won="breach_led_brainfreeze")
    return nxt


def may_win(s: AState, catalogue: Any) -> bool:
    """The model's cheap necessary condition, and two it leaves out: the Breach loop whose Oracle is still in the library,
    and the Station route one tutor away (the model wants Underworld Breach and Grinding Station in hand already)."""
    if model.may_win(s, catalogue):
        return True
    if s.deck or ORACLE in s.exile or ORACLE in s.battlefield:
        return False
    hand = set(s.hand)
    recast = s.breach or BREACH in hand or BREACH in s.graveyard and RECLAIM in hand | s.graveyard
    reach = hand | s.battlefield | (s.graveyard if recast else set())
    cost = min((DIRECT_TUTOR_COST[t] for t in hand if t in DIRECT_TUTOR_COST), default=99)
    mana = max_mana(s, catalogue)
    breach = 0 if s.breach else 2

    def near(pieces: tuple[str, ...], artifact: bool) -> bool:
        """At most one of the pieces to be fetched, with a tutor to do it and the mana for both."""
        missing = [c for c in pieces if c not in reach]
        if any(c not in s.library for c in missing) or len(missing) + (not artifact) > 1:
            return False
        return mana >= breach + (cost if missing or not artifact else 0)
    pieces = () if recast else (BREACH,)
    if ORACLE in s.library and near((*pieces, LED, FREEZE), True):
        return True
    return mana >= breach + (0 if STATION in s.battlefield else 2) and \
        near((*pieces, STATION), any(a in reach for a in LOOP_ARTIFACTS))


__all__ = ["actions", "apply", "led_loop", "may_win", "packages", "piles", "splits"]
