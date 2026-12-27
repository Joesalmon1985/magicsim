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
with a bare All attack, zero individual declarations) and says so in the rationale; a split that kills every living
opponent is never cut by the budget (it wins the game; tr-r08 c227 row 372).
Attackers are assigned in contiguous runs of the power-sorted pool (the smallest run that is lethal for that
opponent), a heuristic, not an exhaustive search; leftover attackers go as margin at the lowest-life survivor, or,
when every living opponent is a kill, as extra margin over the kills.
"""

from __future__ import annotations

import re
from itertools import accumulate, combinations, permutations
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


def life_to_kill(opp) -> int:
    """The damage that kills ``opp``: the life it has and what its blockers with lifelink gain it as the damage is dealt
    (tr-r11b seen-05 rows 87-196: 17 Squirrels at BlueFarm on 15, two blocked, Tymna's lifelink left it on 2 and it won)."""
    return opp.life + sum(_dmg(b) for b in blockers_of(opp) if b.has("lifelink"))


def shielded(ctx) -> dict[str, str]:
    """Opponents with protection from everything (The One Ring, cast since their last turn): no damage of ours reaches them
    (tr-r11d fresh-12 row 67: 36 Squirrels at such a player did nothing, and the split said it killed everyone)."""
    from .sisay_convert import RING, protected_opponents
    rings = {str(q.id): o.name for o in ctx.view.opponents for q in o.battlefield if q.name == RING}
    # a Ring on the first board this seat sees arrived at a time nobody knows: not counted as fresh
    first = ctx.memory.__dict__.setdefault("csi_first_rings", tuple(sorted(rings)))
    fresh = {name for i, name in rings.items() if i not in first}
    return {name: why for name, why in protected_opponents(ctx).items() if name in fresh}


def _plain(attackers: list) -> bool:
    """Ground attackers any blocker stops."""
    return not any(a.has("flying") or a.has("shadow") or a.has("menace") or a.has("trample") or a.has("can't be blocked") for a in attackers)


def through(attackers: list, blockers: list) -> int:
    """Damage that reaches the player when each blocker stops the biggest attacker it legally can."""
    if _plain(attackers):
        d = sorted((_dmg(a) for a in attackers), reverse=True)        # plain ground attackers: any blocker stops any
        return sum(d[len(blockers):])
    # the defender's blocks, greedily: each blocker in turn (narrowest first: ground before flying/reach, then the
    # toughest) takes the block that saves the most damage: a whole unblocked attacker, the second blocker a menace
    # attacker needs, or its toughness off a trampler (gang blocks included: tr-r08 59fb, two blockers may share one
    # trampler, so a trampler is never counted as stopped by one blocker alone)
    left = {id(a): _dmg(a) for a in attackers}
    blocked: dict[int, int] = {}
    free = sorted(blockers, key=lambda b: (b.has("flying") or b.has("reach"), -int(b.toughness or 0)))
    # blockers that are alike make the same blocks (sixty tokens): the first of each kind stands for them
    kind = {id(b): (int(b.toughness or 0), bool(b.has("flying") or b.has("reach"))) for b in free}      # all _can_block reads
    while free:
        best = None
        seen: set = set()
        for b in free:
            if kind[id(b)] in seen:
                continue
            seen.add(kind[id(b)])
            t = max(0, int(b.toughness or 0))
            for a in attackers:
                if not _can_block(b, a) or left[id(a)] <= 0:
                    continue
                n = blocked.get(id(a), 0)
                if a.has("trample"):
                    need = 2 if a.has("menace") and n == 0 else 1
                    gain = min(t, left[id(a)]) if n or need == 1 else 0
                    if need == 2:
                        others = [o for o in free if o is not b and _can_block(o, a)]
                        if not others:
                            continue
                        o = max(others, key=lambda o: int(o.toughness or 0))
                        gain = min(t + max(0, int(o.toughness or 0)), left[id(a)])
                        cand = (gain / 2.0, b, a, o)
                    else:
                        cand = (float(gain), b, a, None)
                elif n:
                    continue                                  # already stopped
                elif a.has("menace"):
                    others = [o for o in free if o is not b and _can_block(o, a)]
                    if not others:
                        continue
                    cand = (left[id(a)] / 2.0, b, a, others[0])
                else:
                    cand = (float(left[id(a)]), b, a, None)
                if best is None or cand[0] > best[0]:
                    best = cand
        if best is None or best[0] <= 0:
            break
        _g, b, a, o = best
        for x in (b, o):
            if x is None:
                continue
            free.remove(x)
            blocked[id(a)] = blocked.get(id(a), 0) + 1
            if a.has("trample"):
                left[id(a)] = max(0, left[id(a)] - max(0, int(x.toughness or 0)))
        if not a.has("trample"):
            left[id(a)] = 0
    return sum(left.values())


def _window(pool: list, opp) -> list | None:
    """The smallest run of the power-sorted pool that is lethal on ``opp`` after blocks (the smallest attackers
    that work among runs of that size), or None."""
    blockers, life = blockers_of(opp), life_to_kill(opp)
    n_all = len(pool)
    best: tuple[int, int] | None = None
    step = max(1, n_all // START_STEPS)
    dmg = [_dmg(p) for p in pool]
    if n_all and _plain(pool) and all(a >= b for a, b in zip(dmg, dmg[1:])):         # an army of tokens: ``through`` by running totals
        total, k = [0, *accumulate(dmg)], len(blockers)

        def hits(i: int, n: int) -> int:
            return total[i + n] - total[i + min(k, n)]
    else:
        def hits(i: int, n: int) -> int:
            return through(pool[i:i + n], blockers)
    for i in sorted(set(list(range(0, n_all, step)) + [n_all - 1])):
        lo, hi = 1, n_all - i
        if hits(i, hi) < life:
            continue
        while lo < hi:
            mid = (lo + hi) // 2
            if hits(i, mid) >= life:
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


def _spare(pool: list, group: tuple, chosen: dict[str, Any], room: int) -> None:
    """Attackers that no kill needs go where the loss of the biggest one would save the player, as far as ``room`` more declarations allow (F-392, tr-r23
    ia-seen-05 RogThras row 674: one attacker each at two players and more than forty at the third; one bounce saves a player)."""
    alloc, sweep = chosen["alloc"], chosen["sweep"]

    def firm(own: list, o: Any) -> bool:
        return through(sorted(own, key=_dmg, reverse=True)[1:], blockers_of(o)) >= life_to_kill(o)
    used = {p.id for own in alloc.values() for p in own}
    left = [p for p in pool if p.id not in used and not p.has("vigilance")]
    last = next((o for o in group if o.name == sweep), None)
    while last is not None and left and not firm(alloc[sweep], last):        # the sweep takes what is left over: its own share first
        alloc[sweep] = [*alloc[sweep], left.pop(0)]
    for o in sorted((o for o in group if o.name != sweep), key=lambda o: o.life):
        more: list = []
        while len(more) < min(room, len(left)) and not firm([*alloc[o.name], *more], o):
            more.append(left[len(more)])
        if more and firm([*alloc[o.name], *more], o):
            alloc[o.name], left, room = [*alloc[o.name], *more], left[len(more):], room - len(more)
            chosen["counts"][o.name] += len(more)
            chosen["cost"] += len(more)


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
    away = shielded(ctx)
    opps = sorted((o for o in view.opponents if o.alive and o.life > 0 and o.name not in away), key=lambda o: o.life)
    away = sorted(o.name for o in view.opponents if o.alive and o.life > 0 and o.name in away)
    if len(opps) < (1 if away else 2) or len(pool) < 2:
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
    multi = [x for x in plans if len(x["group"]) >= (1 if away else 2)]
    if not multi:
        return None
    top = max(len(x["group"]) for x in multi)
    best_all = min((x for x in multi if len(x["group"]) == top), key=lambda x: sum(o.life for o in x["group"]))
    note = ""
    chosen = best_all
    if best_all["cost"] > budget and len(best_all["group"]) < len(opps):
        # the budget bounds partial kills only: a split that kills every living opponent wins the game and is
        # declared however many individual declarations it takes (tr-r08 g01-c227 row 372: 210 attackers, the
        # three-way kill needed 52, the cap of 40 chose two kills and Sisay survived to win; each chosen opponent
        # gets the fewest lethal attackers, so the cost is bounded by the life totals and blockers, not the army)
        fit = [x for x in plans if x["cost"] <= budget]
        chosen = max(fit, key=lambda x: (len(x["group"]), -sum(o.life for o in x["group"]) )) if fit else None
        if chosen is None:
            return None
        note = (f"; budget: {top} kills need {best_all['cost']} individual declarations (csi_split_budget {budget}), "
                f"so {len(chosen['group'])} kill{'s' if len(chosen['group']) != 1 else ''} with {chosen['cost']}")
    if not ctx.p("csi_goldfish", 0):                    # nobody there bounces or blocks what the count has not seen
        _spare(pool, chosen["group"], chosen, budget - chosen["cost"])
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
    alive_all = len(group) == len(opps) and not away
    parts = []
    for o in sorted(group, key=lambda o: o.life):
        parts.append(f"All attack at {o.name} ({o.life}, needs {counts[o.name]})" if o.name == sweep
                     else f"{counts[o.name]} at {o.name} ({o.life})")
    tail = "kills every living opponent" if alive_all else \
        f"kills {len(group)} of {len(opps) + len(away)} ({', '.join([o.name for o in opps if o.name not in killed] + away)} survives)"
    return {"order": order, "assign": assign, "sweep": sweep, "kills": killed, "all": alive_all, "cost": chosen["cost"],
            "text": f"lethal split: {', '.join(parts)}; {tail} after blocks; {chosen['cost']} individual declarations{note}"}


def _state(ctx) -> dict[str, Any]:
    return ctx.memory.__dict__.setdefault("csi_split", {})


# what an ability on the stack must do to matter to an attack that already kills everyone
_STOPS = re.compile(r"prevent|destroy|exile|\btaps?\b|return|sacrifice|damage|draw|gains? .*life|life total|end the turn|"
                    r"remove|control of|phase|block|gets? -|copy|fog")


def answerable(ctx) -> bool:
    """Whether an opponent's object on the stack could change our lethal attack or kill us, so that priority is worth
    keeping. Never in goldfish mode; else any spell of theirs, or an ability whose text can do so (tr-r11 fresh-02 row 557:
    Selvala's "may draw a card" trigger for our own token switched the hold off, ten spells were cast during combat and
    the last drew from the empty library)."""
    if ctx.p("csi_goldfish", 0):
        return False
    for it in ctx.view.stack or []:
        if str(it.get("owner") or it.get("controller") or "") == ctx.view.me.name:
            continue
        text = str(it.get("ability_text") or "").lower()
        if not text or _STOPS.search(re.sub(r"\bmay draw (a card|cards)", "", text)):
            return True
    return False


_WINS_EMPTY = re.compile(r"would draw a card while your library has no cards in it, (you|instead)")
_DRAWS = re.compile(r"(^|[.,:;>)]\s*|then |you )draws? (a card|an additional card|x cards|half x cards|cards|\w+ cards)|"
                    r"each player draws")


_NUMBER = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
_FIXED = re.compile(r"(may |target (?:player|opponent) )?\bdraws? (a|an|one|two|three|four|five|six|seven|eight|nine|ten)(?: additional)? cards?( for each (\w+) counter on)?")


def sure_draws(text: str, counters: dict | None = None) -> int:
    """How many cards of our own library one use of this rules text takes, as far as it says so: a draw we may decline or aim elsewhere, one of
    several modes and a library filled up first count nothing. 'A card for each burden counter' counts the counter the use itself adds."""
    t = re.sub(r"<[^>]+>", " ", str(text)).lower()
    if re.search(r"into (?:their|your|its owner's) librar|choose (?:one|two|up to)|\bbull\b", t):
        return 0
    n = 0
    for m in _FIXED.finditer(t):
        if not m[1]:
            n += _NUMBER[m[2]] * (int((counters or {}).get(m[4], 0)) + len(re.findall(rf"put an? {m[4]} counter on", t[:m.start()])) if m[3] else 1)
    return n


def _draws_of(ctx, c: dict) -> int:
    """What the offered play draws for sure as it resolves."""
    norm = lambda s: re.sub(r"[^a-z0-9{}]+", " ", re.sub(r"<[^>]+>", " ", str(s)).lower()).strip()
    e = (ctx.catalogue.get(str(c.get("name") or "")) if ctx.catalogue is not None else None) or {}
    if c.get("action") == "activate":
        p = next((p for p in ctx.view.me.battlefield if str(p.id) == str(c.get("id"))), None)
        rules = (p.rules if p is not None and p.rules else e.get("rules")) or []
        offered = [norm(str(a).rstrip(". ")) for a in c.get("playable_abilities") or []]
        got = [sure_draws(str(r).split(":", 1)[-1], p.counters if p is not None else None)
               for r in rules if any(a and norm(r).startswith(a) for a in offered)]
        return min(got) if got and len(got) == len(offered) else 0          # the ability is asked for later: all of them must draw too many
    if c.get("action") != "cast":
        return 0
    rules = [str(r) for r in e.get("rules") or []]
    if set(e.get("types") or []) & {"Instant", "Sorcery"}:
        return sum(sure_draws(r) for r in rules if not re.match(r"\W*(?:cycling|flashback|whenever|at the)", r.lower()))
    return sum(sure_draws(r) for r in rules if re.match(r"when \{this\} enters,", r.lower()))


def empty_library(spec, ctx) -> list[Recommendation]:
    """With no library left, a draw of ours loses the game: a "may draw" is declined, and no spell or ability that draws
    (cycling with it) is chosen. A creature offered outside a main phase without flash is offered for its cycling, whatever
    the action says (tr-r11 fresh-02 row 576: Cloud of Faeries, "cast" in the declare attackers step). Vetoes: the caller
    adds them to its own advice (``evaluate``'s answer at priority replaces everything else).

    With cards left, a spell that draws "X" or "half X" cards is vetoed while our mana could make X more than the library
    holds: X is announced as large as it can be paid (bench r11rog rs03: Wan Shi Tong for X = 352 with one card left, Finale
    of Devastation held).

    A play that draws a fixed number of cards, more than are left, is vetoed as well, and on another player's turn a "may draw" that
    takes the last ones (tr-j1 ia-seen-02 s0 row 2061: The One Ring drew two cards from a library of one)."""
    view = ctx.view
    left = int(view.me.library_size or 0)
    if ctx.kind not in ("priority", "ask") or any(
            _WINS_EMPTY.search(str(r).lower()) for p in view.me.battlefield for r in p.rules or []):
        return []
    if ctx.kind == "ask":
        msg = (ctx.req.message or "").lower()
        if left > 0:
            m = _FIXED.search(msg)
            n = _NUMBER[m[2]] if m and not m[3] and not (m[1] or "").startswith("target") and "pay" not in msg else 0
            return [spec.rec({"choice": "no"}, 1000.0, f"no optional draw of the last {left} cards before our own draw step", csi_level=2)] \
                if n > left or n == left and not view.my_turn else []
        return [spec.rec({"choice": "no"}, 1000.0, "our library is empty: no optional draw", csi_level=2)] \
            if re.search(r"\bdraws? ", msg) and "pay" not in msg else []
    out = []
    if left > 0:
        from .resources import floating
        mana = sum(floating(ctx).values()) + \
            sum(not p.tapped for p in view.me.battlefield)
        for c in ctx.choices:
            if (n := _draws_of(ctx, c)) > left:
                out.append(spec.rec({"choice": choice_key(c)}, -1000.0, f"{c.get('name')} draws {n} cards and {left} are left", csi_level=2))
                continue
            if c.get("action") != "cast" or "{X}" not in str(c.get("mana_cost") or (ctx.catalogue.get(str(c.get("name") or "")) or {}).get(
                    "mana_cost") or "" if ctx.catalogue is not None else ""):
                continue
            rules = " ".join(str(r) for r in ((ctx.catalogue.get(str(c.get("name") or "")) or {}).get("rules") or [])).lower()
            n = mana // 2 if "draw half x cards" in rules else mana if "draw x cards" in rules else 0
            if n >= left:
                out.append(spec.rec({"choice": choice_key(c)}, -1000.0, f"{c.get('name')} could draw more than the {left} cards left",
                                    csi_level=2))
        return out
    main = view.my_turn and view.is_main_phase and not view.stack
    for c in ctx.choices:
        e = (ctx.catalogue.get(str(c.get("name") or "")) if ctx.catalogue is not None else None) or {}
        types = set(e.get("types") or [])
        rules = [re.sub(r"<[^>]+>", " ", str(r)).lower() for r in e.get("rules") or []]
        if any(_WINS_EMPTY.search(r) for r in rules):
            continue
        offered = [str(a).lower() for a in c.get("playable_abilities") or []]
        if c.get("action") == "activate":
            bad = any("cycling" in a or _DRAWS.search(a.split(":", 1)[-1]) for a in offered)
        elif c.get("action") != "cast":
            continue
        elif types & {"Instant", "Sorcery"}:
            bad = any(_DRAWS.search(r) for r in rules)
        else:
            enters = any(re.search(r"when \{this\} enters", r) and _DRAWS.search(r) for r in rules)
            cycled = any(r.strip().startswith("cycling") for r in rules)
            bad = enters or cycled and not main and not any(r.startswith("flash") for r in rules)
        if bad:
            out.append(spec.rec({"choice": choice_key(c)}, -1000.0, f"our library is empty: {c.get('name')} would draw a card",
                                csi_level=2))
    return out


def evaluate(spec, ctx) -> list[Recommendation]:
    out = _evaluate(spec, ctx)
    away = shielded(ctx)                # asked at every decision, so that the protection's end is seen
    if ctx.kind == "attack_target" and ctx.view.my_turn and any(c.get("name") not in away for c in ctx.choices):
        out = list(out) + [spec.rec({"choice": choice_key(c)}, -1000.0, f"{c.get('name')} has protection from everything: no damage",
                                    csi_level=2) for c in ctx.choices
                           if c.get("name") in away and c.get("target_type", "player") == "player"]
    return out


TAPS = re.compile(r"\{t\}: [^|]*?\badd (?:\{|one mana|x mana|that much|an amount|two mana|three mana)")


def sources_home(spec, ctx) -> list[Recommendation]:
    """The plan of this turn has a play to pay for after its attack: creatures that tap for mana stay home (tr-r20 ia-fresh-09 Sisay row
    161: "attack; ... search Gaea's Cradle", and Birds of Paradise, Ignoble Hierarch and Deathrite Shaman attacked for one damage)."""
    view = ctx.view
    if ctx.kind != "attackers" or not view.my_turn or ctx.req.legal.response_type == "boolean" or not ctx.choices:
        return []
    from .sis_ahead import MEM
    mem = ctx.memory.__dict__.get(MEM) or {}
    line = (mem.get("line") or []) if mem.get("turn") == view.turn else []
    end = next((i for i, m in enumerate(line) if m.kind == "turn"), len(line))
    at = next((i for i, m in enumerate(line[:end]) if m.kind == "attack"), None)
    after = next((m for m in line[at + 1:end] if m.kind in ("cast", "search")), None) if at is not None else None
    if after is None:
        return []
    keys = [k for c in ctx.choices if c.get("choice_type") != "special" and (k := str(choice_key(c))) != "all"]
    ours = {str(p.id): p for p in view.me.battlefield}

    def pays(k: str) -> bool:
        p = ours.get(k)
        return p is not None and not p.has("vigilance") and any(TAPS.search(str(r).lower()) for r in p.rules or (p.card or {}).get("rules") or ())
    home = [k for k in keys if pays(k)]
    if not home:
        return []
    go = [k for k in keys if k not in home and int(getattr(ours.get(k), "power", 0) or 0) > 0]
    names = ", ".join(sorted(ours[k].name.split(",")[0] for k in home))
    why = f"{names} stay{'s' if len(home) == 1 else ''} home: {after.kind} {after.name} is paid after the attack"
    return [spec.rec({"attackers": ",".join(go)} if go else {"choice": "no"}, SCORE, why, csi_level=5)] \
        + [spec.rec({"attackers": "all"}, -100.0, why, csi_level=4)]


LAST_DRAWS = 5             # cards left in our library from which the attack counts them as a clock


def last_draws(spec, ctx) -> list[Recommendation]:
    """With a few cards left in our library we lose at the draw after the last one: that many attacks after this one are all there will be, and a
    creature kept home for later has no later. Every attacker with power goes, where that can still kill whoever is alive and the way back does not
    endanger us (tr-v9 ia-fresh-18 s1 rows 332 and 346: Silas Renn stayed home with four and three cards left, and the last opponent lived at 4)."""
    view = ctx.view
    if ctx.kind != "attackers" or not view.my_turn or ctx.p("csi_goldfish", 0) or ctx.req.legal.response_type == "boolean" or not ctx.choices:
        return []
    left = int(view.me.library_size or 0)
    if left > LAST_DRAWS or _state(ctx).get("turn") == view.turn or any(_WINS_EMPTY.search(str(r).lower()) for p in view.me.battlefield for r in p.rules or []):
        return []
    away = shielded(ctx)
    alive = [o for o in view.opponents if o.alive and o.life > 0]
    keys = [str(choice_key(c)) for c in ctx.choices]
    ours = {str(p.id): p for p in view.me.battlefield}
    go = [k for k in keys if k != "all" and (p := ours.get(k)) is not None and not p.has("defender") and _dmg(p) > 0]
    if not go or not alive or any(o.name in away for o in alive) or sum(_dmg(ours[k]) for k in go) * (left + 1) < sum(o.life for o in alive):
        return []
    home = [p for p in view.me.battlefield if p.is_creature and not p.has("can't block") and (str(p.id) not in go and not p.tapped or p.has("vigilance"))]
    back = through(sorted((p for o in alive for p in o.battlefield if p.is_creature and not p.has("defender") and _dmg(p) > 0), key=_dmg, reverse=True), home)
    if 2 * back >= int(view.me.life):
        return []
    whole = "all" in keys and len(go) == len(keys) - 1
    return [spec.rec({"attackers": "all" if whole else ",".join(go)}, SCORE, f"every attacker goes: {left} cards are left to draw, so {left + 1} attacks are all we have", csi_level=5)]


def _evaluate(spec, ctx) -> list[Recommendation]:
    st = _state(ctx)
    view = ctx.view
    if ctx.kind == "priority" and st.get("turn") == view.turn and st.get("all") and view.my_turn and \
            view.step in ("DECLARE_ATTACKERS", "DECLARE_BLOCKERS", "FIRST_COMBAT_DAMAGE") and \
            not answerable(ctx):
        # the attack kills everyone: nothing is cast before its damage (bench rp07: Mox, Rhystic Study and Wan Shi Tong
        # went off during combat and drew us out of the game)
        return [spec.rec({"choice": "no"}, SCORE, "lethal split: the attack kills every opponent: pass until damage", csi_level=2)]
    if ctx.kind == "attackers":
        if ctx.req.legal.response_type == "boolean" or not ctx.choices or not view.my_turn:
            return []
        if st.get("turn") == view.turn:
            # planned this turn: the planned attackers still offered, one by one, then one All attack at the sweep
            # opponent. Followed by what the engine still offers, not by a count of target prompts, and re-issued
            # each prompt so a whole-table kill stays above the engine guard (L5). tp-b10rc1 gate
            # gf-fresh-dup-Kinnan+RogThras (RogThras2, rows 3391-3459): 'All attack at Kinnan2, 36 at RogThras1;
            # kills every living opponent after blocks'; after the first declaration the split went quiet, the
            # engine guard dropped Eternal Witness and Samut from the rest, the general attack adviser declared the
            # other 34 at RogThras1 and then stopped: the count never reached 36, the All attack at Kinnan2 never
            # came, and nobody died
            level = 2 if st.get("all") else 5
            offered = {choice_key(c) for c in ctx.choices}
            rest = [a for a in st.get("order", []) if a in offered and a not in st.get("declared", [])]
            if rest:
                st["pending"] = rest[0]
                return [spec.rec({"attackers": ",".join(rest)}, SCORE,
                                 f"lethal split: the planned attackers, {len(rest)} left", csi_level=level)]
            st["pending"] = None
            if st.get("sweep") and not st.get("swept") and "all" in offered:
                st["swept"] = True
                return [spec.rec({"attackers": "all"}, SCORE, f"lethal split: All attack at {st['sweep']} for the rest",
                                 csi_level=level)]
            return []
        plan = plan_split(ctx, int(spec.p("csi_split_budget", 40)))
        if plan is None:
            return []
        st.clear()
        st.update(turn=view.turn, order=list(plan["order"]), assign=dict(plan["assign"]), asked=0, all=plan["all"],
                  sweep=plan["sweep"], swept=False, declared=[], pending=plan["order"][0] if plan["order"] else None)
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
        pending = st.get("pending")
        if "pending" in st and pending:
            # the attacker the last selection declared (the first planned one still offered)
            want = st["assign"].get(pending)
            st.setdefault("declared", []).append(pending)
            st["pending"] = None
        elif "pending" not in st and st["asked"] < len(order):
            want = st["assign"].get(order[st["asked"]])      # (state from before the pending field)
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


# ---- our combat damage assignment among blockers (GAME_GET_MULTI_AMOUNT) ---------------------------------------------
# tr-r08 ia-seen-single g03-59fb (Kinnan seat, row 751): Finale of Devastation X=49, the lethal split sent one 54/54
# trampling Nyxbloom Ancient at Sisay (13 life); Derevi (2/3) blocked it and the general answer "put everything on the
# first item" assigned all 54 to Derevi, so nothing trampled over, Sisay lived on 13 and Kinnan decked. The rule: each
# blocker is assigned exactly the lethal damage the engine offers as its default (toughness less damage marked;
# deathtouch makes it 1), cheapest kills first; with trample the rest is left unassigned and goes to the player.
DAMAGE_PROMPT = "assign combat damage"
_PT = re.compile(r"P/T:\s*(-?\d+)\s*/\s*(-?\d+)")


def _lethal(item: dict) -> int:
    d = item.get("default")
    if d is not None:
        try:
            return max(0, int(d))
        except (TypeError, ValueError):
            pass
    m = _PT.search(str(item.get("description") or ""))
    return max(1, int(m.group(2))) if m else 1


def damage_amounts(items: list, total_min: int, total_max: int, trample: bool) -> list[int]:
    """Damage per blocker: lethal to as many as the power allows (cheapest first); with trample the rest is left
    unassigned (it tramples through), otherwise it goes on the first blocker that is not already dead."""
    n = len(items)
    out = [0] * n
    left = int(total_max)
    for i in sorted(range(n), key=lambda i: _lethal(items[i])):
        cap = items[i].get("max")
        need = min(_lethal(items[i]), left, int(cap) if cap is not None else left)
        out[i] = need
        left -= need
    if not trample and left > 0 and n:
        out[0] += left               # all of it must be assigned among the blockers
        left = 0
    short = int(total_min or 0) - sum(out)
    if short > 0 and n:
        out[0] += short              # the engine's floor (never expected: its floor is the lethal sum)
    return out


def assign_damage(spec, ctx) -> list[Recommendation]:
    msg = (ctx.req.message or "").lower()
    if ctx.kind != "multi_amount" or not msg.startswith(DAMAGE_PROMPT):
        return []
    legal = ctx.req.legal
    items = list(legal.items or [])
    if not items:
        return []
    trample = "trample" in msg
    total_max = int(legal.total_max or legal.total_min or 0)
    amounts = damage_amounts(items, int(legal.total_min or 0), total_max, trample)
    through_ = total_max - sum(amounts)
    why = (f"combat damage: lethal to each blocker ({', '.join(str(a) for a in amounts)}), "
           + (f"{through_} tramples through to the player" if trample else "the rest on the first blocker"))
    return [spec.rec({"amounts": amounts}, 450.0, why, csi_level=2)]


def our_lethal_attack(view: Any) -> tuple[str, int, int] | None:
    """Before our combat: our untapped creatures able to attack now kill EVERY opponent still alive, so the attack
    wins the game. Lethal across a table means each opponent takes at least its own life from attackers assigned to
    it (an attacker attacks one player and its damage is not split), after that opponent's untapped blockers stop the
    biggest attackers they legally can. The assignment is the lethal split allocation (the same one that
    declares the attack), so the guard and the declaration agree. Killing only some of the opponents is not a win and
    does not hold the turn's plays (pod round 5 review: Sisay's g15 loop would have been held for an attack on
    RogThras with Kinnan at 34; scenario runs selvala-s2/-s3: "16 through against life 15" summed three lives of 5,
    the split killed two and the third survived). (opponents, damage assigned, total life) or None."""
    if not getattr(view, "my_turn", False) or not getattr(view, "precombat", False):
        return None
    return table_lethal(view)


def table_lethal(view: Any, only: set[str] | None = None) -> tuple[str, int, int] | None:
    """The phase-free core of our_lethal_attack: ``only`` (permanent ids) restricts the attackers to the ones the
    declare-attackers prompt offers; None takes every untapped creature able to attack."""
    ready = [p for p in view.me.battlefield if getattr(p, "is_creature", False) and not p.tapped
             and "defender" not in getattr(p, "keywords", set())
             and (not getattr(p, "summoning_sick", False) or "haste" in getattr(p, "keywords", set()))
             and _dmg(p) > 0 and (only is None or str(p.id) in only)]
    alive = [o for o in view.opponents if getattr(o, "alive", True) and int(getattr(o, "life", 0) or 0) > 0]
    if not ready or not alive or len(alive) > MAX_OPPONENTS:
        return None
    ready.sort(key=_dmg, reverse=True)
    alloc = _allocate(ready, tuple(sorted(alive, key=lambda o: o.life)))
    if alloc is None:
        return None
    dmg = sum(_dmg(p) for o in alive for p in alloc[o.name])
    return (", ".join(o.name for o in alive), dmg, sum(int(o.life) for o in alive))
