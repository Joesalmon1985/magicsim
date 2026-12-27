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
from functools import lru_cache
from itertools import combinations, zip_longest
from typing import Any, Iterator

from .castable import ways
from .knowledge import knowledge
from . import borrowed, bf_station, model, searching, turbo
from .model import (dear, BREACH, DIRECT_TUTOR_COST, CONSULT, FREEZE, LED, LOOP_ARTIFACTS, ORACLE, PACT, PARTNERS, NECRO, PILE_ORDER, RECLAIM, RECLAIM_TARGETS,
                    STATION, ANY, Act, AState, Src, card_cost, max_mana, any_split, land_source, parse, pay, pile_splits, replace, tutor_can_find)

PETAL = "Lotus Petal"
OPAL = "Mox Opal"
MAX_PILES = 16
BESEECH = "Beseech the Mirror"
FREE_PILES = ("Gifts Ungiven", "Intuition")
FAST = (PETAL, "Dark Ritual", "Chrome Mox")
TO_HAND = ("Demonic Tutor", "Diabolic Intent", "Gamble")      # sorcery-speed tutors to hand, cheapest use first
TO_TOP = ("Imperial Seal", "Vampiric Tutor")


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
    if LED in reach and s.sorcery and not s.later and (breach or BREACH in s.graveyard and RECLAIM in reach):
        # only mana is missing, and a card for the loop that is of use in hand and binned alike: a pile that may win this turn
        fast = tuple(quick_mana(s))
        groups.append([((), fast)] if any(o in reach for o in (FREEZE, STATION)) else [((o,), fast) for o in outlets])
    return groups


def finders(s: AState) -> tuple[str, ...]:
    """The tutors for a pile that is nothing else: with one half of Thassa's Oracle and its partner in hand, whichever of them the
    opponent hands over finds the other half, and nothing we need lies in the graveyard. (tr-r18 ia-fresh-04 row 71: Demonic
    Consultation in hand on turn 4, and every pile offered held the Oracle, which an opponent bins.)"""
    if (ORACLE in s.hand) == any(p in s.hand for p in PARTNERS) or not (ORACLE in s.hand or ORACLE in s.library):
        return ()
    have = [t for t in ("Demonic Tutor", *(("Diabolic Intent",) if s.creatures else ()), *TO_TOP, "Gamble") if t in s.library]
    return tuple(have[:4])


def quick_mana(s: AState) -> list[str]:
    """What the library holds that makes mana the turn it is found: a land for our drop, of the most colours, and what costs less
    than it makes."""
    lands = [(-len(set(src.colours if src.colours != "opponents" else s.opp_colours)), n) for n in sorted(s.library)
             if (src := land_source(n, s.own_turn or 9, s.opp_colours)) is not None and src.colours] if s.land_drop else []
    return [n for _c, n in sorted(lands)[:1]] + [c for c in FAST if c in s.library]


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
    for p in combinations([c for c in finders(s) if can_find(c)], size):
        seen.setdefault(frozenset(p), p)
    return list(seen.values())


def actions(s: AState, catalogue: Any, relevant: set[str] | None = None) -> list[Act]:
    """The model's actions, a pile tutor's piles replaced by the ones above, and the tutors it leaves out."""
    if s.no_search:
        return searching.without(actions(replace(s, no_search=False), catalogue, relevant), catalogue)
    if s.lent:
        return borrowed.offers(s, lambda x: actions(x, catalogue, relevant))
    if s.kit:
        return turbo.actions(s, catalogue, relevant, actions)
    acts = model.actions(s, catalogue, relevant)
    if not s.deck and not s.won:
        acts += _named(s, relevant) + _dug_for(s) + _escaped_tutors(s, catalogue, relevant, acts)
        if s.breach and s.sorcery and STATION in s.graveyard and len(s.graveyard) >= 4:
            acts.append(Act("escape", STATION))
        if not s.later and any(a.card == BESEECH and "free" in a.extra for a in acts):
            acts += _free_piles(s, catalogue)
        acts += _under_the_diamond(s, acts, catalogue) + _dug_from_the_graveyard(s, catalogue)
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


NAUSEAM = "Ad Nauseam"
DIAMOND_FINDS = (BREACH, NECRO, NAUSEAM)      # what three mana of one colour go into, the rest of the hand gone


def _under_the_diamond(s: AState, acts: list[Act], catalogue: Any) -> list[Act]:
    """A tutor to hand, and Lion's Eye Diamond cracked while it is on the stack: the hand is discarded before the card found comes to
    it, and three mana wait for that card. (tr-r17 gf-fresh-06 row 17: Demonic Tutor for Underworld Breach off two lands, {R}{R}{R} for
    it, and Brain Freeze and the Diamond escaped from the hand that went: a win on turn 2 that no other order has.)"""
    if LED not in s.battlefield or s.artifact_lock:
        return []
    return [replace(a, extra=("led", turbo._wants(a.target, catalogue))) for a in acts
            if a.kind == "cast" and not a.extra and a.target in DIAMOND_FINDS and (k := knowledge(a.card)) is not None and k.fx == "tutor"
            and k.params.get("kind") == "direct"]


def _dug_from_the_graveyard(s: AState, catalogue: Any) -> list[Act]:
    """Ad Nauseam or Necropotence cast again under Underworld Breach, and Lion's Eye Diamond cracked for its black (forced case bf-m15); never into an empty
    library (tr-v9 ia-seen-11 row 406: Oracle wins there without it)."""
    digs = [Act("escape", n) for n in (NAUSEAM, NECRO) if n in s.graveyard and model._timing_ok(s, n, catalogue)] if s.breach and s.library_size and len(s.graveyard) >= 4 else []
    return digs + [Act("crack", LED, "B")] if digs and LED in s.battlefield and not s.artifact_lock else digs


def _free_piles(s: AState, catalogue: Any) -> list[Act]:
    """Beseech the Mirror, bargained, finds a pile tutor and casts it for nothing: the mana left then plays what the opponent
    leaves us (tr-r14 gf-fresh-04 row 49: Gifts Ungiven went to hand, and the win of that turn came two turns later). Only in the turn
    we are in: that win is found by the search's second pass, whose nodes run out after two or three of the plays compared by the next
    turn (tr-r12 fresh-12 row 46: City of Brass read 9.75 beside Mana Confluence's 8.3)."""
    out = []
    for n in FREE_PILES:
        k = knowledge(n)
        if n in s.library and card_cost(n, catalogue).total <= 4:
            size = int(k.params.get("pile", 3))
            out += [Act("cast", BESEECH, n, ("free", *p)) for p in piles(s, size, lambda c: c != n and tutor_can_find(n, c, catalogue))[:MAX_PILES // 2]]
    return out


def _named(s: AState, relevant: set[str] | None) -> list[Act]:
    """Demonic Consultation naming a card we need (tr-r11 fresh-11): what is left of the library is unknown afterwards, so
    only a finish that needs none of it counts, with Thassa's Oracle outside the library already."""
    if CONSULT not in s.hand or not s.sorcery or s.oracle_trigger or ORACLE in s.library or ORACLE in s.exile \
            or ORACLE in s.top or ORACLE in s.battlefield:
        return []
    want = [c for c in NAMED if c in s.library and (relevant is None or c in relevant)]
    return [Act("cast", CONSULT, c) for c in want]


def _dug_for(s: AState) -> list[Act]:
    """Tainted Pact stopping at the missing half of the Station loop with the Oracle still in the library (tr-r13 fresh-05: Station and Chrome Mox in hand, Pact, five mana). What it exiles on the way is unknown,
    so the loop is priced over the depths the card may lie at (bf_station)."""
    if not s.sorcery or s.oracle_trigger or ORACLE not in s.library or s.gone:
        return []
    here = {*s.hand, *s.battlefield}
    breach, station = s.breach or BREACH in here, STATION in here or s.breach and STATION in s.graveyard
    want = BREACH if station and not breach else STATION if breach and not station else ""
    return [Act("cast", PACT, want)] if want in s.library and PACT in s.hand else []


NAMED = (BREACH, LED, STATION, FREEZE)
CONSULT_BLIND = 6                       # cards it exiles unseen before it looks for the named one


def _escaped_tutors(s: AState, catalogue: Any, relevant: set[str] | None, have: list[Act]) -> list[Act]:
    """With Underworld Breach in play a tutor in the graveyard is a tutor in hand for three other cards (tr-r11 fresh-04: Gamble
    for Grinding Station). The model offers one of them, by name, and never for the Station."""
    if not s.breach or not s.sorcery or len(s.graveyard) < 4:
        return []
    to_hand = [g for g in s.graveyard if (k := knowledge(g)) is not None and k.fx == "tutor" and k.params.get("kind") in ("direct", "random")
               and "sacrifice" not in k.params]
    if not to_hand:
        return []
    t = min(to_hand, key=lambda g: (card_cost(g, catalogue).total, knowledge(g).params["kind"] != "direct", g))
    old = {(a.card, a.target) for a in have if a.kind == "escape"}
    return [Act("escape", t, c) for c in (ORACLE, CONSULT, PACT, LED, FREEZE, STATION)
            if c in s.library and c not in s.hand and (relevant is None or c in relevant) and (t, c) not in old
            and tutor_can_find(t, c, catalogue)]


def splits(s: AState, a: Act, catalogue: Any) -> list[AState]:
    """The states an opponent can leave us with once the pile tutor `a` has resolved; empty when it cannot be paid."""
    nxt = apply(s, any_split(a), catalogue)
    return pile_splits(s, a, nxt) if nxt is not None else []


# never exiled by the loop's executor (competitive.breach.PROTECTED): no fuel
LOOP_KEEPS = frozenset({BREACH, LED, FREEZE, ORACLE, CONSULT, PACT, "Demonic Tutor"})


def led_loop(s: AState, cast: bool = False) -> bool:
    """Underworld Breach in play, Lion's Eye Diamond and Brain Freeze in reach, Thassa's Oracle in the library, the hand or the graveyard:
    counted cycle by cycle as the executor plays it, until the library is in the graveyard with enough
    left to escape the Diamond and the Oracle. With no card left to mill there is no loop: the Oracle is what comes next (tr-r17 ia-seen-03
    replayed, row 349: a third Brain Freeze took the blue that paid for her). Mana of ours counts only for a first Brain Freeze from hand. ``cast``: that first
    Brain Freeze is cast and counted for storm, and its copies mill us now."""
    reach = set(s.hand) | s.graveyard | s.battlefield
    if s.closing or not s.breach or not s.main or s.teferi or s.artifact_lock or s.noncreature_left < 40 or s.noncreature_mv_cap < 99 or dear(s) \
            or not s.library_size or not {LED, FREEZE} <= reach or NECRO in s.battlefield or s.deck \
            or not (ORACLE in s.library or ORACLE in s.top or ORACLE in s.hand or ORACLE in s.graveyard):
        return False
    fuel = len(s.graveyard - LOOP_KEEPS)
    held = sum(1 for h in s.hand if h not in LOOP_KEEPS)
    lib, storm, led_paid, fresh = s.library_size, s.storm, LED not in s.graveyard, ORACLE in s.library or ORACLE in s.top

    def freeze() -> None:
        nonlocal lib, storm, fuel, fresh
        storm += 1
        mill = min(lib, 3 * storm)
        lib -= mill
        fuel += mill - fresh                    # the Oracle is among the milled, and is not fuel
        fresh = False
    if cast:
        storm -= 1
    if cast or FREEZE in s.hand and pay(s, parse("{1}{U}")) is not None:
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


def last_freeze(s: AState, cast: bool = False) -> bool:
    """One Brain Freeze on ourselves empties the library, and Thassa's Oracle, in hand or escaped, is paid from what is there (tr-r18
    gf-fresh-01 row 303: the Oracle on top of five cards, Underworld Breach in play, storm 6, four mana, and the turn was passed)."""
    if s.closing or not s.breach or not s.main or s.teferi or s.noncreature_left < 2 or s.noncreature_mv_cap < 99 or dear(s) or s.deck \
            or not s.library_size or not (ORACLE in s.library or ORACLE in s.top or ORACLE in s.hand or ORACLE in s.graveyard):
        return False
    held, own = FREEZE in s.hand, ORACLE not in s.hand
    if not cast and not (held or FREEZE in s.graveyard) or 3 * (s.storm + (not cast)) < s.library_size:
        return False
    fuel = len(s.graveyard - LOOP_KEEPS)
    if not cast and not held:
        fuel -= 3
    if fuel < 0 or own and fuel + s.library_size - (ORACLE not in s.graveyard) < 3:
        return False
    return pay(s, parse("{U}{U}" if cast else "{1}{U}{U}{U}")) is not None


def freeze_near(s: AState, mana: int) -> bool:
    """`last_freeze` may be reached this turn, for the cheap gates: no Diamond and no Petal is needed for it."""
    return s.breach and FREEZE in {*s.hand, *s.graveyard} and mana >= 4 and 3 * (s.storm + 1 + len(s.hand)) >= s.library_size > 0 \
        and ORACLE not in s.exile and ORACLE not in s.battlefield


def mills_out(s: AState, a: Act | None = None) -> bool:
    """The Breach loop, or its last Brain Freeze, wins from here; ``a`` led here (a Brain Freeze it cast is on the stack)."""
    if a is not None and a.kind == "crack" and a.target != "U":
        return False                        # the loop pays with blue: the Diamond is not spent on another colour
    cast = a is not None and (a.card == FREEZE and a.kind in ("cast", "escape") or a.card == BESEECH and a.target == FREEZE and "free" in a.extra)
    return led_loop(s, cast) or last_freeze(s, cast)


def freeze_casts(s: AState) -> int:
    """The spells the Brain Freeze loop still casts, Thassa's Oracle left out: each time round Lion's Eye Diamond, unless it waits in
    play, and Brain Freeze, whose copies grow with every spell."""
    n, size, storm, led = 0, s.library_size, s.storm, LED in s.battlefield
    while size > 0:
        n, storm = n + 2 - led, storm + 2 - led
        size, led = size - 3 * storm, False
    return n


def freeze_first(s: AState, station: int, begun: bool = False) -> bool:
    """An opponent draws from each spell we cast (Rhystic Study), and the Brain Freeze loop wins with fewer of them than the Station
    loop's ``station``, which mills three cards for each. ``begun``: it is under way, and stays so while the Diamond's mana waits for
    the next Brain Freeze, and when the library is gone and the Oracle comes. (tr-r17 ia-seen-03 row 259: the third card Hashaton drew off the Station loop was Silence.)"""
    if begun and not s.library_size:
        return True
    if begun and s.pool and FREEZE in s.graveyard and len(s.graveyard - LOOP_KEEPS) >= 3 and pay(s, parse("{1}{U}")) is not None:
        return True
    return led_loop(s) and (begun or freeze_casts(s) < station)


def station_ready(s: AState) -> str | None:
    """The first artifact the Station loop runs on, when the loop started now wins more often than not (bf_station)."""
    if not s.breach or STATION not in s.battlefield or bf_station.chance(s) < bf_station.LEAST:
        return None
    return next((a for z in (s.battlefield, s.hand, s.graveyard) for a in bf_station.ARTS if a in z), None)


def _consulted(s: AState, a: Act, catalogue: Any) -> AState | None:
    nxt = model.apply(s, _dc_replace(a, target=""), catalogue)
    if nxt is None or a.target not in s.library:
        return None
    got = turbo.dug_for(s, nxt, a.target) if s.kit and a.card == PACT else _pacted(s, nxt, a.target) if a.card == PACT else _found(s, nxt, a.target)
    return _dc_replace(got, trail=(*s.trail, a.label()))


def _pacted(s: AState, nxt: AState, card: str) -> AState:
    """`nxt`, our dig for `card` resolved with the Oracle still in the library: half of the rest is exiled on average."""
    rest = max(1, s.library_size - 1)
    return _dc_replace(nxt, hand=nxt.hand + (card,), library_gone=False, library=frozenset(), library_size=max(1, rest // 2),
                       maybe=s.library - {card}, gone=rest - rest // 2, top=())


def _found(s: AState, nxt: AState, card: str) -> AState:
    """`nxt`, our Consultation resolved, with `card` found: `s` is the state before."""
    size = max(1, s.library_size)
    left = max(0, size - CONSULT_BLIND) // 2                 # the named card lies halfway down on average
    return _dc_replace(nxt, hand=nxt.hand + (card,), library_gone=False, library=frozenset(), library_size=max(1, left), top=(),
                       risk=1 - (1 - s.risk) * (1 - min(1.0, CONSULT_BLIND / size)))


def resolve_stack(s: AState, names: list[str], catalogue: Any, targets: dict[str, str] | None = None,
                  bargained: frozenset[str] = frozenset()) -> AState:
    """model.resolve_stack, with a Consultation that was cast for a card finding it."""
    for n in names:
        nxt = model.resolve_stack(s, [n], catalogue, targets, bargained)
        want = (targets or {}).get(n, "")
        if not s.deck and want in s.library and (n == CONSULT or n == PACT and want != ORACLE):
            nxt = _pacted(s, nxt, want) if n == PACT else _found(s, nxt, want)
        s = nxt
    return s


def _spared(s: AState, nxt: AState) -> AState:
    """An escape exiles ordinary cards before the loop's artifacts (specialist's prompts do; the model goes by name)."""
    arts = sorted((nxt.exile - s.exile) & set(bf_station.ARTS))
    plain = sorted(n for n in nxt.graveyard & s.graveyard if n not in bf_station.ARTS and n not in LOOP_KEEPS and n != STATION)
    swap = dict(zip(arts, plain))
    if not swap:
        return nxt
    return _dc_replace(nxt, graveyard=nxt.graveyard - set(swap.values()) | set(swap),
                       exile=nxt.exile - set(swap) | set(swap.values()))


def _discarded(nxt: AState, a: Act) -> AState:
    """Gamble with no other card in hand discards the card it found (tr-r10c fresh-03: Grinding Station, counted as cast from
    hand, had to escape for three cards the loop then lacked)."""
    k = knowledge(a.card)
    if k is None or k.fx != "tutor" or k.params.get("kind") != "random" or a.kind not in ("cast", "escape") or nxt.hand != (a.target,):
        return nxt
    if NECRO in nxt.battlefield:
        return _dc_replace(nxt, hand=(), exile=nxt.exile | {a.target})
    return _dc_replace(nxt, hand=(), graveyard=nxt.graveyard | {a.target})


def apply(s: AState, a: Act, catalogue: Any, loop: bool = True) -> AState | None:
    """The model's state after `a`; a Breach that starts the loop with the Oracle still in the library has won. Without
    ``loop`` a loop already in place is not taken as the end: the state as it is, to search on for a shorter win."""
    if (a.kind == "cast" and a.card in s.lent or a.kind == "land" and a.card in s.ours) and a.card not in s.hand:
        return borrowed.cast(s, a, lambda x, b: apply(x, b, catalogue, loop))
    dig = (a.kind == "cast" or s.kit and a.kind == "escape" and a.card == PACT) and a.target and (a.card == CONSULT or a.card == PACT and a.target != ORACLE)
    nxt = _consulted(s, a, catalogue) if dig else model.apply(s, a, catalogue)
    if nxt is not None and not s.deck and not nxt.won:
        nxt = _discarded(_spared(s, nxt) if a.kind == "escape" else nxt, a)
    if nxt is not None and s.artifacts < 3 <= nxt.artifacts and OPAL in nxt.battlefield and not nxt.artifact_lock and not (nxt.slow and OPAL not in s.battlefield) \
            and not s.deck and not any(x.name == OPAL for x in nxt.sources + nxt.tapped) and "crack" not in " ".join(s.trail):
        # the third artifact turns Mox Opal on (the model only ever turns it off)
        nxt = _dc_replace(nxt, sources=nxt.sources + (Src(OPAL, ANY),))
    if nxt is not None and s.top and nxt.top == (a.target, *s.top):
        # a second tutor to the top shuffles the first one's card away
        nxt = _dc_replace(nxt, top=(a.target,), library=nxt.library | set(s.top))
    # (Blue Farm's look at later turns counts the loop from Breach on, as its tutors and piles were tuned)
    if nxt is not None and not nxt.won and nxt.breach and (s.kit or loop and (not s.later or not s.breach)) and mills_out(nxt, a):
        return replace(nxt, won="breach_led_brainfreeze")
    if nxt is not None and s.kit and s.breach and nxt.breach and not nxt.won and a.card in (LED, FREEZE) and {LED, FREEZE} <= {*nxt.hand, *nxt.graveyard, *nxt.battlefield} \
            and (ORACLE in nxt.exile or ORACLE in nxt.battlefield or nxt.closing):
        nxt = model._breach_loop(nxt)           # Brain Freeze came after Breach: the opponents are milled as well (tr-r19 ia-seen-08 row 169)
    if loop and nxt is not None and not nxt.won and nxt.breach and STATION in nxt.battlefield:
        nxt = model._station_loop(nxt)          # an artifact, mana or fuel that came after Breach and Station
    return nxt


def may_win(s: AState, catalogue: Any) -> bool:
    """The model's cheap necessary condition, and two it leaves out: the Breach loop whose Oracle is still in the library,
    and the Station route one tutor away (the model wants Underworld Breach and Grinding Station in hand already). Both are cheap and can say no to a turn that
    wins; a search they leave empty is asked again with `in_reach` (planner.search_win)."""
    if s.lent or s.graves:
        s = borrowed.as_held(s, any(borrowed.lends(h, catalogue) for h in s.hand))
    if s.kit:
        return turbo.may_win(s, catalogue)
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
    if ORACLE in s.library and near((*pieces, LED, FREEZE), True) or freeze_near(s, mana):
        return True
    return mana >= breach + (0 if STATION in s.battlefield else 2) and \
        near((*pieces, STATION), any(a in reach for a in LOOP_ARTIFACTS))

# the finishes, as (pieces, mana to cast those not yet in play, whether Underworld Breach has to be there)
FINISHES = (((ORACLE, CONSULT), 3, False), ((ORACLE, PACT), 4, False), (("Ad Nauseam",), 5, False), ((LED, FREEZE), 0, True),
            (("Lotus Petal", FREEZE), 0, True), ((STATION,), 2, True))
TUTORED_MANA = {"Lion's Eye Diamond": 3, "Culling the Weak": 3, "Dark Ritual": 2, "Mana Vault": 2, "Cabal Ritual": 3, "Lotus Petal": 1,
                "Sol Ring": 1, "Rite of Flame": 1}          # what the search may fetch or escape for mana, its own cost taken off
TOP = "Borne Upon a Wind"                                   # draws the card a tutor put on top, this turn
UNLIMITED = 99
IN_PLAY = frozenset({ORACLE, STATION, BREACH, *TUTORED_MANA, *(c for f in FINISHES for c in f[0])})


def tutors_at_hand(hand: tuple[str, ...], graveyard: frozenset[str], catalogue: Any, breach: bool) -> dict[str, tuple[int, int]]:
    """Every tutor we could cast this turn from where it lies: {name: (mana, times)}. In hand once; in the graveyard by its own words
    or, with Underworld Breach, for three other cards each time (castable.py). A cast tutor is in the graveyard afterwards, so with
    Breach one in hand is cast again too."""
    out: dict[str, tuple[int, int]] = {}
    size, held = len(graveyard), (BREACH,) if breach else ()
    for n in dict.fromkeys((*hand, *graveyard)):
        k = knowledge(n)
        if k is None or not (k.fx in ("tutor", "pile_tutor") or n in (CONSULT, PACT) and n in hand):
            continue
        cost = card_cost(n, catalogue).total
        if k.params.get("kind") == "top":
            if TOP not in hand:
                continue
            cost += 2
        if n in hand:
            out[n] = (cost, 1 + (size // 3 if breach else 0))
        elif w := [x for x in ways(n, catalogue, held) if x.exile < size]:
            out[n] = (cost, max(1, size // 3) if any(x.kind == "escape" for x in w) else 1)
    return out


def _finds(tutor: str, card: str, library: frozenset[str], catalogue: Any) -> bool:
    """What `actions` lets this tutor find: Tainted Pact stops at Thassa's Oracle or a half of the Station loop, Demonic
    Consultation names a card once the Oracle has left the library."""
    if tutor == PACT:
        return card in (ORACLE, BREACH, STATION)
    if tutor == CONSULT:
        return card in NAMED and ORACLE not in library
    return tutor_can_find(tutor, card, catalogue)


def in_reach(s: AState, catalogue: Any) -> bool:
    """A necessary condition for a win this turn: whether the pieces of some finish could all be cast, counted generously
    (`mana_short_of`). It may say yes to a turn that does not win and never no to one that does (scripts/bf_gate_check.py)."""
    if may_win(s, catalogue):
        return True
    if s.deck or s.kit or ORACLE in s.exile:
        return False
    if s.lent or s.graves:
        s = borrowed.as_held(s, any(borrowed.lends(h, catalogue) for h in s.hand))
    need = mana_short_of(s.hand, s.graveyard, s.library, s.battlefield & IN_PLAY, s.breach, s.oracle_trigger, _Same(catalogue))
    return need < UNLIMITED and max_mana(s, catalogue) >= need


class _Same:
    """A catalogue as a cache key: the same object is the same catalogue."""
    __slots__ = ("it",)

    def __init__(self, it: Any) -> None:
        self.it = it

    def __hash__(self) -> int:
        return id(self.it)

    def __eq__(self, other: Any) -> bool:
        return isinstance(other, _Same) and self.it is other.it


@lru_cache(maxsize=20000)
def mana_short_of(hand: tuple[str, ...], gy: frozenset[str], library: frozenset[str], play: frozenset[str], in_play: bool, trigger: bool,
                  cat: _Same) -> int:
    """The least mana (as `max_mana` counts it) with which some finish could be cast: a piece in hand, in play, or castable from the
    graveyard; a missing one for a tutor, as often as tutors can be cast; every source as if it paid any colour, less what tutors and
    escapes could still add. A piece Beseech the Mirror casts free costs only the Beseech. UNLIMITED when none could."""
    catalogue = cat.it
    best = UNLIMITED
    back = frozenset(RECLAIM_TARGETS) if RECLAIM in hand or RECLAIM in gy else frozenset()      # what it returns to play for {2}{W}
    for breach in (False, True):
        if breach and not (in_play or BREACH in hand or BREACH in library or BREACH in gy & back):
            continue
        tutors = tutors_at_hand(hand, gy, catalogue, breach)
        near = play | set(hand) | (gy if breach else frozenset())
        here = near | (gy & back)
        more = 2 if "Cabal Ritual" in hand else 0
        if breach:
            more += len(gy) // 3 * max((v for c, v in TUTORED_MANA.items() if c in here), default=0)
        need_breach = breach and not in_play
        # each cast of a tutor: (its mana, what a mana card it finds would add, the tutor)
        casts = [(c, max(0, max((v for m, v in TUTORED_MANA.items() if m in library and _finds(t, m, library, catalogue)), default=0) - c), t)
                 for t, (c, n) in tutors.items() for _ in range(min(n, 4))]
        for pieces, cost, wants in FINISHES:
            if wants and not breach:
                continue
            if ORACLE in pieces and (trigger or ORACLE in play):
                pieces, cost = pieces[1:], cost - 2
            if STATION in pieces and STATION in play:
                cost = 0
            missing = [c for c in pieces if c not in here] + ([BREACH] if need_breach and BREACH not in here else [])
            finders = {t: [c for c in missing if _finds(t, c, library, catalogue)] for t in tutors if t not in pieces}
            if any(c not in library or not any(c in f for f in finders.values()) for c in missing):
                continue
            pile = any(finders[t] and (knowledge(t).fx == "pile_tutor" or knowledge(t).params.get("kind") == "pile") for t in finders)
            n = max(1, len(missing) - 2) if missing and pile else len(missing)
            # a cast that finds a piece costs its mana, and the mana it could have found instead
            for_pieces = sorted(c + v for c, v, t in casts if finders.get(t))
            if n > len(for_pieces):
                continue
            free = max((m for c in missing if (m := card_cost(c, catalogue).total) <= 4), default=0) \
                if "Beseech the Mirror" in tutors else 0
            returned = [c for c in (*pieces, *((BREACH,) if need_breach else ())) if c in here and c not in (near if c != BREACH else hand)]
            if returned:                                            # one piece comes back for three mana, not for its own cost
                cost += 3 - max(card_cost(c, catalogue).total for c in returned)
            best = min(best, cost + (2 if need_breach else 0) + sum(for_pieces[:n]) - free - more - sum(v for _c, v, _t in casts))
    return best


__all__ = ["actions", "apply", "in_reach", "led_loop", "may_win", "packages", "piles", "resolve_stack", "splits", "station_ready"]
