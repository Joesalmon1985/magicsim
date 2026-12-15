"""Sisay pilot: runs Joe's Combination A (docs/briefs/cca-001-sisay-design.md, checked in
docs/cedh/sisay-design-check.md) to a Mount Doom win, using the shared combo machinery in combo.py.

Derevi + Emiel + a mana source. Emiel's {3} blinks Derevi; Derevi's enters trigger untaps one permanent. The source
is Bloom Tender (one mana per colour among our permanents) or Gaea's Cradle (one per creature); it nets mana when it
yields more than 3. Each decision reads the board and picks the next action (no fixed script, so the loop survives
the engine asking in a different order):

1. ping: Mount Doom untapped and {1}{B}{R} floating, keeping enough to continue: activate it (1 damage to each
   opponent);
2. fetch: Mount Doom not on the battlefield, Sisay out and WUBRG from the pool or untapped lands (Derevi untaps the
   lands for missing colours), with a blink to spare: Sisay finds it
   (mana value 0 is always below her power);
3. tap the source for mana;
4. blink Derevi: target Mount Doom with the trigger when it is tapped and the pool covers blink + ping + the next
   blink, otherwise the source.

The loop runs only in our main phase with an empty stack, stops when the opponents are dead, and is bounded by the
shared loop guard (an action cap and a no-progress check on mana floated plus damage dealt).
"""

from __future__ import annotations

import re
from typing import Any

from ..generalist.core import Context, Recommendation, choice_key
from ..generalist.specialists import Specialist
from .combo import (POOL_WORDS, activate_choice, can_tap, colours_among_permanents, finisher_target, intent,
                    loop_guard, opposing_life, perm_named, pool)

DEREVI, EMIEL, DOOM, SISAY = ("Derevi, Empyrial Tactician", "Emiel the Blessed", "Mount Doom",
                              "Sisay, Weatherlight Captain")
BLINK = 3          # Emiel's {3}
PING = 3           # Mount Doom's {1}{B}{R}
SISAY_COST = 5     # {W}{U}{B}{R}{G}
TRIGGER_ANSWERS = {"untap that permanent": "yes", "tap that permanent": "no", "pay {g/w}": "no"}


def engine_sources(ctx: Context) -> list[tuple[str, int, str, set[str]]]:
    """Mana sources the blink loop can untap: (name, mana per tap, ability fragment, colours), net positive only."""
    out = []
    if perm_named(ctx, "Bloom Tender"):
        cols = colours_among_permanents(ctx)
        out.append(("Bloom Tender", len(cols), "for each color", cols))
    if perm_named(ctx, "Gaea's Cradle"):
        out.append(("Gaea's Cradle", sum(1 for p in ctx.view.me.battlefield if p.is_creature), "for each creature",
                    {"G"}))
    return [s for s in out if s[1] > BLINK]


def engine_source(ctx: Context, want: set[str] = frozenset()) -> tuple[str, int, str, set[str]] | None:
    """The source to untap next: one that makes a colour the pool lacks (iteration 02: Gaea's Cradle floated 150
    green and no red, so Mount Doom could not ping), otherwise the most productive."""
    out = engine_sources(ctx)
    if not out:
        return None
    return max(out, key=lambda s: (bool(want & s[3]), s[1]))


def colour_taps(ctx: Context, col: str, *, tapped: bool = False) -> list[tuple[Any, int, int, bool]]:
    """Our permanents other than Mount Doom and the engine sources that make ``col``: (perm, ability index among its
    mana abilities, number of mana abilities, painful), painless first. Untapped and tappable now, or (tapped=True)
    tapped ones that Derevi could untap."""
    out = []
    for p in ctx.view.me.battlefield:
        if p.name in (DOOM, "Gaea's Cradle", "Bloom Tender", DEREVI, EMIEL):
            continue
        if tapped != bool(p.tapped) or (not tapped and not can_tap(ctx, p)):
            continue
        # an ability of the permanent itself: the cost before the colon is symbols (and life) only, so Cryptolith
        # Rite's granted '"{T}: Add one mana..."' is not Rite's own
        lines = [r for r in (p.rules or []) if ":" in r and "{t}" in r.split(":", 1)[0].lower()
                 and "add" in r.split(":", 1)[1].lower()
                 and re.fullmatch(r"\s*(\{[^}]+\}\s*,?\s*|pay \d+ life\s*,?\s*)+", r.split(":", 1)[0].lower())]
        if any(re.match(r"^\s*\{\d+\}", ln) for ln in lines):
            continue        # filters (Signets) need mana in
        for i, ln in enumerate(lines):
            low = ln.lower()
            if "{" + col.lower() + "}" in low.split(":", 1)[1] or "any color" in low:
                if "luck counter" in low and not p.counters.get("luck"):
                    continue        # Gemstone Caverns without its luck counter makes {C}
                if "could produce" in low or "target" in low:
                    continue        # Exotic / Forbidden Orchard: opponents' lands; Deathrite Shaman needs a target
                pain = "damage" in low or "life" in low or any("damage to you" in r.lower() for r in p.rules)
                out.append((p, i, len(lines), pain))
                break
    return sorted(out, key=lambda t: t[3])


def _tap_entry(t: tuple[Any, int, int, bool]) -> str:
    return f"{t[0].id}:{t[1]}" if t[2] > 1 else str(t[0].id)


def colour_sources(ctx: Context, fp: dict[str, int], colours: str, *, painless: bool = False,
                   extra: frozenset[str] = frozenset()) -> tuple[list[str], dict[str, Any], list[str]]:
    """Each of ``colours`` from the pool when floating, else from a different untapped permanent (painless first; a
    painful one only above 12 life, never with ``painless``). Returns (colours paid from the pool, colour -> tap,
    colours no source covers), the taps assigned by a small search so one dual land is not spent on the wrong colour."""
    left = dict(fp)
    from_pool: list[str] = []
    need: list[str] = []
    for col in colours:
        if left.get(col, 0) > 0:
            left[col] -= 1
            from_pool.append(col)
        else:
            need.append(col)
    opts = {}
    for col in need:
        cands = colour_taps(ctx, col) + [t for t in colour_taps(ctx, col, tapped=True) if str(t[0].id) in extra]
        opts[col] = [t for t in cands if not (t[3] and (painless or ctx.view.me.life <= 12))]
    best: dict[str, Any] = {}

    def search(i: int, used: set[str], got: dict[str, Any]) -> None:
        nonlocal best
        if len(got) > len(best):
            best = dict(got)
        if i == len(need) or len(best) == len(need):
            return
        col = need[i]
        for t in opts[col]:
            if str(t[0].id) not in used:
                got[col] = t
                search(i + 1, used | {str(t[0].id)}, got)
                del got[col]
                if len(best) == len(need):
                    return
        search(i + 1, used, got)

    search(0, set(), {})
    return from_pool, best, [c for c in need if c not in best]


def ping_plan(ctx: Context, fp: dict[str, int]) -> tuple[str, int] | None:
    """A mana_plan for Mount Doom's {1}{B}{R}: B and R from the pool when floating, else from untapped permanents
    (painless first); the {1} from the pool. Returns (plan, pool mana spent) or None.

    Gaea's Cradle floats green only: gate runs g1/g2 (Sisay g02, g03, g04) had Doom out with 20-44 green floating
    and no red, Birds of Paradise, Taiga, Bayou and Plateau on the battlefield, and the engine never pinged."""
    left = dict(fp)
    pool_part: list[str] = []
    taps: list[str] = []
    used: set[str] = set()
    for col in ("B", "R"):
        if left.get(col, 0) > 0:
            left[col] -= 1
            pool_part.append(POOL_WORDS[col])
            continue
        t = next((t for t in colour_taps(ctx, col) if str(t[0].id) not in used), None)
        if t is None or (t[3] and ctx.view.me.life <= 12):
            return None
        used.add(str(t[0].id))
        taps.append(_tap_entry(t))
    g = max((k for k in "CWUBRG" if left.get(k, 0) > 0), key=lambda k: (k == "C", left[k]), default=None)
    if g is None:
        return None
    pool_part.insert(0, POOL_WORDS[g])
    return ",".join(pool_part + taps), len(pool_part)


class SisayEngineSpecialist(Specialist):
    id = "sisay_engine"
    kinds = ("priority",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        view = ctx.view
        if not (view.my_turn and view.is_main_phase):
            return []
        derevi, emiel = perm_named(ctx, DEREVI), perm_named(ctx, EMIEL)
        if derevi is None or emiel is None:
            return []
        mem0 = ctx.memory.__dict__.get("sisay_engine", {})
        if view.stack:
            # mid-loop, the blink or Derevi's trigger is resolving: hold the floating mana for the loop
            # (iteration 06, Sisay goldfish g01-e95d: with Emiel's ability on the stack the pool was spent on
            # Marvin copying Sisay's search and Marvin's sacrifice, ending the loop)
            top = view.stack[-1] if isinstance(view.stack, list) else None
            src = str((top or {}).get("source_card") or (top or {}).get("name") or "") if isinstance(top, dict) else ""
            # a priority prompt only: 'Pay {3}Emiel the Blessed' is the blink's own payment, and 'no' there cancels
            # it (iteration 07, Sisay goldfish g01-bb34: the loop stopped at 20 floating mana this way)
            is_priority = (ctx.req.message or "").lower().startswith("play")
            if is_priority and mem0.get("turn") == view.turn and src in (EMIEL, DEREVI):
                return [self.rec({"choice": "no"}, 100.0, f"sisay engine: let {src}'s ability resolve, pool held")]
            return []
        if view.me.life <= int(ctx.p("sisay_engine_life_floor", 8)):
            # Mount Doom's own mana costs 1 life a tap and auto-payment uses it (iteration 05, Sisay goldfish
            # g01-8d21: 33 of her 40 life went to Doom's mana, 27 in one turn of loops that never pinged)
            return []
        lives = opposing_life(ctx)
        if not lives:
            return []
        fp = pool(ctx)
        total = sum(fp.values())
        doom = perm_named(ctx, DOOM)
        want = ({"B", "R"} if doom is not None else set("WUBRG")) - {k for k, v in fp.items() if v > 0}
        src = engine_source(ctx, want)
        if src is None:
            return []
        name, yield_, frag, _cols = src
        source = perm_named(ctx, name)
        mem = ctx.memory.__dict__.setdefault("sisay_engine", {})
        if mem.get("turn") != view.turn:
            mem.clear()
            mem.update(turn=view.turn, life0=sum(lives), pings=0)
        dealt = mem["life0"] - sum(lives)
        # floating mana past a hundred is not progress: g4 (Sisay g02-942a) floated 996 green it could not use and
        # ran 331 blinks a turn until the game's decision cap
        useful = min(total, int(ctx.p("sisay_pool_progress_cap", 100)))
        ok, guard = loop_guard(ctx, "sisay_engine", useful + 10 * dealt, cap=int(ctx.p("sisay_loop_cap", 900)),
                               patience=int(ctx.p("sisay_loop_patience", 12)))
        if not ok:
            return []
        state = {"line": "derevi_emiel_" + ("bloomtender" if name == "Bloom Tender" else "cradle"), "source": name,
                 "yield": yield_, "pool": total, "doom": "absent" if doom is None else ("tapped" if doom.tapped else "ready"),
                 "pings_needed": finisher_target(ctx), "actions": guard["actions"]}
        source_ready = can_tap(ctx, source)

        def go(choice_name: str, it: dict[str, Any], why: str) -> list[Recommendation]:
            c = activate_choice(ctx, choice_name)
            if c is None:
                return []
            return [self.rec({"choice": choice_key(c)}, 120.0, f"{state['line']}: {why}", line=state["line"],
                             combo_intent=it, engine=state)]

        # 1. ping: {1}{B}{R}, the colours from the pool or from untapped permanents (ping_plan)
        pp = ping_plan(ctx, fp) if doom is not None and not doom.tapped else None
        if pp is not None and (source_ready or total - pp[1] >= BLINK or max(lives) <= 1):
            c = activate_choice(ctx, DOOM)
            if c is not None:
                mem["pings"] += 1
                # no mana_plan: with one, the bridge answers Doom's 'choose ability' prompt with its first ability,
                # '{T}, Pay 1 life: Add {B}' (gate run g4: 52 activations, no damage). ping_plan only checks that
                # {B}{R} can be paid; the payment is auto-tapped
                return [self.rec({"choice": choice_key(c)}, 120.0,
                                 f"{state['line']}: Mount Doom ping {mem['pings']} (highest opposing life {max(lives)})",
                                 line=state["line"], engine=state,
                                 combo_intent=intent(DOOM, "damage to each opponent"))]
        # 2. fetch Mount Doom with Sisay
        # each colour from the pool or an untapped permanent (fetch_plan): gate run g4 (Sisay g02-942a, rounds 8-9)
        # floated 996 green and a white with Plateau untapped and Tundra and Forbidden Orchard for Derevi to untap,
        # and never fetched Doom: the fetch read the colours from the pool only
        sisay = perm_named(ctx, SISAY)
        sp = fetch_plan(ctx, fp) if doom is None and sisay is not None and not sisay.tapped else None
        if sp is not None and (source_ready or total - sp[1] >= BLINK):
            c = activate_choice(ctx, SISAY)
            if c is not None:
                return [self.rec({"choice": choice_key(c), "mana_plan": sp[0]}, 120.0,
                                 f"{state['line']}: Sisay finds Mount Doom", line=state["line"], engine=state,
                                 combo_intent=intent(SISAY, "search your library", targets=[DOOM]))]
        # 3. tap every productive source that is untapped (the one with the wanted colour first)
        for sname, syield, sfrag, _c in sorted(engine_sources(ctx), key=lambda s: (s[0] != name, -s[1])):
            if can_tap(ctx, perm_named(ctx, sname)):
                r = go(sname, intent(sname, sfrag), f"tap {sname} for {syield}")
                if r:
                    return r
        # 3b. a land source (Gaea's Cradle) is never offered as a choice at priority: the first blink taps it to pay
        # Emiel's {3} (mana_plan), the rest floats, and Derevi untaps it. Gate run g2 (Sisay g02-215b, rounds 8-11):
        # Derevi, Emiel, Cradle with ten creatures and Mount Doom all untapped, an empty pool, and the loop never
        # started
        def untap_target(after: int) -> str:
            """What Derevi untaps, with ``after`` floating once the blink is paid (the source tapped)."""
            # B and R each from the pool or a different untapped permanent (one Cryptolith Rite creature is one)
            colours: dict[str, bool] = {}
            used: set[str] = set()
            for k in "BR":
                if fp.get(k, 0) > 0:
                    colours[k] = True
                    continue
                # painless only: a painful source is used by ping_plan when nothing else makes the colour, but the
                # loop untaps a painless one rather than plan on 3 damage a ping (Tarnished Citadel, g1 g05)
                t = next((t for t in colour_taps(ctx, k) if str(t[0].id) not in used and not t[3]), None)
                colours[k] = t is not None
                if t is not None:
                    used.add(str(t[0].id))
            # untap Mount Doom only when it can ping: {1}{B}{R} obtainable (iteration 05: Doom untapped with a
            # green-only pool from Gaea's Cradle could never ping, and was tapped again for Emiel's {3})
            if doom is not None and doom.tapped and all(colours.values()) and after >= 1 + BLINK:
                return DOOM
            if doom is None and sisay is not None and after >= 2 * BLINK:
                # no Doom yet: untap a land that makes a colour Sisay's fetch still lacks
                _p, _t, lack = colour_sources(ctx, fp, "WUBRG", painless=True)
                if lack:
                    # the tapped land whose untap covers one more colour (an any-colour land may be needed for B
                    # while the assignment gave it U)
                    for t in sorted({str(t[0].id): t for k in "WUBRG" for t in colour_taps(ctx, k, tapped=True)
                                     if not t[3]}.values(), key=lambda t: t[2]):
                        if len(colour_sources(ctx, fp, "WUBRG", painless=True,
                                              extra=frozenset({str(t[0].id)}))[2]) < len(lack):
                            return t[0].name
            # a missing colour: untap a tapped permanent that makes it, with a blink to spare
            missing = [k for k, ok in colours.items() if not ok]
            if doom is not None and missing and after >= 2 * BLINK:
                t = next((t for t in colour_taps(ctx, missing[0], tapped=True) if not t[3]), None)
                if t is not None:
                    return t[0].name
            return name

        # 3b. a land source (Gaea's Cradle) is never offered as a choice at priority: the blink taps it to pay
        # Emiel's {3} (mana_plan), the rest floats. Gate run g2 (Sisay g02-215b, rounds 8-11): Derevi, Emiel,
        # Cradle with ten creatures and Mount Doom all untapped, an empty pool, and the loop never started
        if source_ready and activate_choice(ctx, name) is None and yield_ >= BLINK:
            c = activate_choice(ctx, EMIEL)
            if c is not None:
                target = untap_target(total + yield_ - BLINK)
                return [self.rec({"choice": choice_key(c), "mana_plan": str(source.id)}, 120.0,
                                 f"{state['line']}: blink Derevi paid by tapping {name} for {yield_}, "
                                 f"untap {target} (pool {total})", line=state["line"], engine=state,
                                 combo_intent=intent(EMIEL, "exile another target creature", targets=[DEREVI, target],
                                                     answers=TRIGGER_ANSWERS))]
        # 4. blink Derevi from the pool
        if total >= BLINK:
            target = untap_target(total - BLINK)
            return go(EMIEL, intent(EMIEL, "exile another target creature", targets=[DEREVI, target],
                                    answers=TRIGGER_ANSWERS), f"blink Derevi to untap {target} (pool {total})")
        return []


def fetch_plan(ctx: Context, fp: dict[str, int]) -> tuple[str, int] | None:
    """A mana_plan for Sisay's {W}{U}{B}{R}{G}: each colour from the pool or a different untapped permanent.
    Returns (plan, pool mana spent) or None."""
    from_pool, taps, missing = colour_sources(ctx, fp, "WUBRG")
    if missing:
        return None
    return ",".join([POOL_WORDS[c] for c in from_pool] + [_tap_entry(t) for t in taps.values()]), len(from_pool)


# ---- what Sisay fetches: her power and tiers (docs/briefs/cca-001-sisay-design.md, sections 3 and 7) ----------------

LOW_VALUE_FETCHES = {"Deadpool, Trading Card", "Ertai Resurrected"}
SISAY_SEARCH = "legendary permanent card with mana value less than"


def card_colours(ctx: Context, name: str) -> set[str]:
    """A card's colours (from its mana cost; lands and colourless artifacts have none)."""
    import re
    e = ctx.catalogue.get(name) or {}
    return set(re.findall(r"[WUBRG]", e.get("mana_cost") or ""))


def legendary_colours(ctx: Context) -> set[str]:
    """Colours among our legendary permanents other than Sisay (what her +1/+1s count)."""
    out: set[str] = set()
    for p in ctx.view.me.battlefield:
        e = p.card or ctx.catalogue.get(p.name) or {}
        if p.name != SISAY and "Legendary" in (e.get("supertypes") or []):
            out |= card_colours(ctx, p.name)
    return out


def sisay_power(ctx: Context) -> int:
    perm = perm_named(ctx, SISAY)
    try:
        if perm is not None and perm.power is not None:
            return int(perm.power)
    except (TypeError, ValueError):
        pass
    return 2 + len(legendary_colours(ctx))


def engine_live(ctx: Context) -> bool:
    """Derevi and Emiel on the battlefield with a source the blink loop nets mana from."""
    return (perm_named(ctx, DEREVI) is not None and perm_named(ctx, EMIEL) is not None
            and bool(engine_sources(ctx)))


def sisay_pick(ctx: Context, name: str, score: float, why: str) -> tuple[float, str]:
    """Re-rank one candidate of Sisay's search. Above everything once the engine runs: Mount Doom, its finisher.
    A completed line keeps its score. A legendary adding colours raises her power and unlocks the next tier
    (Lotho: W and B, 2/2 to 4/4). Colourless picks add no power and are kept for when nothing else helps, unless
    they serve the plan (Gaea's Cradle with creatures out). Deadpool and Ertai are not worth an activation."""
    live = engine_live(ctx)
    if name == DOOM and live:
        return 45.0, "Mount Doom: the engine is running, fetch the finisher"
    if why.startswith("completes"):
        return score, why
    if name in LOW_VALUE_FETCHES:
        return min(score, 1.0), f"{name}: not worth a Sisay activation"
    new = card_colours(ctx, name) - legendary_colours(ctx)
    if new:
        power = sisay_power(ctx) + len(new)
        value = 14.0 + 4.0 * len(new)
        if score >= 25.0:
            return score + len(new), f"{why}; raises Sisay to {power}"
        return value, f"raises Sisay to {power} (adds {''.join(sorted(new))})"
    if not card_colours(ctx, name):
        if name == "Gaea's Cradle" and len(ctx.view.me.creatures) >= 3:
            return max(score, 16.0), f"Gaea's Cradle with {len(ctx.view.me.creatures)} creatures"
        if name in (DOOM, "Gaea's Cradle"):
            return min(score, 10.0), f"{name}: the engine is not assembled yet"
        return min(score, 2.0), f"{name}: colourless, adds no power"
    return score, why


def sisay_best_fetch(ctx: Context, st: Any) -> tuple[str | None, float]:
    """The best card Sisay could find now (deck legendaries seen nowhere, mana value below her power)."""
    power = sisay_power(ctx)
    want = set()
    for s in st.statuses:
        want |= set(s.missing)
    best, best_score = None, 0.0
    for name in sorted(st.zones.library_assumed):
        e = ctx.catalogue.get(name) or {}
        if "Legendary" not in (e.get("supertypes") or []) or int(e.get("mana_value") or 0) >= power:
            continue
        if not any(t in (e.get("types") or []) for t in ("Creature", "Artifact", "Enchantment", "Land",
                                                         "Planeswalker", "Battle")):
            continue
        base, why = (25.0, "combination piece") if name in want else (5.0, "other")
        score, _ = sisay_pick(ctx, name, base, why)
        if score > best_score:
            best, best_score = name, score
    return best, best_score
