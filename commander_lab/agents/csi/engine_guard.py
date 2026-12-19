"""Engine pieces do not attack into blockers that kill them (F-087, generalised from Sisay's tp-b7 rule).

The defect (training rounds 4 and 7): the general attack code declares a deck's engine as an attacker for a couple of
points of chip damage; a blocker kills it. Round 4: Sisay (g05-cad7 row 131, g01-b074 rows 148-154). Round 7: Kinnan,
Bonder Prodigy, the deck's mana engine, attacked Sisay "for ~2" on turn 3 and died to a double block (gf g04-a674
Kinnan row 82; also g01-e9ea and g01-e90e), going to the command zone with a recast that costs 2 more.

The rule, shared by every deck: a creature that is an engine or a win-line piece is not declared as an attacker when a
creature of the defender that could block it, untapped, can kill it (deathtouch, or the blockers that may block it
together deal its toughness in damage: a double block counts), unless

  * the attack is lethal for the table (strategy.table_lethal over the creatures the prompt offers: an assignment
    that kills every living opponent after blocks), or
  * the piece has indestructible, or no opponent's blocker can block it (flying, shadow, can't be blocked), or
  * the deck's own plan has retired the piece as an engine (``retired``: Sisay once Mount Doom and the Derevi/Emiel
    loop are all out).

The pieces: (1) our commander(s) on the battlefield (their abilities are the deck's engine: Kinnan, Sisay, Thrasios,
Tymna, Kraum, Rograkh), read from the seat-visible ``is_commander`` flag; (2) every card named in a line table, the
frozen data/cedh/lines.toml (Kinnan, Nyxbloom, Derevi, Emiel, Selvala, Tyvar, Marvin, Ioreth, Eternal Witness, Oboro,
The Unbeatable Squirrel Girl, ...) and data/csi/rogthras-lines.toml; (3) Sisay's loop pieces Bloom Tender and Selvala
(already in the tables). Only creatures matter; a non-creature name never appears among the attack choices.

Mechanics: the reference attack plan is recomputed (generalist plan_attack, as AttackSpecialist does); declarations
that include a guarded piece are vetoed (level 4) and the same attack without it is recommended (level 5), or no
attack when the piece was the only attacker. Blockers are visible, so this is seat-visible only. Training round 4
gf g05-cad7 row 131, g01-d714 row 110, g01-b074 rows 148-154; round 7 gf g04-a674 row 82.
"""

from __future__ import annotations

import tomllib
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..generalist.core import Recommendation, choice_key

ROOT = Path(__file__).resolve().parents[3]
TABLES = (ROOT / "data/cedh/lines.toml", ROOT / "data/csi/rogthras-lines.toml")
SCORE = 400.0

# Sisay's loop: once Mount Doom and these are out, Sisay is no longer the plan's engine
SISAY, DOOM, LOOP = "Sisay, Weatherlight Captain", "Mount Doom", ("Derevi, Empyrial Tactician", "Emiel the Blessed")


@lru_cache(maxsize=1)
def line_pieces() -> frozenset[str]:
    """Every card named by a line table's ``pieces`` (the deck's combo and win-line pieces)."""
    names: set[str] = set()
    for path in TABLES:
        try:
            raw = tomllib.loads(path.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError):
            continue
        for line in raw.get("lines", []):
            names.update(str(n) for n in line.get("pieces", []))
    return frozenset(names)


def is_piece(perm: Any) -> bool:
    return bool(getattr(perm, "is_commander", False)) or perm.name in line_pieces()


def retired(perm: Any, names: set[str]) -> bool:
    """The deck's plan no longer needs ``perm`` as an engine."""
    return perm.name == SISAY and set(LOOP) <= names and DOOM in names


def can_kill(ctx: Any, piece: Any, defender: str | None) -> bool:
    """An untapped creature of the defender (every opponent when unknown) that may block ``piece`` kills it:
    deathtouch, or the blockers together deal at least its toughness."""
    from .combat import _can_block
    if piece.has("indestructible"):
        return False
    try:
        tough = int(piece.toughness)
    except (TypeError, ValueError):
        return True
    for o in ctx.view.opponents:
        if defender and o.name != defender:
            continue
        blockers = [q for q in o.creatures if not q.tapped and not q.has("can't block") and _can_block(q, piece)]
        if any(q.has("deathtouch") for q in blockers):
            return True
        if sum(max(0, int(q.power or 0)) * (2 if q.has("double strike") else 1) for q in blockers) >= tough:
            return True
    return False


def guard_on(spec: Any, ctx: Context) -> bool:
    """The guard's switch: ``csi_engine_attack_guard_<deck>`` when the config sets it, else ``csi_engine_attack_guard``.
    Per deck because the goldfish gate for round 7 measured opposite effects (runs/tr-r07g-b9rc1 against
    runs/tr-r07g-b9rc1-noguard, same 24 deals): Kinnan 4 wins with the guard, 6 without (chip damage feeds its Finale
    kill); Sisay 4 with, 2 without. The goldfish config switches it off for Kinnan only."""
    deck = str(getattr(getattr(ctx, "cedh", None), "deck", None) or "")
    base = spec.p("csi_engine_attack_guard", 1.0)
    return bool(spec.p(f"csi_engine_attack_guard_{deck}", base) if deck else base)


def evaluate(spec: Any, ctx: Context) -> list[Recommendation]:
    from ..generalist.combat import fighter_from, plan_attack
    from ..generalist.specialists import PASS, AttackSpecialist
    from . import strategy
    view = ctx.view
    if ctx.kind != "attackers" or not view.my_turn or not guard_on(spec, ctx):
        return []
    if ctx.req.legal.response_type == "boolean" or not ctx.choices:
        return []
    names = {p.name for p in view.me.battlefield}
    keys = {choice_key(c) for c in ctx.choices if c.get("choice_type") != "special" and choice_key(c) != "all"}
    pieces = {str(p.id): p for p in view.me.battlefield
              if p.is_creature and str(p.id) in keys and is_piece(p) and not retired(p, names)}
    if not pieces:
        return []
    params = dict(ctx.config.params)
    params.update(ctx.profile.params)
    mine = {p.id: fighter_from(p, {}, ctx.valuer, view) for p in view.me.creatures}
    fighters = []
    for c in ctx.choices:
        k = choice_key(c)
        if c.get("choice_type") == "special" or k == "all":
            continue
        perm = view.perms_by_id.get(k)
        if perm is not None and perm.has("defender"):
            continue
        fighters.append(fighter_from(perm, c, ctx.valuer, view))
    full = plan_attack(view, fighters, ctx.valuer, params, AttackSpecialist.aggression(None, ctx), mine)
    plan_mem = ctx.memory.attack_plan
    if plan_mem.get("turn") == view.turn and plan_mem.get("order"):
        order = [a for a in plan_mem["order"] if a in keys and a not in plan_mem.get("declared", [])]
        defenders = dict(plan_mem.get("defender_by_attacker") or {})
        lethal_plan, planned = False, True
    else:
        if not full.attackers or full.score <= 0.5:
            return []
        order = list(full.attackers)
        defenders = dict(full.defender_by_attacker)
        lethal_plan, planned = bool(full.lethal), False
    risky = {i for i in pieces if i in order and can_kill(ctx, pieces[i], defenders.get(i))}
    if not risky or (lethal_plan and risky <= set(full.attackers)) or strategy.table_lethal(view, keys):
        return []
    allx = not planned and set(order) == keys and len(set(defenders.values())) == 1 and len(keys) > 1
    ref = [{"attackers": "all" if allx else ",".join(order)}]
    out, seen = [], set()
    for a in ref + [{"attackers": "all"}] + [{"attackers": i} for i in sorted(risky)]:
        if a["attackers"] not in seen:
            seen.add(a["attackers"])
            out.append(spec.rec(a, -100.0, "engine guard: an engine piece would attack into a blocker that kills it",
                                csi_level=4))
    rest = [a for a in order if a not in risky]
    label = ", ".join(sorted(pieces[i].name.split(",")[0] for i in risky))
    alt = {"attackers": ",".join(rest)} if rest else PASS
    out.append(spec.rec(alt, SCORE, f"engine guard: the attack without {label}" if rest else f"engine guard: {label} stays home",
                        csi_level=5))
    return out

