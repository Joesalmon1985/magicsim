"""Engine pieces do not attack into blockers that kill them (F-087, generalised from Sisay's tp-b7 rule).

The defect (training rounds 4 and 7): the general attack code declares a deck's engine as an attacker for a couple of
points of chip damage; a blocker kills it. Round 4: Sisay (g05-cad7 row 131, g01-b074 rows 148-154). Round 7: Kinnan,
Bonder Prodigy, the deck's mana engine, attacked Sisay "for ~2" on turn 3 and died to a double block (gf g04-a674
Kinnan row 82; also g01-e9ea and g01-e90e), going to the command zone with a recast that costs 2 more.

The rule, shared by every deck: a creature that is an engine or a win-line piece is not declared as an attacker when a
creature of the defender that could block it, untapped, can kill it (deathtouch, or the blockers that may block it
together deal its toughness in damage: a double block counts), unless

  * the attack is lethal for the table (combat.table_lethal over the creatures the prompt offers: an assignment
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

``sent`` (tr-r24 ia-seen-02 row 153, gf-fresh-07 row 34, gf-fresh-09 row 51, ia-fresh-19 row 129): the attack of the general adviser is judged as it
will be declared. The adviser does not know that a player has protection from everything, and it counts a creature that is taken out of its attack as
if the rest had been its choice. Both are planned again here, until nobody goes who can only die or do nothing, and nobody goes at a player whom no
damage reaches. This holds for every creature, not only for the engine pieces, and in the goldfish mode.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..generalist.core import Recommendation, choice_key

ROOT = Path(__file__).resolve().parents[3]
TABLES = (ROOT / "data/cedh/lines.toml", ROOT / "data/csi/rogthras-lines.toml")
SCORE = 400.0
# what an attacker brings besides its damage: its own trigger or an equipment's, or one that another permanent has for whoever attacks
GAINS = re.compile(r"\bwhenever (?:\{this\}|equipped creature|enchanted creature|(?:a|one or more) creatures? you control)[^|,]*(?:attacks?|deals? combat damage)")
ATTACKS = re.compile(r"\bwhenever (?:\{this\} (?:enters or )?attacks|you attack|(?:equipped|enchanted) creature attacks|(?:a|another|one or more)(?: other)? (?:\w+ )?creatures? you control attacks?)|\bmyriad\b|\bexalted\b|"
                     r"\bbattle cry\b|\bmelee\b|\btraining\b|\bannihilator\b")
OWN = re.compile(r"\{this\}|\bmyriad\b|\bbattle cry\b|\bmelee\b|\btraining\b|\bannihilator\b")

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
        if len(blockers) < 1 + piece.has("menace"):
            continue
        if any(q.has("deathtouch") for q in blockers):
            return True
        if sum(max(0, int(q.power or 0)) * (2 if q.has("double strike") else 1) for q in blockers) >= tough:
            return True
    return False


def guard_on(spec: Any, ctx: Context) -> bool:
    """The guard's switch: ``csi_engine_attack_guard_<deck>`` when the config sets it, else ``csi_engine_attack_guard``.
    On for every deck. Goldfish Kinnan had it off since round 7 (runs/tr-r07g-b9rc1 against -noguard: 4 wins with it, 6 without, chip damage feeds its
    Finale); the guard then only kept her home, and she died in double blocks for it (tr-r24 gf-fresh-07 row 34). Now she goes where nobody kills her."""
    deck = str(getattr(getattr(ctx, "cedh", None), "deck", None) or "")
    base = spec.p("csi_engine_attack_guard", 1.0)
    return bool(spec.p(f"csi_engine_attack_guard_{deck}", base) if deck else base)


def _brings(ctx: Any, perm: Any) -> bool:
    """Something happens because this creature attacks, whatever its damage."""
    for q in ctx.view.me.battlefield:
        for r in q.rules or (q.card or {}).get("rules") or ():
            m = ATTACKS.search(re.sub(r"<[^>]+>", "", str(r)).lower())
            if m and (q is perm or not OWN.search(m[0])):
                return True
    return False


def vain(ctx: Any, order: list[str], to: dict[str, str], fight: dict[str, Any]) -> set[str]:
    """The attackers that can only die or do nothing: no power and nothing that happens because they attack, or, as the attack is counted, a death that
    takes no blocker with it and lets no more damage through."""
    from ..generalist.combat import defenders_blockers, predict_blocks
    view, out = ctx.view, set()
    for o in view.opponents:
        group = [i for i in order if to.get(i) == o.name and i in fight and i in view.perms_by_id]
        nothing = {i for i in group if fight[i].damage <= 0 and not _brings(ctx, view.perms_by_id[i])}
        out |= nothing
        group = [i for i in group if i not in nothing]
        walls = defenders_blockers(o, ctx.valuer, view)
        got = predict_blocks([fight[i] for i in group], walls, o.life)
        if got.damage_through >= o.life:
            continue
        for i in got.attackers_lost:
            less = predict_blocks([fight[k] for k in group if k != i], walls, o.life)
            if not _brings(ctx, view.perms_by_id[i]) and less.damage_through >= got.damage_through and less.defender_losses >= got.defender_losses:
                out.add(i)
                break                           # the next one is judged without it
    return out


def _closed(view: Any, names: set[str], n: int) -> Any:
    """The table as the attack adviser should see it: at these players every attacker is stopped and killed."""
    from ..generalist.view import Perm

    def shut(o: Any) -> Any:
        walls = [Perm(f"wall:{o.name}:{k}", "wall", o.name, power=999, toughness=999, is_creature=True, keywords={"defender", "flying", "reach", "first strike"}) for k in range(2 * n)]
        return replace(o, battlefield=[*o.battlefield, *walls])
    return replace(view, opponents=[shut(o) if o.name in names else o for o in view.opponents])


def sent(ctx: Any, fighters: list, mine: dict, params: dict, guarded: set[str], away: set[str]) -> Any:
    """The general adviser's best attack of which nobody has to stay home, or None: no attack. A creature that must not go at one player may go at another."""
    from ..generalist.combat import plan_attack
    from ..generalist.specialists import AttackSpecialist
    fight, brave = {f.id: f for f in fighters}, AttackSpecialist.aggression(None, ctx)

    def best(pool: list, shut: frozenset) -> Any:
        if not pool or all(o.name in shut for o in ctx.view.opponents):
            return None
        got = plan_attack(_closed(ctx.view, set(shut), len(pool)) if shut else ctx.view, pool, ctx.valuer, params, brave, mine)
        if not got.attackers or got.score <= 0.5:
            return None
        to = got.defender_by_attacker
        lost = {i for i in got.attackers if to[i] in shut}          # unblockable: planned at a closed player all the same
        bad = lost | {i for i in guarded if i in got.attackers and can_kill(ctx, ctx.view.perms_by_id[i], to[i])} | vain(ctx, got.attackers, to, fight)
        if not bad:
            return got
        ways = [best([f for f in pool if f.id not in bad], shut)]
        if not lost:
            ways.append(best(pool, shut | {to[i] for i in bad}))
        elif len(lost) == len(pool) == 1:
            foes = sorted((o for o in ctx.view.opponents if o.name not in shut), key=lambda o: o.life)
            got.attackers, got.defender_by_attacker, got.defender = list(lost), dict.fromkeys(lost, foes[0].name), foes[0].name
            got.reason = f"attack {foes[0].name} with 1 for ~{fight[next(iter(lost))].damage}"
            return got
        return max((w for w in ways if w is not None), key=lambda w: w.score, default=None)
    return best(fighters, frozenset(away))


def evaluate(spec: Any, ctx: Context) -> list[Recommendation]:
    from ..generalist.combat import fighter_from, plan_attack
    from ..generalist.specialists import PASS, AttackSpecialist
    from . import combat
    view = ctx.view
    if ctx.kind != "attackers" or not view.my_turn:
        return []
    if ctx.req.legal.response_type == "boolean" or not ctx.choices:
        return []
    names = {p.name for p in view.me.battlefield}
    keys = {choice_key(c) for c in ctx.choices if c.get("choice_type") != "special" and choice_key(c) != "all"}
    pieces = {str(p.id): p for p in view.me.battlefield
              if p.is_creature and str(p.id) in keys and is_piece(p) and not retired(p, names)} if guard_on(spec, ctx) else {}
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
    plan_mem = ctx.memory.attack_plan
    if plan_mem.get("turn") == view.turn and plan_mem.get("order"):
        order = [a for a in plan_mem["order"] if a in keys and a not in plan_mem.get("declared", [])]
        defenders = dict(plan_mem.get("defender_by_attacker") or {})
        lethal_plan, planned = False, True
    else:
        full = plan_attack(view, fighters, ctx.valuer, params, AttackSpecialist.aggression(None, ctx), mine)
        if not full.attackers or full.score <= 0.5:
            return []
        order = list(full.attackers)
        defenders = dict(full.defender_by_attacker)
        lethal_plan, planned = bool(full.lethal), False
    risky = {i for i in pieces if i in order and can_kill(ctx, pieces[i], defenders.get(i))}
    away = set(combat.shielded(ctx))
    foes = {o.name for o in view.opponents}
    fresh = planned and not plan_mem.get("declared") and not plan_mem.get("split") and set(defenders.values()) <= foes      # the general adviser's own, nothing of it declared
    idle = vain(ctx, order, defenders, {f.id: f for f in fighters}) if fresh else set()
    wrong = {i for i in order if defenders.get(i) in away} if fresh else set()
    if not risky | idle | wrong or (lethal_plan and risky <= set(order)) or not wrong and combat.table_lethal(view, keys):
        return []
    whole = {"attackers": "all" if set(order) == keys and len(set(defenders.values())) == 1 and len(keys) > 1 else ",".join(order)}
    if fresh:
        new = sent(ctx, fighters, mine, params, set(pieces), away)
        rest = list(new.attackers) if new is not None else []
        if new is not None:
            ctx.memory.attack_plan = {"turn": view.turn, "order": rest, "declared": [], "defender_by_attacker": dict(new.defender_by_attacker), "primary": new.defender}
        else:
            ctx.memory.attack_plan = {}
            ctx.memory.attack_turns.discard(view.turn)
    else:
        rest = [a for a in order if a not in risky]
    home = [i for i in order if i not in rest]
    out, seen = [], set()
    for a in [whole] + [{"attackers": "all"}] + [{"attackers": i} for i in sorted(home)] if home else []:
        if a["attackers"] not in seen and set(a["attackers"].split(",")) != set(rest) and not (a["attackers"] == "all" and set(rest) == keys):
            seen.add(a["attackers"])
            why = "an engine piece would attack into a blocker that kills it" if risky else "an attacker could only die or do nothing"
            out.append(spec.rec(a, -100.0, f"engine guard: {why}", csi_level=4))
    label = ", ".join(sorted(view.perms_by_id[i].name.split(",")[0] for i in home if i in view.perms_by_id))
    if not rest:
        why = f"engine guard: {label} stays home"
    elif fresh:
        why = f"engine guard: {new.reason}" + (f", without {label}" if label else "") + (f"; {' and '.join(sorted(away))} is protected" if wrong else "")
    else:
        why = f"engine guard: the attack without {label}"
    alt = {"attackers": "all" if fresh and set(rest) == keys and len(keys) > 1 and len(set(new.defender_by_attacker.values())) == 1 else ",".join(rest)} if rest else PASS
    out.append(spec.rec(alt, SCORE, why, csi_level=6 if fresh and rest else 5))      # at 6 the interaction part still says who stays home as a blocker
    return out
