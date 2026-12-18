"""RogThras goal-directed lines: a line table, a turn simulation, a loop executor and a development planner for
Rograkh, Son of Rohgahh + Thrasios, Triton Hero (training round 2 review: F-008, F-037, F-068, F-073, F-079).

RogThras runs csi-001-basic: the frozen reference pilot with the shared CSI guards and no card model. Reviewers
saw its engines assembled and never run (Eternal Witness + Snap + Gaea's Cradle; Oboro Breezecaller + Talon Gates
of Madara + Gaea's Cradle; The Unbeatable Squirrel Girl with Enduring Vitality and Shang-Chi) and its tutors cast
for other things or not at all. This module works backwards from the deck's wins (data/csi/rogthras-lines.toml,
docs/cedh/training/ROGTHRAS-LINES.md):

* engines: ``witness_snap_cradle`` (N - 4 green an iteration), ``oboro_talon_cradle`` (N - 5, N - 4 with Training
  Grounds or Biomancer's Familiar), ``squirrel_vitality_shangchi`` (S - 4 an activation, S doubles);
* finishers: Finale of Devastation with X >= 10 (+X/+X and haste), Samut, Hazoret's Champion (haste) with Squirrel
  Girl's army, and the Thrasios dig (unbounded mana into draws: honest about not being a verified win).

Each own main-phase decision with an empty stack the board is re-read and ``simulate`` decides what the turn can
reach with the interactions left (the bridge's per-turn cap): "win" (a finisher is reachable with exact arithmetic),
"dig" (an unbounded engine and Thrasios, a finisher still in the library) or "none" (with the reason). The executor
then takes the first step of that plan, answers its own prompts (Snap's target and untaps, Witness's return, Oboro's
target and returned land, Talon's phasing target, Squirrel Girl's ability, colour prompts, Finale's X and target,
Thrasios's scry) and records an abandonment reason when a step cannot be made. Without a plan, the development
planner picks the line closest to completion from seat-visible state and biases the turn's mana towards it: the
missing piece if castable, otherwise the tutor that finds it (and that piece at the tutor's prompt), with X-cost
tutors announced at the piece's mana value and paid by an explicit plan that never uses Shang-Chi's restricted mana
(tr-r02 g01-ca4a and g01-93e0: the rollbacks came from that mana), retried once if the engine rolls the cast back.

Seat-visible information only: our zones, the decklist minus seen cards for the library (never its order),
opponents' boards and life. Deterministic; no hindsight rules.
"""

from __future__ import annotations

import math
import re
import tomllib
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..generalist.core import Context, Recommendation, choice_key

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data/csi/rogthras-lines.toml"

WITNESS, SNAP, CRADLE = "Eternal Witness", "Snap", "Gaea's Cradle"
OBORO, TALON = "Oboro Breezecaller", "Talon Gates of Madara"
GIRL, VITALITY, RITE = "The Unbeatable Squirrel Girl", "Enduring Vitality", "Cryptolith Rite"
SHANGCHI, SAMUT, EARTHCRAFT = "Shang-Chi, Master of Kung Fu", "Samut, Hazoret's Champion", "Earthcraft"
THRASIOS, ROGRAKH, FINALE = "Thrasios, Triton Hero", "Rograkh, Son of Rohgahh", "Finale of Devastation"
CHORD, GSZ, RHYTHM, INVASION = "Chord of Calling", "Green Sun's Zenith", "Nature's Rhythm", "Invasion of Ikoria"
CROP, SCRYING, GAMBLE, SPELLSEEKER = "Crop Rotation", "Sylvan Scrying", "Gamble", "Spellseeker"
SPEAKER, PIA, NANTUKO, CHATTERSTORM = "Formidable Speaker", "Pia, Aether Ascetic", "Springheart Nantuko", "Chatterstorm"
REDUCERS = ("Training Grounds", "Biomancer's Familiar")
BLUE_LANDS = ("Island", "Tropical Island", "Volcanic Island", "Breeding Pool", "Command Tower", "City of Brass",
              "Minamo, School at Water's Edge", "Otawara, Soaring City")
X_TUTORS = (FINALE, CHORD, GSZ, RHYTHM, INVASION)
MEM = "rog_lines"
SCORE = 420.0
DIG_RESERVE = 5             # Thrasios stops this many cards above an empty library
# decisions each step costs at the bridge (estimates from the records: a cast with its target and pass 3-4, a
# trigger with its yes/no and target 3; Sisay's measured blink 11, ping 5)
COST = {"snap": 5, "witness": 5, "oboro": 5, "talon": 4, "squirrel": 4, "thrasios": 4, "finale": 6, "cast": 3,
        "attack": 8}
POOL_WORDS = {"W": "WHITE", "U": "BLUE", "B": "BLACK", "R": "RED", "G": "GREEN", "C": "COLORLESS"}
COLOUR_WORDS = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}


# ---- the line table ---------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Line:
    id: str
    kind: str
    pieces: tuple[str, ...]
    roles: dict
    zones: dict
    alternatives: dict
    net: str
    cost: int
    needs: str
    steps: tuple[str, ...]
    finishers: tuple[str, ...]
    priority: int

    def slot_cards(self, piece: str) -> tuple[str, ...]:
        """The cards that fill ``piece``'s slot (the piece itself, or its alternatives)."""
        alts = tuple(self.alternatives.get(piece, ()))
        return alts if piece in ("blue land", "basic land") else (piece,) + alts


@dataclass(frozen=True)
class Tutor:
    name: str
    cost: str
    x: bool
    kind: str
    finds: str
    extra: str = ""


@lru_cache(maxsize=1)
def table() -> tuple[dict[str, Line], dict[str, Tutor]]:
    raw = tomllib.loads(DATA.read_text(encoding="utf-8"))
    lines = {}
    for d in raw.get("lines", []):
        lines[d["id"]] = Line(d["id"], d["kind"], tuple(d["pieces"]), dict(d.get("roles", {})), dict(d.get("zones", {})),
                              dict(d.get("alternatives", {})), d.get("net", ""), int(d.get("cost", 0)),
                              d.get("needs", ""), tuple(d.get("steps", [])), tuple(d.get("finishers", [])),
                              int(d.get("priority", 0)))
    tutors = {n: Tutor(n, t["cost"], bool(t.get("x", 0)), t["kind"], t["finds"], t.get("extra", ""))
              for n, t in raw.get("tutors", {}).items()}
    return lines, tutors


def tutor_finds(tutor: Tutor, card: str, catalogue: Any) -> bool:
    """``tutor`` can find ``card`` (by the card's types, colour and creature types in the catalogue)."""
    e = (catalogue.get(card) if catalogue is not None else None) or {}
    types = set(e.get("types") or [])
    subtypes = set(e.get("subtypes") or [])
    cost = str(e.get("mana_cost") or "")
    f = tutor.finds
    if f == "any":
        return True
    if f == "land":
        return "Land" in types
    if f == "enchantment":
        return "Enchantment" in types
    if f == "instant_sorcery_2":
        return bool(types & {"Instant", "Sorcery"}) and int(e.get("mana_value") or 0) <= 2
    if "Creature" not in types:
        return False
    if f == "green_creature":
        return "G" in cost or card == "Dryad Arbor"
    if f == "nonhuman_creature":
        return "Human" not in subtypes
    return True


# ---- reading the board ------------------------------------------------------------------------------------------------

@dataclass
class Board:
    bf: dict[str, list]                     # name -> our permanents
    hand: dict[str, str]                    # name -> id
    gy: set[str]
    command: set[str]
    library: set[str]
    library_size: int
    creatures: int
    squirrels: int
    pool: Counter
    taps: dict[str, list]                   # untapped usable source id -> its mana abilities (competitive.mana._Tap)
    perms: dict[str, Any]                   # our permanent id -> Perm
    lives: list[int]
    blockers: list[int]                     # per living opponent: untapped creatures that can block
    land_drop: bool
    haste_all: bool                         # Samut, Hazoret's Champion: creatures have haste
    ability_haste: bool                     # Shang-Chi (or haste): creatures' abilities as though they had haste
    budget: int
    choices: list[dict[str, Any]]
    catalogue: Any = None
    tax: dict = field(default_factory=dict)

    def has(self, name: str) -> bool:
        return name in self.bf

    def perm(self, name: str):
        return (self.bf.get(name) or [None])[0]

    def choice(self, name: str, action: str | None = None) -> dict[str, Any] | None:
        for c in self.choices:
            if str(c.get("name") or "") == name and (action is None or c.get("action") == action):
                return c
        return None

    def castable(self, name: str) -> dict[str, Any] | None:
        """The engine's own offer to cast ``name`` (a hand cast, or a commander's 'Cast X' activation)."""
        c = self.choice(name, "cast")
        if c is not None:
            return c
        for c in self.choices:
            if str(c.get("name") or "") == name and c.get("action") == "activate" and any(
                    str(a).lower().startswith("cast ") for a in c.get("playable_abilities") or []):
                return c
        return None

    def mana_total(self, *, creature_ability: bool = False, legendary: bool = False, exclude: set[str] = frozenset()) -> int:
        n = sum(self.pool.values())
        for sid, opts in self.taps.items():
            if sid in exclude:
                continue
            n += max((len(_usable(t.units, creature_ability, legendary)) for t in opts), default=0)
        return n


def _usable(units, creature_ability: bool, legendary: bool) -> list:
    return [u for u in units if not u.restricted or (u.restricted == "creature_ability" and creature_ability)
            or (u.restricted == "legendary" and legendary)]


def _pool(ctx: Context) -> Counter:
    for pl in (ctx.req.observation or {}).get("board") or []:
        if isinstance(pl, dict) and pl.get("is_you"):
            return Counter({k: int(v) for k, v in (pl.get("mana_pool") or {}).items()
                            if isinstance(v, (int, float)) and v and k in POOL_WORDS})
    return Counter()


def _budget_left(ctx: Context) -> tuple[int, dict[str, Any]]:
    """Interactions left this turn under the bridge's cap (sisay_convert's count: the seat's decision counter since
    our turn began, else this module's own count)."""
    mem = ctx.memory.__dict__.setdefault(MEM, {})
    key = [ctx.view.turn, str(ctx.req.active_player or "")]
    if mem.get("key") != key:
        keep = {k: mem[k] for k in ("scan", "cmd_times") if k in mem}
        mem.clear()
        mem.update(keep, key=key, seq0=int(getattr(ctx.req, "seq", 0) or 0), n=0, steps=0, log=[])
    mem["n"] += 1
    used = max(mem["n"], int(getattr(ctx.req, "seq", 0) or 0) - mem["seq0"] + 1)
    return int(ctx.p("rog_lines_budget", ctx.p("sisay_convert_budget", 496))) - used, mem


def fix_taps(view, taps: dict[str, list]) -> dict[str, list]:
    """competitive.mana._taps as the payer here needs it: Gaea's Cradle's '{G} for each creature you control' as N
    units (_taps counts one), and no source whose activated abilities an opponent's Collector Ouphe or similar has
    switched off (the engine's hint 'Can't use activated abilities': tr-r02 g01-93e0 row 268, Mox Diamond under
    Collector Ouphe was the one mana Finale's payment lacked)."""
    from dataclasses import replace
    n = sum(1 for p in view.me.battlefield if p.is_creature)
    perms = {str(p.id): p for p in view.me.battlefield}
    out = {}
    for sid, opts in taps.items():
        p = perms.get(str(sid))
        rules = [str(r) for r in (p.rules if p is not None else [])]
        if any("can't use activated abilities" in r.lower() or "can't be activated" in r.lower() for r in rules):
            continue
        fixed = []
        for t in opts:
            if any("for each creature you control" in r.lower() and "add" in r.lower() for r in rules) and t.units:
                t = replace(t, units=[t.units[0]] * n)
            fixed.append(t)
        if any(t.units for t in fixed):
            out[sid] = fixed
    return out


def read_board(ctx: Context, budget: int) -> Board:
    from ..competitive.mana import _taps, build_plan
    from .combat import blockers_of
    view = ctx.view
    me = view.me
    bf: dict[str, list] = {}
    for p in me.battlefield:
        bf.setdefault(p.name, []).append(p)
    hand = {h.name: str(h.id) for h in view.hand}
    gy = {str(c.get("name")) for c in me.graveyard or [] if isinstance(c, dict)}
    st = getattr(ctx, "cedh", None)
    command = set(getattr(getattr(st, "zones", None), "command", set()) or set())
    library = set(getattr(getattr(st, "zones", None), "library_assumed", set()) or set())
    if not command:
        command = {n for n in (me.commanders or []) if n not in bf}
    plan = getattr(st, "mana", None) if st is not None else None
    if plan is None:
        plan = build_plan(view, ctx.catalogue)
    taps = fix_taps(view, _taps(view, plan))
    names = set(bf)
    squirrels = sum(1 for p in me.battlefield if p.is_creature and ("Squirrel" in (p.subtypes or set())
                                                                    or "Squirrel" in p.name or p.name == GIRL))
    opps = [o for o in view.opponents if o.alive and o.life > 0]
    return Board(bf=bf, hand=hand, gy=gy, command=command, library=library, library_size=int(me.library_size or 0),
                 creatures=sum(1 for p in me.battlefield if p.is_creature), squirrels=squirrels, pool=_pool(ctx),
                 taps=taps, perms={str(p.id): p for p in me.battlefield}, lives=[int(o.life) for o in opps],
                 blockers=[len(blockers_of(o)) for o in opps], land_drop=int(view.land_drops_used or 0) == 0,
                 haste_all=SAMUT in names, ability_haste=bool(names & {SHANGCHI, SAMUT}), budget=budget,
                 choices=list(ctx.choices), catalogue=ctx.catalogue)


# ---- paying --------------------------------------------------------------------------------------------------------

@dataclass
class Payment:
    words: list[str]
    entries: list[str]
    pool: Counter                           # the pool after paying (multi-mana taps float the rest)
    used: set[str]
    colours: list[str] = field(default_factory=list)   # colour prompt answers, in tap order (any-colour taps)

    @property
    def plan(self) -> str:
        return ",".join(self.words + self.entries)


def pay(b: Board, cost: str, *, creature_ability: bool = False, legendary: bool = False, prefer: tuple[str, ...] = (),
        avoid: set[str] = frozenset(), pool: Counter | None = None, used: set[str] | None = None,
        x: int = 0) -> Payment | None:
    """An explicit payment of ``cost`` from the pool, then untapped sources: coloured pips first (the narrowest
    source), generic from the pool (colourless first), then sources listed in ``prefer`` (Gaea's Cradle while
    Witness is on the battlefield), then single-mana painless sources. Restricted mana (Shang-Chi's two: creature
    abilities only; Delighted Halfling's colour: legendary spells only) is used only where it is allowed. A tap
    making more than needed floats the rest (green for an any-colour unit). None when the cost cannot be paid."""
    from ..competitive.mana import parse_cost
    c = parse_cost(cost, x_value=x)
    generic = c.generic
    pips = sorted(c.pips, key=len)
    pool = Counter(pool if pool is not None else b.pool)
    floating = Counter(pool)                # mana already in the pool: paid by naming it (pool words)
    used = set(used or ())
    words: list[str] = []
    entries: list[str] = []
    colours: list[str] = []

    def options(sid: str):
        out = []
        for t in b.taps.get(sid, []):
            units = _usable(t.units, creature_ability, legendary)
            if units:
                out.append((t, units))
        return out

    def tap(sid: str, want: str | None) -> bool:
        opts = options(sid)
        if want is not None:
            opts = [(t, u) for t, u in opts if any(want in x.colors for x in u)]
        if not opts:
            return False
        t, units = min(opts, key=lambda tu: (tu[0].pain, len(tu[1]) if want else -len(tu[1])))
        entry = f"{t.source_id}:{t.index}" if t.n_abilities > 1 else str(t.source_id)
        used.add(sid)
        entries.append(entry)
        made = []
        for u in units:
            col = want if (want and want in u.colors and want not in made) else (
                "G" if "G" in u.colors else ("C" if "C" in u.colors else sorted(u.colors)[0]))
            made.append(col)
        if len(units) == 1 and len(units[0].colors) > 1:
            colours.append(made[0])
        for col in made:
            pool[col] += 1
        return True

    def free(sid: str) -> bool:
        return sid not in used and sid not in avoid and sid in b.taps

    for pip in pips:
        col = next((k for k in sorted(pip) if pool[k] > 0), None)
        if col is None:
            cands = [sid for sid in b.taps if free(sid) and any(any(ch in u.colors for ch in pip)
                                                               for _t, units in options(sid) for u in units)]
            cands.sort(key=lambda sid: (sid not in prefer, min((t.pain for t in b.taps[sid]), default=False),
                                        max(len(u.colors) for t in b.taps[sid] for u in t.units),
                                        -max((len(t.units) for t in b.taps[sid]), default=1)))
            want = next(iter(sorted(pip)))
            done = False
            for sid in cands:
                for ch in sorted(pip):
                    if tap(sid, ch):
                        want, done = ch, True
                        break
                if done:
                    break
            if not done:
                return None
            col = want if pool[want] > 0 else next((k for k in sorted(pip) if pool[k] > 0), None)
            if col is None:
                return None
            pool[col] -= 1
            continue
        pool[col] -= 1
        if floating[col] > 0:
            floating[col] -= 1
            words.append(POOL_WORDS[col])
    need = generic
    while need > 0:
        col = next((k for k in ["C"] + sorted("WUBRG", key=lambda k: -pool[k]) if pool[k] > 0), None)
        if col is not None:
            pool[col] -= 1
            if floating[col] > 0:
                floating[col] -= 1
                words.append(POOL_WORDS[col])
            need -= 1
            continue
        cands = [sid for sid in b.taps if free(sid) and options(sid)]
        if not cands:
            return None
        cands.sort(key=lambda sid: (sid not in prefer, min(t.pain for t in b.taps[sid]),
                                    0 if max(len(u) for _t, u in options(sid)) <= need else 1,
                                    -max(len(u) for _t, u in options(sid))))
        before = sum(pool.values())
        if not tap(cands[0], None) or sum(pool.values()) <= before:
            return None
        k = min(need, sum(pool.values()) - before)
        for _ in range(k):
            col = next(c2 for c2 in ["C"] + sorted("WUBRG", key=lambda k2: -pool[k2]) if pool[c2] > 0)
            pool[col] -= 1
        need -= k
    # the words of pips paid by fresh taps are implicit: the tap entries pay them
    return Payment(words, entries, +pool, used, colours)


# ---- engines -----------------------------------------------------------------------------------------------------------

@dataclass
class Engine:
    id: str
    ready: bool
    net: int                                # mana one iteration nets now
    grows: bool = False                     # N or S grows each iteration (Springheart Nantuko; Squirrel doubling)
    why: str = ""


def _blue_land(b: Board):
    """A land of ours that makes {U} (Snap untaps it with Gaea's Cradle)."""
    for name in BLUE_LANDS:
        for p in b.bf.get(name, []):
            return p
    for p in (q for ps in b.bf.values() for q in ps):
        if p.is_land and any("{U}" in r or "any color" in r for r in (p.rules or []) if "add" in r.lower()):
            return p
    return None


def engines(b: Board) -> list[Engine]:
    out = []
    n = b.creatures
    # Eternal Witness + Snap + Gaea's Cradle
    w_bf, w_hand = b.has(WITNESS), WITNESS in b.hand
    snap_ok = (SNAP in b.hand and w_bf) or (w_hand and (SNAP in b.gy or SNAP in b.hand))
    blue = _blue_land(b)
    if b.has(CRADLE) and (w_bf or w_hand) and snap_ok and blue is not None:
        nn = n + (0 if w_bf else 1)
        out.append(Engine("witness_snap_cradle", nn - 4 >= 1, nn - 4,
                          why="" if nn >= 5 else f"{nn} creatures: an iteration nets {nn - 4} (Cradle needs 5)"))
    else:
        miss = [x for x, ok in ((WITNESS, w_bf or w_hand), (SNAP, snap_ok), (CRADLE, b.has(CRADLE)),
                                ("a blue land", blue is not None)) if not ok]
        out.append(Engine("witness_snap_cradle", False, 0, why="missing " + ", ".join(miss)))
    # Oboro + Talon Gates + Gaea's Cradle
    talon = b.has(TALON) or TALON in b.hand
    if b.has(OBORO) and talon and b.has(CRADLE):
        k = 4 if any(b.has(r) for r in REDUCERS) else 5
        grows = b.has(NANTUKO) and b.perm(NANTUKO).is_creature
        out.append(Engine("oboro_talon_cradle", n - k >= 1 or (grows and n - k >= 0), n - k, grows,
                          why="" if n - k >= 1 else f"{n} creatures: an iteration nets {n - k}"))
    else:
        miss = [x for x, ok in ((OBORO, b.has(OBORO)), (TALON, talon), (CRADLE, b.has(CRADLE))) if not ok]
        out.append(Engine("oboro_talon_cradle", False, 0, why="missing " + ", ".join(miss)))
    # Squirrel Girl with a creature-mana grant and ability haste
    grant = b.has(VITALITY) or b.has(RITE)
    if b.has(GIRL) and grant and b.ability_haste:
        out.append(Engine("squirrel_vitality_shangchi", True, b.squirrels - 4, True))
    else:
        miss = [x for x, ok in ((GIRL, b.has(GIRL)), ("Enduring Vitality or Cryptolith Rite", grant),
                                ("Shang-Chi or Samut, Hazoret's Champion", b.ability_haste)) if not ok]
        out.append(Engine("squirrel_vitality_shangchi", False, 0, why="missing " + ", ".join(miss)))
    return out


# ---- the turn simulation ------------------------------------------------------------------------------------------------

@dataclass
class Plan:
    kind: str                               # "win", "dig" or "none"
    line: str                               # the engine line (or "" without one)
    finisher: str                           # the finisher line ("finale_haste", "samut_squirrel_army", "thrasios_dig")
    reason: str
    doublings: int = 0                      # Squirrel Girl activations the finisher needs
    x: int = 0                              # Finale's X (or the X of the tutor finding Samut)
    budget: int = 0                         # decisions the plan needs (estimate)
    route: str = ""                         # how Samut arrives: "Samut, Hazoret's Champion" (cast) or the tutor

    def summary(self) -> str:
        head = {"win": "wins this turn", "dig": "digs (not a verified win)", "none": "no line this turn"}[self.kind]
        parts = [p for p in (self.line, self.finisher) if p and p != "attack"] or (["attack"] if self.finisher else [])
        return f"{head}: {' + '.join(parts) or '-'}; {self.reason}"


def attackers_now(b: Board, haste: bool) -> int:
    """Our creatures that can attack this turn: untapped, and not summoning sick unless ``haste``."""
    return sum(1 for ps in b.bf.values() for p in ps if p.is_creature and not p.tapped
               and (haste or b.haste_all or not p.summoning_sick or p.has("haste")) and int(p.power or 0) >= 0
               and not p.has("defender"))


def finale_need(b: Board) -> int:
    """Attackers Finale (X >= every life total) needs: one per living opponent past each one's blockers."""
    return sum(1 + k for k in b.blockers)


def attack_power(b: Board, haste: bool) -> int:
    """Damage our possible attackers deal past the opponents' untapped blockers, if each blocker stops our biggest
    attacker (conservative: every blocker is assumed able to block)."""
    powers = sorted((max(0, int(p.power or 0)) for ps in b.bf.values() for p in ps if p.is_creature and not p.tapped
                     and (haste or b.haste_all or not p.summoning_sick or p.has("haste")) and not p.has("defender")),
                    reverse=True)
    return sum(powers[sum(b.blockers):])


def already_lethal(b: Board) -> bool:
    """Our attack this turn already deals at least every living opponent's life past all blockers (combat.py
    splits it)."""
    return bool(b.lives) and attack_power(b, False) >= sum(b.lives)


def army_need(b: Board) -> int:
    """1/1 hasty attackers that kill every living opponent past their blockers (a blocker stops one)."""
    return sum(life + k for life, k in zip(b.lives, b.blockers))


def doublings_for(squirrels: int, extra: int) -> int:
    """Squirrel Girl activations that add at least ``extra`` Squirrels starting from ``squirrels``."""
    if extra <= 0:
        return 0
    s = max(1, squirrels)
    return max(1, math.ceil(math.log2((s + extra) / s)))


def finisher_in_library(b: Board) -> list[str]:
    lib = b.library
    out = [c for c in (FINALE,) if c in lib]
    if SAMUT in lib and (b.has(GIRL) or GIRL in b.hand or GIRL in lib):
        out.append(SAMUT)
    if lib & {CHORD, RHYTHM} and (SAMUT in lib or FINALE in lib or b.has(GIRL)):
        out += sorted(lib & {CHORD, RHYTHM})
    return out


def simulate(b: Board) -> Plan:
    """What this turn can reach from here (see the module docstring). Mana from an engine that nets at least one
    an iteration is limited only by the interactions left, so the checks are on attackers, colours and budget."""
    if not b.lives:
        return Plan("none", "", "", "no living opponent")
    if already_lethal(b):
        return Plan("win", "", "attack", f"the attack already deals {attack_power(b, False)} past blockers for "
                                         f"{sum(b.lives)} life: combat decides")
    engs = engines(b)
    live = [e for e in engs if e.ready]
    eng = max(live, key=lambda e: (e.net, e.id)) if live else None
    unbounded = eng is not None
    line = eng.id if eng else ""
    reasons = [f"{e.id}: {e.why}" for e in engs if not e.ready and e.why and not e.why.startswith("missing")]
    per_iter = COST.get({"witness_snap_cradle": "snap", "oboro_talon_cradle": "oboro"}.get(line, "squirrel"), 5) * 2
    lives_max = max(b.lives)
    # Finale of Devastation in hand: X >= 10 and >= every life total; Squirrel Girl's tokens add hasty attackers
    if FINALE in b.hand:
        x = max(10, lives_max)
        short = finale_need(b) - (attackers_now(b, True) + 1)
        d = doublings_for(b.squirrels, short) if short > 0 and b.has(GIRL) else 0
        if short <= 0 or d:
            mana = 2 + x + 4 * d
            have = b.mana_total()
            if unbounded or have >= mana:
                iters = 0 if have >= mana else math.ceil((mana - have) / max(1, eng.net))
                need = COST["finale"] + d * COST["squirrel"] + iters * per_iter + COST["attack"]
                if need <= b.budget:
                    return Plan("win", line if iters else "", "finale_haste",
                                f"Finale X={x}: {attackers_now(b, True) + 1 + (2 ** d - 1) * max(1, b.squirrels) * (d > 0)} "
                                f"attackers for {finale_need(b)} needed; {d} doublings, {iters} iterations", d, x, need)
                return Plan("none", line, "finale_haste", f"interaction budget: Finale needs about {need}, "
                                                          f"{b.budget} left", d, x, need)
        elif short > 0:
            reasons.append(f"Finale: {short} attackers short and no Squirrel Girl")
    # haste (Samut, Hazoret's Champion on the battlefield, castable, or found onto the battlefield by a creature
    # tutor with X = 2) with Squirrel Girl
    route, route_cost = "", 0
    if b.has(GIRL) and not b.haste_all:
        if SAMUT in b.hand and b.castable(SAMUT) is not None and pay(b, "{1}{R}") is not None:
            route, route_cost = SAMUT, 2
        elif SAMUT in b.library:
            for t in (CHORD, RHYTHM, FINALE):
                tt = table()[1].get(t)
                if t in b.hand and tt is not None and b.castable(t) is not None and pay(b, tt.cost, x=2) is not None:
                    route, route_cost = t, 2 + len(re.findall(r"\{[WUBRGC]\}", tt.cost))
                    break
    if b.has(GIRL) and (b.haste_all or route):
        extra = sum(b.lives) - attack_power(b, True)
        # creatures that tap for mana (Enduring Vitality, Cryptolith Rite) do not attack: count every mana spent
        # as one attacker lost; in the Squirrel engine 4 of each batch pay the next activation
        grant = b.has(VITALITY) or b.has(RITE)
        d = doublings_for(b.squirrels, extra)
        for _ in range(3):
            d = doublings_for(b.squirrels, extra + ((4 * d + route_cost) if grant else 0))
        mana = 4 * d + route_cost
        have = b.mana_total(creature_ability=True)
        if unbounded or have >= mana:
            iters = 0 if have >= mana or line == "squirrel_vitality_shangchi" else \
                math.ceil((mana - have) / max(1, eng.net))
            need = d * COST["squirrel"] + iters * per_iter + COST["attack"] + (COST["cast"] if route else 0)
            if need <= b.budget:
                how = {"": "", SAMUT: "; cast Samut"}.get(route, f"; {route} X=2 for Samut")
                return Plan("win", line, "samut_squirrel_army",
                            f"{d} Squirrel Girl activations for {sum(b.lives)} hasty power past blockers{how}",
                            d, 2 if route and route != SAMUT else 0, need, route)
            reasons.append(f"Squirrel army needs about {need} interactions, {b.budget} left")
        else:
            reasons.append(f"Squirrel army: {mana} mana needed, {have} available and no engine")
    # the Thrasios dig: unbounded mana and a finisher still in the library
    if unbounded:
        thr = b.has(THRASIOS) or THRASIOS in b.command or THRASIOS in b.hand
        fins = finisher_in_library(b)
        if not thr:
            return Plan("none", line, "", "engine assembled but Thrasios is not available and no finisher is held")
        if not fins:
            return Plan("none", line, "thrasios_dig", "engine assembled; no finisher left in the library "
                                                      "(Finale of Devastation, Samut with Squirrel Girl)")
        draws = max(0, b.library_size - DIG_RESERVE)
        expected = math.ceil((draws + 1) / (len(set(fins)) + 1))
        need = expected * (COST["thrasios"] + math.ceil(per_iter * 4 / max(1, eng.net) / 2))
        if need > b.budget:
            return Plan("none", line, "thrasios_dig", f"interaction budget: about {need} for {expected} draws, "
                                                      f"{b.budget} left", budget=need)
        return Plan("dig", line, "thrasios_dig", f"{eng.net} mana an iteration; about {expected} draws for "
                                                 f"{', '.join(fins)}", budget=need)
    why = "; ".join(reasons) or "no engine assembled"
    return Plan("none", "", "", why)


# ---- steps ---------------------------------------------------------------------------------------------------------------

@dataclass
class Step:
    kind: str
    choice: dict[str, Any] | None
    payment: Payment | None
    text: str
    targets: list[str] = field(default_factory=list)      # ids, in prompt order
    names: list[str] = field(default_factory=list)        # names, in prompt order (graveyard / library picks)
    x: int = 0
    ability: str = ""                                       # fragment of the ability text ('choose ability' prompt)

    def action(self) -> dict[str, Any]:
        a: dict[str, Any] = {"choice": choice_key(self.choice)} if self.choice is not None else {"choice": "no"}
        if self.payment is not None and self.payment.plan:
            a["mana_plan"] = self.payment.plan
        return a


def _cradle_id(b: Board) -> str:
    p = b.perm(CRADLE)
    return str(p.id) if p is not None else ""


def _entry(b: Board, sid: str, colour: str | None = None) -> str | None:
    """The mana_plan entry tapping ``sid`` (for ``colour`` if given): 'pid' or 'pid:index'."""
    for t in b.taps.get(sid, []):
        units = _usable(t.units, False, False)
        if units and (colour is None or any(colour in u.colors for u in units)):
            return f"{t.source_id}:{t.index}" if t.n_abilities > 1 else str(t.source_id)
    return None


def snap_payment(b: Board, blue) -> Payment | None:
    """Snap's {1}{U}: {U} from the pool or the blue land, {1} from Gaea's Cradle when it is untapped (its N green
    float for Eternal Witness: Snap then untaps both). Otherwise any payment."""
    cradle = _cradle_id(b)
    if not cradle or cradle not in b.taps:
        return pay(b, "{1}{U}", prefer=(str(blue.id),) if blue is not None else ())
    pool = Counter(b.pool)
    words, entries, colours = [], [], []
    if pool["U"] > 0:
        pool["U"] -= 1
        words.append("BLUE")
    else:
        e = _entry(b, str(blue.id), "U") if blue is not None else None
        if e is None:
            p = pay(b, "{U}", avoid={cradle})
            if p is None:
                return None
            words, entries, colours, pool = p.words, list(p.entries), list(p.colours), Counter(p.pool)
        else:
            entries.append(e)
            if any(len(u.colors) > 1 for t in b.taps[str(blue.id)] for u in t.units):
                colours.append("U")
    entries.append(_entry(b, cradle))
    pool["G"] += b.creatures - 1
    return Payment(words, entries, +pool, set(), colours)


def engine_step(b: Board, line: str) -> Step | str:
    """The next action of the engine loop, or the reason there is none."""
    cradle = b.perm(CRADLE)
    if line == "witness_snap_cradle":
        w = b.perm(WITNESS)
        blue = _blue_land(b)
        if w is not None and SNAP in b.hand:
            c = b.castable(SNAP)
            if c is None:
                return "Snap is not offered"
            p = snap_payment(b, blue)
            if p is None:
                return "Snap's {1}{U} cannot be paid"
            untap = [x for x in (_cradle_id(b), str(blue.id) if blue is not None else "") if x]
            return Step("snap", c, p, f"Snap our Eternal Witness, untap Gaea's Cradle and {blue.name if blue else '-'}",
                        targets=[str(w.id)] + untap)
        if WITNESS in b.hand:
            c = b.castable(WITNESS)
            if c is None:
                return "Eternal Witness is not offered"
            p = pay(b, "{1}{G}{G}", prefer=(_cradle_id(b),))
            if p is None:
                return "Eternal Witness's {1}{G}{G} cannot be paid"
            return Step("witness", c, p, "cast Eternal Witness, return Snap", names=[SNAP])
        return "Witness and Snap are not in place"
    if line == "oboro_talon_cradle":
        o = b.perm(OBORO)
        t = b.perm(TALON)
        if t is not None and o is not None:
            c = b.choice(OBORO, "activate")
            if c is None:
                return "Oboro's ability is not offered"
            cost = "{1}" if any(b.has(r) for r in REDUCERS) else "{2}"
            pref = tuple(x for x in (str(t.id) if not t.tapped else "", _cradle_id(b)) if x)
            p = pay(b, cost, creature_ability=True, prefer=pref)
            if p is None:
                return f"Oboro's {cost} cannot be paid"
            # Talon's {T}: Add {C} first (its index 0), so the returned land has made its mana
            if not t.tapped and str(t.id) in b.taps and not any(e.split(":")[0] == str(t.id) for e in p.entries):
                p.entries.insert(0, f"{t.id}:0" if len(b.taps[str(t.id)]) > 1 or b.taps[str(t.id)][0].n_abilities > 1
                                 else str(t.id))
                p.pool["C"] += 1
            return Step("oboro", c, p, "Oboro: return Talon Gates, untap Gaea's Cradle",
                        targets=[_cradle_id(b), str(t.id)], ability="untap target land")
        if TALON in b.hand and o is not None:
            c = b.choice(TALON, "land")
            if c is None:
                return "Talon Gates is not offered from the hand"
            if b.land_drop:
                return Step("talon", c, None, "play Talon Gates as the land drop")
            p = pay(b, "{4}")
            if p is None:
                return "Talon Gates' {4} cannot be paid"
            return Step("talon", c, p, "Talon Gates' {4}: onto the battlefield from the hand", ability="from your hand")
        return "Oboro and Talon Gates are not in place"
    if line == "squirrel_vitality_shangchi":
        return squirrel_step(b, line) or "Squirrel Girl's {1}{G}{G}{G} cannot be paid"
    return "no engine"


def reserve(b: Board, line: str) -> list[set[str]]:
    """Sources a payment outside the loop should leave alone, strictest first: the Witness loop's blue land (each
    Snap needs its {U}; with no other blue source a spent blue land ends the loop) and Gaea's Cradle (best tapped by
    Snap's own payment while Witness is on the battlefield); Oboro's Cradle and Talon Gates."""
    cradle = _cradle_id(b)
    if line == "witness_snap_cradle":
        blue = _blue_land(b)
        keep = {str(blue.id)} if blue is not None and b.pool.get("U", 0) == 0 else set()
        return [keep | ({cradle} if cradle else set()), keep]
    if line == "oboro_talon_cradle":
        t = b.perm(TALON)
        keep = {x for x in (cradle, str(t.id) if t is not None else "") if x}
        return [keep, set()]
    return [set()]


def pay_outside(b: Board, line: str, cost: str, **kw) -> Payment | None:
    """``pay`` for a step that is not the loop's own: the reserve kept where possible."""
    for avoid in reserve(b, line):
        p = pay(b, cost, avoid=avoid | set(kw.pop("avoid", set())), **kw)
        if p is not None:
            return p
    return None


def squirrel_step(b: Board, line: str = "") -> Step | None:
    c = b.choice(GIRL, "activate")
    if c is None:
        return None
    p = pay_outside(b, line, "{1}{G}{G}{G}", creature_ability=True)
    if p is None:
        return None
    return Step("squirrel", c, p, f"Squirrel Girl: {b.squirrels} more Squirrels", ability="create x")


def dig_pool_target(b: Board) -> int:
    """Floating mana the Witness loop builds before its blue land pays Thrasios: every draw the library allows."""
    return 4 * max(0, b.library_size - DIG_RESERVE) + 4


def land_step(b: Board) -> Step | None:
    """The land drop first (mana, colours, landfall for Springheart Nantuko), unless the land is a loop piece the
    engine plays itself (Talon Gates)."""
    if not b.land_drop:
        return None
    for c in b.choices:
        if c.get("action") == "land" and str(c.get("name") or "") not in (TALON,):
            return Step("land", c, None, f"play {c.get('name')} first")
    return None


def next_step(b: Board, plan: Plan) -> Step | str:
    """The plan's next action (the simulation's first step), or the reason there is none."""
    line = plan.line
    if plan.finisher == "attack":
        return Step("attack", None, None, plan.reason)
    land = land_step(b)
    if land is not None:
        return land
    if plan.finisher == "finale_haste":
        c = b.castable(FINALE)
        short = finale_need(b) - (attackers_now(b, True) + 1)
        if short > 0 and b.has(GIRL):
            s = squirrel_step(b, line)
            if s is not None:
                return s
        if c is not None and short <= 0:
            p = pay(b, "{X}{G}{G}", x=plan.x)
            if p is not None:
                target = next((n for n in (SAMUT, GIRL, VITALITY, WITNESS) if n in b.library), "")
                return Step("finale", c, p, f"Finale of Devastation X={plan.x} (creatures +{plan.x}/+{plan.x}, haste)",
                            names=[target] if target else [], x=plan.x)
        return engine_step(b, line) if line else "Finale cannot be paid yet and no engine runs"
    if plan.finisher == "samut_squirrel_army":
        if not b.haste_all:
            if plan.route and plan.route != SAMUT:
                c = b.castable(plan.route)
                tt = table()[1].get(plan.route)
                p = pay_outside(b, line, tt.cost, x=2) if c is not None and tt is not None else None
                if p is not None:
                    return Step("tutor", c, p, f"{plan.route} X=2 for Samut, Hazoret's Champion (haste)",
                                names=[SAMUT], x=2)
                return f"{plan.route} cannot be cast for Samut"
            c = b.castable(SAMUT)
            p = pay_outside(b, line, "{1}{R}") if c is not None else None
            if p is not None:
                return Step("cast", c, p, "cast Samut, Hazoret's Champion (haste)")
            return "Samut, Hazoret's Champion cannot be cast"
        if attack_power(b, True) >= sum(b.lives):
            return Step("attack", None, None, f"attack: {attack_power(b, True)} hasty power for {sum(b.lives)} life")
        s = squirrel_step(b, line)
        if s is not None:
            return s
        return engine_step(b, line) if line and line != "squirrel_vitality_shangchi" else \
            "Squirrel Girl's activation cannot be paid"
    if plan.kind == "dig":
        if b.has(GIRL) and line in ("witness_snap_cradle", "oboro_talon_cradle") and b.squirrels < 32:
            # each activation adds creatures, so Gaea's Cradle (and the loop's net) grows
            s = squirrel_step(b, line)
            if s is not None:
                return s
        if not b.has(THRASIOS):
            c = b.castable(THRASIOS)
            if c is not None:
                p = pay_outside(b, line, _commander_cost(b, THRASIOS), legendary=True)
                if p is None and line == "witness_snap_cradle" and sum(b.pool.values()) >= dig_pool_target(b):
                    # the pool holds the whole dig: the loop's blue land may now pay Thrasios's {U}
                    p = pay(b, _commander_cost(b, THRASIOS), legendary=True)
                if p is not None:
                    return Step("cast", c, p, "cast Thrasios, Triton Hero (the dig's outlet)")
            step = engine_step(b, line)
            return step if isinstance(step, Step) else f"Thrasios cannot be cast ({step})"
        if b.library_size <= DIG_RESERVE:
            return f"the library is down to {b.library_size}: no more Thrasios draws"
        # the loop first while the pool cannot pay a draw; then draws from the pool (and spare sources)
        step = engine_step(b, line) if line != "squirrel_vitality_shangchi" else None
        if isinstance(step, Step) and sum(b.pool.values()) < 4:
            return step
        c = b.choice(THRASIOS, "activate")
        if c is not None:
            p = pay_outside(b, line, "{4}", creature_ability=True)
            if p is not None:
                return Step("thrasios", c, p, "Thrasios: scry 1, then a land or a draw", ability="scry")
        return step if step is not None else engine_step(b, line)
    return plan.reason


def _commander_cost(b: Board, name: str) -> str:
    """A commander's cost with tax: {2} per earlier cast from the command zone. The engine shows the count on the
    permanent ('Commander N time(s) played from the command zone'); while it is in the command zone the count is the
    one remembered from the battlefield (Board.tax, kept across turns), else 0."""
    base = _cost_of(b, name) or "{G}{U}"
    return base + "{2}" * int(b.tax.get(name, 0))


# ---- the executor ---------------------------------------------------------------------------------------------------------

def _intent(mem: dict[str, Any], card: str, ability: str = "", targets: list[str] | None = None) -> dict[str, Any]:
    from ..competitive.combo import intent
    return dict(intent(card, ability, targets=targets or []), by=MEM, step=mem.get("steps"))


def _ours(ctx: Context, mem: dict[str, Any]) -> bool:
    from ..competitive.combo import current_intent
    it = current_intent(ctx) or {}
    return it.get("by") == MEM and it.get("step") == mem.get("steps")


def _record(ctx: Context, rec: dict[str, Any]) -> None:
    """The decision record's plan JSON carries this (player.py: details['rog_lines'])."""
    ctx.memory.__dict__["rog_record"] = rec


def _commander_tax(ctx: Context, b: Board, mem: dict[str, Any]) -> None:
    """Times each commander was cast from the command zone, read from its permanent's hint and remembered."""
    times = mem.setdefault("cmd_times", {})
    for name in (THRASIOS, ROGRAKH):
        p = b.perm(name)
        for r in (p.rules or []) if p is not None else []:
            m = re.search(r"Commander (\d+) times? played", str(r))
            if m:
                times[name] = int(m.group(1))
    b.tax = dict(times)


def evaluate(spec: Any, ctx: Context) -> list[Recommendation]:
    """Entry point from CsiSpecialist for RogThras (csi-001-basic, goldfish and interactive)."""
    if not ctx.p("rog_lines", 1):
        return []
    view = ctx.view
    if not view.my_turn:
        return []
    left, mem = _budget_left(ctx)
    out = _prompt(spec, ctx, mem)
    if out is not None:
        return out
    if ctx.kind in ("target", "choose_choice"):
        return piece_target(spec, ctx, mem, left)
    if ctx.kind != "priority" or not view.is_main_phase:
        return []
    if view.stack:
        return _hold_stack(spec, ctx, mem)
    b = read_board(ctx, left)
    _commander_tax(ctx, b, mem)
    retry = _x_retry(spec, ctx, mem, b)
    if retry:
        return retry
    plan = simulate(b)
    mem["plan"] = plan.summary()
    if plan.kind == "none":
        if mem.get("active"):
            mem["active"] = False
            mem["log"].append(f"T{view.turn} abandoned: {plan.reason}")
        _record(ctx, {"plan": plan.summary(), "line": plan.line or None, "kind": plan.kind})
        return develop(spec, ctx, mem, b, plan)
    if plan.finisher == "attack":
        # already lethal on board: the reference pilot's attack and csi/combat.py's split take it from here
        _record(ctx, {"plan": plan.summary(), "line": None, "kind": plan.kind})
        return []
    step = next_step(b, plan)
    if isinstance(step, str):
        mem["active"] = False
        mem["log"].append(f"T{view.turn} abandoned ({plan.line or plan.finisher}): {step}")
        _record(ctx, {"plan": plan.summary(), "abandoned": step, "line": plan.line, "finisher": plan.finisher})
        return develop(spec, ctx, mem, b, plan)
    # progress guard: the plan's own measure must move within a few steps (never an open-ended loop)
    prog = (len(b.hand) + sum(b.pool.values()) // 4, b.squirrels, b.creatures, -b.library_size)
    hist = mem.setdefault("prog", [])
    hist.append(prog)
    if len(hist) > 24 and max(hist[-24:]) <= hist[-25]:
        mem["active"] = False
        mem["log"].append(f"T{view.turn} abandoned: no progress in 24 steps")
        _record(ctx, {"plan": plan.summary(), "abandoned": "no progress in 24 steps"})
        return []
    mem["active"] = True
    mem["steps"] = mem.get("steps", 0) + 1
    mem["step"] = {"kind": step.kind, "targets": list(step.targets), "names": list(step.names), "x": step.x,
                   "colours": list(step.payment.colours if step.payment else []), "ability": step.ability,
                   "card": str((step.choice or {}).get("name") or ""), "n": 0}
    feats = {"csi_level": 3, "rog_lines": plan.summary()}
    _record(ctx, {"plan": plan.summary(), "step": step.kind, "text": step.text, "line": plan.line,
                  "finisher": plan.finisher})
    reason = f"rog lines: {step.text} ({plan.summary()})"
    if step.kind == "attack":
        # the attack is lethal: go to combat (the declaration is csi/combat.py's lethal split)
        return [spec.rec({"choice": "no"}, SCORE, reason, **feats)]
    if step.kind == "tutor":
        card = str((step.choice or {}).get("name") or "")
        mem["tutor"] = {"by": card, "want": list(step.names), "line": plan.finisher, "turn": view.turn}
        mem["xcast"] = {"card": card, "x": step.x, "target": (step.names or [""])[0], "tries": 1, "turn": view.turn,
                        "plan": step.payment.plan if step.payment else "", "min_x": step.x}
    if step.kind == "finale":
        mem["xcast"] = {"card": FINALE, "x": step.x, "target": (step.names or [""])[0], "tries": 1,
                        "turn": view.turn, "plan": step.payment.plan if step.payment else "", "pending": True}
    card = str((step.choice or {}).get("name") or "")
    return [spec.rec(step.action(), SCORE, reason, combo_intent=_intent(mem, card, step.ability), **feats)]


def _hold_stack(spec: Any, ctx: Context, mem: dict[str, Any]) -> list[Recommendation]:
    """Our loop's own object on top of the stack: let it resolve (no response from the reference's advisers)."""
    if not mem.get("active"):
        return []
    top = ctx.view.stack[-1] if ctx.view.stack else None
    if not isinstance(top, dict) or str(top.get("owner") or "") != ctx.view.me.name:
        return []
    src = str(top.get("source_card") or top.get("name") or "")
    if src in (SNAP, WITNESS, OBORO, TALON, GIRL, THRASIOS, FINALE, SAMUT, NANTUKO):
        return [spec.rec({"choice": "no"}, SCORE, f"rog lines: let {src} resolve", csi_level=3)]
    return []


def _pick(ctx: Context, spec: Any, c: dict[str, Any] | None, why: str, level: int = 3) -> list[Recommendation] | None:
    if c is None:
        return None
    return [spec.rec({"choice": choice_key(c)}, SCORE, f"rog lines: {why}", csi_level=level)]


def _prompt(spec: Any, ctx: Context, mem: dict[str, Any]) -> list[Recommendation] | None:
    """Answers to the prompts that follow our own steps and planned tutors; None when the prompt is not ours."""
    msg = (ctx.req.message or "").lower()
    kind = ctx.kind
    # X-cost tutors: the X planned at the cast
    xc = mem.get("xcast")
    if kind == "amount" and xc and xc.get("turn") == ctx.view.turn and xc.get("x") is not None \
            and f"source: {xc['card'].lower()}" in msg:
        xc["announced"] = True
        return [spec.rec({"amount": int(xc["x"])}, 1000.0, f"rog lines: {xc['card']} X={xc['x']} for "
                         f"{xc.get('target') or 'the finish'}", csi_level=2)]
    if kind == "amount" and "announce the value for {x}" in msg:
        card = next((t for t in X_TUTORS if f"source: {t.lower()}" in msg), None)
        if card is not None:
            # an X tutor the reference cast: remembered so a rolled-back cast is retried once (_x_retry)
            mem["xcast"] = {"card": card, "x": None, "target": "", "tries": 1, "turn": ctx.view.turn, "plan": "",
                            "announced": True, "by": "reference"}
        return None
    tut = mem.get("tutor")
    if tut and tut.get("turn") == ctx.view.turn and kind in ("target", "choose_choice") and ctx.choices:
        want = [w for w in tut.get("want", []) if w]
        names = [str(c.get("name") or "") for c in ctx.choices]
        if any(w in names for w in want) and ("card" in msg or "select a" in msg):
            for w in want:
                c = next((c for c in ctx.choices if str(c.get("name") or "") == w), None)
                if c is not None:
                    mem["tutor"] = None
                    return _pick(ctx, spec, c, f"{tut['by']} finds {w} for {tut['line']}")
    if kind == "ask" and tut and tut.get("turn") == ctx.view.turn and "search your library" in msg:
        return [spec.rec({"choice": "yes"}, SCORE, "rog lines: search for the planned piece", csi_level=3)]
    st = mem.get("step") or {}
    if not st or not mem.get("active") or not _ours(ctx, mem):
        return _scry(spec, ctx, mem) if kind == "target" else None
    st["n"] = st.get("n", 0) + 1
    k = st.get("kind")
    if kind == "choose_ability" and st.get("ability"):
        for c in ctx.choices:
            d = str(c.get("description") or c.get("text") or "").lower()
            if st["ability"] in d or (st["ability"] == "create x" and "squirrel creature tokens" in d):
                return _pick(ctx, spec, c, f"{st.get('card')}'s ability")
        return None
    if kind == "choose_choice" and ("color of mana" in msg or "mana color" in msg):
        want = (st.get("colours") or ["G"]).pop(0) if st.get("colours") else "G"
        word = {v: k2 for k2, v in COLOUR_WORDS.items()}.get(want, "green")
        c = next((c for c in ctx.choices if str(c.get("description") or c.get("name") or "").lower() == word), None)
        return _pick(ctx, spec, c, f"the plan taps this for {want}")
    if kind == "ask":
        if "eternal witness" in msg and "return target card" in msg:
            return [spec.rec({"choice": "yes"}, SCORE, "rog lines: Witness returns Snap", csi_level=3)]
        if "search your library" in msg and k == "finale":
            return [spec.rec({"choice": "yes"}, SCORE, "rog lines: Finale searches", csi_level=3)]
        if "command zone" in msg and k == "snap":
            return None
        return None
    if kind == "target" and ctx.choices:
        ids = {str(c.get("id") or ""): c for c in ctx.choices}
        if k == "snap":
            if msg.startswith("select a creature") and st["targets"]:
                return _pick(ctx, spec, ids.get(st["targets"][0]), "Snap targets our Eternal Witness")
            if "untap" in msg and "land" in msg:
                for t in st["targets"][1:]:
                    if t in ids:
                        st["targets"] = [st["targets"][0]] + [x for x in st["targets"][1:] if x != t]
                        return _pick(ctx, spec, ids[t], f"Snap untaps our {ids[t].get('name')}")
                return [spec.rec({"choice": "no"}, SCORE, "rog lines: Snap's untaps are chosen", csi_level=3)]
        if k == "witness" and "graveyard" in msg:
            c = next((c for c in ctx.choices if str(c.get("name") or "") in st.get("names", [])), None)
            return _pick(ctx, spec, c, "Witness returns Snap")
        if k == "oboro":
            # the activation's target first (601.2c: the land to untap), then its cost (the land returned)
            want = st["targets"][1] if ("return" in msg or st.get("oboro_n", 0) >= 1) else st["targets"][0]
            st["oboro_n"] = st.get("oboro_n", 0) + 1
            return _pick(ctx, spec, ids.get(want), f"Oboro: {'return' if want == st['targets'][1] else 'untap'} "
                                                   f"{(ids.get(want) or {}).get('name')}")
        if k == "talon" and "up to one" in msg:
            return [spec.rec({"choice": "no"}, SCORE, "rog lines: Talon Gates phases nothing out", csi_level=3)]
        if k == "finale" and "creature card" in msg:
            for w in st.get("names", []):
                c = next((c for c in ctx.choices if str(c.get("name") or "") == w), None)
                if c is not None:
                    return _pick(ctx, spec, c, f"Finale puts {w} onto the battlefield")
        if k == "thrasios":
            return _scry(spec, ctx, mem)
    return None


def _scry(spec: Any, ctx: Context, mem: dict[str, Any]) -> list[Recommendation] | None:
    """Thrasios's scry during our dig: keep a finisher (or its tutor) on top, bottom anything else."""
    msg = (ctx.req.message or "").lower()
    if "(scry)" not in msg or "bottom" not in msg or not mem.get("active") or not ctx.choices:
        return None
    if "dig" not in str(mem.get("plan") or ""):
        return None
    want = {FINALE, SAMUT, GIRL, CHORD, RHYTHM, GSZ, CHATTERSTORM}
    c = ctx.choices[0]
    if str(c.get("name") or "") in want:
        return [spec.rec({"choice": "no"}, SCORE, f"rog lines: keep {c.get('name')} on top", csi_level=3)]
    return _pick(ctx, spec, c, f"bottom {c.get('name')} (the dig wants a finisher)")


# ---- X-cost tutors: a rolled-back cast is retried once ------------------------------------------------------------------

def _x_retry(spec: Any, ctx: Context, mem: dict[str, Any], b: Board) -> list[Recommendation]:
    """An X tutor we cast is back in hand after its X was announced (the engine rolled the cast back, tr-r02 g01-ca4a
    rows 81-83, g01-93e0 rows 268-270): one retry with a fresh payment and X recomputed from the mana the payer can
    really use; never a second retry."""
    xc = mem.get("xcast")
    if not xc or xc.get("turn") != ctx.view.turn or not xc.get("announced"):
        return []
    card = xc["card"]
    if card not in b.hand:
        mem["xcast"] = None                  # it resolved (or left the hand some other way)
        return []
    if xc.get("tries", 1) >= 2:
        mem["log"].append(f"T{ctx.view.turn} {card} rolled back twice: not retried")
        mem.setdefault("xfailed", []).append(card)
        mem["xcast"] = None
        return []
    c = b.castable(card)
    if c is None:
        mem["xcast"] = None
        return []
    t = table()[1].get(card)
    cost = t.cost if t is not None else "{X}{G}{G}"
    # the failed payment's suspects stay out: Mox Amber (it made no usable mana in g01-ca4a) and Shang-Chi (its two
    # mana are for creature abilities: pay() never spends them on a spell anyway)
    suspects = {sid for sid, q in b.perms.items() if q.name in ("Mox Amber", SHANGCHI)}
    if xc.get("x") is None:
        # the reference's cast: X as large as the explicit payment allows (its own rule was 'X from exact mana')
        x = max(0, b.mana_total(exclude=suspects) - (len(re.findall(r"\{[WUBRGC]\}", cost))))
    else:
        x = int(xc["x"])
    floor = int(xc.get("min_x", 0) or 0)
    p = pay(b, cost, x=x, avoid=suspects)
    while p is None and x > floor:
        x -= 1
        p = pay(b, cost, x=x, avoid=suspects)
    if p is None:
        mem["log"].append(f"T{ctx.view.turn} {card} rolled back; no explicit payment for X >= {floor}")
        mem["xcast"] = None
        return []
    xc.update(tries=2, x=x, plan=p.plan, announced=False)
    _record(ctx, {"retry": f"{card} X={x}", "plan": p.plan})
    mem["log"].append(f"T{ctx.view.turn} {card} rolled back: retried with X={x}, plan {p.plan}")
    return [spec.rec({"choice": choice_key(c), "mana_plan": p.plan}, SCORE,
                     f"rog lines: retry {card} X={x} after the engine rolled the cast back", csi_level=3,
                     combo_intent=_intent(mem, card))]


def safe_x(b: Board, card: str, floor: int = 0) -> tuple[int, Payment] | None:
    """The largest X an explicit payment covers for X tutor ``card`` without the suspect sources (Mox Amber,
    Shang-Chi), and that payment; None below ``floor``."""
    t = table()[1].get(card)
    cost = t.cost if t is not None else "{X}{G}{G}"
    suspects = {sid for sid, q in b.perms.items() if q.name in ("Mox Amber", SHANGCHI)}
    x = max(0, b.mana_total(exclude=suspects) - len(re.findall(r"\{[WUBRGC]\}", cost)))
    while x >= floor:
        p = pay(b, cost, x=x, avoid=suspects)
        if p is not None:
            return x, p
        x -= 1
    return None


def guard_x_cast(ctx: Context, action: dict[str, Any]) -> tuple[str, str] | None:
    """The decision casts an X tutor with no payment of ours (the reference chose it): an explicit payment and the X
    it covers, announced at the X prompt (_prompt). tr-r02 g01-ca4a row 82 announced 'largest X we can pay: 4
    (mana 7)' counting Shang-Chi's creature-only mana, and the engine rolled the cast back. (mana_plan, note) or None."""
    try:
        if not ctx.p("rog_lines", 1) or not ctx.view.my_turn:
            return None
        ch = next((c for c in ctx.choices if choice_key(c) == str(action.get("choice"))), None)
        if ch is None or ch.get("action") != "cast" or str(ch.get("name")) not in X_TUTORS:
            return None
        card = str(ch.get("name"))
        mem = ctx.memory.__dict__.setdefault(MEM, {})
        xc = mem.get("xcast") or {}
        if xc.get("card") == card and xc.get("turn") == ctx.view.turn and xc.get("plan") \
                and xc.get("plan") == action.get("mana_plan"):
            return None                       # our own cast (planner or retry): its X is already set
        b = read_board(ctx, 0)
        got = safe_x(b, card, 1)
        if got is None:
            return None
        x, p = got
        mem["xcast"] = {"card": card, "x": x, "target": "", "tries": 1, "turn": ctx.view.turn, "plan": p.plan,
                        "announced": False, "by": "reference", "min_x": 1}
        return p.plan, f"{card} X={x} paid by {p.plan}"
    except Exception:  # noqa: BLE001 - the reference's own payment stands if this breaks
        return None


# ---- the development planner ---------------------------------------------------------------------------------------------

@dataclass
class Distance:
    line: str
    missing: list[str]                      # slots (piece names) not yet in place
    have: list[str]
    actions: list[tuple]                    # (kind, card, piece, choice, payment, x) castable now towards the line
    score: tuple = ()


def _in_place(b: Board, line: Line, piece: str) -> bool:
    zones = line.zones.get(piece, ["battlefield"])
    for card in line.slot_cards(piece):
        if "battlefield" in zones and b.has(card):
            return True
        if "hand" in zones and card in b.hand:
            return True
        if "graveyard" in zones and card in b.gy:
            return True
        if "command" in zones and card in b.command:
            return True
    return False


def _cost_of(b: Board, card: str) -> str:
    e = (b.catalogue.get(card) if b.catalogue is not None else None) or {}
    return str(e.get("mana_cost") or "")


def _mv(b: Board, card: str) -> int:
    e = (b.catalogue.get(card) if b.catalogue is not None else None) or {}
    return int(e.get("mana_value") or 0)


def distances(b: Board) -> list[Distance]:
    lines, tutors = table()
    out = []
    for line in lines.values():
        if line.kind != "engine" or not line.steps:
            continue
        missing = [pc for pc in line.pieces if not _in_place(b, line, pc)]
        have = [pc for pc in line.pieces if pc not in missing]
        acts: list[tuple] = []
        for pc in missing:
            for card in line.slot_cards(pc):
                if card in b.hand:
                    e = (b.catalogue.get(card) if b.catalogue is not None else None) or {}
                    if "Land" in (e.get("types") or []):
                        c = b.choice(card, "land")
                        if c is not None and b.land_drop:
                            acts.append(("land", card, pc, c, None, 0))
                        continue
                    if card == SNAP:
                        continue           # Snap is a loop step, never cast for development
                    c = b.castable(card)
                    p = pay(b, _cost_of(b, card)) if c is not None else None
                    if p is not None:
                        acts.append(("cast", card, pc, c, p, 0))
            for tname, t in tutors.items():
                if tname not in b.hand or tname == FINALE:
                    continue            # Finale of Devastation is kept as the finisher
                targets = [card for card in line.slot_cards(pc) if card in b.library and tutor_finds(t, card, b.catalogue)]
                if not targets:
                    continue
                c = b.castable(tname)
                if c is None:
                    continue
                target = targets[0]
                x = _mv(b, target) if t.x else 0
                p = pay(b, t.cost, x=x)
                if p is not None:
                    acts.append(("tutor", tname, pc, c, p, x, target))
        out.append(Distance(line.id, missing, have, acts, (len(missing), -line.priority)))
    return sorted(out, key=lambda d: d.score)


def develop(spec: Any, ctx: Context, mem: dict[str, Any], b: Board, plan: Plan) -> list[Recommendation]:
    """The development bias towards the line closest to completion (planner, level 5): the missing piece if it is
    castable, otherwise the tutor that finds it; the tutor's prompt then picks that piece (_prompt)."""
    if not ctx.p("rog_planner", 1):
        return []
    if plan.line:
        return []                   # an engine is already assembled: another one adds nothing (its finisher is missing)
    if not ctx.p("csi_goldfish", 0):
        # interactive: a castable interaction card (counter, removal, bounce, stax) stays the reference's call; the
        # planner biases development, not the choice to interact
        from .goldfish import interaction_cards
        inter = interaction_cards()
        if any(c.get("action") == "cast" and str(c.get("name")) in inter for c in ctx.choices):
            _record(ctx, dict(ctx.memory.__dict__.get("rog_record") or {}, develop="interaction castable: left to the reference"))
            return []
    ds = [d for d in distances(b) if d.missing and len(d.missing) <= 2]
    if not ds:
        return []
    best = ds[0]
    close = [d for d in ds if d.score == best.score]
    best = max(close, key=lambda d: (len(d.actions) > 0, d.line))
    rec = {"line": best.line, "missing": best.missing, "have": best.have,
           "options": [f"{a[0]}:{a[1]}->{a[2]}" for a in best.actions]}
    prev = ctx.memory.__dict__.get("rog_record") or {}
    _record(ctx, dict(prev, develop=rec))
    if not best.actions:
        return []
    # piece first (lands, then casts), then tutors; X tutors announce the piece's mana value; a tutor the engine
    # rolled back twice this turn is not cast again
    best.actions = [a for a in best.actions if a[1] not in mem.get("xfailed", [])]
    if not best.actions:
        return []
    order = sorted(best.actions, key=lambda a: ({"land": 0, "cast": 1, "tutor": 2}[a[0]], a[1]))
    a = order[0]
    kind, card, piece, c, p = a[0], a[1], a[2], a[3], a[4]
    act: dict[str, Any] = {"choice": choice_key(c)}
    if p is not None and p.plan:
        act["mana_plan"] = p.plan
    why = f"rog lines: {best.line} is missing {', '.join(best.missing)}: "
    if kind == "tutor":
        target = a[6]
        mem["tutor"] = {"by": card, "want": [target] + [x for x in table()[0][best.line].slot_cards(piece)
                                                         if x != target], "line": best.line, "turn": ctx.view.turn}
        if card in X_TUTORS:
            mem["xcast"] = {"card": card, "x": a[5], "target": target, "tries": 1, "turn": ctx.view.turn,
                            "plan": p.plan if p else "", "min_x": a[5]}
        why += f"{card} for {target}" + (f" (X={a[5]})" if card in X_TUTORS else "")
    else:
        why += f"{'play' if kind == 'land' else 'cast'} {card}"
        if card == CRADLE or card == TALON:
            mem["tutor"] = None
    return [spec.rec(act, 60.0, why, csi_level=5, rog_lines=why)]


SEARCH = re.compile(r"^select (a|an|up to one) [a-z ,'-]*card")
NOT_SEARCH = ("graveyard", "discard", "sacrifice", "bottom", "exile", "reveal", "hand", "to put on top")


def piece_target(spec: Any, ctx: Context, mem: dict[str, Any], left: int) -> list[Recommendation]:
    """A library search on our turn (a tutor the reference cast, Crop Rotation, Sylvan Scrying, a fetch land) whose
    choices hold a piece the nearest line misses: that piece. With an engine already assembled, a finisher first."""
    if not ctx.p("rog_planner", 1) or not ctx.view.my_turn or not ctx.choices:
        return []
    msg = (ctx.req.message or "").lower()
    if not SEARCH.search(msg) or any(w in msg for w in NOT_SEARCH):
        return []
    b = read_board(ctx, left)
    names = {str(c.get("name") or ""): c for c in ctx.choices if not c.get("controller")}
    if not names or not any(n in b.library for n in names):
        return []
    if any(e.ready for e in engines(b)):
        for card in (FINALE, SAMUT if (b.has(GIRL) or GIRL in b.hand) else "", GIRL):
            if card and card in names and card in b.library:
                _record(ctx, {"develop": {"finisher": card}})
                return [spec.rec({"choice": choice_key(names[card])}, SCORE,
                                 f"rog lines: engine assembled: find {card}", csi_level=3)]
    for d in distances(b):
        if len(d.missing) > 2:
            continue
        line = table()[0][d.line]
        for pc in d.missing:
            for card in line.slot_cards(pc):
                if card in names and card in b.library:
                    _record(ctx, {"develop": {"line": d.line, "missing": d.missing, "find": card}})
                    return [spec.rec({"choice": choice_key(names[card])}, SCORE,
                                     f"rog lines: {d.line} is missing {pc}: find {card}", csi_level=3)]
    return []


__all__ = ["table", "Line", "Tutor", "tutor_finds", "Board", "read_board", "pay", "engines", "simulate", "Plan",
           "next_step", "engine_step", "distances", "develop", "evaluate", "piece_target", "Step", "guard_x_cast", "safe_x"]
