"""Sisay pilot: runs Joe's Combination A (docs/briefs/cca-001-sisay-design.md, checked in
docs/cedh/sisay-design-check.md) to a Mount Doom win, using the shared combo machinery in combo.py.

Derevi + Emiel + a mana source. Emiel's {3} blinks Derevi; Derevi's enters trigger untaps one permanent. The source
is Bloom Tender (one mana per colour among our permanents) or Gaea's Cradle (one per creature); it nets mana when it
yields more than 3. Each decision reads the board and picks the next action (no fixed script, so the loop survives
the engine asking in a different order):

1. ping: Mount Doom untapped and {1}{B}{R} floating, keeping enough to continue: activate it (1 damage to each
   opponent);
2. fetch: Mount Doom not on the battlefield, Sisay out and WUBRG floating plus a blink to spare: Sisay finds it
   (mana value 0 is always below her power);
3. tap the source for mana;
4. blink Derevi: target Mount Doom with the trigger when it is tapped and the pool covers blink + ping + the next
   blink, otherwise the source.

The loop runs only in our main phase with an empty stack, stops when the opponents are dead, and is bounded by the
shared loop guard (an action cap and a no-progress check on mana floated plus damage dealt).
"""

from __future__ import annotations

from typing import Any

from ..generalist.core import Context, Recommendation, choice_key
from ..generalist.specialists import Specialist
from .combo import (activate_choice, can_tap, colours_among_permanents, finisher_target, intent, loop_guard,
                    opposing_life, perm_named, pool)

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


class SisayEngineSpecialist(Specialist):
    id = "sisay_engine"
    kinds = ("priority",)

    def evaluate(self, ctx: Context) -> list[Recommendation]:
        view = ctx.view
        if not (view.my_turn and view.is_main_phase) or view.stack:
            return []
        derevi, emiel = perm_named(ctx, DEREVI), perm_named(ctx, EMIEL)
        if derevi is None or emiel is None:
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
        ok, guard = loop_guard(ctx, "sisay_engine", total + 10 * dealt, cap=int(ctx.p("sisay_loop_cap", 900)),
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

        # 1. ping
        if doom is not None and not doom.tapped and fp.get("B", 0) >= 1 and fp.get("R", 0) >= 1 and total >= PING \
                and (source_ready or total - PING >= BLINK or max(lives) <= 1):
            mem["pings"] += 1
            r = go(DOOM, intent(DOOM, "damage to each opponent"), f"Mount Doom ping {mem['pings']} "
                   f"(highest opposing life {max(lives)})")
            if r:
                return r
        # 2. fetch Mount Doom with Sisay
        sisay = perm_named(ctx, SISAY)
        if doom is None and sisay is not None and all(fp.get(k, 0) >= 1 for k in "WUBRG") \
                and total >= SISAY_COST + (0 if source_ready else BLINK):
            r = go(SISAY, intent(SISAY, "search your library", targets=[DOOM]), "Sisay finds Mount Doom")
            if r:
                return r
        # 3. tap every productive source that is untapped (the one with the wanted colour first)
        for sname, syield, sfrag, _c in sorted(engine_sources(ctx), key=lambda s: (s[0] != name, -s[1])):
            if can_tap(ctx, perm_named(ctx, sname)):
                r = go(sname, intent(sname, sfrag), f"tap {sname} for {syield}")
                if r:
                    return r
        # 4. blink Derevi
        if total >= BLINK:
            target = DOOM if (doom is not None and doom.tapped and total >= BLINK + PING + BLINK) else name
            return go(EMIEL, intent(EMIEL, "exile another target creature", targets=[DEREVI, target],
                                    answers=TRIGGER_ANSWERS), f"blink Derevi to untap {target} (pool {total})")
        return []
