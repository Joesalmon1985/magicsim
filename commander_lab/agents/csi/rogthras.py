"""RogThras goal-directed lines: a line table, a turn simulation, a loop executor and a development planner for
Rograkh, Son of Rohgahh + Thrasios, Triton Hero (training round 2 review: F-008, F-037, F-068, F-073, F-079).

RogThras runs csi-001-basic: the frozen reference pilot with the shared CSI guards and no card model. Reviewers
saw its engines assembled and never run (Eternal Witness + Snap + Gaea's Cradle; Oboro Breezecaller + Talon Gates
of Madara + Gaea's Cradle; The Unbeatable Squirrel Girl with Enduring Vitality and Shang-Chi) and its tutors cast
for other things or not at all. This module works backwards from the deck's wins (data/csi/rogthras-lines.toml,
docs/cedh/training/ROGTHRAS-LINES.md):

* engines: ``witness_snap_cradle`` (N - 4 green an iteration once Witness is paid off Gaea's Cradle, else N - 5), ``oboro_talon_cradle`` (N - 5, N - 4 with Training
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

import copy
import math
import re
import tomllib
from collections import Counter
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from ..generalist.core import Context, Recommendation, choice_key
from . import capability as K, choice, pace, parts
from .cardfacts import PROTECT_SPELLS, stops_spells
from .searching import stopped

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
VIBRANCE, MYCOSPAWN = "Vibrance", "Sowing Mycospawn"
REDUCERS = ("Training Grounds", "Biomancer's Familiar")
# Gaea's Cradle untappers (catalogue: '{X}, {T}: Untap X target lands.'): X = 1 aimed at Cradle, paid by tapping Cradle
# itself (its N green, one pays X, the rest floats), then the untap: N - 1 more mana once a turn each (primer gap 4.3)
CANDELABRA, MAGUS = "Candelabra of Tawnos", "Magus of the Candelabra"
UNTAPPERS = (CANDELABRA, MAGUS)
BLUE_LANDS = ("Island", "Tropical Island", "Volcanic Island", "Breeding Pool", "Command Tower", "City of Brass",
              "Minamo, School at Water's Edge", "Otawara, Soaring City")
X_TUTORS = (FINALE, CHORD, GSZ, RHYTHM, INVASION)
RAGAVAN, REMORA = "Ragavan, Nimble Pilferer", "Mystic Remora"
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
    ec = lines.get("squirrel_earthcraft")
    if ec is not None and not ec.steps:
        # a line to develop towards like the others (round 10 seen-12: Earthcraft and Squirrel Girl held all game, and no fetch
        # took the basic). Only the Forest: an Island's blue pays one generic of the {1}{G}{G}{G}
        lines[ec.id] = replace(ec, steps=("tap a creature for Earthcraft: untap the basic Forest", "Squirrel Girl's ability"),
                               alternatives={**ec.alternatives, "basic land": ["Forest"]})
    tutors = {n: Tutor(n, t["cost"], bool(t.get("x", 0)), t["kind"], t["finds"], t.get("extra", ""))
              for n, t in raw.get("tutors", {}).items()}
    # searches the table did not list, from their rules text: Vibrance's enter trigger with {G}{G} spent (its evoke {R/G}{R/G}),
    # Sowing Mycospawn's cast trigger
    tutors.setdefault(VIBRANCE, Tutor(VIBRANCE, "{G}{G}", False, "hand", "land", "evoke"))
    tutors.setdefault(MYCOSPAWN, Tutor(MYCOSPAWN, "{3}{G}", False, "battlefield", "land"))
    return lines, tutors


def tutor_finds(tutor: Tutor, card: str, catalogue: Any) -> bool:
    """``tutor`` can find ``card`` (by the card's types, colour and creature types in the catalogue)."""
    if parts.on("card_facts") and (got := K.reach(tutor.name, card, K.Same(catalogue))) is not None:
        return got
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


def chain_finds(tutor: Tutor, second: str, catalogue: Any) -> bool:
    """``tutor`` finds ``second``, itself a search, and that search still works: Vibrance looks at the mana spent on it and Sowing
    Mycospawn at its casting, so neither searches when it is put onto the battlefield."""
    return tutor_finds(tutor, second, catalogue) and not (tutor.kind == "battlefield" and second in (VIBRANCE, MYCOSPAWN))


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
    locks: dict = field(default_factory=dict)   # seat-visible opposing static effects (read_locks)
    opps: list = field(default_factory=list)    # living opponents (the lethal assignment's targets)
    cushion: dict = field(default_factory=dict)  # the mana cushion's state when a Finale step looked at it
    interactive: bool = False                   # not goldfish: protection before the kill (strategy.PROTECT_SPELLS)
    protected: bool = True                      # this turn's protection is cast or not wanted (evaluate: rog_protect)
    storm: int = 0                              # our spells cast this turn (player.py 'csi_casts'): a storm floor
    dig: dict | None = None                     # this turn's draw-the-deck state (evaluate; None: no draw-the-deck)
    attacked: bool = False                      # this turn's combat is over: no finisher of ours, all of them attacks, wins before the next
    away: tuple = ()                            # living opponents our damage cannot reach this turn (The One Ring)
    gifts: tuple = ()                           # what our draws give the opponents (drawpain.Gift)
    shields: tuple = ()                         # the costs of the counterspells we hold that need mana (interactive games)
    tithes: int = 0                             # opposing Smothering Tithes: {2} and two decisions per draw of ours
    dig_seconds: float = 100.0                  # draw-the-deck wall-clock bounds (Kinnan's: 100 s dig, 180 s turn)
    turn_seconds: float = 180.0
    dig_keep: int = 1                           # library cards a draw-the-deck dig keeps (rog_dig_keep)
    life: int = 40                              # our life total
    kill_budget: int = -1                       # interactions a verified kill may plan with (-1: the ordinary budget;
                                                # csi/killbudget.py)
    draw_pain: int = 0                          # life one extra draw of ours costs (Orcish Bowmasters: csi/drawpain.py)
    filters: list = field(default_factory=list)  # our untapped sources that cost mana themselves (Talon Gates' {1}: any colour)
    host: str = ""                              # id of our creature that Springheart Nantuko enchants (nantuko_host)
    convoke: Any = None                         # the context, when the bridge can tap creatures for a convoke spell (convoke.py)

    def has(self, name: str) -> bool:
        return name in self.bf

    def perm(self, name: str):
        return (self.bf.get(name) or [None])[0]

    def choice(self, name: str, action: str | None = None) -> dict[str, Any] | None:
        for c in self.choices:
            if str(c.get("name") or "") == name and (action is None or c.get("action") == action):
                offers = [str(a).lower() for a in c.get("playable_abilities") or []]
                if action == "activate" and offers and all(a.startswith("cast ") for a in offers):
                    continue            # a commander's cast is labelled an activation (tr-r11b seen-07 row 53): ``castable``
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
    """Interactions left this turn under the bridge's cap (the stack coordinator's one counter) and this executor's
    turn memory."""
    from . import coordinator
    mem = ctx.memory.__dict__.setdefault(MEM, {})
    key = [ctx.view.turn, str(ctx.req.active_player or "")]
    if mem.get("key") != key:
        # the committed target line survives the turn change (I-001 / F-119: it was cleared with the rest of the
        # turn's memory, so every turn chose afresh and ties went to the table's priority)
        keep = {k: mem[k] for k in ("scan", "cmd_times", "target", "target_since", "nantuko") if k in mem}
        mem.clear()
        import time as _time
        mem.update(keep, key=key, steps=0, log=[], dig={"t0": _time.monotonic(), "draws": 0})
    used = coordinator.interactions_used(ctx)
    if isinstance(mem.get("dig"), dict):
        mem["dig"]["used"] = used       # this turn's interactions: the dig's clock in exact-replay mode (_elapsed)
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
    # a land with a filter ability besides a plain {T} ability is left out of _taps whole (is_filter_source):
    # Talon Gates of Madara ('{T}: Add {C}.' and '{1}, {T}: Add one mana of any color.') never paid its {C} in the
    # Oboro loop (tr-r04 77bb RogThras1 row 189: Talon untapped, 'Oboro's {2} cannot be paid')
    from ..competitive.mana import _Tap, source_options
    for p in view.me.battlefield:
        sid = str(p.id)
        if sid in out or p.tapped or not p.is_land:
            continue
        rules = [str(r) for r in (p.rules or [])]
        if any("can't use activated abilities" in r.lower() for r in rules):
            continue
        lines = [r for r in rules if ":" in r and "add" in r.split(":", 1)[1].lower()
                 and "{t}" in r.split(":", 1)[0].lower()]
        opts = []
        for i, line in enumerate(lines):
            if line.split(":", 1)[0].strip().lower() != "{t}":
                continue
            units = source_options(p.name, [line])
            if units and units[0]:
                opts.append(_Tap(sid, i, len(lines), units[0], False))
        if opts:
            out[sid] = opts
    return out


def read_taps(ctx: Context) -> dict[str, list]:
    """Our untapped usable mana sources in the shape the lines read (source id -> its mana abilities as
    competitive.mana._Tap), from the shared source model (csi/resources.py, M1): Gaea's Cradle as one {G} a creature,
    Chrome Mox by its imprint, Mox Amber by our legends, no source under Collector Ouphe or a "can't use activated
    abilities", summoning sickness with Samut / Shang-Chi's ability haste, Treasures. Filters (Talon Gates' {1}
    line) are left out: a tap here costs nothing but the tap and life."""
    from . import resources
    taps = taps_of(resources.read(ctx))
    for p in ctx.view.me.battlefield if any(q.name == ROGRAKH for q in ctx.view.me.battlefield) else ():
        # Rograkh is red by its colour indicator, which Mox Amber reads and a mana cost of {0} does not show
        if p.name == "Mox Amber" and not p.tapped and str(p.id) not in taps and not resources.ouphe_out(ctx.view):
            from ..competitive.mana import Unit, _Tap
            taps[str(p.id)] = [_Tap(str(p.id), 0, 1, [Unit(str(p.id), frozenset("R"), "")], False)]
    if parts.on("sources"):
        taps.update(taps_of(resources.hand_sources(ctx)))       # a spirit guide in hand, as rog_setup.SetupPos has it
    return taps


class Price(str):
    """The cost of the card ``of`` in hand, which is no source for itself (a spirit guide cast as a creature)."""
    of = ""


_COUNT = re.compile(r"creatures you control: (\d+)")


def correct_view(ctx: Context) -> None:
    """Four things the seat's view shows wrongly, put right before anything here counts mana:

    * a phased-out permanent is still listed (tr-r11b fresh-09: Rograkh, phased out by Talon Gates; a loop that nets nothing was
      planned at one mana an iteration). Gaea's Cradle's own line says how many creatures we control;
    * "haste" in a reminder text is not haste (fresh-03: Badgermole Cub's earthbend; the engine refused the sick Cub's tap);
    * an earthbent land is a creature "that's still a land" (tr-tryrog-30 fresh-08): untaps, returns and land counts see it.
      Not Dryad Arbor: worth one mana, and as one more land to untap or return it cost tr-r11e fresh-12 row 84 its line of this turn;
    * the land an Aura is on is not named: we remember where we put it (Wild Growth on Taiga, and Thrasios's {4} was called unpayable
      with four mana in play: tr-r17 ia-seen-03 row 143)."""
    me = ctx.view.me
    for p in me.battlefield:
        printed = (getattr(p, "card", None) or {}).get("types") or []
        if p.is_creature and "Land" in printed and "Creature" not in printed:
            p.is_land = True
    from .resources import grow, own_haste
    own_haste(ctx.view)
    grown = (getattr(getattr(ctx, "memory", None), "__dict__", {}).get(MEM) or {}).get("grown") or {}
    for a in [q for q in me.battlefield if q.name in grown]:
        for p in me.battlefield:
            if p.is_land and str(p.id) == grown[a.name]:
                grow(p, a)
    said = [int(m.group(1)) for p in me.battlefield for r in p.rules or [] for m in [_COUNT.fullmatch(str(r).strip().lower())] if m]
    ours = [p for p in me.battlefield if p.is_creature]
    gone = len(ours) - said[0] if said else 0
    if gone > 0:
        pieces = {c for ln in table()[0].values() for c in ln.pieces}
        off = {id(p) for p in sorted(ours, key=lambda p: (p.name in pieces, p.name != ROGRAKH, int(p.power or 0), str(p.id)))[:gone]}
        me.battlefield = [p for p in me.battlefield if id(p) not in off]


def taps_of(sources: Any) -> dict[str, list]:
    """``resources`` sources as {permanent id: its tap options}."""
    from ..competitive.mana import Unit, _Tap
    out: dict[str, list] = {}
    for s in sources:
        if not s.id or s.cost.total or not s.units:
            continue
        sid, _, idx = s.entry.partition(":")
        restricted = {"other": "creature_type"}.get(s.spend, s.spend)
        # Kinnan's extra mana is one more of a type the tap made
        units = [Unit(sid, frozenset(u), restricted) for u in s.units + (s.units[:1] if s.extra else ())]
        out.setdefault(sid, []).append(_Tap(sid, int(idx) if idx else 0, 2 if idx else 1, units, s.life > 0))
    return out


def _sources(b: "Board") -> list:
    """``b.taps`` as the shared payer's sources (one per tap option; the permanent is the group)."""
    from . import resources
    out = []
    for sid, opts in b.taps.items():
        for k, t in enumerate(opts):
            units = tuple(frozenset(u.colors) for u in t.units)
            if not units:
                continue
            spend = {"creature_type": "other"}.get(t.units[0].restricted, t.units[0].restricted)
            entry = f"{t.source_id}:{t.index}" if t.n_abilities > 1 else str(t.source_id)
            p = b.perms.get(str(sid))
            heads = [str(r).lower().split(":", 1)[0] for r in (p.rules or [] if p is not None else [])
                     if ":" in str(r) and "add" in str(r).split(":", 1)[1].lower()]
            guide = next((n for n, i in (getattr(b, "hand", None) or {}).items() if i == str(sid)), "") if p is None and parts.on("sources") else ""
            sac = any("sacrifice" in h for h in heads) or bool(guide)
            crew = any("tap an untapped creature" in h for h in heads)     # Springleaf Drum: after plain sources
            out.append(resources.Source(id=str(sid), name=guide or str(getattr(p, "name", sid)), entry=entry, units=units,
                                        group=str(sid), life=1 if t.pain else 0, sac=sac, spend=spend,
                                        prompt=len(units[0]) > 1, index=k,
                                        rank=(9,) if guide else (1,) if crew else ()))
    return out


# opposing static effects in the four pod lists (decks/benchmark/cedh-pod-v1/*.txt) that change what our lines can
# do on our own turn: Deafening Silence and Lavinia, Azorius Renegade (Sisay), Opposition Agent (BlueFarm), Collector
# Ouphe (RogThras mirror: artifacts' mana abilities, already left out of the payer). Grand Abolisher and Voice of
# Victory act on their controller's turn only; Teferi, Time Raveler leaves our main-phase loops legal.
DEAFENING, LAVINIA = "Deafening Silence", "Lavinia, Azorius Renegade"


def read_locks(ctx: Context) -> dict:
    """{'deafening': (id, owner) or None, 'noncreature_left': spells we may still cast this turn, 'lavinia': our land
    count (the mana-value cap for our noncreature spells) or None, 'agent': owner or None, 'enter_tapped': owner of
    a permanent making our creatures enter tapped, or None, 'creatures_off': activated abilities of creatures are switched off}."""
    out: dict = {"deafening": None, "noncreature_left": 99, "lavinia": None, "agent": None, "enter_tapped": None}
    view = ctx.view
    for o in view.opponents:
        for p in o.battlefield:
            if out["enter_tapped"] is None and any(
                    "enter tapped" in str(r).lower() and "creature" in str(r).lower() and "opponents control" in str(r).lower()
                    for r in (p.rules or [])):
                out["enter_tapped"] = o.name        # Spider-Woman, Stunning Savior: our new tokens cannot attack (tr-r07 77b9)
            if p.name == DEAFENING and out["deafening"] is None:
                out["deafening"] = (str(p.id), o.name)
            elif p.name == LAVINIA:
                out["lavinia"] = sum(1 for q in view.me.battlefield if q.is_land)
    out["agent"] = stopped(view)[1] or None          # who takes what our searches find, or forbids them (searching.py)
    from .win_search import read_hate
    nc, al = (ctx.memory.__dict__.get(k) or (None, 0) for k in ("csi_noncreature", "csi_casts"))
    hate = read_hate(view, nc[1] if nc[0] == view.turn else 0, al[1] if al[0] == view.turn else 0)
    out["spells_left"], out["free_off"], out["creatures_off"] = hate.spells_left, hate.free_off, hate.creatures_off
    if out["deafening"] is not None:
        out["noncreature_left"] = max(0, 1 - (nc[1] if nc[0] == view.turn else 0))
    # Ranger-Captain of Eos sacrificed (F-274, the replay of tr-r22 ia-seen-13): the set-up went on to find Snap for a loop that could not start
    out["hushed"] = bool(hate.hushed) and view.my_turn
    return out


def noncreature_ok(b: Board, card: str, x: int = 0) -> str:
    """'' when ``card`` (with X = ``x``) may be cast under the opposing locks, else why not: any spell for a limit on spells or on
    free ones, a noncreature spell for the rest. What acts on its controller's turn alone (Grand Abolisher, Voice of Victory) or
    asks for sorcery speed (Teferi, Time Raveler) stops nothing the planner casts: our own main phase, the stack empty."""
    e = (b.catalogue.get(card) if b.catalogue is not None else None) or {}
    lk = b.locks or {}
    if lk.get("spells_left", 99) < 1:
        return "no more spells this turn"
    if lk.get("free_off") and "{" in str(e.get("mana_cost") or "") and not x and \
            not _cost_mv(_commander_cost(b, card) if card in b.command else str(e["mana_cost"])):
        return "a spell no mana is spent on is countered"
    if "Creature" in (e.get("types") or []):
        return ""
    if lk.get("hushed"):
        return "no noncreature spells this turn"
    if lk.get("kept") and lk.get("noncreature_left", 99) < 2 and card not in lk["kept"]:
        return f"the one noncreature spell this turn is for {' or '.join(lk['kept'])}"
    if lk.get("deafening") and lk.get("noncreature_left", 99) < 1:
        return f"Deafening Silence ({lk['deafening'][1]}): our one noncreature spell this turn is spent"
    if lk.get("lavinia") is not None and int(e.get("mana_value") or 0) + x > lk["lavinia"]:
        return f"Lavinia: mana value {int(e.get('mana_value') or 0) + x} above our {lk['lavinia']} lands"
    return ""


FINISHER_SPELLS = ("Finale of Devastation", "Nature's Rhythm", "Chord of Calling", "Green Sun's Zenith", "Chatterstorm")


def finale_ok(b: Board) -> str:
    """'' when Finale of Devastation may be cast this turn at an X that kills, else why not."""
    return noncreature_ok(b, FINALE, max([10] + list(b.lives)))


def x_cap(b: Board, card: str) -> int:
    """The largest X that a cap on mana value (Lavinia: our lands) leaves ``card``."""
    cap = (b.locks or {}).get("lavinia")
    return 10 ** 9 if cap is None else cap - int(((b.catalogue.get(card) if b.catalogue is not None else None) or {}).get("mana_value") or 0)


def is_squirrel(p: Any) -> bool:
    return "Squirrel" in (p.subtypes or set()) or "Squirrel" in p.name


def nantuko_host(perms: Any, cat: Any, chosen: str = "") -> str:
    """The id of our creature that Springheart Nantuko enchants, or "". The view names no attachment: it is the one our own answer
    chose, else (Nantuko has no power while it is an Aura) the one creature exactly +1/+1 above its printed size."""
    if not any(p.name == NANTUKO and not p.is_creature for p in perms):
        return ""
    own = [p for p in perms if p.is_creature and not p.is_land]
    if any(str(p.id) == chosen for p in own):
        return chosen

    def grown(p):
        e = (cat.get(p.name) if cat is not None else None) or {}
        try:
            return int(p.power) - int(e.get("power")) == 1 and int(p.toughness) - int(e.get("toughness")) == 1
        except (TypeError, ValueError):
            return False
    up = [str(p.id) for p in own if grown(p)]
    return up[0] if len(up) == 1 else ""


HASTE_ALL = re.compile(r"creatures you control have haste\b", re.I)     # as a permanent's own ability; not "until end of turn"


def _filters(ctx: Context) -> list:
    from . import resources
    return [x for x in resources.read(ctx) if x.cost.total and not (x.sac or x.life)]


def read_board(ctx: Context, budget: int) -> Board:
    from . import convoke
    from .combat import blockers_of, life_to_kill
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
    taps = read_taps(ctx)
    names = set(bf)
    squirrels = sum(1 for p in me.battlefield if p.is_creature and is_squirrel(p))
    away = shielded(ctx)
    opps = [o for o in view.opponents if o.alive and o.life > 0 and o.name not in away]
    casts = ctx.memory.__dict__.get("csi_casts") or (None, 0)
    return Board(bf=bf, hand=hand, gy=gy, command=command, library=library, library_size=int(me.library_size or 0),
                 creatures=sum(1 for p in me.battlefield if p.is_creature), squirrels=squirrels, pool=_pool(ctx),
                 away=tuple(sorted(o.name for o in view.opponents if o.alive and o.life > 0 and o.name in away)),
                 taps=taps, perms={str(p.id): p for p in me.battlefield}, lives=[int(life_to_kill(o)) for o in opps],
                 blockers=[len(blockers_of(o)) for o in opps], land_drop=int(view.land_drops_used or 0) == 0,
                 haste_all=SAMUT in names or any(HASTE_ALL.match(str(r)) for p in me.battlefield for r in p.rules or []),
                 filters=[x for x in _filters(ctx) if x.units], ability_haste=bool(names & {SHANGCHI, SAMUT}), budget=budget,
                 choices=list(ctx.choices), catalogue=ctx.catalogue, locks=read_locks(ctx), opps=opps,
                 interactive=not ctx.p("csi_goldfish", 0), attacked=view.my_turn and view.step == "POSTCOMBAT_MAIN",
                 storm=int(casts[1]) if casts[0] == view.turn else 0,
                 gifts=tuple(found := gifts(view)), tithes=sum(1 for g in found if g.tax),
                 shields=() if ctx.p("csi_goldfish", 0) else tuple(str((ctx.catalogue.get(n) or {}).get("mana_cost") or "")
                                                                  for n in port.part(ctx).for_the_win(ctx)) if ctx.catalogue is not None else (),
                 life=int(me.life or 0), draw_pain=draw_damage(view),
                 convoke=ctx if convoke.on(ctx) else None,
                 host=nantuko_host(me.battlefield, ctx.catalogue, (ctx.memory.__dict__.get(MEM) or {}).get("nantuko", "")),
                 kill_budget=budget + kill_extra(ctx, "rog_lines_budget"))


from .combat import answerable, empty_library, shielded  # noqa: E402  (an opposing object worth keeping priority for)
from .drawpain import asked_for_casts, draw_damage, given, gifts  # noqa: E402  (what our draws cost us and give the table)
from . import port  # noqa: E402  (what we hold to protect a win)
from .killbudget import kill_extra  # noqa: E402  (a verified kill's interactions)
from . import coordinator  # noqa: E402  (M4: the budget counter, abandonments with their reasons)


# ---- paying --------------------------------------------------------------------------------------------------------

@dataclass
class Payment:
    words: list[str]
    entries: list[str]
    pool: Counter                           # the pool after paying (multi-mana taps float the rest)
    used: set[str]
    colours: list[str] = field(default_factory=list)   # colour prompt answers, in tap order (any-colour taps)
    stuck: Counter = field(default_factory=Counter)    # restricted mana left floating: it pays for no spell

    @property
    def plan(self) -> str:
        return ",".join(self.words + self.entries)


def _set_stuck_aside(mem: dict[str, Any], b: Board) -> None:
    """Restricted mana still floating leaves the board's pool: it is in no payment. Its colour is what the pool shows beyond the
    last payment's own count (the engine chose it)."""
    old = Counter({c: min(n, b.pool.get(c, 0)) for c, n in (mem.get("stuck") or {}).items()})
    n, want = mem.pop("stuck_new", None) or (0, Counter())
    for c, k in sorted((b.pool - old - want).items()):
        got = min(k, n)
        old[c] += got
        n -= got
    mem["stuck"] = +old
    b.pool = b.pool - old


def fed(p: Any) -> tuple[list[str], list[str], list[str]]:
    """(pool words, tap entries, colour answers) of a shared payment in the order the bridge can follow: it pays a filter land's own
    {1} with the next entry of the plan, so what feeds it stands right after it, colourless first (bench r11rog rs03: Talon Gates
    was fed with Dryad Arbor's green, Sol Ring was left for Vibrance's {R/G}, and the cast was undone).

    The payer's own ``order`` stands where it gives one: the engine spends each tap on what is still owed at once, so in another order
    the mana kept for a later spell is gone (Gaea's Cradle named before Sol Ring pays {1}{G}{G} alone and leaves no green). Only a filter
    beside mana for legendary spells is put in order here: that mana feeds no filter."""
    if p.order and not (any(s.cost.total for s, _c in p.taps) and any(s.spend == "legendary" for s, _c in p.taps)):
        n = next((i for i, e in enumerate(p.order) if e not in POOL_WORDS.values()), len(p.order))
        return list(p.order[:n]), list(p.order[n:]), list(p.colours)
    from .resources import _asked
    words, items = list(p.words), []
    for (src, c), entry in zip(p.taps, p.entries):
        items.append((src, entry, [_asked(src, c)] if src.prompt else []))
    if len(items) != len(p.entries) or not any(src.cost.total for src, _e, _c in items):
        return list(p.words), list(p.entries), list(p.colours)
    plain = [it for it in items if not it[0].cost.total]
    out: list = []
    for it in (it for it in items if it[0].cost.total):
        out.append(it)
        due = it[0].cost.total
        while due > 0:
            c = next((w for w in words if w == "COLORLESS"), None)
            if c is not None:
                words.remove(c)
                out.append((None, c, []))
                due -= 1
                continue
            if not plain and words:             # nothing but the pool feeds it: its word stands after the filter as well
                out.append((None, words.pop(), []))
                due -= 1
                continue
            if not plain:
                break
            able = [x for x in plain if x[0].spend != "legendary"] or plain       # its mana pays for no filter
            f = min(able, key=lambda x: (bool(x[0].colours - {"C"}), len(x[0].colours), items.index(x)))
            plain.remove(f)
            out.append(f)
            due -= f[0].amount
    out += plain
    return words, [e for _s, e, _c in out], [c for _s, _e, cs in out for c in cs]


def pay(b: Board, cost: str, *, creature_ability: bool = False, legendary: bool = False, prefer: tuple[str, ...] = (),
        avoid: set[str] = frozenset(), pool: Counter | None = None, used: set[str] | None = None,
        x: int = 0, fresh: Counter | None = None, keep: tuple[str, ...] = (), by: str = "") -> Payment | None:
    """An explicit payment of ``cost`` from the pool, then untapped sources, by the shared payer (csi/resources.py,
    M1: exact pip matching; painless, narrow sources first; ``prefer`` first, e.g. Gaea's Cradle while Witness is on
    the battlefield). Restricted mana (Shang-Chi's two: creature abilities only; Delighted Halfling's colour:
    legendary spells only) is used only where it is allowed. A tap making more than needed floats the rest.
    ``fresh``: mana from taps already in the plan (no pool words). ``by``: the permanent whose ability is paid, which the bridge
    never taps for it (csi/payment.py). None when the cost cannot be paid."""
    from . import resources
    avoid = set(avoid) | {str(q.id) for q in (b.bf.get(by) or [])} | ({b.hand[cost.of]} if getattr(cost, "of", "") in b.hand else set())
    used_in = set(used or ())
    p = resources.pay(cost, _sources(b), pool if pool is not None else b.pool, exclude=used_in | set(avoid),
                      creature_ability=creature_ability, legendary=legendary, prefer=prefer, x=x, fresh=fresh, keep=keep)
    if p is None:
        return None
    tapped = set(p.used)
    # Springleaf Drum ('{T}, Tap an untapped creature you control') needs a creature this plan does not tap for mana:
    # tr-r04 b074 RogThras1 rows 115-117, 153-155, 404 planned Drum with every creature as Cryptolith Rite mana and
    # Nature's Rhythm was cancelled after its X three turns running
    crew = [sid for sid in tapped if sid in b.perms and any("tap an untapped creature" in str(r).lower()
                                                            for r in (b.perms[sid].rules or []))]
    if crew:
        free_creatures = [q for sid2, q in b.perms.items() if q.is_creature and not q.tapped
                          and sid2 not in tapped | used_in]
        if len(free_creatures) < len(crew):
            return pay(b, cost, creature_ability=creature_ability, legendary=legendary, prefer=prefer,
                       avoid=set(avoid) | set(crew), pool=pool, used=used, x=x, fresh=fresh, keep=keep)
    left = +Counter(p.left)
    colour = {w: c for c, w in POOL_WORDS.items()}
    kept = Counter(pool if pool is not None else b.pool) + Counter(fresh or {}) - Counter(colour[w] for w in p.words if w in colour)
    stuck = _stuck(b, tapped, left, kept)
    words, entries, colours = fed(p)
    return Payment(words, entries, left - stuck, used_in | tapped, colours, stuck)


def filter_pay(ctx: Context, b: Board, cost: str, legendary: bool = False) -> Payment | None:
    """``pay`` with the filters ``read_taps`` leaves out, each with the source that feeds it named after it (tr-r11d seen-07 row 55:
    only Talon Gates was named, the engine fed it with Delighted Halfling's legendary-only mana, and Thrasios was undone)."""
    from . import resources
    srcs = resources.read(ctx)
    have = {x.id for x in srcs}
    srcs = list(srcs) + [x for x in _sources(b) if x.id not in have]        # Mox Amber's red from Rograkh
    p = resources.pay(cost, srcs, b.pool, legendary=legendary)
    if p is None:
        return None
    words, entries, colours = fed(p)
    return Payment(words, entries, +Counter(p.left), set(p.used), colours)


def _stuck(b: Board, tapped: set[str], left: Counter, before: Counter) -> Counter:
    """What restricted taps leave floating (Shang-Chi's two for creature abilities): no later spell may count on it (bench
    rp09: a {W} left by Squirrel Girl's payment was sent for Snap, and the loop ended)."""
    n = sum(max((len(t.units) for t in b.taps.get(sid, []) if t.units and t.units[0].restricted), default=0) for sid in tapped)
    out: Counter = Counter()
    for c, k in sorted((left - before).items()):
        out[c] = min(k, n)
        n -= out[c]
    return +out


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


def squirrel_runs(b: Board) -> tuple[bool, str]:
    """Whether Squirrel Girl's activations run away from the untapped mana we have now: each {1}{G}{G}{G} adds S
    Squirrels that tap for one each (the grant and ability haste), so S doubles while the mana lasts. tr-r06 f2f4 row
    154 started a Thrasios dig on '-2 mana an iteration' with one Squirrel, tapping Squirrel Girl's mana, and row 166
    then announced a Squirrel army win with nothing untapped."""
    return _squirrels_run(b, b.mana_total(creature_ability=True) + earth_mana(b), max(1, b.squirrels))


def army_after(b: Board, p: "Payment", doublings: int) -> bool:
    """Whether the pool and the untapped sources that ``p`` leaves still pay for the Squirrels' doublings."""
    q = replace(b, pool=Counter(p.pool), taps={sid: t for sid, t in b.taps.items() if sid not in p.used})
    m = q.mana_total(creature_ability=True) + earth_mana(q)
    return m >= 4 * doublings or squirrel_payable(q) and _squirrels_run(q, m, max(1, q.squirrels))[0]


def doubles_on(b: Board, p: "Payment") -> bool:
    """Whether the Squirrels that this activation makes, with what ``p`` leaves, still pay for one doubling after another (tr-r20
    ia-seen-01 s2 row 85: two new Squirrels made four mana with Kinnan, the next activation exactly, and the announced win was left)."""
    if not squirrel_payable(b):
        return False
    q = replace(b, pool=Counter(p.pool), taps={sid: t for sid, t in b.taps.items() if sid not in p.used})
    new = token_yield(b) * b.squirrels
    return _squirrels_run(q, q.mana_total(creature_ability=True) + earth_mana(q) + new, 2 * b.squirrels, -new)[0]


def green_total(b: Board) -> int:
    """How much of ``mana_total`` can be green."""
    return b.pool["G"] + sum(max((sum("G" in u.colors for u in _usable(t.units, True, False)) for t in opts), default=0)
                             for opts in b.taps.values())


MOST_TOKENS = 500           # the engine makes a player no token beyond this many (TokenImpl.MAX_TOKENS_PER_GAME)


def tokens_full(b: Board) -> bool:
    """No further token comes, whatever makes it."""
    return sum(p.is_token or p.name.endswith(" Token") for p in b.perms.values()) >= MOST_TOKENS


def _squirrels_run(b: Board, m: int, s: int, spent: int = 0) -> tuple[bool, str]:
    """``m``: the mana for it, ``spent`` green of ours already used. Each activation needs three green, and Sol Ring pays one
    generic of it (bench r11rog rs06: ten mana, four of it colourless, stopped at the third activation)."""
    each, cost = token_yield(b), 3 if reduced(b) else 4
    green = min(m, green_total(b) + earth_mana(b) - spent)
    other = m - green
    for _ in range(12):
        if s >= 64:
            return True, ""
        off = min(other, cost - 3)
        if green < cost - off:
            return False, f"{b.squirrels} Squirrels and {b.mana_total(creature_ability=True)} untapped mana: " \
                          "Squirrel Girl's activations stop before the Squirrels pay for them"
        green, other, s = green - (cost - off) + each * s, other - off, 2 * s
    return True, ""


CUB_TAP = re.compile(r"whenever you tap a creature for mana, add an additional")
KINNAN_TAP = re.compile(r"whenever you tap a nonland permanent for mana, add one mana")


def reduced(b: Board) -> bool:
    """Creatures' abilities cost {2} less, never below one mana (Training Grounds, Biomancer's Familiar)."""
    return any(b.has(r) for r in REDUCERS)


def girl_cost(b: Board) -> str:
    return "{G}{G}{G}" if reduced(b) else "{1}{G}{G}{G}"


def draw_ability(b: Board) -> str:
    """Thrasios's ability as it is paid now."""
    return "{2}" if reduced(b) else "{4}"


def earth_basic(b: Board):
    """The basic land Earthcraft untaps for {G} (a Forest), or None. Island's blue pays no Squirrel."""
    if not b.has(EARTHCRAFT):
        return None
    for p in (q for ps in b.bf.values() for q in ps):
        if p.is_land and "Basic" in ((p.card or {}).get("supertypes") or []) and any("{G}" in str(r) for r in p.rules or []):
            return p
    return None


def earth_lands(b: Board) -> dict[str, Any]:
    """The basics Earthcraft untaps, by the colour each makes (tr-r17 gf-seen-04 row 31: an Island and two creatures were {U}{U}, and
    Sowing Mycospawn stayed in hand)."""
    out: dict[str, Any] = {}
    if b.has(EARTHCRAFT):
        for p in (q for ps in b.bf.values() for q in ps):
            if p.is_land and "Basic" in ((p.card or {}).get("supertypes") or []):
                for m in re.findall(r"\{T\}: Add \{([WUBRG])\}", " ".join(str(r) for r in p.rules or [])):
                    out.setdefault(m, p)
    return out


def earth_crew(b: Board) -> list:
    """Untapped creatures Earthcraft may tap: those that make no mana themselves first (summoning sickness does not
    matter: the ability has no {T})."""
    return sorted((p for p in b.perms.values() if p.is_creature and not p.tapped),
                  key=lambda p: (str(p.id) in b.taps, not is_squirrel(p) or p.name == GIRL, p.name in (THRASIOS, SAMUT, SHANGCHI), str(p.id)))


def earth_mana(b: Board) -> int:
    """Mana Earthcraft makes beyond what the board taps for: one {G} for each untapped creature without its own."""
    return sum(str(p.id) not in b.taps for p in earth_crew(b)) if earth_basic(b) is not None else 0


def token_yield(b: Board) -> int:
    """Mana a new Squirrel makes at once: the grant's one with Kinnan's and Badgermole Cub's additions while abilities
    have haste; else one through Earthcraft."""
    got = 0
    if (b.has(VITALITY) or b.has(RITE)) and b.ability_haste:
        rules = [" ".join(str(r) for r in getattr(p, "rules", None) or []).lower() for p in b.perms.values()]
        got = 1 + sum(bool(CUB_TAP.search(r)) + bool(KINNAN_TAP.search(r)) for r in rules)
    return max(got, 1 if earth_basic(b) is not None else 0)


def squirrel_payable(b: Board) -> bool:
    """The next activation can be paid, its colours too."""
    if pay(b, girl_cost(b), creature_ability=True) is not None:
        return True
    n = earth_mana(b)
    if not n:
        return False
    return pay(replace(b, pool=b.pool + Counter({"G": n})), girl_cost(b), creature_ability=True) is not None


def own_float(b: Board, name: str, cost: str) -> "Step | None":
    """``name``'s own mana into the pool first, when its ability can only be paid with it (bench r11rog rs02: three Squirrels and
    Squirrel Girl made the four mana, the payment never taps her, and the activation was undone)."""
    if pay(b, cost, creature_ability=True, by=name) is not None:
        return None
    p = pay(b, cost, creature_ability=True)
    q = next((q for q in b.bf.get(name) or [] if p is not None and str(q.id) in p.used), None)
    return None if q is None else _floated(b, q, p, f"float {q.name}'s own mana before its ability")


def _tap_in(b: Board, sid: str, p: "Payment") -> Any:
    """The mana ability of ``sid`` that payment ``p`` uses."""
    entry = next((e for e in p.entries if e.split(":")[0] == sid), sid)
    return next((t for t in b.taps.get(sid) or [] if f"{t.source_id}:{t.index}" == entry or ":" not in entry), None)


def unseen_float(b: Board, name: str, cost: str, ability: bool = True) -> "Step | None":
    """The engine offers an ability only when it counts the mana for it, one for each tap: what Kinnan adds is not in that count. A creature
    of the payment that makes more is floated first, and the ability is offered (tr-r21 ia-seen-16 row 157: two fresh Squirrels made
    four mana, Squirrel Girl was not listed, and a won turn went into a Mockingbird), and so is a land that makes one mana for each of something
    (tr-r24 ia-seen-15 row 380: Gaea's Cradle untapped for 13, Talon Gates' {4} from the hand not listed, and the running loop was left). What a basic
    under Earthcraft is short of comes one {G} at a time (row 429: Talon Gates' {C}, the Forest and Oboro's {2}). None where the payment has no such source: the
    ability is missing for another reason then."""
    p = pay(b, cost, creature_ability=ability, by=name)
    for sid in sorted(p.used) if p is not None else ():
        q, t = b.perms.get(sid), _tap_in(b, sid, p)
        if q is not None and t is not None and len(t.units) > 1 and (q.is_creature or not q.is_land or any("for each" in str(r) for r in q.rules or [])):
            return _floated(b, q, p, f"float {q.name}'s mana: {name}'s ability is not offered yet")
    return earth_for(b, cost, creature_ability=ability, by=name)


def _floated(b: Board, q: Any, p: "Payment", why: str) -> "Step":
    t = _tap_in(b, str(q.id), p)
    colours = set().union(*(u.colors for u in t.units)) if t is not None and t.units else {"G"}
    colour = "G" if "G" in colours else sorted(colours)[0]
    return Step("float", {"id": f"mana:{q.id}", "name": q.name}, Payment([], [], Counter(), set(), [colour]), why, ability="add one mana")


def earth_step(b: Board, colour: str = "") -> "Step | None":
    """One {G} into the pool: the Forest tapped at priority, else untapped by Earthcraft for a creature. ``colour``: another basic's."""
    f = earth_lands(b).get(colour) if colour else earth_basic(b)
    if f is None:
        return None
    crew = earth_crew(b)
    if not f.tapped:
        return Step("float", {"id": f"mana:{f.id}", "name": f.name}, None, f"float {f.name}'s mana")
    c = b.choice(EARTHCRAFT, "activate")
    if c is None or not crew:
        return None
    return Step("earth", c, None, f"Earthcraft: tap {crew[0].name}, untap {f.name}", targets=[str(f.id), str(crew[0].id)])


def earth_for(b: Board, cost: str, **how) -> "Step | None":
    """The next mana through Earthcraft for a cost that nothing else pays: from a Forest, or from whichever basic's colour pays it (an Island for a cost without a
    colour: F-024, tr-r24 gf-fresh-03 s0 rows 39 and 82, four and five mana for Thrasios's {4} and a pass). Every idle creature counts, the one whose
    ability is paid as well: neither has {T}. None where it is paid already, or not even so."""
    n = sum(str(p.id) not in b.taps for p in earth_crew(b))
    if not n or pay(b, cost, **how) is not None:
        return None
    return next((earth_step(b, c) for c in sorted(earth_lands(b), key=lambda c: (c != "G", c))
                 if pay(replace(b, pool=b.pool + Counter({c: n})), cost, **how) is not None), None)


def lands_dimmed(b: Board) -> str:
    """Why no loop lives on one land's many mana: something in play lets a land that would make two or more make one {C} (Damping Sphere,
    whoever controls it). "" where nothing does."""
    from . import resources
    from types import SimpleNamespace
    view = SimpleNamespace(me=SimpleNamespace(battlefield=list(b.perms.values())), opponents=b.opps)
    return "a land tapped for two or more mana makes one {C}" if resources.lands_colourless(view) else ""


def engines(b: Board) -> list[Engine]:
    out = []
    n = b.creatures
    # Eternal Witness + Snap + Gaea's Cradle
    w_bf, w_hand = b.has(WITNESS), WITNESS in b.hand
    snap_ok = (SNAP in b.hand and w_bf) or (w_hand and (SNAP in b.gy or SNAP in b.hand))
    blue = _blue_land(b)
    lk = b.locks or {}
    lock = ""
    if lk.get("deafening"):
        lock = f"Deafening Silence ({lk['deafening'][1]}): Snap is a noncreature spell, one a turn"
    elif lk.get("hushed"):
        lock = "no noncreature spells this turn: Snap is one"
    elif lk.get("spells_left", 99) < 2:         # (without a limit the count starts at 99 and the search takes its casts off)
        lock = "one spell a turn: Snap and Eternal Witness are two"
    elif lk.get("lavinia") is not None and lk["lavinia"] < 2:
        lock = f"Lavinia: Snap's mana value 2 above our {lk['lavinia']} lands"
    dim = lands_dimmed(b)           # tr-r24 ia-seen-15 s0 row 376: a win by 47 passes was announced, Gaea's Cradle made one {C}, and the first was the last
    lock = lock or dim
    if b.has(CRADLE) and (w_bf or w_hand) and snap_ok and blue is not None:
        nn = n + (0 if w_bf else 1)
        net = nn - 4 if witness_off_cradle(b, blue) else nn - 5
        why = lock or ("" if net >= 1 else f"{nn} creatures: an iteration nets {net}" + (
            " (Cradle needs 5)" if net == nn - 4 else " (Witness is paid by tapping Cradle: Cradle needs 6)"))
        if not why and not w_bf and SNAP in b.hand and not loop_survives(b, "witness_snap_cradle", Payment([], [], Counter(b.pool), set())):
            # tr-r15 ia-fresh-02 row 115: Witness took the blue land and the Petal, and Snap stayed in hand. Until both are paid for,
            # Snap on another creature of ours, untapping the same lands, is the set-up's to find
            why = "Eternal Witness's {1}{G}{G} leaves Snap's {1}{U} unpaid"
        out.append(Engine("witness_snap_cradle", not why, net, why=why))
    else:
        miss = [x for x, ok in ((WITNESS, w_bf or w_hand), (SNAP, snap_ok), (CRADLE, b.has(CRADLE)),
                                ("a blue land", blue is not None)) if not ok]
        out.append(Engine("witness_snap_cradle", False, 0, why="missing " + ", ".join(miss)))
    # Oboro + Talon Gates + Gaea's Cradle
    talon = b.has(TALON) or TALON in b.hand
    # F-178: Kinnan and Thrasios were cast for Oboro's loop under Cursed Totem, and seven mana was lost (tr-r20 ia-fresh-01 s0 row 127)
    off = "activated abilities of creatures are switched off" if lk.get("creatures_off") else ""
    if off and (b.has(OBORO) or b.has(GIRL)):
        out += [Engine("oboro_talon_cradle", False, 0, why=off), Engine("squirrel_vitality_shangchi", False, 0, why=off)]
        return out
    if b.has(OBORO) and talon and b.has(CRADLE):
        k = 4 if any(b.has(r) for r in REDUCERS) else 5
        grows = b.has(NANTUKO)                  # landfall makes an Insect whether or not it is attached
        out.append(Engine("oboro_talon_cradle", not dim and (n - k >= 1 or (grows and n - k >= 0)), n - k, grows,
                          why=dim or ("" if n - k >= 1 else f"{n} creatures: an iteration nets {n - k}")))
    else:
        miss = [x for x, ok in ((OBORO, b.has(OBORO)), (TALON, talon), (CRADLE, b.has(CRADLE))) if not ok]
        out.append(Engine("oboro_talon_cradle", False, 0, why="missing " + ", ".join(miss)))
    run = copies(b) if b.host else []
    if run:
        out.append(Engine(COPIES, True, max(1, (run[-1] - run[0]) // (len(run) - 1)), True))
    # Squirrel Girl with a creature-mana grant and ability haste
    grant = b.has(VITALITY) or b.has(RITE)
    if b.has(GIRL) and token_yield(b):
        runs, why = squirrel_runs(b)
        out.append(Engine("squirrel_vitality_shangchi", runs, token_yield(b) * b.squirrels - (3 if reduced(b) else 4), True, why=why))
    else:
        miss = [x for x, ok in ((GIRL, b.has(GIRL)), ("Enduring Vitality or Cryptolith Rite", grant),
                                ("Shang-Chi or Samut, Hazoret's Champion", b.ability_haste)) if not ok]
        out.append(Engine("squirrel_vitality_shangchi", False, 0, why="missing " + ", ".join(miss)))
    return out


COPIES = "oboro_talon_copies"       # Oboro + Talon Gates + Springheart Nantuko on a Badgermole Cub, no Gaea's Cradle needed


def _land_yield(b: Board, p: Any) -> int:
    """Mana land ``p`` makes when it is tapped, tapped or not now."""
    from types import SimpleNamespace
    from . import resources
    ctx = SimpleNamespace(view=SimpleNamespace(me=SimpleNamespace(battlefield=list(b.perms.values()), name=""), opponents=b.opps),
                          catalogue=b.catalogue, cedh=None)
    return max((s.amount - s.cost.total for s in resources.perm_sources(ctx, p, creatures=b.creatures, check_tap=False)
                if not s.spend), default=0)


def copy_land(b: Board) -> Any:
    """The land Oboro untaps in the copies' loop: the earthbent one that makes most."""
    lands = [p for p in b.perms.values() if p.is_land and p.is_creature and p.name != TALON]
    return max(lands, key=lambda p: (_land_yield(b, p), str(p.id) in b.taps, str(p.id)), default=None)


def _is_cub(p: Any) -> bool:
    return not p.is_land and any(CUB_TAP.search(str(r).lower()) for r in p.rules or [])


def copies(b: Board, pool: Counter | None = None, used: Any = frozenset()) -> list[int]:
    """The mana after each of the loop's next four passes, or [] when it cannot be run or does not grow. A pass: Talon Gates enters
    ({4} from the hand, or the land drop), landfall pays {1}{G} for another Badgermole Cub, whose earthbend makes Talon Gates a creature
    that taps at once for one and one more a Cub; Oboro ({2}) returns Talon Gates and untaps the earthbent land, which makes one more
    than the pass before. ``pool`` and ``used``: what a payment leaves (``loop_survives``)."""
    host, talon = b.perms.get(b.host), b.perm(TALON)
    if host is None or not _is_cub(host) or not b.has(OBORO) or (talon is None and TALON not in b.hand) or \
            (b.locks or {}).get("enter_tapped") or lands_dimmed(b):
        return []
    land = copy_land(b)
    if land is None:
        return []
    pool = b.pool if pool is None else pool
    have = sum(pool.values()) + b.mana_total(exclude=set(used)) - sum(b.pool.values())       # its total counts the pool
    k, y, cubs = 1 if reduced(b) else 2, _land_yield(b, land), sum(_is_cub(p) for p in b.perms.values())
    if talon is not None:
        have -= k
        if have < 0:
            return []
        have += y
    elif not pool.get("G") and not any("G" in u.colors for sid, ts in b.taps.items() if sid not in used for t in ts for u in t.units):
        return []
    out = [have]
    for i in range(4):
        have -= 2 if i == 0 and talon is None and b.land_drop else 6
        if have < 0:
            return []
        cubs += 1
        have += 1 + cubs - k
        if have < 0:
            return []
        have += y + i + 1
        out.append(have)
    return out if out[-1] > out[-2] and out[-1] > out[0] else []


def _copy_words(pool: Any) -> tuple:
    """The pool words that pay {1}{G}: what is no green first."""
    other = next((x for x in "CWUBRG" if (Counter(pool) - Counter("G")).get(x)), "G")
    return POOL_WORDS[other], POOL_WORDS["G"]


def copies_step(b: Board) -> "Step | str":
    """The next action of the copies' loop. The mana floats before the land is untapped or returned, and before Talon Gates enters:
    landfall's {1}{G} is then paid from the pool, whatever the engine would have tapped for it."""
    from .rog_setup import _float_step
    land, talon = copy_land(b), b.perm(TALON)
    lid = str(land.id) if land is not None else ""

    def floats(p, why):
        t = max(b.taps[str(p.id)], key=lambda t: (len(t.units), any("G" in u.colors for u in t.units), -t.index))
        colours = t.units[0].colors
        want = "U" if "U" in colours and not b.has(THRASIOS) and not b.pool.get("U") else "G" if "G" in colours else sorted(colours)[0]
        return _float_step(b, str(p.id), f"{t.source_id}:{t.index}" if t.n_abilities > 1 else str(t.source_id), want, why)
    if lid in b.taps:
        return floats(land, "Oboro untaps it")
    if talon is not None:
        c = b.choice(OBORO, "activate")
        p = pay_forced(b, "{1}" if reduced(b) else "{2}", [x for x in (str(talon.id),) if x in b.taps], creature_ability=True, by=OBORO)
        if c is None or p is None:
            return "Oboro's ability is not offered" if c is None else "Oboro's ability cannot be paid"
        return Step("oboro", c, p, f"Oboro: return Talon Gates, untap {land.name}", targets=[lid, str(talon.id)], ability="untap target land")
    if sum(b.pool.values()) < (2 if b.land_drop else 6) or not b.pool.get("G"):
        free = [b.perms[sid] for sid, ts in b.taps.items() if sid in b.perms and any(t.units and not t.units[0].restricted for t in ts)]
        if not free:
            return "Talon Gates and the copy cannot be paid"
        return floats(max(free, key=lambda p: (max(len(t.units) for t in b.taps[str(p.id)]), str(p.id))), "Talon Gates enters")
    if b.land_drop:
        c = b.choice(TALON, "land")
        return "Talon Gates is not offered" if c is None else Step("talon", c, None, "play Talon Gates, copy Badgermole Cub",
                                                                   ability="play talon gates", copy=True, tail=_copy_words(b.pool))
    c, hold = b.choice(TALON, "activate") or b.choice(TALON), Counter({"G": 1})
    other = next((x for x in "CWUBRG" if (b.pool - hold).get(x)), "G")
    p = pay(b, "{4}", pool=b.pool - hold - Counter({other: 1}), avoid=set(b.taps))
    if c is None or p is None:
        return "Talon Gates is not offered from the hand" if c is None else "Talon Gates' {4} cannot be paid"
    words = (POOL_WORDS[other], POOL_WORDS["G"])
    p.pool = p.pool + hold + Counter({other: 1})
    return Step("talon", c, p, "Talon Gates' {4}: onto the battlefield from the hand, copy Badgermole Cub", ability="from your hand", copy=True, tail=words)


def witness_off_cradle(b: Board, blue=None) -> bool:
    """Whether the Witness loop reaches its N - 4 phase: Snap taps Gaea's Cradle with Eternal Witness on the
    battlefield (N green) and Witness is paid from the pool or other sources. Otherwise Witness is paid by tapping
    Cradle while it is on the stack (N - 1 green) and Snap from the pool, every iteration: N - 5 (tr-r08fix-int
    g03-29e9 RogThras rows 1534-1586: Snap on 'GREEN, Island', Witness on 'GREEN, Gaea's Cradle', the pool stuck at
    1-2 green). Once Witness is paid off Cradle the pool keeps it so (each iteration nets N - 4 >= 1 more)."""
    blue = blue if blue is not None else _blue_land(b)
    cid = _cradle_id(b)
    keep = {x for x in (cid, str(blue.id) if blue is not None else "") if x}
    if b.has(WITNESS) and cid in b.taps:
        # Snap next, Cradle untapped: its N green (less Snap's {1}) and the pool pay Witness
        return sum(b.pool.values()) + b.creatures - 1 >= 3
    # Witness to cast (from hand, or after a Snap paid from the pool): {1}{G}{G} without Cradle or the blue land,
    # plus Snap's {1} first when Witness is still on the battlefield
    cost = "{2}{G}{G}" if b.has(WITNESS) else "{1}{G}{G}"
    return pay(b, cost, avoid=keep) is not None


def witness_payment(b: Board) -> Payment | None:
    """Eternal Witness's {1}{G}{G}: off Gaea's Cradle and the blue land when the pool and other sources pay (Snap
    then taps Cradle with Witness on the battlefield), otherwise Cradle first, the blue land (Snap's {U}) last
    (witness_off_cradle)."""
    blue = _blue_land(b)
    cid = _cradle_id(b)
    keep = {x for x in (cid, str(blue.id) if blue is not None else "") if x}
    bid = {str(blue.id)} if blue is not None else set()
    return pay(b, "{1}{G}{G}", avoid=keep) or pay(b, "{1}{G}{G}", avoid=bid, prefer=(cid,)) or \
        pay(b, "{1}{G}{G}", prefer=(cid,))


def chatter_kick(b: Board) -> Step | None:
    """F-074: Squirrel Girl with the mana grant and ability haste assembled, but too few Squirrels for the
    activations to pay for themselves (squirrel_runs): Chatterstorm ({1}{G}: a Squirrel and a copy per spell cast
    before it this turn) when its Squirrels make the doubling run away. The engine then runs on the next decision
    and simulate takes its finisher (or the dig)."""
    if not (b.has(GIRL) and (b.has(VITALITY) or b.has(RITE)) and b.ability_haste) or not chatter_ok(b):
        return None
    if (b.locks or {}).get("deafening") or squirrel_runs(b)[0]:
        return None
    c = b.castable(CHATTERSTORM)
    p = pay(b, "{1}{G}", avoid={sid for sid, q in b.perms.items() if q.name == GIRL}) if c is not None else None
    if p is None:
        return None
    m = b.mana_total(creature_ability=True) - 2
    if not _squirrels_run(b, m, b.squirrels + 1 + b.storm, 1)[0]:
        return None
    return Step("chatter", c, p, f"Chatterstorm: {b.storm + 1} Squirrels start Squirrel Girl's doubling "
                                 f"({b.squirrels} now, {m} mana after it)")


# ---- Candelabra of Tawnos / Magus of the Candelabra: Gaea's Cradle untapped once a turn each ---------------------------

def untappers(b: Board) -> list:
    """Our untapped Candelabra of Tawnos / Magus of the Candelabra ('{X}, {T}: Untap X target lands.') that can untap
    Gaea's Cradle now: Magus is a creature, so its {T} needs it free of summoning sickness or Shang-Chi / Samut's
    ability haste; none under 'Can't use activated abilities' (Collector Ouphe). Empty without Cradle or with fewer
    than two creatures (Cradle's N - 1 is the gain)."""
    if not b.has(CRADLE) or b.creatures < 2:
        return []
    out = []
    for name in UNTAPPERS:
        for p in b.bf.get(name, []):
            if p.tapped or any("can't use activated abilities" in str(r).lower() for r in p.rules or []):
                continue
            if name == MAGUS and p.summoning_sick and not b.ability_haste and not p.has("haste"):
                continue
            out.append(p)
    return out


def untap_bonus(b: Board) -> int:
    """Mana the untappers add this turn: Gaea's Cradle's N again for X = 1 each, N - 1 net."""
    return 0 if lands_dimmed(b) else len(untappers(b)) * max(0, b.creatures - 1)


def untap_step(b: Board, line: str = "") -> Step | None:
    """Candelabra (or Magus), X = 1, target Gaea's Cradle. Cradle untapped: the payment taps Cradle itself (N green,
    one pays X, N - 1 float) and the ability untaps it again; Cradle tapped: X from the pool or a source outside the
    loop's reserve. The engine must offer the activation (it checks summoning sickness and the {T})."""
    cid = _cradle_id(b)
    if not cid:
        return None
    for p in untappers(b):
        c = next((c for c in b.choices if str(c.get("id")) == str(p.id) and c.get("action") == "activate"), None)
        if c is None:
            continue
        if cid in b.taps:
            e = _entry(b, cid)
            if e is None:
                continue
            pool = Counter(b.pool)
            pool["G"] += b.creatures - 1
            pay_ = Payment([], [e], +pool, {cid}, [])
        else:
            pay_ = pay_outside(b, line, "{1}") if line else pay(b, "{1}", avoid={str(p.id)})
        if pay_ is None:
            continue
        return Step("untap", c, pay_, f"{p.name}: X=1, untap Gaea's Cradle (+{b.creatures - 1} mana)",
                    targets=[cid], x=1, ability="untap")
    return None


def oboro_step(b: Board, line: str = "", kill: frozenset[str] | None = None) -> Step | None:
    """Oboro Breezecaller as mana for Thrasios's draws: '{2}, Return a land: Untap target land' on the land that makes most, when that is
    more than the ability costs and the draw is payable after it. The land returned makes one mana less next turn, for a card now:
    a tapped one, no piece of a line, not our only blue land while the line needs it; what stays pays for a draw next turn too.
    With ``kill`` (what a payment may not tap) the mana is for a win this turn: any land may go, and no draw has to follow."""
    o, c = b.perm(OBORO), b.choice(OBORO, "activate")
    lands = [p for p in b.perms.values() if p.is_land]
    if o is None or c is None or len(lands) < 2:
        return None
    made = {str(p.id): _land_yield(b, p) for p in lands}
    land = max(lands, key=lambda p: (made[str(p.id)], str(p.id)))
    cost = "{1}" if reduced(b) else "{2}"
    if made[str(land.id)] <= int(cost[1]):
        return None
    pieces = {x for ln in table()[0].values() for pc in ln.pieces if pc not in ("blue land", "basic land") for x in ln.slot_cards(pc)}
    blue = _blue_land(b) if line == "witness_snap_cradle" else None
    rest = sum(max((len(t.units) for t in opts), default=0) for sid, opts in b.taps.items() if sid not in made)
    back = [p for p in lands if p is not land and (kill is not None or p is not blue and p.name not in pieces and not (p.is_creature and p.power)
            and sum(made.values()) - made[str(p.id)] + rest >= int(draw_ability(b)[1]))]
    for p in sorted(back, key=lambda p: (kill is not None and p.is_creature, not p.tapped, made[str(p.id)], p.name))[:2]:
        forced = [str(q.id) for q in (p, land) if str(q.id) in b.taps]
        paid = pay_forced(b, cost, forced, creature_ability=True, by=OBORO, avoid=kill or frozenset())
        if paid is None:
            continue
        after = replace(b, pool=paid.pool + Counter({"G": made[str(land.id)]}), taps={s: t for s, t in b.taps.items() if s not in paid.used})
        if kill is not None or pay(after, draw_ability(b), creature_ability=True, by=THRASIOS) is not None:
            from .rog_setup import _float_step
            have = sum(b.pool.values())
            for sid in forced:
                if have >= int(cost[1]):                    # the pool pays it all: the engine would never tap this land, and its mana is lost
                    t = max(b.taps[sid], key=lambda t: len(t.units))
                    colours = t.units[0].colors
                    return _float_step(b, sid, f"{t.source_id}:{t.index}" if t.n_abilities > 1 else str(t.source_id),
                                       "G" if "G" in colours else sorted(colours)[0], "Oboro untaps or returns it")
                have += made[sid]
            return Step("oboro", c, paid, f"Oboro: return {p.name}, untap {land.name} (+{made[str(land.id)] - int(cost[1])} mana)",
                        targets=[str(land.id), str(p.id)], ability="untap target land", x=made[str(land.id)] - int(cost[1]))
    return None


LAND_UNTAP = re.compile(r"^(\{[1-9WUBRG]\}), \{T\}: Untap (?:another )?target (land|(?:legendary )?permanent)\.", re.I)


def land_untap_step(b: Board, avoid: frozenset[str] = frozenset()) -> Step | None:
    """A permanent of ours that untaps a land for one mana and its own tap (Deserted Temple; Minamo for a legendary land; Formidable Speaker for any
    permanent), on the land that makes most, when that is more than the ability takes (tr-r18 ia-seen-06 row 133; tr-v9 ia-seen-13 row 325). A land's other ability is sent without a
    mana plan (the bridge would take its mana ability), so the target's mana floats first, in an action of its own."""
    made = {str(p.id): _land_yield(b, p) for p in b.perms.values() if p.is_land}
    for u in sorted(b.perms.values(), key=lambda p: str(p.id)):
        m = next((m for r in u.rules or [] for m in [LAND_UNTAP.match(str(r))] if m), None)
        c = next((c for c in b.choices if str(c.get("id")) == str(u.id) and c.get("action") == "activate"), None) if m and not u.tapped else None
        lands = [p for p in b.perms.values() if p.is_land and p is not u and ("legendary" not in m[2].lower() or _legendary(b, p))] if c else []
        land = max(lands, key=lambda p: (made[str(p.id)], str(p.id)), default=None)
        own = made.get(str(u.id), int(str(u.id) in b.taps))         # what its own tap would make (a creature under Cryptolith Rite, too)
        if land is None or made[str(land.id)] <= 1 + own:
            continue
        after = replace(b, taps={s: t for s, t in b.taps.items() if s != str(u.id)})       # its own tap is the cost
        paid = pay_forced(after, m[1], [str(land.id)] if str(land.id) in b.taps else [], by=u.name, avoid=avoid)
        if paid is not None:
            gain = made[str(land.id)] - 1 - own
            if str(land.id) in b.taps:
                return Step("float", {"id": f"mana:{land.id}", "name": land.name}, None, f"float {land.name}'s mana before {u.name} untaps it",
                            x=gain)
            return Step("untap", c, paid, f"{u.name}: untap {land.name} (+{gain} mana)", targets=[str(land.id)], ability="untap", x=gain)
    return None


def _after_untap(b: Board, s: Step) -> Board:
    """The board once a step of ``oboro_step`` or ``land_untap_step`` is done, the land's new mana floating."""
    land = b.perms[s.choice["id"].split(":", 1)[1] if s.kind == "float" else s.targets[0]]
    pool = Counter(b.pool if s.kind == "float" else s.payment.pool) + Counter({"G" if land.name == CRADLE else "C": _land_yield(b, land)})
    used = {str(land.id)} | (set() if s.kind == "float" else set(s.payment.used))
    perms, gone = dict(b.perms), None
    if s.kind == "oboro":
        gone = perms.pop(s.targets[1])
        used.add(s.targets[1])
    elif s.kind == "untap":
        u = str(s.choice["id"])
        perms[u] = replace(perms[u], tapped=True)
        used.add(u)
    bf: dict[str, list] = {}
    for p in perms.values():
        bf.setdefault(p.name, []).append(p)
    return replace(b, pool=pool, perms=perms, bf=bf, taps={i: t for i, t in b.taps.items() if i not in used},
                   creatures=b.creatures - (gone is not None and bool(gone.is_creature)))


def finale_mana(b: Board) -> tuple[Step, int] | None:
    """The first step, and X, of a finite chain of land untaps after which Finale of Devastation kills this turn, no engine needed
    (tr-r19 ia-seen-03 s3 row 188: Gaea's Cradle for 19, twice through Oboro, X = 35 for four attackers against three opponents without
    an untapped creature; the mana went into Squirrels that could not attack). None when it kills already or never does."""
    x_min, first, now = max([10] + list(b.lives)), None, b
    for _ in range(16):
        keep = frozenset(attacker_ids(now) | x_suspects(now))
        s = land_untap_step(now, keep) or oboro_step(now, kill=keep)
        if s is None:
            return None
        first, now = first or s, _after_untap(now, s)
        if attackers_now(now, True) + 1 >= finale_need(now):
            got = finale_payment(now, x_min)
            if got is not None:
                return first, got[0]
    return None


def _legendary(b: Board, p: Any) -> bool:
    e = (b.catalogue.get(p.name) if b.catalogue is not None else None) or {}
    return "Legendary" in [*(e.get("supertypes") or []), *(e.get("types") or [])] or str(e.get("type_line") or "").startswith("Legendary")


# ---- the turn simulation ------------------------------------------------------------------------------------------------

GATHERED = "all pieces this turn's mana finds"
RUSHED = "mana for the draws that find the last piece this turn"
CROWDED = "the most this turn's mana casts, Earthcraft's with it"
PAYABLE = "every step of it is payable now"
HASTE = "the Squirrels need haste, not more cards"
ATTACKED = "this turn's attack is over: the finisher waits for the next"


@dataclass
class Plan:
    kind: str                               # "win", "dig" or "none"
    line: str                               # the engine line (or "" without one)
    finisher: str                           # the finisher line ("finale_haste", "samut_squirrel_army", "chatter_army",
    #                                         "thrasios_dig", "assemble")
    reason: str
    doublings: int = 0                      # Squirrel Girl activations the finisher needs
    x: int = 0                              # Finale's X (or the X of the tutor finding Samut)
    budget: int = 0                         # decisions the plan needs (estimate)
    route: str = ""                         # how Samut arrives: "Samut, Hazoret's Champion" (cast) or the tutor
    storm: int = 0                          # Chatterstorm: storm copies (spells cast before it) the finisher needs
    then: str = ""                          # a dig before a verified kill (draw the deck first): the kill's finisher
    bodies: int = 0                         # M2: attackers Finale (held in hand) is short: the dig casts bodies
    back: str = ""                          # the finisher in the graveyard that ``route`` returns to our hand (return_ways)
    away: tuple = ()                        # opponents this turn's damage cannot reach: the kill of the others is no win
    step: Any = None                        # "unlock": the answer that takes a lock away first (rog_setup.unlock)
    sure: bool = False                      # ... and what follows it is a verified win

    def summary(self) -> str:
        head = {"setup": "sets up an engine that runs this turn", "win": "wins this turn", "dig": "digs (not a verified win)", "none": "no line this turn"}[self.kind]
        if self.away and (self.kind == "win" or self.then):
            head = f"kills all but {', '.join(self.away)} this turn (protected by The One Ring)"
            return f"{head}: {self.line or 'attack'} + {self.then or self.finisher}; {self.reason}"
        if self.kind == "dig" and self.then:
            head = f"digs the deck first, then wins this turn ({self.then} verified)"
        elif self.finisher == "unlock" and self.sure:
            head = "wins this turn once a lock is gone"
        elif self.kind == "dig" and self.finisher == "army":
            head = "prepares an attack for next turn"
        elif self.kind == "dig" and self.finisher == "assemble":
            head = "digs (not a verified win): assembles a finisher"
        elif self.kind == "setup" and ("mana source" in self.reason or self.reason in (GATHERED, CROWDED, RUSHED)):
            head = "develops"
        elif self.kind == "setup" and "next turn" in self.reason:
            head = "prepares an engine for next turn"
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


def tokens_enter_tapped(b: Board) -> bool:
    """An opposing permanent makes our creatures (so Squirrel Girl's tokens) enter tapped: they cannot attack this turn."""
    return bool((b.locks or {}).get("enter_tapped"))


def lethal_now(b: Board, haste: bool) -> bool:
    """THE goal test of the Squirrel army (planner and executor share it): our untapped attackers (summoning-sick ones
    only with haste) kill EVERY living opponent, by combat.py's per-opponent assignment (the one that declares the
    attack), not by the sum of the life totals. Without the opponents' objects (a hand-built board) the sum test."""
    if not b.lives:
        return False
    from .combat import MAX_OPPONENTS
    if b.opps and len(b.opps) <= MAX_OPPONENTS:
        from . import combat
        pool = sorted((p for ps in b.bf.values() for p in ps if p.is_creature and not p.tapped and not p.has("defender")
                       and (haste or b.haste_all or not p.summoning_sick or p.has("haste")) and combat._dmg(p) > 0),
                      key=combat._dmg, reverse=True)
        return bool(pool) and combat._allocate(pool, tuple(sorted(b.opps, key=lambda o: o.life))) is not None
    return attack_power(b, haste) >= sum(b.lives)


def already_lethal(b: Board) -> bool:
    """Our attack this turn already deals at least every living opponent's life past all blockers (combat.py
    splits it)."""
    return lethal_now(b, False)


def army_need(b: Board) -> int:
    """1/1 hasty attackers that kill every living opponent past their blockers (a blocker stops one)."""
    return sum(life + k for life, k in zip(b.lives, b.blockers))


def doublings_for(squirrels: int, extra: int) -> int:
    """Squirrel Girl activations that add at least ``extra`` Squirrels starting from ``squirrels``."""
    if extra <= 0:
        return 0
    s = max(1, squirrels)
    return max(1, math.ceil(math.log2((s + extra) / s)))


def samut_ready(b: Board) -> bool:
    """Samut, Hazoret's Champion (haste for our creatures) on the battlefield or in hand."""
    return b.has(SAMUT) or SAMUT in b.hand


def finisher_in_library(b: Board) -> list[str]:
    lib = b.library
    ok = lambda c, want="": not noncreature_ok(b, c, _mv(b, want) if want else 0)  # noqa: E731
    finale = not finale_ok(b)
    held = FINALE in b.hand and finale
    out = [FINALE] if FINALE in lib and finale else []
    if held and GIRL in lib:
        out.append(GIRL)                    # Finale in hand: Squirrel Girl's army then Finale's haste (tr-r04 b5cf)
    if SAMUT in lib and (b.has(GIRL) or GIRL in b.hand or GIRL in lib):
        out.append(SAMUT)
    if SAMUT in lib and SAMUT not in out and any(p.name == NANTUKO for p in b.perms.values()):
        out.append(SAMUT)                   # the loop's landfall makes the attackers (haste_attack)
    if GIRL in lib and (samut_ready(b) or RHYTHM in b.gy and SAMUT in lib and ok(RHYTHM, SAMUT)) and GIRL not in out:
        out.append(GIRL)                    # Samut drawn (tr-r07 846b row 209): Squirrel Girl is the other half
    if CHATTERSTORM in lib and ok(CHATTERSTORM) and (held and not (b.locks or {}).get("deafening") or samut_ready(b)):
        out.append(CHATTERSTORM)            # tokens with haste from Finale or Samut (the Witness loop's storm)
    if SAMUT in lib or FINALE in lib and finale:
        out += [t for t in sorted(lib & {CHORD, RHYTHM}) if ok(t, SAMUT)]
    if SAMUT in b.hand and b.has(GIRL) and not b.haste_all and not held:
        out += red_sources(b, lib)          # Samut waits for her {R}
    if GSZ in lib and GIRL in lib and samut_ready(b) and ok(GSZ, GIRL):
        out.append(GSZ)
    if WITNESS in lib and WITNESS not in out and returned_finisher(b):
        out.append(WITNESS)                 # she returns the finisher that is in the graveyard
    if returned_finisher(b):                # and what makes her enter: a clone beside her, a search that finds one of the two
        own = clones(b) if b.has(WITNESS) else []
        out += [n for n in own if n in lib and n not in out and paid_by_engine(b, _cost_of(b, n))]
        out += [t for t in sorted(lib & {CHORD, RHYTHM, GSZ}) if t not in out and any(
            c in lib and tutor_finds(table()[1][t], c, b.catalogue) and ok(t, c) for c in [WITNESS, *own])]
    return out


def returned_finisher(b: Board) -> str:
    """The card in our graveyard that Eternal Witness returns to finish: Finale, or the half of Samut and Squirrel Girl we lack."""
    if FINALE in b.gy and not finale_ok(b):
        return FINALE
    if b.has(GIRL) and SAMUT in b.gy and not samut_ready(b):
        return SAMUT
    return GIRL if GIRL in b.gy and samut_ready(b) and not b.has(GIRL) else ""


def clones(b: Board) -> list[str]:
    """The cards of our hand and library that enter as a copy of any creature on the battlefield, whatever was paid for them (not Mockingbird)."""
    return sorted({n for n in [*b.hand, *b.library] if any(CLONE.search(str(r)) and "mana spent" not in str(r) for r in (
        (b.catalogue.get(n) if b.catalogue is not None else None) or {}).get("rules") or [])})


def paid_by_engine(b: Board, cost: str, x: int = 0) -> bool:
    """Whether the engine's green and one tap of our other sources pay ``cost``: its colours are counted, not only named ({U}{U} with one blue source)."""
    return pay_any(replace(b, pool=b.pool + Counter({"G": 20 + x})), "", cost, x=x) is not None


def return_ways(b: Board) -> list[Way]:
    """Every way to have Eternal Witness enter, the cheapest first: herself, a clone beside her, or a creature tutor for either."""
    got = ways(b, WITNESS) + ([w for n in clones(b) for w in ways(b, n)] if b.has(WITNESS) else [])
    got = [w for w in got if w.zone != "copy" and w.name != FINALE and paid_by_engine(b, w.cost, w.x)]
    return sorted(got, key=lambda w: (w.name != WITNESS, _cost_mv(w.cost.replace("{X}", "")) + w.x, w.name))


def finale_returns(b: Board, line: str) -> bool:
    """The Eternal Witness loop runs and Finale of Devastation lies in our graveyard: the finisher needs no draw, she brings it back
    (tr-r22 ia-fresh-08 s0 rows 183 to 256: Finale, spent on a piece of the loop the turn before, lay there while Thrasios looked for one)."""
    return line == "witness_snap_cradle" and FINALE in b.gy and FINALE not in b.hand and not finale_ok(b)


def finale_back(b: Board, line: str, x: int) -> Step | str:
    """Eternal Witness returns Finale instead of Snap once what she leaves pays it at ``x`` without its attackers; until then the loop makes
    mana."""
    step = engine_step(b, line)
    if not isinstance(step, Step) or step.kind != "witness" or finale_cushion(b, line)[0]:
        return step
    left = replace(b, pool=Counter(step.payment.pool), taps={s: t for s, t in b.taps.items() if s not in step.payment.used})
    return replace(step, text="cast Eternal Witness, return Finale of Devastation", names=[FINALE]) if finale_payment(left, x) is not None else step


def colours_of(b: Board, card: str) -> set[str]:
    """The colours of mana ``card`` in hand makes this turn once it is cast: its own abilities, or what it grants a creature that can tap."""
    from types import SimpleNamespace
    from ..generalist.view import Perm
    from . import resources
    e = (b.catalogue.get(card) if b.catalogue is not None else None) or {}
    if "Land" in (e.get("types") or []):
        return set()
    rules = [str(r) for r in e.get("rules") or []]
    if any(CREATURE_MANA.search(r.lower()) for r in rules) and any(
            q.is_creature and not q.tapped and (b.ability_haste or not q.summoning_sick or q.has("haste")) for q in b.perms.values()):
        return set("WUBRG")
    if "Creature" in (e.get("types") or []):
        return set()
    p = Perm(id="new", name=card, controller="", rules=rules, card=e)
    ctx = SimpleNamespace(view=SimpleNamespace(me=SimpleNamespace(battlefield=[*b.perms.values(), p], name=""), opponents=b.opps),
                          catalogue=b.catalogue, cedh=None)
    out = {c for s in resources.perm_sources(ctx, p, creatures=b.creatures) if not s.cost.total and not s.spend for c in s.colours}
    return out | ({"R"} if card == "Mox Amber" and b.has(ROGRAKH) else set())


def colour_card(b: Board, need: str) -> str:
    """A card in hand that makes the colours ``need`` this turn, the cheapest. A Mox Diamond without a land in hand goes to the graveyard."""
    land = any("Land" in _types(b, h) for h in b.hand)
    got = [h for h in b.hand if need and set(need) <= colours_of(b, h) and not noncreature_ok(b, h) and (land or LAND_FOR_IT not in _rules(b, h))]
    return min(got, key=lambda h: (_mv(b, h), h), default="")


def army_ready(b: Board, spare: int = 0) -> bool:
    """Whether our untapped creatures but ``spare`` Squirrels would kill every opponent if they could all attack."""
    gone = {str(p.id) for p in [p for p in b.perms.values() if p.is_creature and not p.tapped and is_squirrel(p) and p.name != GIRL][:spare]}
    left = {n: [p for p in ps if str(p.id) not in gone] for n, ps in b.bf.items()}
    return lethal_now(replace(b, bf=left, haste_all=True), True)


def red_sources(b: Board, names) -> list[str]:
    """Cards among ``names`` that would make {R} this turn: a cheap artifact, or a creature-mana grant."""
    out = []
    for n in sorted(names):
        e = (b.catalogue.get(n) if b.catalogue is not None else None) or {}
        text = " ".join(str(r) for r in e.get("rules") or [])
        makes = "Add" in text and ("{R}" in text or "any color" in text or "any one color" in text)
        if makes and ("Artifact" in (e.get("types") or []) and _mv(b, n) <= 1 or n in (RITE, VITALITY) and
                      (b.ability_haste or SHANGCHI in b.hand)):
            out.append(n)
    return out


def chatter_iters(b: Board, line: str, copies: int) -> int | None:
    """Witness + Snap iterations before Chatterstorm has ``copies`` storm copies: each iteration casts Snap and Eternal
    Witness (storm +2), counted from our own casts this turn (b.storm: a floor, opponents' spells only add). None when
    the storm cannot grow (no Witness loop) and is short."""
    short = copies - b.storm
    if short <= 0:
        return 0
    if line != "witness_snap_cradle":
        return None
    return math.ceil(short / 2)


def chatter_ok(b: Board) -> bool:
    """Chatterstorm ({1}{G}, sorcery: one 1/1 Squirrel and a copy per spell cast before it) can make attackers: in hand,
    allowed under the opposing locks, tokens untapped."""
    return CHATTERSTORM in b.hand and not noncreature_ok(b, CHATTERSTORM) and not tokens_enter_tapped(b)


def _kill_plan(b: Board, eng: Engine | None, line: str, per_iter: int, reasons: list[str]) -> Plan | None:
    """A kill this turn with exact arithmetic (Finale of Devastation; Samut with the Squirrel army; Samut with
    Chatterstorm's storm tokens), a terminal 'none' (the kill exists but the interactions do not cover it), or None."""
    unbounded = eng is not None
    lives_max = max(b.lives)
    lk = b.locks or {}
    # Finale of Devastation in hand: X >= 10 and >= every life total; Squirrel Girl's or Chatterstorm's tokens add
    # hasty attackers
    no = finale_ok(b) if FINALE in b.hand else ""
    back = finale_returns(b, line)
    if no:
        reasons.append(f"Finale of Devastation cannot be cast: {no}")
    elif FINALE in b.hand or back:
        x = max(10, lives_max)
        # the Witness loop between Snap and the recast (tr-r07 13f8 RogThras1 rows 471-476: 'Finale X=27: 8 attackers'
        # while Witness was on the battlefield, 7 once Snap had bounced it, and the verified kill became a dig): the
        # bounced Witness is the loop's next cast and an attacker under Finale's haste
        pending = 1 if (line == "witness_snap_cradle" and WITNESS in b.hand and not b.has(WITNESS)) else 0
        short = finale_need(b) - (attackers_now(b, True) + 1 + pending)
        d = doublings_for(b.squirrels, short) if short > 0 and b.has(GIRL) and not tokens_enter_tapped(b) else 0
        chat, storm, s_iters = False, 0, 0
        if short > 0 and not d and chatter_ok(b) and not lk.get("deafening"):
            # Chatterstorm: one Squirrel and a copy per earlier spell this turn; Finale gives them haste
            got = chatter_iters(b, line, short - 1)
            if got is not None and (unbounded or got == 0):
                chat, storm, s_iters = True, short - 1, got
        if short <= 0 or d or chat:
            have = b.mana_total() + untap_bonus(b)
            if not unbounded and not d and not chat and have < 2 + x:
                # below every life total X still kills with several attackers for one opponent (combat.py's assignment), and lands that
                # untap make more mana before it
                got = finale_payment(b, x)
                more = finale_mana(b) if got is None else None
                x = got[0] if got is not None else more[1] if more is not None else x
                have = 2 + x if more is not None else have
            mana = 2 + x + 4 * d + (2 if chat else 0) + (3 if back else 0)
            if not unbounded and have >= mana and not d and not chat and finale_payment(b, x) is None and finale_mana(b) is None:
                # the mana is there only by tapping the attackers (tr-r07 d0d9 row 375): counted after the payment
                reasons.append(f"Finale X={x}: {have} mana only by tapping attackers it needs "
                               f"({finale_need(b)} needed past blockers)")
            elif unbounded or have >= mana:
                iters = 0 if have >= mana else math.ceil((mana - have) / max(1, eng.net))
                iters = max(iters, s_iters, 1 - pending if back else 0)
                need = COST["finale"] + d * COST["squirrel"] + iters * per_iter + COST["attack"] + \
                    ((COST["cast"] + short) if chat else 0)
                how = (f"; Chatterstorm with {storm} storm copies" if chat else "") + ("; Eternal Witness returns it" if back else "")
                if need <= _kill_budget(b):
                    return Plan("win", line if iters or back else "", "finale_haste",
                                f"Finale X={x}: {attackers_now(b, True) + 1 + pending + (2 ** d - 1) * max(1, b.squirrels) * (d > 0)} "
                                f"attackers for {finale_need(b)} needed; {d} doublings, {iters} iterations{how}", d, x,
                                need, storm=storm)
                return Plan("none", line, "finale_haste", f"interaction budget: Finale needs about {need}, "
                                                          f"{b.budget} left", d, x, need)
        elif short > 0:
            reasons.append(f"Finale: {short} attackers short and " + (
                f"new tokens enter tapped ({b.locks['enter_tapped']})" if b.has(GIRL) and tokens_enter_tapped(b)
                else "no Squirrel Girl"))
    # haste (Samut, Hazoret's Champion on the battlefield, castable, or found onto the battlefield by a creature
    # tutor with X = 2) with Squirrel Girl
    route, route_cost = "", 0
    if b.has(GIRL) and not b.haste_all:
        if SAMUT in b.hand and b.castable(SAMUT) is not None and pay(b, "{1}{R}") is not None:
            route, route_cost = SAMUT, 2
        elif SAMUT in b.library:
            w = next((w for w in ways(b, SAMUT) if way_choice(b, w) is not None and pay(b, w.cost, x=w.x) is not None), None)
            if w is not None:
                route, route_cost = w.name, w.x + _cost_mv(w.cost.replace("{X}", ""))
    if b.has(GIRL) and (b.haste_all or route) and tokens_enter_tapped(b) and not lethal_now(b, True):
        # the doublings add Squirrels that enter tapped (Spider-Woman, Stunning Savior): no hasty attackers come of them
        reasons.append(f"Squirrel army: new tokens enter tapped ({b.locks['enter_tapped']}) and the untapped "
                       f"attackers are not lethal")
    elif b.has(GIRL) and (b.haste_all or route):
        extra = 0 if lethal_now(b, True) else max(1, sum(b.lives) - attack_power(b, True))
        # creatures that tap for mana (Enduring Vitality, Cryptolith Rite) do not attack: count every mana spent
        # as one attacker lost; in the Squirrel engine 4 of each batch pay the next activation
        # (Earthcraft taps its attackers for mana too)
        grant = b.has(VITALITY) or b.has(RITE) or (earth_mana(b) > 0 and squirrel_payable(b))
        d = doublings_for(b.squirrels, extra)
        for _ in range(3):
            d = doublings_for(b.squirrels, extra + ((4 * d + route_cost) if grant else 0))
        mana = 4 * d + route_cost
        have = b.mana_total(creature_ability=True) + untap_bonus(b) + earth_mana(b)
        pay_why = "" if grant else army_unpayable(b, d)
        if pay_why and untap_bonus(b):
            # Candelabra / Magus untapping Gaea's Cradle between activations: N - 1 more green each (primer gap 4.3)
            pay_why = army_unpayable(replace(b, pool=b.pool + Counter({"G": untap_bonus(b)})), d)
        if pay_why:
            reasons.append(f"Squirrel army: {pay_why}")
        elif unbounded or have >= mana:
            iters = 0 if have >= mana or line == "squirrel_vitality_shangchi" else \
                math.ceil((mana - have) / max(1, eng.net))
            need = d * COST["squirrel"] + iters * per_iter + COST["attack"] + (COST["cast"] if route else 0)
            if need <= _kill_budget(b):
                how = {"": "", SAMUT: "; cast Samut"}.get(route, f"; {route} X=2 for Samut")
                return Plan("win", line, "samut_squirrel_army",
                            f"{d} Squirrel Girl activations for {sum(b.lives)} hasty power past blockers{how}",
                            d, 2 if route and route != SAMUT else 0, need, route)
            reasons.append(f"Squirrel army needs about {need} interactions, {b.budget} left")
        else:
            reasons.append(f"Squirrel army: {mana} mana needed, {have} available and no engine")
    # Samut's haste with Chatterstorm's storm tokens (the Witness loop casts two spells an iteration)
    if chatter_ok(b) and samut_ready(b) and unbounded and not lk.get("deafening") and \
            (b.haste_all or pay_outside(b, line, "{1}{R}") is not None):
        tokens = 0 if lethal_now(b, True) else max(1, sum(b.lives) - attack_power(b, True)) + sum(b.blockers)
        got = chatter_iters(b, line, tokens - 1)
        if tokens and got is not None:
            need = got * per_iter + 2 * COST["cast"] + tokens + COST["attack"]
            if need <= _kill_budget(b):
                return Plan("win", line, "chatter_army", f"Chatterstorm with {tokens - 1} storm copies: {tokens} hasty "
                                                         f"Squirrels for {sum(b.lives)} life past blockers; {got} "
                                                         f"iterations" + ("" if b.haste_all else "; cast Samut"),
                            budget=need, storm=tokens - 1, route="" if b.haste_all else SAMUT)
            reasons.append(f"Chatterstorm army needs about {need} interactions, {b.budget} left")
    return None


# ---- a card from where it lies, and the plain attack with haste ----------------------------------------------------------

GY_CAST = re.compile(r"^(harmonize|flashback) ((?:\{[^}]+\})+)(?=[ (]|$)", re.I)     # a cost of mana alone
HASTE_ATTACK = "haste_attack"


@dataclass
class Way:
    """A cast that puts ``want`` where it is wanted: the card itself, or a creature tutor onto the battlefield (``x``)."""
    name: str
    zone: str                               # "hand", "graveyard", "command"; "copy": a permanent of ours becomes it
    cost: str
    want: str
    x: int = 0
    ability: str = ""                       # the graveyard cast's keyword


def own_way(b: Board, name: str) -> Way | None:
    """``name`` cast by its owner from the hand, the command zone, or the graveyard for its own rules text's cost."""
    if name in b.hand:
        return Way(name, "hand", _cost_of(b, name), name)
    if name in b.command:
        return Way(name, "command", _commander_cost(b, name), name)
    if name in b.gy:
        for r in ((b.catalogue.get(name) if b.catalogue is not None else None) or {}).get("rules") or []:
            m = GY_CAST.match(str(r))
            if m:
                return Way(name, "graveyard", m.group(2), name, ability=m.group(1).lower())
    return None


COPIES_GRAVE = re.compile(r"((?:\{[^}]+\})+): \{this\} becomes a copy of target permanent card in your graveyard", re.I)


def copiers(b: Board) -> list[tuple[Any, str]]:
    """(permanent, cost) of ours that can become a copy of a permanent card in our graveyard now (Shifting Woodland, with delirium)."""
    types = {t for n in b.gy for t in ((b.catalogue.get(n) if b.catalogue is not None else None) or {}).get("types") or []}
    out = []
    for p in b.perms.values():
        for r in p.rules or []:
            m = COPIES_GRAVE.search(str(r))
            if m and ("four or more card types" not in str(r) or len(types) >= 4) and \
                    not any("can't use activated abilities" in str(q).lower() for q in p.rules):
                out.append((p, m.group(1)))
    return out


def ways(b: Board, want: str) -> list[Way]:
    """Every way to get creature ``want`` onto the battlefield from the cards we know we have, the cheapest first: itself, then
    the creature tutors that find it, from the hand or the graveyard, and a permanent that becomes a copy of it in the graveyard
    (tr-r17 ia-seen-01 row 383: Samut in the graveyard beside Shifting Woodland). Finale of Devastation last: it is a finisher too."""
    own = own_way(b, want)
    out = [own] if own is not None and own.zone != "graveyard" else []
    if want in b.gy:
        out += [Way(p.name, "copy", cost, want, ability="becomes a copy") for p, cost in copiers(b)]
    if want in b.library and not (b.locks or {}).get("agent"):
        x = _mv(b, want)
        for t, tt in sorted(table()[1].items()):
            w = own_way(b, t) if tt.kind == "battlefield" and tt.x else None
            if w is None or not tutor_finds(tt, want, b.catalogue) or noncreature_ok(b, t, x):
                continue
            out.append(replace(w, want=want, x=x, cost=tt.cost if w.zone == "hand" else w.cost))
    return sorted(out, key=lambda w: (w.name == FINALE, _cost_mv(w.cost.replace("{X}", "")) + w.x, w.name))


def pay_any(b: Board, line: str, cost: str, **kw) -> Payment | None:
    """``pay_outside``, or with the filters ``b.taps`` leaves out (Talon Gates' {1}: any colour), as long as the loop goes on."""
    p = pay_outside(b, line, cost, **kw)
    if p is not None or not b.filters:
        return p
    from . import resources
    avoid = set(kw.get("avoid") or ())
    q = resources.pay(cost, _sources(b) + b.filters, b.pool, exclude=avoid, legendary=kw.get("legendary", False), x=kw.get("x", 0))
    if q is None:
        return None
    words, entries, colours = fed(q)
    p = Payment(words, entries, +Counter(q.left), set(q.used), colours)
    return p if loop_survives(b, line, p) else None


def colours_missing(b: Board, line: str, cost: str) -> str:
    """The colours of ``cost`` that neither the pool nor a source of ours makes, the loop's own lands counted tapped or not: each
    pass untaps or replays them. A pool of any size in another colour pays none of them."""
    need = {c for c in re.findall(r"\{([WUBRG])\}", cost)}
    have = {c for c, n in b.pool.items() if n}
    if line:
        have.add("G")
    for opts in b.taps.values():
        have |= {c for t in opts for u in t.units for c in u.colors}
    have |= {c for x in b.filters for u in x.units for c in u}
    texts = []
    blue = _blue_land(b) if line == "witness_snap_cradle" else None
    if blue is not None:
        texts += blue.rules or []
    if line in ("oboro_talon_cradle", COPIES):
        texts += ((b.catalogue.get(TALON) if b.catalogue is not None else None) or {}).get("rules") or []
    for r in texts:
        if "add" in str(r).lower():
            have |= set("WUBRG") if "any color" in str(r).lower() else set(re.findall(r"\{([WUBRG])\}", str(r).split(":")[-1]))
    return "".join(sorted(need - have))


LANDFALL_BODY = re.compile(r"whenever a land you control enters.*create an? (\d+)/(\d+) [^.]*creature token", re.I | re.S)


def pass_body(b: Board, line: str) -> int:
    """The power of the creature one pass of the engine leaves behind (0: none). Both Oboro loops play a land each pass, so any
    landfall that makes a creature counts; the copies' loop makes a Badgermole Cub."""
    if tokens_enter_tapped(b) or tokens_full(b) or line not in ("oboro_talon_cradle", COPIES):
        return 0
    if line == COPIES:
        host = b.perms.get(b.host)
        return max(0, int(((getattr(host, "card", None) or {}).get("power")) or 0))
    return max((int(m.group(1)) for p in b.perms.values() for r in p.rules or [] for m in [LANDFALL_BODY.search(str(r))] if m),
               default=0)


def bodies_short(b: Board, power: int, gone: Any = frozenset(), most: int = 512) -> int | None:
    """How many more creatures of ``power`` kill every living opponent with ours, all with haste (``gone``: tapped by the payment);
    None when no number up to ``most`` does."""
    from ..generalist.view import Perm
    left = replace(b, bf={n: [p for p in ps if str(p.id) not in gone] for n, ps in b.bf.items()}, haste_all=True) if gone else b

    def lethal(k: int) -> bool:
        extra = [Perm(id=f"new{i}", name="its token", controller="", power=power, toughness=power, is_creature=True) for i in range(k)]
        return lethal_now(replace(left, bf={**left.bf, "its token": extra}) if extra else left, True)
    if lethal(0):
        return 0
    if power <= 0 or not lethal(most):
        return None
    lo, hi = 0, most
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if lethal(mid) else (mid, hi)
    return hi


def haste_cards(b: Board) -> list[str]:
    """Creatures of ours, not in play, whose own text gives our creatures haste."""
    out = []
    for n in sorted(set(b.hand) | set(b.library) | set(b.command) | (set(b.gy) if copiers(b) else set())):
        e = (b.catalogue.get(n) if b.catalogue is not None else None) or {}
        if "Creature" in (e.get("types") or []) and any(HASTE_ALL.match(str(r)) for r in e.get("rules") or []):
            out.append(n)
    return out


def haste_way(b: Board, line: str) -> Way | None:
    """The way to haste for all our creatures that can be paid now, or that the running engine will pay."""
    all_ = [w for n in haste_cards(b) for w in ways(b, n)]
    for w in all_:
        if way_choice(b, w) is not None and pay_any(b, line, w.cost, x=w.x) is not None or way_crew(b, line, w):
            return w
    return next((w for w in all_ if not colours_missing(b, line, w.cost)), None) if line else None


def way_choice(b: Board, w: Way) -> dict[str, Any] | None:
    if w.zone == "copy":
        return b.choice(w.name, "activate")
    if w.zone != "graveyard":
        return b.castable(w.name)
    return next((c for c in b.choices if str(c.get("name")) == w.name and any(
        str(a).lower().startswith(w.ability) for a in c.get("playable_abilities") or [])), None)


def way_crew(b: Board, line: str, w: Way) -> list:
    """The creatures Earthcraft taps, one {G} each, until ``w`` is paid, where that leaves an army that kills: a spell the engine does not
    offer until its mana is there (tr-r24 gf-fresh-11 s3 row 197: 108 idle Squirrels, four mana at most in the pool, six needed; each four went
    into the next activation, and a won turn ran until the server fell). Empty: payable already, or not in this way."""
    f = earth_basic(b)
    if f is None or not (b.pool["G"] or b.choice(EARTHCRAFT, "activate") is not None or not f.tapped):
        return []
    crew = [p for p in earth_crew(b) if str(p.id) not in b.taps]
    kw = {"x": w.x, "avoid": x_suspects(b) if w.x else set()}
    if pay_any(b, line, w.cost, **kw) is not None and way_choice(b, w) is not None:
        return []
    n = next((n for n in range(1, min(len(crew), _cost_mv(w.cost.replace("{X}", "")) + w.x) + 1)
              if pay_any(replace(b, pool=b.pool + Counter({"G": n})), line, w.cost, **kw) is not None), 0)
    return crew[:n] if n and bodies_short(b, 0, frozenset(str(p.id) for p in crew[:n])) == 0 else []


def way_step(b: Board, line: str, w: Way, why: str) -> Step | None:
    c = way_choice(b, w)
    p = pay_any(b, line, w.cost, x=w.x, avoid=x_suspects(b) if w.x else set()) if c is not None else None
    if p is None:
        return earth_step(b) if way_crew(b, line, w) else None
    if w.name == w.want:
        return Step("cast", c, p, f"cast {w.name} ({why})")
    if w.zone == "copy":
        return Step("copy", c, p, f"{w.name} becomes {w.want} ({why})", names=[w.want], ability=w.ability)
    return Step("harmonize" if w.zone == "graveyard" else "tutor", c, p, f"{w.name} X={w.x} "
                + (f"from the graveyard ({w.ability}) " if w.zone == "graveyard" else "") + f"for {w.want} ({why})",
                names=[w.want], x=w.x, ability=w.ability)


def haste_attack(b: Board, eng: Engine | None, line: str, per_iter: int, reasons: list[str]) -> Plan | None:
    """Haste for all our creatures and enough attackers, whichever engine made them (tr-r12 fresh-03: 236 Insects and 28,000
    green, Nature's Rhythm in the graveyard, and the pilot looked for Squirrel Girl). The haste comes first; an engine that
    leaves a creature each pass then runs until the attack kills every opponent, and no longer."""
    way = None if b.haste_all else haste_way(b, line)
    if not b.haste_all and way is None:
        return None
    paid = pay_any(b, line, way.cost, x=way.x) if way is not None else None
    crew = way_crew(b, line, way) if way is not None else []
    if way is not None and eng is None and not crew and (paid is None or way_choice(b, way) is None):
        return None
    body = pass_body(b, line) if eng is not None else 0
    k = 0 if crew else bodies_short(b, body, paid.used if paid is not None and eng is None else frozenset())
    if k is None:
        if eng is None or b.creatures > 12:
            reasons.append("haste is in reach, the attackers are not lethal")
        return None
    iters = max(k, 0 if way is None or paid is not None or crew else 1 + (_cost_mv(way.cost.replace("{X}", "")) + way.x) // max(1, eng.net))
    need = iters * (per_iter + (2 if body else 0)) + COST["attack"] + (COST["finale"] if way is not None else 0)
    if need > _kill_budget(b):
        reasons.append(f"attack with haste: about {need} interactions, {_kill_budget(b)} left")
        return None
    how = "" if way is None else f"{way.name}" + (f" from the {way.zone}" if way.zone != "hand" else "") + \
        (f" X={way.x} for {way.want}" if way.want != way.name else "") + ", then "
    return Plan("win", line, HASTE_ATTACK, f"{how}the attack with haste for {sum(b.lives)} life"
                + (f"; {k} passes make the other attackers" if k else ""), x=way.x if way is not None else 0, budget=need)


def haste_attack_step(b: Board, line: str) -> Step | str:
    if not b.haste_all:
        w = haste_way(b, line)
        s = way_step(b, line, w, "haste for the attack") if w is not None else None
        if s is not None:
            return s
        return engine_step(b, line) if line and w is not None else "haste for the attack is out of reach"
    if lethal_now(b, True):
        return Step("attack", None, None, f"attack: {attack_power(b, True)} hasty power kills every opponent ({sum(b.lives)} life)")
    return engine_step(b, line) if line and pass_body(b, line) else "the attackers are not lethal and no engine makes more"


def _kill_budget(b: Board) -> int:
    """A verified kill's interactions: the ordinary budget, or the larger kill budget when configured (killbudget)."""
    return b.kill_budget if b.kill_budget >= 0 else b.budget


def draw_cost(b: Board, eng: Engine, per_iter: int) -> int:
    """Decisions one Thrasios draw costs: its activation, resolution and scry, the iterations that make its {4} and
    the opposing Smothering Tithe taxes it triggers ({2} and a pass and an answer each)."""
    mana = 4 + 2 * b.tithes
    return COST["thrasios"] + 2 * b.tithes + math.ceil(mana / max(1, eng.net)) * per_iter


DET_INTERACTIONS_PER_SECOND = 3.0   # exact-replay clock: 300 interactions = the 100 s dig, 540 = the 180 s turn
                                    # (the same calibration as Kinnan's kinnan_dig/turn_interactions)


def _elapsed(b: Board) -> float:
    """Seconds of this turn spent; in exact-replay mode (COMMANDER_LAB_DETERMINISTIC) this turn's interactions /
    DET_INTERACTIONS_PER_SECOND, so no wall-clock cut decides an action (commander_lab/replay_mode.py)."""
    import time as _time
    from ...replay_mode import deterministic
    if deterministic():
        return float((b.dig or {}).get("used", 0)) / DET_INTERACTIONS_PER_SECOND
    t0 = (b.dig or {}).get("t0")
    return 0.0 if t0 is None else _time.monotonic() - float(t0)


def dig_clocks(ctx: Context) -> tuple[float, float]:
    """The dig's and the turn's clock bounds in seconds (0: none).

    Live play: the wall-clock bounds rog_dig_seconds (100) and rog_turn_seconds (180), Kinnan's.
    Exact-replay mode: no clock by default (rog_dig_interactions / rog_turn_interactions, 0), the interaction budget
    alone bounds the dig: the line planner only starts a dig whose estimate fits the budget (dig_plan) and draw_deck
    keeps the kill's estimate and cushion.MARGIN. The counted clock (300 interactions for the 100 s) contradicted the
    planner: tr-r08fix-rog3 gf-fresh-single g03 (ecdf deal) turn 5 rows 1170-1510, the Snap/Eternal Witness/Cradle
    loop (2 mana an iteration, about 45 interactions a Thrasios draw) was planned at 'about 15 draws' inside a
    2990-interaction budget, the clock stopped it after 6 draws at 303 interactions ('wall time: 101 s') and the turn
    passed without a kill. A whole 2990-interaction turn is about 6.5 minutes at the 0.13 s an interaction measured
    in tr-r08 2c4f, inside the 20-minute stall watchdog."""
    from ...replay_mode import deterministic
    if deterministic():
        return (float(ctx.p("rog_dig_interactions", 0)) / DET_INTERACTIONS_PER_SECOND,
                float(ctx.p("rog_turn_interactions", 0)) / DET_INTERACTIONS_PER_SECOND)
    return float(ctx.p("rog_dig_seconds", 100.0)), float(ctx.p("rog_turn_seconds", 180.0))


def draws_give(b: Board, eng: Engine, line: str) -> str:
    """'' when the loop may draw on, else what that gives an opponent (drawpain.given), against opponents alone. Eternal Witness and Snap are cast
    again for each pass: where a tax is asked for a cast (Rhystic Study) the loop has to earn it, or each pass gives a card."""
    if not b.interactive:
        return ""
    asked = sum(n * (1 if noncreature else 2) for n, noncreature in asked_for_casts(b.opps)) if line == "witness_snap_cradle" else 0
    return given(b.gifts) or (f"each pass gives a card: the tax of {asked} is more than it makes" if asked and eng.net - asked < 1 else "")


def draw_deck(b: Board, eng: Engine, line: str, per_iter: int, win: Plan) -> Plan | None:
    """Parity with Kinnan's rule (Joe, 19 Dec 2026: 'draw the whole deck'): with an unbounded engine, Thrasios and a
    kill verified this turn, Thrasios draws until the library is empty or a bound: the interactions left (the kill's
    own estimate and cushion.MARGIN kept), 100 s of the turn (the stall watchdog: Kinnan's dig bound). The stop is
    recorded in b.dig (evaluate's per-turn state); then the kill. None: no dig (the kill goes now)."""
    st = b.dig
    if st is None or st.get("stop") or line not in CUSHION_LINES:
        # the Squirrel engine's mana is its attackers (Squirrels, Enduring Vitality): its kill goes now
        return None
    if draws_give(b, eng, line):
        return None
    if not (b.has(THRASIOS) or b.castable(THRASIOS) is not None) or (b.locks or {}).get("creatures_off"):
        return None
    from . import cushion
    per = draw_cost(b, eng, per_iter)
    why = ""
    if b.library_size <= b.dig_keep:
        # every RogThras kill is a combat kill: one card kept for the next draw step in case the attack does not kill
        # (bench rog-routes-5 chatterstorm-finale-blockers: the deck drawn, Finale X=73 and the attack dealt no damage;
        # RogThras lost drawing from the empty library on its next turn). rog_dig_keep = 0 draws every card
        why = "library empty" if b.library_size <= 0 else f"library down to {b.library_size} (kept for the next draw)"
    elif b.budget - per < win.budget + cushion.MARGIN:
        why = f"interaction budget: {b.budget} left, a draw costs about {per}, the kill keeps {win.budget} + " \
              f"{cushion.MARGIN}"
    elif b.dig_seconds and _elapsed(b) > b.dig_seconds:
        why = f"wall time: {_elapsed(b):.0f} s of this turn spent, the dig stops at {b.dig_seconds:.0f} s so the " \
              f"kill finishes inside the stall watchdog"
    if why:
        st.update(stop=why, library=b.library_size, budget=b.budget, seconds=round(_elapsed(b), 1))
        return None
    return Plan("dig", line, "thrasios_dig", f"{b.library_size} cards left, about {per} decisions a draw; then "
                                             f"{win.reason}", win.doublings, win.x, win.budget, win.route,
                storm=win.storm, then=win.finisher)


OUTLET_MIN_NET = 2      # a loop netting 1 an iteration does not build the dig's pool before its outlet (seen-11)


def outlet_missing(b: Board, eng: Engine, line: str, per_iter: int) -> str:
    """M2 (round 9 seen-11 rows 199-273): no loop runs as a dig without its outlet. With Thrasios off the battlefield
    the dig step casts it from mana outside the loop, or (the Witness loop) builds the whole dig's pool first and then
    lets the loop's blue land pay Thrasios's {U}. When neither is in reach (the build needs a loop netting at least
    OUTLET_MIN_NET and the interactions left), the live engine is not run: '' when the outlet is in place or reachable,
    else why (the plan is 'none' and the turn develops the outlet). seen-11 iterated Witness + Snap seven times with
    Thrasios in the command zone and the pool at {G} each time, until the repeat-answer guard cut the loop."""
    if b.has(THRASIOS):
        return ""
    cost = _commander_cost(b, THRASIOS)
    if b.castable(THRASIOS) is not None and pay_any(b, line, cost, legendary=True) is not None:
        return ""
    no = colours_missing(b, line, cost)
    if no and not spare_blue(b, line):
        return f"engine live, outlet not in place: nothing makes {{{no}}} for Thrasios ({cost}), whatever the pool holds"
    if spare_blue(b, line):
        if (max(0, _cost_mv(cost) + 1 - sum(b.pool.values())) + 1) * per_iter <= b.budget:
            return ""
    if line == "witness_snap_cradle":
        build = max(0, dig_pool_target(b) - sum(b.pool.values()))
    else:
        build = max(0, _cost_mv(cost) - sum(b.pool.values()))
    iters = math.ceil(build / max(1, eng.net))
    need = iters * per_iter
    if eng.net >= OUTLET_MIN_NET and need <= b.budget:
        return ""
    return (f"engine live, outlet not in place: Thrasios ({cost}) is not on the battlefield and cannot be paid outside "
            f"the loop; building {build} mana at {eng.net} an iteration needs about {need} interactions "
            f"({b.budget} left): develop the outlet instead")


def spare_blue(b: Board, line: str) -> Step | str:
    """The Witness loop's only blue goes to Snap, so Thrasios's {U} waits for a pool the size of the whole dig. Crop Rotation gives a
    second one: the blue land is tapped for {U} into the pool, given up, and another blue land comes untapped, which Snap taps
    and untaps from then on (tr-r11b fresh-02 row 55: the loop ran, 'develop the outlet instead', and the turn was lost).
    The step, or '' when there is no such way, or what the pool lacks."""
    blue = _blue_land(b)
    if line != "witness_snap_cradle" or CROP not in b.hand or blue is None or b.has(THRASIOS) or noncreature_ok(b, CROP) or \
            (b.locks or {}).get("agent"):
        return ""
    lands = [n for n in sorted(b.library) if n not in (CRADLE, TALON) and "U" in land_colours(b, n) and not enters_tapped(b, n)
             and "Land" in ((b.catalogue.get(n) if b.catalogue is not None else None) or {}).get("types", [])
             and not any("search your library" in str(r).lower() or "luck counter" in str(r).lower() or "sacrifice" in str(r).lower()
                         for r in b.catalogue.get(n).get("rules") or [])]
    if not lands:
        return ""
    need = _cost_mv(_commander_cost(b, THRASIOS))
    bid, cid = str(blue.id), _cradle_id(b)
    if not (b.has(WITNESS) and SNAP in b.hand and cid in b.taps):
        return "the loop is between two casts"
    have, up = sum(b.pool.values()), b.pool["U"] > 0
    if have + (0 if up else 1) < need + 1 or b.pool["G"] < 2:
        return f"{need + 1 - have} more mana first"
    if not up:
        e = _entry(b, bid, "U")
        return "the blue land is tapped" if e is None else Step(
            "float", {"id": f"mana:{bid}", "name": blue.name}, Payment([], [], Counter(), set(), ["U"]),
            f"{blue.name}'s blue floats for Thrasios", ability="add" if ":" in e else "")
    c = b.castable(CROP)
    left = Counter(b.pool)
    left["G"] -= 1
    colours = land_colours
    best = max(lands, key=lambda n: (len(colours(b, n)), not any("damage" in str(r).lower() for r in b.catalogue.get(n).get("rules") or []), n))
    return "Crop Rotation is not offered" if c is None else Step(
        "tutor", c, Payment(["GREEN"], [], +left, set(), []), f"Crop Rotation: {blue.name}, its blue in the pool, for {best} "
        "(Snap's next blue)", names=[best], give=blue.name)


def _cost_mv(cost: str) -> int:
    return sum(int(x) if x.isdigit() else 1 for x in re.findall(r"\{([^}]*)\}", cost))


def assemble(b: Board, line: str) -> Plan | None:
    """An unbounded engine and half of the Samut + Squirrel Girl finisher: the other half from the hand (cast it) or a
    creature tutor in hand (tr-r07 846b row 209: Samut drawn, Green Sun's Zenith in hand, Squirrel Girl in the
    library; the plan said 'no finisher left' and the reference cast Shang-Chi). A dig plan whose step is that cast
    (assemble_step), paid from the loop's mana."""
    want = ""
    if samut_ready(b) and not b.has(GIRL):
        want = GIRL
    elif b.has(GIRL) and not samut_ready(b) and SAMUT in b.library:
        want = SAMUT
    if b.has(GIRL) and not b.haste_all and line and not (b.locks or {}).get("creatures_off"):
        # Samut wherever she is, paid by the engine; the colour the engine does not make from a card in hand (tr-r16 ia-seen-03 row
        # 1821: Samut and Lotus Petal in hand, 255 Squirrels, "no finisher left")
        for w in ways(b, SAMUT):
            miss = colours_missing(b, line, w.cost)
            if w.name != FINALE and (not miss or colour_card(b, miss)) and (w.name in (SAMUT,) or w.zone == "copy"):
                how = f"{w.name} becomes {SAMUT}" if w.zone == "copy" else f"cast {SAMUT}"
                return Plan("dig", line, "assemble", how + (f" with {colour_card(b, miss)}" if miss else "") + " (haste for the Squirrels)", route=w.name)
    back = returned_finisher(b) if line and line != "witness_snap_cradle" else ""
    r = next(iter(return_ways(b)), None) if back else None
    returns = None
    if r is not None:                           # (tr-v9 ia-fresh-13 s0 row 373: Finale in the graveyard, Eternal Witness in play, Nature's Rhythm in
        #                                         hand and Flesh Duplicate in the library, and the engine was dropped with 64 cards undrawn)
        how = "" if r.name == WITNESS else f"{r.name}: " if r.name == r.want else f"{r.name} X={r.x} for {r.want}: "
        returns = Plan("dig", line, "assemble", f"{how}Eternal Witness returns {back}", x=r.x, route=r.name, back=back)
        if r.name == WITNESS:
            return returns
    if want and want in b.hand:
        return Plan("dig", line, "assemble", f"cast {want} (the other half of Samut + Squirrel Girl)", route=want)
    w = next((w for w in ways(b, want) if w.name not in (want, FINALE)), None) if want else None
    if w is not None:
        return Plan("dig", line, "assemble", f"{w.name} X={w.x} for {want} (Samut + Squirrel Girl)", x=w.x, route=w.name)
    return returns                              # a search spent on the finisher itself comes before one that only returns it


def simulate(b: Board) -> Plan:
    return later_army(b, _simulate(b))


def _simulate(b: Board) -> Plan:
    """What this turn can reach from here (see the module docstring). Mana from an engine that nets at least one
    an iteration is limited only by the interactions left, so the checks are on attackers, colours and budget."""
    if not b.lives:
        return Plan("none", "", "", "no living opponent")
    lk = b.locks or {}
    if already_lethal(b) and not b.attacked:
        return Plan("win", "", "attack", f"the attack already deals {attack_power(b, False)} past blockers for "
                                         f"{sum(b.lives)} life: combat decides")
    engs = engines(b)
    live = [e for e in engs if e.ready]
    # an engine whose next cycle is paid for now, before one that nets more but cannot reach its untap (bench rp07: the
    # Oboro loop was left for Eternal Witness's, cast with the last mana, and Snap was never paid)
    paid = [e for e in live if loop_survives(b, e.id, Payment([], [], Counter(b.pool), set()))]
    eng = max(paid or live, key=lambda e: (e.net, e.id)) if live else None
    unbounded = eng is not None
    line = eng.id if eng else ""
    reasons = [f"{e.id}: {e.why}" for e in engs if not e.ready and e.why and not e.why.startswith("missing")]
    per_iter = COST.get({"witness_snap_cradle": "snap", "oboro_talon_cradle": "oboro", COPIES: "oboro"}.get(line, "squirrel"), 5) * 2
    if b.attacked:
        # (tr-v9 ia-fresh-05 s3 rows 698 to 721: "wins this turn" by Samut and the Squirrels, after combat)
        if FINALE in b.hand or b.has(GIRL) and (b.haste_all or SAMUT in b.hand):
            return Plan("none", line, "", "; ".join([ATTACKED, *reasons]))
        kill = None
    else:
        kill = _kill_plan(b, eng, line, per_iter, reasons) or haste_attack(b, eng, line, per_iter, reasons)
    if kill is not None and kill.kind == "win":
        if unbounded and kill.finisher != HASTE_ATTACK:     # its engine makes the attackers: no draws on the way
            dig = draw_deck(b, eng, line, per_iter, kill)
            if dig is not None:
                return dig
            if b.has(THRASIOS) and (why := draws_give(b, eng, line)):
                return replace(kill, reason=f"{kill.reason}; no draws first: {why}")
        return kill
    if kill is not None:
        return kill
    # the Thrasios dig: unbounded mana and a finisher still in the library
    if unbounded:
        asm = assemble(b, line)
        if asm is not None:
            return asm
        thr = b.has(THRASIOS) or THRASIOS in b.command or THRASIOS in b.hand
        fins = finisher_in_library(b)
        if lk.get("creatures_off"):
            return Plan("none", line, "", "engine assembled, but Thrasios's ability is switched off and no finisher is held")
        if not thr:
            return Plan("none", line, "", "engine assembled but Thrasios is not available and no finisher is held")
        out = outlet_missing(b, eng, line, per_iter)
        if out:
            return Plan("none", line, "", out)
        if not fins and FINALE in b.hand and not finale_ok(b) and b.library_size > DIG_RESERVE:
            # M2 (round 9 fresh-08 row 759): the finisher is in hand, not the library. Finale is short of attackers:
            # the dig draws bodies (cast from the loop's mana, body_step) and the loop keeps the attackers untapped
            short = finale_need(b) - attackers_now(b, True) - 1
            return Plan("dig", line, "thrasios_dig", f"Finale of Devastation in hand, {short} attackers short: the dig "
                                                     "draws bodies for it", bodies=max(1, short))
        if not fins:
            held = "" if FINALE not in b.hand else f"; Finale in hand cannot be cast: {finale_ok(b)}" if finale_ok(b) else \
                f"; Finale in hand is {finale_need(b) - attackers_now(b, True) - 1} attackers short"
            return Plan("none", line, "thrasios_dig", "engine assembled; no finisher left in the library or hand "
                                                      f"(Finale of Devastation, Samut with Squirrel Girl){held}")
        if b.dig is not None and b.dig.get("stop"):
            return Plan("none", line, "thrasios_dig", f"the dig has stopped this turn: {b.dig['stop']}")
        if b.dig is not None and b.dig_seconds and _elapsed(b) > b.dig_seconds:
            b.dig.update(stop=f"wall time: {_elapsed(b):.0f} s of this turn spent (no kill found)",
                         library=b.library_size, budget=b.budget)
            return Plan("none", line, "thrasios_dig", f"the dig has stopped this turn: {b.dig['stop']}")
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
    give: str = ""                                          # the card a cost discards or sacrifices
    tail: tuple = ()                                        # pool words for the payment the landfall asks for next
    copy: bool | None = None                                # Springheart Nantuko's landfall: pay for the copy (None: not planned)

    def action(self) -> dict[str, Any]:
        a: dict[str, Any] = {"choice": choice_key(self.choice)} if self.choice is not None else {"choice": "no"}
        if self.kind == "float":
            a["auto_tap"] = True            # a permanent's mana into the pool at priority (bridge patch 0017)
        if self.payment is not None and self.payment.plan or self.tail:
            # the bridge pays from untapped permanents before the pool where it has no plan: the plan of this action still stands
            # when landfall's {1}{G} is asked for (tr-tryrog-30: it tapped Talon Gates, with {G}{G} floating)
            a["mana_plan"] = ",".join(([self.payment.plan] if self.payment is not None and self.payment.plan else []) + list(self.tail))
        if self.copy and str((self.choice or {}).get("name")) == TALON and self.payment is None:
            a["text"] = "play " + TALON.lower()     # not its {4} ability
        if self.kind == "channel":
            a["text"] = "channel"           # a land in hand: with a land drop open the bridge would play it (position totem-otawara)
        elif self.kind == "unlock" and self.ability:
            a["text"] = self.ability
        if self.kind == "bestow":
            a["text"] = "bestow"            # which of the card's two casts: the bridge takes the ability named here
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
    # Cradle first: an entry the engine does not need is skipped, and a skipped Cradle stays untapped, so Snap's untap
    # is wasted (bench rog-routes-2 drawall-witness-magus rows 274-303: 'Tropical Island, Gaea's Cradle' tapped only
    # Tropical Island; the loop netted nothing and stalled). Cradle's green pays the {1}, the blue land the {U}
    entries.insert(0, _entry(b, cradle))
    pool["G"] += b.creatures - 1
    return Payment(words, entries, +pool, set(), colours)


def pay_forced(b: Board, cost: str, forced: list[str], **kw) -> Payment | None:
    """``pay`` with the sources in ``forced`` tapped first (their mana in the plan before anything else): the Oboro
    loop's Gaea's Cradle while untapped (otherwise Oboro untaps an untapped Cradle: tr-r04 g04-6076 seat 3 row 552)
    and Talon Gates' {C} before Oboro returns it."""
    entries, fresh, used = [], Counter(), set()
    for sid in forced:
        opts = [t for t in b.taps.get(sid, []) if _usable(t.units, kw.get("creature_ability", False), False)]
        if not opts:
            continue
        t = max(opts, key=lambda t: len(t.units))
        entries.append(f"{t.source_id}:{t.index}" if t.n_abilities > 1 else str(t.source_id))
        for u in t.units:
            fresh["G" if "G" in u.colors else ("C" if "C" in u.colors else sorted(u.colors)[0])] += 1
        used.add(sid)
    p = pay(b, cost, used=used, fresh=fresh, **kw)
    if p is None:
        return None
    return Payment(p.words, entries + p.entries, p.pool, p.used | used, p.colours, p.stuck)


def engine_reserve(b: Board, line: str) -> int:
    """Floating mana the engine needs kept for its next step, beyond the sources that step taps itself (Gaea's
    Cradle when untapped, the blue land, Talon Gates' {C}): a Thrasios draw may spend only the rest."""
    cradle = b.perm(CRADLE)
    cradle_up = cradle is not None and _cradle_id(b) in b.taps
    n = b.creatures if cradle_up else 0
    if line == "oboro_talon_cradle":
        k = 1 if any(b.has(r) for r in REDUCERS) else 2
        t = b.perm(TALON)
        if t is not None:                    # next: Oboro (Talon's {C} and an untapped Cradle pay first)
            return max(0, k - (1 if str(t.id) in b.taps else 0) - n)
        return 0 if b.land_drop else max(0, 4 - n)
    if line == COPIES:
        land, t = copy_land(b), b.perm(TALON)
        n = _land_yield(b, land) if land is not None and str(land.id) in b.taps else 0
        if t is not None:
            return 0 if n or str(t.id) in b.taps else 1 if reduced(b) else 2
        return max(0, (2 if b.land_drop else 6) - n)
    if line == "witness_snap_cradle":
        if SNAP in b.hand and b.has(WITNESS):
            return max(0, 1 - n)             # Snap's {1} (its {U} from the blue land)
        return max(0, 3 - n)                 # Witness {1}{G}{G}
    return 0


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
            p = witness_payment(b)
            if p is None:
                return "Eternal Witness's {1}{G}{G} cannot be paid"
            return Step("witness", c, p, "cast Eternal Witness, return Snap", names=[SNAP])
        return "Witness and Snap are not in place"
    if line == "oboro_talon_cradle":
        o = b.perm(OBORO)
        t = b.perm(TALON)
        cid = _cradle_id(b)
        if t is not None and o is not None:
            c = b.choice(OBORO, "activate")
            if c is None:
                return unseen_float(b, OBORO, "{1}" if reduced(b) else "{2}") or "Oboro's ability is not offered"
            cost = "{1}" if reduced(b) else "{2}"
            if cid and cid in b.taps and str(t.id) in b.taps and (cost == "{1}" or sum(b.pool.values())):
                # Talon's {C} and the pool pay it all: Gaea's Cradle is tapped first, or its untap makes nothing (bench rp08;
                # tr-r11d fresh-09: every sixth iteration lost Cradle's six mana, and the dig never paid a draw)
                return Step("float", {"id": f"mana:{cid}", "name": CRADLE}, None, "float Gaea's Cradle's mana before Oboro untaps it")
            # Talon's {C} first (it is returned by the cost), Gaea's Cradle while untapped (Oboro untaps it)
            forced = [x for x in (str(t.id), cid) if x and x in b.taps]
            p = pay_forced(b, cost, forced, creature_ability=True, by=OBORO, avoid={x for x in (cid,) if x and x not in forced})
            if p is None:
                return f"Oboro's {cost} cannot be paid"
            return Step("oboro", c, p, "Oboro: return Talon Gates, untap Gaea's Cradle",
                        targets=[cid, str(t.id)], ability="untap target land")
        if TALON in b.hand and o is not None:
            c = b.choice(TALON, "land") or b.choice(TALON, "activate")      # its {4} alone once the land drop is used
            if c is None:
                return unseen_float(b, TALON, "{4}", ability=False) or "Talon Gates is not offered from the hand"
            if b.land_drop:
                return Step("talon", c, None, "play Talon Gates as the land drop")
            forced = [cid] if cid and cid in b.taps else []
            p = pay_forced(b, "{4}", forced)
            if p is None:
                return "Talon Gates' {4} cannot be paid"
            return Step("talon", c, p, "Talon Gates' {4}: onto the battlefield from the hand", ability="from your hand")
        return "Oboro and Talon Gates are not in place"
    if line == COPIES:
        return copies_step(b)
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
    if line == COPIES:
        return [{str(p.id) for p in (copy_land(b), b.perm(TALON)) if p is not None}, set()]
    return [set()]


def pay_outside(b: Board, line: str, cost: str, **kw) -> Payment | None:
    """``pay`` for a step that is not the loop's own: the reserve kept where possible."""
    extra = set(kw.pop("avoid", set()))
    for avoid in reserve(b, line):
        p = pay(b, cost, avoid=avoid | extra, **kw)
        if p is not None:
            return p
    return None


def draw_payment(ctx: Context, b: Board, line: str) -> Payment | None:
    """Thrasios's draw paid with what keeps the answers in our hand payable left untapped, where another payment of it does that (tr-v9
    ia-seen-11 s1 row 275: Breeding Pool was tapped beside a Gaea's Cradle for six, and no blue was left for Swan Song before Breach). The
    line's own reserve goes before it. No source is tapped beside others that pay all of it: it is a colour less for what comes next."""
    from .reserve import spared
    cost, how = draw_ability(b), {"creature_ability": True, "by": THRASIOS}
    his = {str(q.id) for q in b.bf.get(THRASIOS) or []}
    kept = [set(k) for k in reserve(b, line)] if line else [set()]
    for avoid in kept:
        gone = spared(ctx, cost, [s for s in _sources(b) if s.id not in avoid | his], b.pool, creature_ability=True)
        p = (pay(b, cost, avoid=avoid | {s.id for s in _sources(b) if s.key in gone}, **how) if gone else None) or pay(b, cost, avoid=avoid, **how)
        for sid in sorted(p.used) if p is not None and not ctx.p("csi_goldfish", 0) else ():
            q = pay(b, cost, avoid={str(i) for i in b.taps} - (p.used - {sid}), **how)
            p = q if q is not None and len(q.used) < len(p.used) else p
        if p is not None:
            return p
    return None


def tapped_power(b: Board, p: Payment, haste: bool = True) -> int:
    """Power of the attackers (creatures able to attack this turn) that payment ``p`` taps for mana."""
    return sum(max(0, int(q.power or 0)) for sid in p.used for q in [b.perms.get(sid)]
               if q is not None and q.is_creature and not q.tapped and not q.has("defender")
               and (haste or b.haste_all or not q.summoning_sick or q.has("haste")))


def army_unpayable(b: Board, d: int) -> str:
    """'' when ``d`` Squirrel Girl activations can be paid one after the other from the untapped sources (colours as
    well as the total: tr-r07 e90e row 348 counted 4 mana but had no {G}{G}{G}), else why not. Tokens made by the
    activations are not counted as sources: only checked where no creature-mana grant lets them pay (the caller)."""
    used: set[str] = set()
    pool = None
    for i in range(max(1, d)):
        p = pay(b, girl_cost(b), creature_ability=True, used=used, pool=pool, by=GIRL)
        if p is None:
            return f"activation {i + 1} of {d} cannot be paid"
        used, pool = set(p.used), p.pool
    return ""


def squirrel_step(b: Board, line: str = "", protect: bool = False) -> Step | None:
    """Squirrel Girl's activation. ``protect`` (a combat finisher): the payment taps no creature that attacks unless
    the activation still adds attackers (new Squirrels minus the power tapped), and with nothing else to pay it the
    step is not taken (tr-r07 77b9 row 330: the last activation tapped three attackers)."""
    def spends_army(pay_: Payment) -> bool:
        # the new Squirrels attack in place of what is tapped, or pay for the next activation themselves
        if not tokens_enter_tapped(b) and doubles_on(b, pay_):
            return False
        return tokens_enter_tapped(b) or (b.squirrels <= tapped_power(b, pay_)
                                          and b.squirrels * token_yield(b) <= (3 if reduced(b) else 4))
    if tokens_full(b):
        return None
    c = b.choice(GIRL, "activate")
    if c is None:
        # the engine offers the ability only once its mana is there, and it does not count what Earthcraft would make
        # (bench rp13, rp15: Squirrel Girl resolved with every land tapped, ten creatures idle, and the turn was passed)
        if not b.has(GIRL):
            return None
        plain = pay(b, girl_cost(b), creature_ability=True, by=GIRL)
        if plain is None:
            return (own_float(b, GIRL, girl_cost(b)) or earth_step(b)) if squirrel_payable(b) else None
        return None if protect and spends_army(plain) else unseen_float(b, GIRL, girl_cost(b))
    p = None
    if protect:
        creature_ids = {sid for sid, q in b.perms.items() if q.is_creature}
        p = pay_outside(b, line, girl_cost(b), creature_ability=True, avoid=creature_ids, by=GIRL)
    if p is None:
        p = pay_outside(b, line, girl_cost(b), creature_ability=True, by=GIRL)
        if p is not None and protect and spends_army(p):
            return None
    if p is None:
        own = own_float(b, GIRL, girl_cost(b))
        if own is not None and protect and spends_army(pay(b, girl_cost(b), creature_ability=True)):
            own = None
        return own or earth_step(b)         # the pool fills one {G} at a time until it pays
    return Step("squirrel", c, p, f"Squirrel Girl: {b.squirrels} more Squirrels", ability="create x")


ARMY = 128                  # Squirrels whose mana pays about thirty draws


def squirrels_first(b: Board) -> bool:
    """The Squirrel engine's mana is its Squirrels: they are doubled until they pay for a dig, and again before a draw would
    leave too little for the next doubling (bench rp13, rp15: 28 Squirrels were all tapped for draws and the turn ended)."""
    cost = 3 if reduced(b) else 4
    if tokens_full(b):
        return False
    if tokens_enter_tapped(b) or token_yield(b) * max(1, b.squirrels) <= cost:
        return b.squirrels < 32
    m = b.mana_total(creature_ability=True) + earth_mana(b)
    return b.squirrels < ARMY or m < (2 if reduced(b) else 4) + 2 * b.tithes + cost


def dig_pool_target(b: Board) -> int:
    """Floating mana the Witness loop builds before its blue land pays Thrasios: every draw the library allows."""
    return 4 * max(0, b.library_size - DIG_RESERVE) + 4


def land_step(b: Board, line: str = "") -> Step | None:
    """The land drop first (mana, colours, landfall for Springheart Nantuko), unless the land is a loop piece the
    engine plays itself (Talon Gates)."""
    if not b.land_drop:
        return None
    if line == "oboro_talon_cradle" and not b.has(TALON) and b.choice(TALON, "land") is not None:
        # the loop's own land is worth the {4} its first iteration would pay (tr-r10c seen-02 row 95: Boseiju went first, and the
        # loop stopped one mana short of Talon Gates)
        return Step("talon", b.choice(TALON, "land"), None, "play Talon Gates as the land drop")
    for c in b.choices:
        if c.get("action") == "land" and str(c.get("name") or "") not in (TALON,):
            return Step("land", c, None, f"play {c.get('name')} first")
    return None


# ---- the mana cushion and Finale at large X (Joe, 19 Dec 2026; csi/cushion.py) ------------------------------------------

# colours each unbounded loop makes for the cushion: Gaea's Cradle's green (the Witness loop's blue land only pays
# Snap's {U}). The Squirrel engine is left out: its mana is creatures (Squirrels, Enduring Vitality), Finale's attackers
CUSHION_LINES = {"witness_snap_cradle": "G", "oboro_talon_cradle": "G", COPIES: "G"}


def finale_cushion(b: Board, line: str) -> tuple[bool, str]:
    """(True, why) while the running loop should go on before Finale: the pool lacks 50 of each colour the loop makes
    and another iteration fits the interactions left with Finale's cast and the attack kept. The decision record
    carries target, amounts and the reason it stopped (``finale_cushion_note``)."""
    from . import cushion
    if b.cushion.get("off"):
        return False, "cushion off (csi_cushion = 0)"
    if line not in CUSHION_LINES or not any(e.id == line and e.ready for e in engines(b)):
        return False, "no unbounded loop running"
    want = cushion.target(CUSHION_LINES[line])
    per = COST["snap" if line == "witness_snap_cradle" else "oboro"] * 2
    kill = COST["finale"] + COST["attack"] + 4 * len(b.lives)
    build, why = cushion.keep_building(b.pool, want, b.budget, per, kill)
    b.cushion = {"target": want, "pool": dict(b.pool), "stop": why or "building", "budget": b.budget}
    return build, why or f"{dict(b.pool)} of {want}, {b.budget} interactions left"


def cushion_line(b: Board) -> str:
    """The unbounded loop on the board the cushion runs, when the plan needs no iterations for Finale's minimum X
    (bench cush-r1: the pool reached 33 green, the plan dropped its line and Finale was cast at X=38 with no
    cushion)."""
    return next((e.id for e in engines(b) if e.ready and e.id in CUSHION_LINES), "")


def attacker_ids(b: Board) -> set[str]:
    """Our creatures that attack once Finale (X >= 10) gives haste: untapped, not defenders."""
    return {sid for sid, q in b.perms.items() if q.is_creature and not q.tapped and not q.has("defender")}


def finale_payment(b: Board, x_min: int) -> tuple[int, Payment] | None:
    """``_finale_payment``, leaving the mana of a counterspell we hold where Finale still kills without it: what the draws found to protect the
    win has to be payable while the win is on the stack (a large X took every blue land)."""
    for cost in b.shields:
        kept = pay(b, cost, avoid=attacker_ids(b) | x_suspects(b))
        if kept is None:
            continue
        rest = replace(b, pool=Counter(kept.pool), taps={s: t for s, t in b.taps.items() if s not in kept.used})
        got = _finale_payment(rest, x_min)
        if got is not None and got[0] >= x_min and not set(got[1].used) & attacker_ids(b):
            return got
    return _finale_payment(b, x_min)


def _finale_payment(b: Board, x_min: int) -> tuple[int, Payment] | None:
    """Finale of Devastation's explicit payment and its X: the floating pool and noncreature sources first, never a
    creature that attacks (tr-r07 d0d9 RogThras2 row 375: X=20 tapped Rograkh, Shang-Chi, Eternal Witness and
    Enduring Vitality through Cryptolith Rite, and only Collector Ouphe attacked). X is as large as that payment
    covers, up to 500 (csi/cushion.py), never below ``x_min`` (10 and every life total). With no such payment, the
    least creature mana that still leaves one attacker per opponent past blockers (``finale_need``), counted after
    the payment. None when Finale cannot be paid and still kill."""
    from . import cushion
    attackers = attacker_ids(b)
    avoid = attackers | x_suspects(b)
    avail = b.mana_total(exclude=avoid) - 2
    cap = x_cap(b, FINALE)
    x = min(cushion.finale_x(avail, b.lives) if avail >= x_min else 0, cap)
    x = max(x, x_min)
    for xx in () if cap < x_min else sorted({x, max(x_min, x - 1), max(x_min, x - 2), x_min}, reverse=True):
        p = pay(b, "{X}{G}{G}", x=xx, avoid=avoid)
        if p is not None:
            return xx, p
    # below every life total: X of 10 or more still kills when the pumped, hasty attackers cover every opponent by
    # combat.py's per-opponent assignment (d0d9 row 375: 15 mana without the attackers, X=13 on nine attackers
    # kills 19, 19 and 20 past three blockers)
    for xx in range(min(avail, x_min - 1, cap), cushion.X_FLOOR - 1, -1):
        if not pumped_lethal(b, attackers, xx):
            continue
        p = pay(b, "{X}{G}{G}", x=xx, avoid=avoid)
        if p is not None:
            return xx, p
    # creature mana, as little as kills: only the attackers beyond one per opponent past blockers may tap (the
    # plainest first: no evasion, least power), and the count is taken after the payment
    spare = len(attackers) + 1 - finale_need(b)          # Finale's own creature attacks too
    if spare <= 0 or cap < x_min:
        return None
    order = sorted(attackers, key=lambda sid: (b.perms[sid].has("flying") or b.perms[sid].has("can't be blocked"),
                                               int(b.perms[sid].power or 0), sid))
    for k in range(1, min(spare, len(order)) + 1):
        p = pay(b, "{X}{G}{G}", x=x_min, avoid=(attackers - set(order[:k])) | x_suspects(b))
        if p is not None and len(attackers - set(p.used)) + 1 >= finale_need(b):
            return x_min, p
    return None


def pumped_lethal(b: Board, attackers: set[str], x: int) -> bool:
    """Finale at ``x`` (10 or more): ``attackers`` and Finale's own creature (counted at power X) with +X/+X and haste
    kill every living opponent after blocks, by combat.py's per-opponent assignment (the one that declares the
    attack). Without the opponents' objects: one attacker per opponent past blockers and X >= every life."""
    from dataclasses import replace as dc_replace
    from . import combat
    if x < 10 or not b.lives:
        return False
    if not b.opps or len(b.opps) > combat.MAX_OPPONENTS:
        return len(attackers) + 1 >= finale_need(b) and x >= max(b.lives)
    pool = [dc_replace(b.perms[sid], power=int(b.perms[sid].power or 0) + x, keywords=set(b.perms[sid].keywords)
                       | {"haste"}) for sid in attackers]
    if pool:
        pool.append(dc_replace(pool[0], id="finale-creature", name="Finale's creature", power=x,
                               keywords={"haste"}))
    pool = [q for q in pool if combat._dmg(q) > 0]
    pool.sort(key=combat._dmg, reverse=True)
    return bool(pool) and combat._allocate(pool, tuple(sorted(b.opps, key=lambda o: o.life))) is not None


def finale_held(spec: Any, ctx: Context, mem: dict[str, Any]) -> list[Recommendation] | None:
    """Finale has resolved this turn (the kill is set): nothing else is cast or activated before combat, so no
    payment taps a pumped, hasty attacker (tr-r07 d0d9 row 382: Sol Ring after Finale tapped Samut for mana). A
    creature cast now would gain neither haste nor +X/+X (Finale's effect is fixed at resolution). None otherwise."""
    if mem.get("finale_turn") != ctx.view.turn or not getattr(ctx.view, "precombat", False) or ctx.view.stack:
        return None
    if any(h.name == FINALE for h in ctx.view.hand):
        return None                              # rolled back: _x_retry handles it
    out = [spec.rec({"choice": "no"}, 1000.0, "rog lines: Finale of Devastation has resolved: to combat with every "
                    "attacker untapped", csi_level=2)]
    for c in ctx.choices:
        if c.get("action") in ("cast", "activate"):
            out.append(spec.rec({"choice": choice_key(c)}, -SCORE, f"rog lines: Finale's attack is set; "
                                f"{c.get('name')} is not cast or activated before combat", csi_level=4))
    return out


def engine_line(b: Board) -> str:
    """The unbounded engine on the board (the best net), or ''."""
    live = [e for e in engines(b) if e.ready]
    return max(live, key=lambda e: (e.net, e.id)).id if live else ""


def protect_step(b: Board, plan: Plan) -> Step | None:
    """Interactive games only (Kinnan's rule, Joe 19 Dec 2026: 'protection first in interactive'): a one-turn
    protection spell (strategy.PROTECT_SPELLS: Silence, Veil of Summer; the list holds Veil) cast before the kill's
    loop or finisher, once a turn, paid outside the loop's reserve, with an unbounded engine running (its mana pays
    for it; finite mana stays for the kill). Not under Deafening Silence (the turn's one noncreature spell is the
    kill's)."""
    if not b.interactive or b.protected:
        return None
    if plan.kind not in ("win", "dig") or plan.finisher in ("attack", "unlock"):
        return None
    eline = plan.line or engine_line(b)
    if not eline or (b.locks or {}).get("deafening"):
        return None
    for name in sorted(PROTECT_SPELLS):
        if name not in b.hand or noncreature_ok(b, name):
            continue
        c = b.castable(name)
        p = pay_outside(b, eline, _cost_of(b, name) or "{G}") if c is not None else None
        if p is not None and sum(p.pool.values()) >= engine_reserve(b, eline):      # not with the mana of the loop's next step
            return Step("protect", c, p, f"{name} before the kill (interactive: protection first)")
    return None


def bodies_allowed(b: Board, plan: Plan) -> bool:
    """Creatures before the kill only inside the turn's bounds: the kill's estimate and cushion.MARGIN kept of the
    interactions, and Kinnan's 180 s turn bound (bench drawall-k4: with the deck in hand every step is slow)."""
    from . import cushion
    if b.dig is None:
        return False
    if b.budget - COST["cast"] < plan.budget + cushion.MARGIN:
        return False
    return not (b.turn_seconds and _elapsed(b) > b.turn_seconds)


def body_step(b: Board, line: str, keep, why: str, helpers: bool = False) -> Step | None:
    """A creature from hand cast with the engine's mana (Joe's Kinnan rule for every deck: 'play all the creatures
    they can saving 2 green for finale'): cheapest first, paid outside the loop's reserve and never by an attacker,
    and only when ``keep(payment)`` says the finisher's reserve is still there; each card tried once a turn. Not a
    goldfish interaction card (Collector Ouphe would switch off our own artifacts), a control-exchange creature
    (Gilded Drake), an X-cost creature, or the Witness loop's own Witness. ``helpers``: Training Grounds too, first."""
    from .goldfish import interaction_cards
    inter = interaction_cards()
    tried = b.dig.setdefault("bodies", []) if b.dig is not None else []
    avoid = attacker_ids(b) | x_suspects(b)
    less = [r for r in REDUCERS if helpers and not reduced(b)]
    for h in sorted(b.hand, key=lambda h: (h not in less, _mv(b, h), h)):
        if h in tried or h in inter or h in (SNAP, WITNESS) or not (_is_creature(b, h) or h in less) or noncreature_ok(b, h):
            continue
        cost = _cost_of(b, h)
        e = (b.catalogue.get(h) if b.catalogue is not None else None) or {}
        if not cost or "X" in cost or any("exchange control" in str(r).lower() for r in e.get("rules") or []):
            continue
        c = b.castable(h)
        p = pay_outside(b, line, cost, avoid=avoid) if c is not None else None
        # a spirit guide that is cast is no mana of our hand any more (tr-r23 gf-fresh-19 row 103: it paid Oboro's {1} in the count, and the loop ended)
        if p is None or not keep(replace(p, used=set(p.used) | ({b.hand[h]} if h in HAND_GUIDES else set()))):
            continue
        tried.append(h)
        return Step("body", c, p, f"cast {h} " + ("during the dig: abilities cost less" if h in less else why))
    return None


def chatter_step(b: Board, line: str) -> Step | None:
    """Chatterstorm from the loop's mana: one Squirrel and a copy per spell cast before it this turn."""
    c = b.castable(CHATTERSTORM)
    p = pay_outside(b, line, "{1}{G}") if c is not None else None
    if p is None:
        return None
    return Step("chatter", c, p, f"Chatterstorm: at least {b.storm + 1} Squirrels (storm {b.storm} from our casts)")


def assemble_step(b: Board, plan: Plan) -> Step | str:
    """Cast the missing half of Samut + Squirrel Girl, or the creature tutor that finds it (X = its mana value), from
    the loop's mana; while it cannot be paid, Candelabra or the loop makes the mana."""
    line = plan.line
    if plan.back or plan.route and b.has(GIRL) and not b.haste_all and any(
            w.name == plan.route and (w.name == SAMUT or w.zone == "copy") for w in ways(b, SAMUT)):
        return engine_paid(b, line, plan)
    if plan.route in (GIRL, SAMUT):
        c = b.castable(plan.route)
        p = pay_outside(b, line, _cost_of(b, plan.route)) if c is not None else None
        if p is not None:
            return Step("cast", c, p, f"cast {plan.route} (Samut + Squirrel Girl)")
    else:
        w = next((w for w in ways(b, GIRL if samut_ready(b) else SAMUT) if w.name == plan.route), None)
        st = way_step(b, line, w, "Samut + Squirrel Girl") if w is not None else None
        if st is not None:
            return st
    u = untap_step(b, line)
    if u is not None:
        return u
    step = engine_step(b, line)
    return step if isinstance(step, Step) else f"{plan.reason}: cannot be paid ({step})"


def engine_paid(b: Board, line: str, plan: Plan) -> Step | str:
    """A finisher's last card, paid by the running engine. The Squirrel engine's mana is its attackers: they are doubled until they kill
    without those that pay, then Earthcraft or their own taps make the mana, a missing colour first from a card in hand."""
    if plan.back:
        w, names = next(w for w in return_ways(b) if w.name == plan.route), [plan.back]
    else:
        w, names = next(w for w in ways(b, SAMUT) if w.name == plan.route), None
    miss = colours_missing(b, line, w.cost)
    card = colour_card(b, miss) if miss else ""
    due = _cost_mv(w.cost) + (_mv(b, card) if card else 0)
    own = line == "squirrel_vitality_shangchi"
    if own and not army_ready(b, max(0, due - sum(b.pool.values()))):
        s = squirrel_step(b, line)
        if s is not None:
            return s
    if card:
        c, p = b.castable(card), pay_any(b, line, _cost_of(b, card))
        if c is not None and p is not None:
            return Step("cast", c, p, f"cast {card}: the {'/'.join(miss)} for {names[0] if names else SAMUT}")
        w = Way(card, "hand", _cost_of(b, card), card)
    st = way_step(b, line, w, "haste for the Squirrels" if names is None else f"returns {names[0]}")
    if st is not None:
        if names and w.name == w.want:
            st = replace(st, kind="witness", names=names, targets=[] if w.name == WITNESS else [str(b.perm(WITNESS).id)])
        elif names:
            st = replace(st, names=[w.want, *names])
        return st
    if pay_any(b, line, w.cost) is None:
        s = (untap_step(b, line) or earth_step(b)) if own else engine_step(b, line)
        if isinstance(s, Step):
            return s
        return f"{plan.reason}: cannot be paid ({s or 'nothing makes the mana'})"
    return f"{plan.reason}: {w.name} is not offered"


def later_army(b: Board, plan: Plan) -> Plan:
    """No finisher this turn, and the Squirrel engine runs: the army is made for the next attack, half of it to spare for what blocks or
    dies until then. Not when it is that large already, and not beyond the interactions left."""
    if plan.kind != "none" or not b.has(GIRL) or not squirrel_runs(b)[0] or tokens_enter_tapped(b) or \
            next((e for e in engines(b) if e.id == "squirrel_vitality_shangchi" and e.ready), None) is None:
        return plan
    if army_ready(b, b.squirrels // 2) or b.squirrels >= 4 * ARMY or 200 > b.budget:
        return plan
    return Plan("dig", "squirrel_vitality_shangchi", "army", f"{plan.reason}; the Squirrels are doubled for the next turn's attack")


def loop_survives(b: Board, line: str, p: Payment | None) -> bool:
    """Whether the Cradle loop can still reach its next untap of Gaea's Cradle after payment ``p``: its remaining costs
    up to that untap, one after the other, from the pool and the sources ``p`` leaves. ``engine_reserve`` counts one
    step and the sources as they are now; a payment that taps Cradle itself, or a loop with two costs to go (Talon
    Gates' {4} then Oboro; Eternal Witness then Snap), needs this. tr-r09/tr-r10 (three RogThras seats): Squirrel
    Girl's activations spent the floating green down to 1 with Talon Gates in hand and Cradle tapped, and a running
    unbounded loop ended there."""
    if line not in CRADLE_LINES or p is None:
        return True
    if line == COPIES:
        return bool(copies(b, Counter(p.pool), p.used))
    if line == "oboro_talon_cradle":
        k = 1 if any(b.has(r) for r in REDUCERS) else 2
        if not b.has(OBORO):
            return True
        if b.has(TALON):
            bills = [("{%d}" % k, True)]
        elif TALON in b.hand:                # Talon Gates enters untapped: its {C} pays one of Oboro's cost
            bills = [] if b.land_drop else [("{4}", False)]
            if k > 1:
                bills.append(("{%d}" % (k - 1), True))
        else:
            return True
    else:
        if b.has(WITNESS) and SNAP in b.hand:
            bills = [("{1}{U}", False)]
        elif WITNESS in b.hand and (SNAP in b.gy or SNAP in b.hand):
            bills = [("{1}{G}{G}", False), ("{1}{U}", False)]
            blue = _blue_land(b)
            off = {x for x in (_cradle_id(b), str(blue.id) if blue is not None else "") if x}
            if b.creatures + 1 - 5 < 1 and _cradle_id(b) in b.taps and pay(b, "{1}{G}{G}", avoid=off) is not None \
                    and pay(b, "{1}{G}{G}", used=set(p.used), pool=Counter(p.pool), avoid=off) is None:
                # at five creatures the loop only gains while Witness is paid without Cradle (witness_off_cradle):
                # bench rp09, rp10: a Thrasios draw took that mana, and the loop ran on at nothing an iteration
                return False
        else:
            return True
    used, pool = set(p.used), Counter(p.pool)
    blue = _blue_land(b) if line == "witness_snap_cradle" else None
    for i, (cost, ability) in enumerate(bills):
        keep = {str(blue.id)} if blue is not None and i < len(bills) - 1 else set()
        q = pay(b, cost, creature_ability=ability, used=used, pool=pool, avoid=keep) or \
            (pay(b, cost, creature_ability=ability, used=used, pool=pool) if keep else None)
        if q is None:
            return False
        used, pool = set(q.used), Counter(q.pool)
    return True


def tax_reserve(b: Board, line: str, step: Step) -> int:
    """Floating mana an opposing tax on this step must leave: 2, or for a cast or draw beside the loop what the loop still needs up to
    its next untap of Gaea's Cradle (tr-r10c seen-02 row 116: Rhystic Study took one of the four that Talon Gates needed)."""
    p = step.payment
    if step.kind in OWN_STEPS or p is None or line not in CRADLE_LINES or not loop_survives(b, line, p):
        return 2
    units = [c for c in "CWUBRG" for _ in range(p.pool.get(c, 0))]       # taken in this order, green last
    lo, hi = 0, len(units)
    while lo < hi:                      # the most the loop can do without (28,000 floated in tr-r12 fresh-03: not one at a time)
        mid = (lo + hi + 1) // 2
        lo, hi = (mid, hi) if loop_survives(b, line, replace(p, pool=Counter(units[mid:]))) else (lo, mid - 1)
    return max(2, len(units) - lo)


OWN_STEPS = ("snap", "witness", "oboro", "talon", "finale", "attack", "unlock", "untap", "land", "protect")
                                             # the loop's own steps, the kill itself, and steps with their own rules


def next_step(b: Board, plan: Plan) -> Step | str:
    """The plan's next action. A step that is not the loop's own waits while its payment would leave the Cradle loop
    unable to run again and the loop can run now: the loop nets mana, so the same step comes back payable. Not when
    the pool left already pays every Squirrel Girl activation the kill still needs."""
    step = _next_step(b, plan)
    line = plan.line
    if not isinstance(step, Step) or step.payment is None or step.kind in OWN_STEPS or line not in CRADLE_LINES \
            or loop_survives(b, line, step.payment):
        return step
    if plan.kind == "win" and step.kind == "squirrel" and plan.finisher == "samut_squirrel_army" \
            and sum(step.payment.pool.values()) >= 4 * max(0, plan.doublings - 1):
        return step
    own = engine_step(b, line)
    if isinstance(own, Step):
        own.text += f" (before '{step.text[:40]}': that payment would end the loop)"
        return own
    return step


def _next_step(b: Board, plan: Plan) -> Step | str:
    """The plan's next action (the simulation's first step), or the reason there is none."""
    line = plan.line
    if plan.finisher == "attack":
        return Step("attack", None, None, plan.reason)
    if plan.finisher == "unlock":
        return plan.step
    land = land_step(b, line)
    if land is not None:
        return land
    prot = protect_step(b, plan)
    if prot is not None:
        return prot
    if plan.finisher == "army":
        return squirrel_step(b, line) or "Squirrel Girl's {1}{G}{G}{G} cannot be paid"
    if plan.finisher == "assemble":
        return assemble_step(b, plan)
    if plan.finisher == HASTE_ATTACK:
        return haste_attack_step(b, line or engine_line(b))
    if plan.kind == "win" and plan.finisher == "finale_haste":
        c = b.castable(FINALE)
        back = finale_returns(b, line)
        if line == "witness_snap_cradle" and WITNESS in b.hand and not b.has(WITNESS) and not back:
            # the bounced Witness first (tr-r07 13f8 row 476): the loop's next cast and an attacker under the haste
            step = engine_step(b, line)
            if isinstance(step, Step):
                return step
        short = finale_need(b) - (attackers_now(b, True) + 1) - (1 if back and not b.has(WITNESS) else 0)
        if back and short <= 0:
            return finale_back(b, line, plan.x or max([10] + list(b.lives)))
        if short > 0 and b.has(GIRL) and not tokens_enter_tapped(b):
            s = squirrel_step(b, line)
            if s is not None:
                return s
        if short > 0 and chatter_ok(b):
            if b.storm >= short - 1:
                s = chatter_step(b, line)
                if s is not None:
                    return s
            elif line:
                step = engine_step(b, line)
                if isinstance(step, Step):
                    step.text += f" (storm {b.storm} of {short - 1} for Chatterstorm)"
                    return step
        if c is not None and short <= 0:
            cline = line or cushion_line(b)
            build, cwhy = finale_cushion(b, cline)
            if build:
                step = engine_step(b, cline)
                if isinstance(step, Step):
                    step.text += f" (mana cushion: {cwhy})"
                    return step
            eline = line or engine_line(b)
            if eline and bodies_allowed(b, plan):
                attackers = attacker_ids(b) | x_suspects(b)
                x_min = plan.x or 10

                def keep(p, attackers=attackers, x_min=x_min):
                    # Finale's {G}{G} and the lethal X still payable without an attacker after this body
                    return pay(b, "{X}{G}{G}", x=x_min, avoid=attackers | p.used, pool=p.pool, used=p.used) is not None
                bs = body_step(b, eline, keep, f"before Finale: one more hasty +X/+X attacker ({{G}}{{G}} and X={x_min} "
                                               "kept)")
                if bs is not None:
                    return bs
            got = finale_payment(b, plan.x)
            if got is not None:
                x, p = got
                target = next((n for n in (SAMUT, GIRL, VITALITY, WITNESS) if n in b.library), "")
                return Step("finale", c, p, f"Finale of Devastation X={x} (creatures +{x}/+{x}, haste; "
                                            f"cushion: {cwhy})", names=[target] if target else [], x=x)
            u = untap_step(b, line)
            if u is not None:
                return u
            more = finale_mana(b) if not (line or engine_line(b)) else None
            if more is not None:
                more[0].text += f": Finale of Devastation kills at X={more[1]}"
                return more[0]
        eline = line or engine_line(b)
        if eline:
            # the plan counted 0 iterations (its mana included the attackers': bench rog-routes-4 g01 row 614 abandoned
            # here with the Witness loop running, and the reference spent Finale at X=41 for Shang-Chi)
            return engine_step(b, eline)
        u = untap_step(b, line)
        return u if u is not None else "Finale cannot be paid yet without tapping its attackers, and no engine runs"
    if plan.kind == "win" and plan.finisher == "samut_squirrel_army":
        if not b.haste_all:
            if plan.route and plan.route != SAMUT:
                w = next((w for w in ways(b, SAMUT) if w.name == plan.route), None)
                st = way_step(b, line, w, "haste") if w is not None else None
                if st is not None and line == "squirrel_vitality_shangchi" and not lethal_now(b, True) and \
                        not army_after(b, st.payment, plan.doublings):
                    # her cost would take the mana the Squirrels double with: the Squirrels first (tr-r06 f2f4 row 154)
                    return squirrel_step(b, line) or st
                if st is not None:
                    return st
                return f"{plan.route} cannot be cast for Samut"
            c = b.castable(SAMUT)
            p = pay_outside(b, line, "{1}{R}") if c is not None else None
            if p is not None:
                return Step("cast", c, p, "cast Samut, Hazoret's Champion (haste)")
            return "Samut, Hazoret's Champion cannot be cast"
        if lethal_now(b, True):
            return Step("attack", None, None, f"attack: {attack_power(b, True)} hasty power kills every opponent "
                                              f"({sum(b.lives)} life)")
        if tokens_enter_tapped(b):
            return f"new tokens enter tapped ({b.locks['enter_tapped']}): Squirrel Girl adds no attackers"
        s = squirrel_step(b, line, protect=True)
        if s is not None:
            return s
        if b.choice(GIRL, "activate") is None and sum(b.pool.values()) >= 4 * max(1, plan.doublings):
            # the pool already pays every activation but the engine does not offer it (bench rog-routes-4 g01: 850
            # green floated, the loop ran on until the interaction cap): no more loop iterations for this finisher
            return "Squirrel Girl's activation is not offered (the pool already pays it)"
        u = untap_step(b, line)
        if u is not None:
            return u
        return engine_step(b, line) if line and line != "squirrel_vitality_shangchi" else \
            "Squirrel Girl's activation cannot be paid"
    if plan.kind == "win" and plan.finisher == "chatter_army":
        if not b.haste_all:
            c = b.castable(SAMUT)
            p = pay_outside(b, line, "{1}{R}") if c is not None else None
            if p is not None:
                return Step("cast", c, p, "cast Samut, Hazoret's Champion (haste for the storm Squirrels)")
            step = engine_step(b, line)
            return step if isinstance(step, Step) else "Samut, Hazoret's Champion cannot be cast"
        if lethal_now(b, True):
            return Step("attack", None, None, f"attack: {attack_power(b, True)} hasty power kills every opponent "
                                              f"({sum(b.lives)} life)")
        if line == "witness_snap_cradle" and WITNESS in b.hand and not b.has(WITNESS):
            step = engine_step(b, line)
            if isinstance(step, Step):
                return step
        if b.storm >= plan.storm and chatter_ok(b):
            s = chatter_step(b, line)
            if s is not None:
                return s
        step = engine_step(b, line)
        if isinstance(step, Step):
            step.text += f" (storm {b.storm} of {plan.storm} for Chatterstorm)"
        return step
    if plan.kind == "dig":
        fin_held = finale_finisher(b, plan)
        if b.has(GIRL) and line in ("witness_snap_cradle", "oboro_talon_cradle", "squirrel_vitality_shangchi") \
                and (squirrels_first(b) if line == "squirrel_vitality_shangchi" else b.squirrels < 32):
            # each activation adds creatures, so Gaea's Cradle (and the loop's net) grows
            s = squirrel_step(b, line, protect=fin_held)
            if s is not None:
                return s
        if not b.has(THRASIOS):
            s = spare_blue(b, line)
            if isinstance(s, Step):
                return s
            c = b.castable(THRASIOS)
            if c is not None:
                p = pay_any(b, line, _commander_cost(b, THRASIOS), legendary=True)
                if p is None and line == "witness_snap_cradle" and sum(b.pool.values()) >= dig_pool_target(b):
                    # the pool holds the whole dig: the loop's blue land may now pay Thrasios's {U}
                    p = pay(b, _commander_cost(b, THRASIOS), legendary=True)
                if p is not None:
                    return Step("cast", c, p, "cast Thrasios, Triton Hero (the dig's outlet)")
            step = engine_step(b, line)
            return step if isinstance(step, Step) else f"Thrasios cannot be cast ({step})"
        if plan.then == "finale_haste" and plan.storm and chatter_ok(b) and b.storm >= plan.storm:
            # Chatterstorm as soon as the storm covers Finale's shortfall, before the dig: each storm copy is one more
            # resolution (bench rog-routes-1 chatterstorm-finale-blockers: cast after the dig at storm ~210, its copies
            # took 280 s), and the tokens raise Gaea's Cradle's N for every draw
            s = chatter_step(b, line)
            if s is not None:
                return s
        floor = b.dig_keep if plan.then else DIG_RESERVE
        if b.library_size <= floor:
            return f"the library is down to {b.library_size}: no more Thrasios draws"
        keep = engine_reserve(b, line)
        # one mana an iteration is some twenty decisions a draw (bench r11rog rs05: 1000 decisions, five creatures and
        # Training Grounds held): there the first dig too
        if line in CRADLE_LINES and line != COPIES and engines_net(b, line) < (3 if plan.then else 2) or plan.bodies:
            # a cheap creature from the drawn cards raises Gaea's Cradle's N, so every later draw costs fewer
            # iterations (bodies are the kill's next step anyway)
            bs = body_step(b, line, lambda p: sum(p.pool.values()) >= keep and loop_survives(b, line, p),
                           "during the dig: Gaea's Cradle makes one more an iteration", helpers=True)
            if bs is not None:
                return bs
        # the loop first while the pool cannot pay a draw (and its opposing taxes); then draws from the pool
        step = engine_step(b, line) if line != "squirrel_vitality_shangchi" else None
        if sum(b.pool.values()) < 4 + 2 * b.tithes + keep:
            u = untap_step(b, line)
            if u is not None:
                return u
            if isinstance(step, Step):
                return step
        if line == "witness_snap_cradle" and isinstance(step, Step) and shot_piece(b, line) == WITNESS:
            return step             # back to our hand before the draw that an opponent answers with damage (F-166, tr-r19 ia-fresh-08 row 357)
        c = b.choice(THRASIOS, "activate")
        if c is not None:
            p = loop_payment(b, line, draw_ability(b), fin_held, creature_ability=True, by=THRASIOS)
            if p is not None and (sum(p.pool.values()) >= keep + 2 * b.tithes or not isinstance(step, Step)):
                if b.draw_pain and b.life <= b.draw_pain:
                    # F-009 (tr-r08 g03-ae54 rows 531-542: Thrasios dug at 1 life under Orcish Bowmasters and died):
                    # the draw's life loss is counted before it is taken (csi/drawpain.py)
                    if b.dig is not None and not b.dig.get("stop"):
                        b.dig.update(stop=f"life {b.life}: a draw costs {b.draw_pain}", library=b.library_size,
                                     budget=b.budget)
                    return f"the dig stops: life {b.life} and each draw costs {b.draw_pain} (opposing draw punishers)"
                return Step("thrasios", c, p, "Thrasios: scry 1, then a land or a draw", ability="scry")
        return step if step is not None else engine_step(b, line)
    return plan.reason


def finale_finisher(b: Board, plan: Plan | None = None) -> bool:
    """M2 (round 9 fresh-08): Finale of Devastation is the kill's finisher (in hand, or the plan's finisher or next
    step), so its attackers are not mana."""
    return FINALE in b.hand and not finale_ok(b) or (plan is not None and "finale" in f"{plan.finisher} {plan.then}")


def loop_payment(b: Board, line: str, cost: str, protect: bool, **kw) -> Payment | None:
    """``pay_outside`` for a loop step (a Thrasios draw) that, with Finale the finisher (``protect``), taps none of the
    attackers Finale needs: first with every attacker avoided, then with only the ones past Finale's count
    (finale_need, one per opponent past blockers, Finale's fetched creature counted) free to tap. fresh-08 rows 731-797:
    the dig tapped all 63 Squirrels, Rograkh, Samut and Shang-Chi while 61-76 green floated; Finale X=59 had no
    attacker."""
    if not protect:
        return pay_outside(b, line, cost, **kw)
    att = attacker_ids(b)
    p = pay_outside(b, line, cost, avoid=att, **kw)
    if p is not None:
        return p
    spare = len(att) + 1 - finale_need(b)
    if spare <= 0:
        return None
    order = sorted(att, key=lambda sid: (b.perms[sid].has("flying") or b.perms[sid].has("can't be blocked"),
                                         int(b.perms[sid].power or 0), sid))
    p = pay_outside(b, line, cost, avoid=set(order[spare:]), **kw)
    return p if p is not None and len(att - p.used) + 1 >= finale_need(b) else None


def engines_net(b: Board, line: str) -> int:
    return next((e.net for e in engines(b) if e.id == line), 0)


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


def _cushion_note(ctx: Context, b: Board) -> None:
    from . import cushion
    c = b.cushion
    cushion.note(ctx, "rogthras", c["target"], c["pool"], c["stop"], budget=c["budget"])


def _commander_tax(ctx: Context, b: Board, mem: dict[str, Any]) -> None:
    """Times each commander was cast from the command zone, read from its permanent's hint and remembered; one that was countered, or died before we
    saw it, by the count of the command zone (tr-r22 ia-fresh-17 row 57: Rograkh was countered, and his {2} was called free)."""
    times = mem.setdefault("cmd_times", {})
    for name in (THRASIOS, ROGRAKH):
        p = b.perm(name)
        for r in (p.rules or []) if p is not None else []:
            m = re.search(r"Commander (\d+) times? played", str(r))
            if m:
                times[name] = int(m.group(1))
    from .specialist import count_plays
    count_plays(ctx)
    counted = ctx.memory.__dict__.get("csi_cmd_tax") or {}
    b.tax = {n: max(int(times.get(n, 0)), int(counted.get(n, 0))) for n in (THRASIOS, ROGRAKH)}


def evaluate(spec: Any, ctx: Context) -> list[Recommendation]:
    """Entry point from CsiSpecialist for RogThras (csi-001-basic, goldfish and interactive)."""
    shielded(ctx)               # The One Ring's turn is remembered from every decision
    correct_view(ctx)
    _note_cast(ctx)
    if ctx.kind == "blockers" and ctx.p("rog_lines", 1):
        return keep_from_blocking(spec, ctx)
    recs = _evaluate(spec, ctx)
    if ctx.view.my_turn or not int(ctx.view.me.library_size or 0):
        never = empty_library(spec, ctx)
        recs = never if ctx.kind == "ask" and never else list(recs) + never
    if ctx.p("rog_lines", 1) and ctx.kind == "priority" and any(
            c.get("name") == FINALE and c.get("action") == "cast" and all(str(r.action.get("choice")) != str(choice_key(c)) for r in recs)
            for c in ctx.choices or []):
        # at every prompt, not our main phase alone: Valley Floodcaller lets it be cast over our own Sol Ring (tr-r17 ia-seen-01 row 121:
        # X=0 for Dryad Arbor, and the only finisher was gone)
        recs = with_finale_veto(spec, ctx, read_board(ctx, 0), list(recs))
    if ctx.p("rog_lines", 1) and ctx.kind == "priority":
        recs = list(recs) + held_back(spec, ctx, recs)
    if ctx.p("rog_lines", 1) and ctx.kind == "priority" and ctx.view.my_turn:
        recs = list(recs) + x_vetoes(spec, ctx) + unpaid_vetoes(spec, ctx, recs) + early_vetoes(spec, ctx) + legend_vetoes(spec, ctx) + \
            clone_vetoes(spec, ctx, recs) + talon_vetoes(spec, ctx, recs)
    return recs


def talon_vetoes(spec: Any, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
    """Talon Gates' {4} from the hand is not paid while the same mana draws with Thrasios, unless the planner chose it: one colourless
    land for a card (tr-r18 ia-seen-06 row 134, cast by the reference over our own draw on the stack)."""
    t = next((c for c in ctx.choices or [] if c.get("name") == TALON and c.get("action") == "activate"), None)
    if t is None or any(str(r.action.get("choice")) == str(choice_key(t)) and r.score > 0 for r in recs):
        return []
    b = read_board(ctx, 0)
    if TALON not in b.hand or b.choice(THRASIOS, "activate") is None or pay(b, draw_ability(b), creature_ability=True, by=THRASIOS) is None:
        return []
    why = "rog lines: the mana is Thrasios's; Talon Gates enters for the loop"
    return [spec.rec({"choice": choice_key(t)}, -1000.0, why, csi_level=2, rog_lines=why)]


BLOCK_LIFE = 10                 # below this the reference pilot chumps: the choice stays its own


def line_role(p: Any, target: str = "") -> str:
    """What a creature of ours is to the deck's lines, read from the line table (``target``: the line now pursued, named first)
    and its own text; "" for a mere body."""
    lines = sorted(table()[0].values(), key=lambda ln: ln.id != target)
    line = next((ln for ln in lines for pc in ln.pieces if p.name in ln.slot_cards(pc)), None)
    text = " ".join(str(r) for r in p.rules or []).lower()
    return f"a piece of {line.id}" if line is not None else "the haste of the attack" if "creatures you control have haste" in text \
        else "a mana multiplier" if CUB_TAP.search(text) or KINNAN_TAP.search(text) else ""


def keep_from_blocking(spec: Any, ctx: Context) -> list[Recommendation]:
    """A deck that races gives up no piece of its lines in a block it does not need (tr-r11e fresh-12: Samut, Hazoret's Champion traded
    with a 2/2 at 39 life with Nature's Rhythm in hand, and the next turn's attack had no haste). The reference pilot's own blocks,
    planned without the pieces that would die; only when this attack and then every other opponent's whole board, unblocked, still
    leave more than ``BLOCK_LIFE`` before our next turn, and no commander comes near 21."""
    if not ctx.p("csi_goldfish", 0) or not ctx.p("rog_keep_blockers", 1):
        return []
    from ..generalist.combat import duel, fighter_from, plan_blocks
    view, attackers, mine, roles = ctx.view, {}, {}, {}
    groups = [a for g in view.combat if g.get("defending") in (view.me.name, None) for a in g.get("attackers") or []]
    for a in groups or view.incoming:
        attackers.setdefault(str(a.get("id")), fighter_from(view.perms_by_id.get(str(a.get("id"))), a, ctx.valuer, view))
    target = (ctx.memory.__dict__.get(MEM) or {}).get("target", "")
    for c in ctx.choices or []:
        i = choice_key(c)
        p = view.perms_by_id.get(i)
        if p is not None and p.is_creature and i not in ctx.memory.bad_blockers.get(view.turn, set()):
            mine.setdefault(i, fighter_from(p, c, ctx.valuer, view))
            if line_role(p, target):
                roles[i] = line_role(p, target)
    params = {**ctx.config.params, **ctx.profile.params}
    foes = list(attackers.values())
    # a plan made with the pieces, to see whether one would die in it: in a double block either may
    pairs = plan_blocks(view, foes, list(mine.values()), params).pairs if roles and foes else []
    crowd = Counter(a for _b, a in pairs)
    lost = [b for b, a in pairs if b in roles and (crowd[a] > 1 or duel(attackers[a], mine[b])[1])]
    if not lost:
        return []
    plan = plan_blocks(view, foes, [f for i, f in mine.items() if i not in roles], params)
    # what may still come before our turn: every creature of the opponents that is not attacking now (whose turn it is does not
    # matter: too many counted is the safe side), and what attacks now and could attack again is counted once
    later = [fighter_from(p, {}, ctx.valuer, view) for o in view.opponents for p in o.battlefield
             if p.is_creature and str(p.id) not in attackers]
    if view.me.life - plan.features["incoming_after"] - sum(f.damage for f in later) <= BLOCK_LIFE or any(
            f.commander and f.commander_damage.get(view.me.name, 0) + f.damage >= 21 for f in foes + later):
        return []
    crowd = Counter(a for _b, a in plan.pairs)
    pairs = [(b, a) for b, a in dict(plan.pairs).items() if "menace" not in attackers[a].keywords or crowd[a] > 1]
    act = {"blockers": ",".join(f"{b}:{a}" for b, a in pairs)} if pairs else {"choice": "no"}
    return [spec.rec(act, 60.0, "rog lines: no block that loses " + ", ".join(f"{mine[i].name} ({roles[i]})" for i in lost) +
                     f": {view.me.life} life is enough until our turn", csi_level=3)]


def early_vetoes(spec: Any, ctx: Context) -> list[Recommendation]:
    """Our own upkeep and draw step: nothing is cast there that the main phase's mana could pay for. The mana is gone by then
    (round 10 seen-02 and round 11 seen-08: Borne Upon a Wind; fresh-05: creatures through Valley Floodcaller, and Enduring Vitality
    could not be cast; tr-r11b fresh-09: Talon Gates' {4}, with every land). Answers to an opponent's object stay the reference's call."""
    if not ctx.p("rog_early_veto", 1) or str(getattr(ctx.view, "step", "") or "").upper() not in ("UPKEEP", "DRAW") or \
            ctx.view.is_main_phase:
        return []
    from .goldfish import interaction_cards
    inter = interaction_cards() if not ctx.p("csi_goldfish", 0) else frozenset()
    return [spec.rec({"choice": choice_key(c)}, -1000.0, f"rog lines: {c.get('name')} waits for the main phase: its mana is that "
                     "turn's", csi_level=2) for c in ctx.choices or []
            if c.get("action") == "cast" and str(c.get("name")) not in inter
            or c.get("action") == "activate" and str(c.get("name")) in (TALON, OBORO, THRASIOS, GIRL)]


def legend_vetoes(spec: Any, ctx: Context) -> list[Recommendation]:
    """The engine offers a spell because Delighted Halfling's legendary-only mana seems to pay it: the cast is undone (tr-r11b seen-07
    row 50, Biomancer's Familiar). Only a plain cost that legendary mana alone completes; anything with another way to be paid
    stays."""
    taps = read_taps(ctx)
    if not any(u.restricted == "legendary" for opts in taps.values() for t in opts for u in t.units):
        return []
    from . import resources
    srcs, pool, out = resources.read(ctx, hand=parts.on("sources")), resources.floating(ctx), []
    if any(p.name == ROGRAKH for p in ctx.view.me.battlefield):
        srcs = srcs + [s for s in _sources(SimpleNamespace(taps=taps, perms={str(p.id): p for p in ctx.view.me.battlefield}))
                       if s.name == "Mox Amber" and all(x.id != s.id for x in srcs)]
    for c in ctx.choices or []:
        e = (ctx.catalogue.get(str(c.get("name") or "")) if ctx.catalogue is not None else None) or {}
        cost = str(e.get("mana_cost") or "")
        text = " ".join(str(r) for r in e.get("rules") or []).lower()
        if c.get("action") != "cast" or not cost or "X" in cost or "Legendary" in (e.get("supertypes") or []) or \
                re.search(r"rather than pay|without paying|convoke|delve|improvise|evoke|affinity|less to cast|/p\}", text + cost.lower()):
            continue
        if resources.pay(cost, srcs, pool) is None and resources.pay(cost, srcs, pool, legendary=True) is not None:
            out.append(spec.rec({"choice": choice_key(c)}, -1000.0, f"rog lines: only legendary mana would complete {c.get('name')}'s cost",
                                csi_level=2))
    return out


CLONE = re.compile(r"enter as a copy of any creature on the battlefield", re.I)


def copy_worth(bf: Any, opps: Any, cat: Any) -> bool:
    """Whether a clone has a creature to copy that the legend rule does not take from us at once."""
    def legend(p):
        return "Legendary" in ((p.card or (cat.get(p.name) if cat is not None else None) or {}).get("supertypes") or [])
    ours = {p.name for p in bf if legend(p)}
    return any(p.is_creature and p.name not in ours for p in [*bf, *(q for o in opps for q in o.battlefield)])


def clone_vetoes(spec: Any, ctx: Context, recs: list) -> list[Recommendation]:
    """A clone waits while all it could copy is a legend of ours: one of the two would go to the graveyard (tr-r16 gf-seen-06 row 8:
    Phantasmal Image as a second Rograkh, a card and two mana on turn 1). What the planner itself sends has its copy."""
    ours = {str(r.action.get("choice")) for r in recs if r.score > 0}
    out = []
    for c in ctx.choices or []:
        e = (ctx.catalogue.get(str(c.get("name") or "")) if ctx.catalogue is not None else None) or {}
        if c.get("action") == "cast" and str(choice_key(c)) not in ours and any(CLONE.search(str(r)) for r in e.get("rules") or []) and \
                not copy_worth(ctx.view.me.battlefield, ctx.view.opponents, ctx.catalogue):
            out.append(spec.rec({"choice": choice_key(c)}, -1000.0, f"rog lines: {c.get('name')} waits: all it could copy is a legend of ours",
                                csi_level=2))
    return out


def step_text(step: Any) -> str:
    return str(getattr(step, "text", "") or "")


def _answers_held(ctx: Context) -> bool:
    """Interactive: whether an answer that can be cast now silences the plan. It does not (tr-r18 ia-fresh-04 row 72: Collector Ouphe was
    castable, the plan said nothing, Earthcraft came a turn later): the answer is one offer among others, and the interaction part casts it
    or keeps its mana by recommendations and vetoes that outrank development (interact/)."""
    if ctx.p("csi_goldfish", 0) or ctx.p("rog_plan_with_answers", 1):
        return False
    from .goldfish import interaction_cards
    inter = interaction_cards()
    return any(c.get("action") == "cast" and str(c.get("name")) in inter for c in ctx.choices)


def _idle(spec: Any, ctx: Context, b: Board, why: str) -> list[Recommendation]:
    """The turn's moves are played and next turn's are fixed: spare mana draws with Thrasios, or we pass."""
    c = b.choice(THRASIOS, "activate")
    p = pay(b, draw_ability(b), creature_ability=True, by=THRASIOS) if c is not None else None
    _record(ctx, {"plan": why, "line": None, "kind": "ahead"})
    if p is not None:
        return [spec.rec({"choice": choice_key(c), "mana_plan": p.plan} if p.plan else {"choice": choice_key(c)}, SCORE,
                         f"rog lines: {why}: Thrasios draws with the spare mana", csi_level=3)]
    return [spec.rec({"choice": "no"}, SCORE, f"rog lines: {why}: pass", csi_level=3)]


def army_stands_still(last: tuple | None, power: tuple) -> bool:
    """The same activation twice must raise the hasty power (`lethal_now` is what it feeds) or the number of Squirrels: few of them do not get
    past the blockers at all (F-233, tr-r21 ia-seen-16: a power of 0 and 0 on the way from two to 64 ended a won turn)."""
    return last is not None and power[0] <= last[0] and power[1] <= last[1]


def _evaluate(spec: Any, ctx: Context) -> list[Recommendation]:
    if not ctx.p("rog_lines", 1):
        return []
    view = ctx.view
    _note_order(ctx)
    if not view.my_turn:
        top = _top(ctx)
        aimed = _own_target(spec, ctx, str(top.get("name") or "")) if ctx.kind == "target" and ctx.choices and not top.get("ability_text") and \
            (top.get("controller") or top.get("owner")) == view.me.name else None
        return aimed if aimed is not None else offturn_dig(spec, ctx)
    left, mem = _budget_left(ctx)
    out = _prompt(spec, ctx, mem)
    if out is not None:
        return out
    out = budget_prompt(spec, ctx, mem, left)
    if out is not None:
        return out
    if ctx.kind in ("target", "choose_choice"):
        return discard_keep(spec, ctx) or tap_cost_target(spec, ctx, left) or piece_target(spec, ctx, mem, left)
    if ctx.kind == "priority" and not view.is_main_phase and int(view.me.library_size or 0) == 0 and \
            not answerable(ctx):
        # the deck drawn this turn and the attack under way: nothing outside the main phase is worth a card draw from
        # the empty library (bench rog-routes-5 chatterstorm-finale-blockers: during declare attackers the reference
        # flashed Valley Floodcaller, then cycled Cloud of Faeries, and RogThras lost to the empty library before
        # combat damage; 21 attackers with Finale X=73 were removed from combat)
        return [spec.rec({"choice": "no"}, SCORE, "rog lines: the library is empty: pass (no card draw) until combat "
                                                  "damage", csi_level=2)]
    if ctx.kind != "priority" or not view.is_main_phase:
        return []
    held = finale_held(spec, ctx, mem)
    if held is not None:
        return held
    if view.stack:
        return _hold_stack(spec, ctx, mem)
    b = read_board(ctx, left)
    _set_stuck_aside(mem, b)
    if not ctx.p("csi_cushion", 1):
        b.cushion = {"off": True}
    b.protected = bool(mem.get("protected")) or not ctx.p("rog_protect", 1)
    if ctx.p("rog_draw_deck", 1):
        b.dig = mem.setdefault("dig", {"draws": 0})
        b.dig_seconds, b.turn_seconds = dig_clocks(ctx)
        b.dig_keep = int(ctx.p("rog_dig_keep", 1))
    _commander_tax(ctx, b, mem)
    retry = _x_retry(spec, ctx, mem, b)
    if retry:
        return retry
    stopped = bool((b.dig or {}).get("stop"))
    plan = simulate(b)
    if (plan.kind == "none" or plan.kind == "dig" and not plan.then) and ctx.p("rog_setup", 1):
        from . import rog_setup
        from .specialist import _commander_cost as cost_of
        plan = rog_setup.unlock(ctx, b, mem, sorted(b.library), (ROGRAKH, THRASIOS), cost_of, plan) or plan
    plan.away = b.away
    port.win_line(ctx)                          # said again below, by the step that carries it out
    dig_rec = _dig_record(b, stopped)
    latched = ""
    if plan.kind == "win" or plan.then:
        if plan.finisher != "attack":
            # a verified kill this turn: remembered so a state inside the loop's iteration (Witness bounced by Snap)
            # cannot turn it into a dig or a development play (I-030: tr-r07 13f8 RogThras1 rows 471-476)
            mem["latch"] = {"line": plan.line or engine_line(b), "finisher": plan.then or plan.finisher, "n": 0,
                            "reason": plan.reason}
    elif mem.get("latch") and plan.finisher != "assemble":
        lt = mem["latch"]
        step0 = engine_step(b, lt["line"]) if lt.get("line") and lt["n"] < LATCH_STEPS and \
            any(e.id == lt["line"] and e.ready for e in engines(b)) else None
        if isinstance(step0, Step):
            lt["n"] += 1
            latched = f"latched kill ({lt['finisher']}, step {lt['n']} of {LATCH_STEPS}): {plan.summary()}"
            plan = Plan("win", lt["line"], lt["finisher"], f"the verified kill continues: {lt['reason']}")
        else:
            mem["log"].append(f"T{view.turn} latched kill dropped: {plan.summary()}")
            mem["latch"] = None
    setup = None
    if plan.kind in ("none", "dig") and not plan.then and b.has(GIRL) and not b.haste_all and ctx.p("rog_setup", 1) and \
            not tokens_enter_tapped(b) and any(e.id == "squirrel_vitality_shangchi" and e.ready for e in engines(b)):
        from . import rog_setup
        from .specialist import _commander_cost as cost_of
        setup = rog_setup.haste(ctx, b, mem, sorted(b.library), (ROGRAKH, THRASIOS), cost_of)
        if setup is not None:
            plan = Plan("setup", "squirrel_vitality_shangchi", "", HASTE)
    if setup is None and plan.kind == "dig" and plan.finisher == "thrasios_dig" and not plan.then and ctx.p("rog_setup", 1):
        # the engine runs, and the cards we hold may finish without a look at the library
        from . import rog_setup
        from .specialist import _commander_cost as cost_of
        setup = rog_setup.step(ctx, b, mem, sorted(b.library), (ROGRAKH, THRASIOS), cost_of, digs=True)
        if setup is not None:
            plan = Plan("setup", "", "", PAYABLE)
    mem["plan"] = plan.summary()
    if b.locks.get("deafening") and plan.kind in ("win", "dig"):
        b.locks["kept"] = (FINALE,) if FINALE in b.hand and not finale_ok(b) else FINISHER_SPELLS
    try:
        # M2: the live engine (or the best assembled one) as an untap_loop offer with its outlets and finishers
        from . import modules
        offers = modules.rogthras_offers(b)
        off = next((o for o in offers if o.engine == plan.line), None) or next((o for o in offers if o.live), None)
        if off is not None:
            req = modules.finale_x(b.lives, b.blockers, attackers_now(b, True), b.locks) \
                if "finale" in f"{plan.finisher} {plan.then}" or plan.bodies else None
            modules.note(ctx, off, req, plan.summary())
    except Exception:  # noqa: BLE001 - the record is instrumentation; it never changes the step
        pass
    if (plan.kind == "win" or plan.then) and not plan.away:
        from .metrics import win_found
        win_found("rogthras")                              # M0 counter (metrics.py)
    if plan.kind == "none":
        if mem.get("active"):
            coordinator.end_loop(ctx, "rogthras", mem, plan.reason)
            mem["log"].append(f"T{view.turn} abandoned: {plan.reason}")
        if not plan.line and ctx.p("rog_setup", 1):
            from . import rog_setup
            from .specialist import _commander_cost as cost_of
            setup = rog_setup.step(ctx, b, mem, sorted(b.library), (ROGRAKH, THRASIOS), cost_of)
            if setup is None:
                setup = rog_setup.rush(ctx, b, mem, sorted(b.library), (ROGRAKH, THRASIOS), cost_of)
            if setup is None and ctx.p("rog_ahead", 1) and not _answers_held(ctx):
                setup = rog_setup.ahead(ctx, b, mem, sorted(b.library), (ROGRAKH, THRASIOS), cost_of)
                if isinstance(setup, str):          # this turn's part is done: the draws keep the hand, nothing else is cast
                    return _idle(spec, ctx, b, setup)
            if setup is None and ctx.p("rog_gather", 1):
                setup = rog_setup.gather(ctx, b, mem, sorted(b.library), (ROGRAKH, THRASIOS), cost_of)
            if setup is None and earth_lands(b):
                setup = rog_setup.crowd(ctx, b, mem, sorted(b.library), (ROGRAKH, THRASIOS), cost_of)
        if setup is None and b.host and not plan.line and ctx.p("rog_setup", 1):
            from . import rog_setup
            from .specialist import _commander_cost as cost_of
            setup = rog_setup.landfall(ctx, b, mem, sorted(b.library), (ROGRAKH, THRASIOS), cost_of)
        if setup is None:
            _record(ctx, dict({"plan": plan.summary(), "line": plan.line or None, "kind": plan.kind}, **dig_rec))
            recs = develop(spec, ctx, mem, b, plan)
            setup = mem.pop("kinnan_step", None)
            if setup is None:
                setup = earth_cast(b) if not recs and not plan.line and not _answers_held(ctx) and ctx.p("rog_earth_cast", 1) else None
            if setup is None and not recs and not plan.line and not _answers_held(ctx) and ctx.p("rog_setup", 1) and ctx.p("rog_ahead", 1):
                from . import rog_setup
                from .specialist import _commander_cost as cost_of
                setup = rog_setup.later(ctx, b, mem, sorted(b.library), (ROGRAKH, THRASIOS), cost_of)
            if setup is None and not recs and not plan.line and not _answers_held(ctx):
                setup = earth_dig(b)
            if setup is None:
                return with_finale_veto(spec, ctx, b, recs or land_order(spec, ctx, b))
        plan = Plan("setup", "", "", "a mana source from now on" if "[mana:" in step_text(setup) else
                    "another Badgermole Cub" if "[landfall]" in step_text(setup) else
                    GATHERED if "[pieces this turn:" in step_text(setup) else
                    RUSHED if "[mana for the draws:" in step_text(setup) else
                    CROWDED if "[Earthcraft pays:" in step_text(setup) else
                    PAYABLE if "[next turn:" not in step_text(setup) else
                    "with the cards now in hand the engine runs next turn")
        mem["plan"] = plan.summary()
    if plan.finisher == "attack":
        # already lethal on board: the reference pilot's attack and csi/combat.py's split take it from here
        _record(ctx, {"plan": plan.summary(), "line": None, "kind": plan.kind})
        return with_finale_veto(spec, ctx, b, [])
    step = setup if plan.kind == "setup" else engine_step(b, plan.line) if latched else next_step(b, plan)
    if isinstance(step, str) and plan.kind == "dig" and not plan.then and not latched and ctx.p("rog_setup", 1):
        # every piece is there and its first move cannot be paid: what pays for it is a set-up of its own (tr-tryrog-18 fresh-09:
        # {C}{C} floating, Talon Gates' {4} unpayable, and Oboro's {2} untaps Gaea's Cradle first)
        from . import rog_setup
        from .specialist import _commander_cost as cost_of
        setup = rog_setup.step(ctx, b, mem, sorted(b.library), (ROGRAKH, THRASIOS), cost_of)
        if setup is not None and not isinstance(setup, str):
            step, plan = setup, Plan("setup", "", "", PAYABLE)
            mem["plan"] = plan.summary()
    stall = "" if isinstance(step, str) else _stalled(mem, b, plan, step) or ("" if plan.kind == "setup" else _glut(mem, b, plan, step))
    if plan.then and b.dig is not None and (isinstance(step, str) or stall):
        # the dig before a verified kill cannot go on (bench rog-routes-1 drawall-witness-magus: the progress guard
        # abandoned the dig, the reference spent the loop's mana and Finale was discarded at cleanup): the dig stops
        # and the kill goes now (I-030: a verified kill before any development action)
        why = stall or step
        b.dig["stop"] = f"dig abandoned: {why}"
        mem["log"].append(f"T{view.turn} dig stopped ({why}): the verified kill goes now")
        mem.pop("prog_dig", None)
        plan = simulate(b)
        plan.away = b.away
        mem["plan"] = plan.summary()
        dig_rec = _dig_record(b, stopped)
        step = next_step(b, plan) if plan.kind == "win" else f"no kill after the dig stopped: {plan.summary()}"
        stall = ""
    if stall:
        coordinator.end_loop(ctx, "rogthras", mem, stall)
        mem["log"].append(f"T{view.turn} abandoned: {stall}")
        _record(ctx, {"plan": plan.summary(), "abandoned": stall})
        return with_finale_veto(spec, ctx, b, [])
    b.locks.pop("kept", None)                   # no line goes on: what the turn has left is for developing
    if isinstance(step, str):
        coordinator.end_loop(ctx, "rogthras", mem, f"{plan.line or plan.finisher}: {step}")
        mem["log"].append(f"T{view.turn} abandoned ({plan.line or plan.finisher}): {step}")
        _record(ctx, dict({"plan": plan.summary(), "abandoned": step, "line": plan.line, "finisher": plan.finisher},
                          **dig_rec))
        return with_finale_veto(spec, ctx, b, develop(spec, ctx, mem, b, plan))
    if step.kind == "squirrel" and plan.finisher == "samut_squirrel_army":
        power = (attack_power(b, True), b.squirrels)
        last = mem.get("army_power")
        mem["army_power"] = power
        if army_stands_still(last, power):
            coordinator.end_loop(ctx, "rogthras", mem, "a Squirrel Girl activation did not raise the hasty power")
            mem["log"].append(f"T{view.turn} abandoned: a Squirrel Girl activation did not raise the hasty power "
                              f"({last} -> {power})")
            _record(ctx, {"plan": plan.summary(), "abandoned": "an activation did not raise the hasty power"})
            return with_finale_veto(spec, ctx, b, [])
    if pace.of(ctx) and not b.away and _held(ctx, b, plan, step, left):
        mem["latch"], b.locks["kept"] = None, ()
        _record(ctx, {"plan": plan.summary(), "line": plan.line or None, "kind": "held"})
        return with_finale_veto(spec, ctx, b, [])
    mem["active"] = True
    if step.payment is not None and step.payment.stuck:
        mem["stuck_new"] = (sum(step.payment.stuck.values()), Counter(step.payment.pool))
    mem["steps"] = mem.get("steps", 0) + 1
    mem["step"] = {"kind": step.kind, "targets": list(step.targets), "names": list(step.names), "x": step.x,
                   "colours": list(step.payment.colours if step.payment else []), "ability": step.ability,
                   "card": str((step.choice or {}).get("name") or ""), "n": 0}
    if step.give:
        mem["step"]["give"] = step.give
    if step.copy is not None:
        mem["step"]["copy"] = step.copy
    if plan.kind == "setup":
        mem["step"]["paying"] = [str(e).split(":")[0] for e in (step.payment.entries if step.payment else [])]
    # pieces without an engine this turn or next are development: a veto that keeps an answer's mana (level 4) goes before them
    feats = {"csi_level": 5 if plan.reason in (GATHERED, CROWDED, RUSHED) else 3, "rog_lines": plan.summary()}
    if plan.reason == GATHERED:
        feats["whole_turn"] = True              # several plays of this turn that need each other's mana (last_look.answer_as_a_land)
    if plan.line and plan.kind in ("win", "dig") and plan.finisher != "army":
        feats["engine_now"] = True              # an engine that pays for itself runs from this step on: our game is decided this turn
    mem["step"]["runs"] = "engine_now" in feats or plan.kind == "setup" and plan.reason in (PAYABLE, HASTE)       # ... or once this step has brought its piece
    rec = {"plan": plan.summary(), "step": step.kind, "text": step.text, "line": plan.line, "finisher": plan.finisher}
    if latched:
        rec["latched"] = latched
    _record(ctx, dict(rec, **dig_rec))
    reason = f"rog lines: {step.text} ({plan.summary()})"
    if step.kind == "attack":
        # the attack is lethal: go to combat (the declaration is csi/combat.py's lethal split)
        return [spec.rec({"choice": "no"}, SCORE, reason, **feats)]
    if step.kind in ("tutor", "harmonize"):
        card = str((step.choice or {}).get("name") or "")
        mem["tutor"] = {"by": card, "want": list(step.names), "line": plan.finisher, "turn": view.turn}
        if card in X_TUTORS:
            mem["xcast"] = {"card": card, "x": step.x, "target": (step.names or [""])[0], "tries": 1, "turn": view.turn,
                            "plan": step.payment.plan if step.payment else "", "min_x": step.x}
    if step.kind == "setup" and _x_cost(ctx, str((step.choice or {}).get("name") or "")):
        mem["xcast"] = {"card": step.choice["name"], "x": step.x, "target": (step.names or ["its own body"])[0], "tries": 1,
                        "turn": view.turn, "plan": step.payment.plan if step.payment else "", "min_x": step.x, "by": "setup"}
    if step.kind == "setup" and step.give and mem["step"]["card"] in COPIERS:           # the clone enters as a creature that searches
        mem["tutor"] = {"by": mem["step"]["card"], "want": list(step.names)[1:], "line": "the set-up", "turn": view.turn}
    if step.kind == "crack":
        mem["tutor"] = {"by": mem["step"]["card"], "want": list(step.names), "line": "the set-up", "turn": view.turn}
    if step.kind == "untap":
        mem["untap"] = {"turn": view.turn, "target": step.targets[0], "card": mem["step"]["card"], "done": False}
    if step.kind == "protect":
        mem["protected"] = mem["step"]["card"]
        if b.dig is not None:
            b.dig["protected"] = mem["step"]["card"]
    if step.kind == "thrasios" and b.dig is not None:
        b.dig["draws"] = int(b.dig.get("draws", 0)) + 1
    from . import cushion as _cushion
    if b.cushion and not b.cushion.get("off"):
        _cushion_note(ctx, b)
    if b.cushion and not b.cushion.get("off") or (plan.line and plan.kind in ("win", "dig")):
        _cushion.loop_running(ctx, "rogthras", {"G": tax_reserve(b, plan.line, step)})   # opposing taxes are paid from the pool (c145)
    if step.kind == "finale":
        mem["finale_turn"] = view.turn
        mem["xcast"] = {"card": FINALE, "x": step.x, "target": (step.names or [""])[0], "tries": 1,
                        "turn": view.turn, "plan": step.payment.plan if step.payment else "", "pending": True}
    card = str((step.choice or {}).get("name") or "")
    if (plan.kind == "win" or plan.sure) and not b.away:
        port.win_line(ctx, step.action().get("choice"), {n for n in (card, FINALE if "finale" in plan.finisher else "") if n})
    return [spec.rec(step.action(), SCORE, reason, combo_intent=_intent(mem, card, step.ability), **feats)]


def _held(ctx: Context, b: Board, plan: Plan, step: Any, left: int) -> bool:
    """The pace of this seat (pace.py) holds the win that would begin here: an engine that runs this turn, or a kill. What only develops goes on."""
    runs = plan.kind == "win" or plan.then or plan.line and plan.kind == "dig" or plan.kind == "setup" and plan.reason in (PAYABLE, HASTE)
    if not runs or plan.finisher == "attack":
        return False
    ln = table()[0].get(plan.line)
    said = f"{step.text} {plan.summary()}"
    ours = set(b.hand) | set(b.bf)
    cards = {n for pc in (ln.pieces if ln is not None else ()) for n in ln.slot_cards(pc)} | {n for n in ours if n in said} | {str(n) for n in step.names} \
        | {n for n in b.hand if n == FINALE or n in FINISHER_SPELLS}
    basics = {n for n in ours if any(p.is_land and "Basic" in ((p.card or {}).get("supertypes") or ()) for p in b.bf.get(n, []))}

    def beside(cost: str) -> bool:
        from . import resources
        got = resources.pay(cost, resources.read(ctx), resources.floating(ctx))
        if got is None:
            return False
        ids = {str(s.id).partition(":")[0] for s, _colour in got.taps}
        less = copy.copy(ctx)
        less.view = copy.copy(ctx.view)
        less.view.me = copy.copy(ctx.view.me)
        less.view.me.battlefield = [replace(p, tapped=True) if str(p.id) in ids else p for p in ctx.view.me.battlefield]
        after = simulate(read_board(less, left))
        return after.kind == "win" or bool(after.then) or bool(after.line) and after.kind == "dig"
    return pace.holds(ctx, cards - basics, beside=beside, covered=str((step.choice or {}).get("name") or "") if step.kind == "protect" else "")


ORDER = "rog_order"
OFFTURN_STEPS = ("UPKEEP", "DRAW", "PRECOMBAT_MAIN", "POSTCOMBAT_MAIN", "END_TURN", "END", "END_STEP", "CLEANUP")
LATE_STEPS = ("POSTCOMBAT_MAIN", "END_TURN", "END", "END_STEP", "CLEANUP")


def _note_order(ctx: Context) -> None:
    """Seat-visible turn order: the player whose turn came last before ours (their turn ends just before our untap
    step, so mana still untapped then is lost)."""
    o = ctx.memory.__dict__.setdefault(ORDER, {})
    act = str(ctx.req.active_player or "")
    if not act:
        return
    if act == ctx.view.me.name:
        if o.get("last") and o.get("last") != act:
            o["before_us"] = o["last"]
    o["last"] = act


def draw_punisher(ctx: Context) -> str:
    """An opposing permanent that punishes our extra draws (Orcish Bowmasters, Smothering Tithe...): its name, or ''."""
    return next((g.name for g in gifts(ctx.view)), "")


def shot_piece(b: Board, line: str) -> str:
    """A creature in play that this line needs and that one damage kills, while an opposing permanent answers each draw of ours with
    damage to any target (Orcish Bowmasters): its name, or ''. A look at the library finds one given card far less often than the
    first card drawn costs us this one. Mana creatures and Rograkh are no reason: thirteen looks cost three of them (tr-r17 ia-seen-01 T6-T8)."""
    if not any(p.name == "Orcish Bowmasters" or any(re.search(r"opponent draws a card.*any target", str(r), re.I) for r in p.rules or [])
               for o in b.opps for p in o.battlefield or []):
        return ""
    ln = table()[0].get(line)
    need = {n for pc in ln.pieces for n in ln.slot_cards(pc)} - {THRASIOS} if ln is not None else set()
    return next((n for n in sorted(need) for p in b.bf.get(n, []) if p.is_creature and str(p.toughness) == "1"), "")


def offturn_dig(spec: Any, ctx: Context) -> list[Recommendation]:
    """Mana left untapped on an opponent's turn goes into Thrasios draws (F-119: tr-r08 6068 RogThras1 ended T6-T9
    with mana open and the committed line one draw short; c11b, ecdf). Our lands untap in our untap step, so mana
    unspent by the end of the turn before ours is lost. Goldfish: any opponent's turn, stack empty, outside combat
    (nothing of ours wants the mana: interaction is not cast). Interactive: only on the turn of the player just
    before us, after their combat, and only while no interaction card of ours is castable (its mana is held).
    Never with a draw punisher on the table, never with the library at DIG_RESERVE, never during our own turn."""
    if not ctx.p("rog_eot_dig", 1) or ctx.kind != "priority" or ctx.view.my_turn:
        return []
    view = ctx.view
    step = str(view.step or "").upper()
    goldfish = bool(ctx.p("csi_goldfish", 0))
    # interactive: over a spell of theirs we have no answer to, too, as there may be no later prompt before our untap (tr-r17
    # ia-seen-01 rows 233-234: RogSi's Lotus Petal after combat, Sol Ring for a {2} draw, and our turn came next)
    if view.stack and (goldfish or any(str(x.get("owner") or x.get("controller") or "") in ("", view.me.name) for x in view.stack)):
        return []
    if step not in (OFFTURN_STEPS if goldfish else LATE_STEPS):
        return []
    if not goldfish:
        o = ctx.memory.__dict__.get(ORDER) or {}
        if not o.get("before_us") or str(ctx.req.active_player or "") != o["before_us"]:
            return []
        from .goldfish import interaction_cards
        lines, tutors = table()
        ours = {x for ln in lines.values() for pc in ln.pieces for x in ln.slot_cards(pc)} | set(tutors)
        inter = interaction_cards() - ours          # Snap is a loop piece, not held interaction
        if any(c.get("action") == "cast" and str(c.get("name")) in inter for c in ctx.choices):
            return []
    if int(view.me.library_size or 0) <= DIG_RESERVE + 1 or draw_punisher(ctx):
        return []
    c = next((c for c in ctx.choices if str(c.get("name") or "") == THRASIOS and c.get("action") == "activate"
              and not any(str(a).lower().startswith("cast ") for a in c.get("playable_abilities") or [])), None)
    if c is None:
        return []
    b = read_board(ctx, 0)
    if not b.has(THRASIOS):
        return []
    p = pay(b, draw_ability(b), creature_ability=True, by=THRASIOS)
    if p is None:
        return []
    act: dict[str, Any] = {"choice": choice_key(c)}
    if p.plan:
        act["mana_plan"] = p.plan
    why = f"rog lines: Thrasios draws with mana left open on {ctx.req.active_player}'s turn (it untaps on ours)"
    _record(ctx, {"offturn_dig": why})
    return [spec.rec(act, 60.0, why, csi_level=5, rog_lines=why)]


def _stalled(mem: dict[str, Any], b: Board, plan: Plan, step: Step) -> str:
    """Progress guard: the plan's own measure must move within 24 loop steps (never an open-ended loop). One-off steps
    (a creature, protection, Chatterstorm, Candelabra, Finale, a tutor) are finite by themselves. A Thrasios dig's
    measure is the library alone: the first element of the general measure (hand + pool / 4) falls while the dig
    spends a pool built earlier, although every draw is progress (bench rog-routes-1 drawall-witness-magus row 289)."""
    if step.kind not in LOOP_STEPS:
        return ""
    if plan.kind == "dig" and plan.finisher == "thrasios_dig":
        key, prog = "prog_dig", (-b.library_size, b.creatures)
    else:
        key, prog = "prog", (len(b.hand) + sum(b.pool.values()) // 4, b.squirrels, b.creatures, -b.library_size)
    hist = mem.setdefault(key, [])
    hist.append(prog)
    if len(hist) > 24 and max(hist[-24:]) <= hist[-25]:
        return "no progress in 24 steps"
    return ""


def _glut(mem: dict[str, Any], b: Board, plan: Plan, step: Step) -> str:
    """An engine stops once the mana (or, Squirrel Girl's, the tokens) it has made is more than the turn can use: the finisher at its
    X, its doublings, and a draw for every card of the library. More passes are for what they leave behind alone, attackers or a
    storm count still short, and only while it comes (tr-r13 ia-fresh-01: 220 passes for a Finale the engine never offered). A
    pass that is half done is finished: Eternal Witness comes back."""
    if step.kind not in ("snap", "oboro", "talon", "float", "squirrel"):
        return ""
    use = max([10, plan.x] + list(b.lives)) + 4 * (plan.doublings + 3) + 2 + (4 + 2 * b.tithes) * b.library_size
    if not b.cushion.get("off"):
        want = b.cushion.get("target") or 0
        use = max(use, 2 * (sum(want.values()) if isinstance(want, dict) else int(want)))
    if step.kind == "squirrel":
        return "" if b.squirrels <= use + 2 * army_need(b) else f"{b.squirrels} Squirrels are more than the turn can use"
    if sum(b.pool.values()) <= use:
        return ""
    made = b.creatures + b.storm
    if plan.finisher == HASTE_ATTACK and not lethal_now(replace(b, haste_all=True), True) or plan.storm > b.storm:
        hist = mem.setdefault("made", [])
        hist.append(made)
        if len(hist) <= 24 or made > hist[-25]:
            return ""
    return f"{sum(b.pool.values())} mana floats, {use} is all this turn can use: the engine stops"


LATCH_STEPS = 8             # loop steps a latched verified kill may take while the re-check does not see it
LOOP_STEPS = ("snap", "witness", "oboro", "talon", "squirrel", "thrasios")


def _dig_record(b: Board, stopped_before: bool) -> dict[str, Any]:
    """The draw-the-deck state for the decision record (like Kinnan's kinnan_dig record): draws, and once stopped the
    reason, the library, the interactions left and the seconds of the turn."""
    st = b.dig
    if not st or (not st.get("draws") and not st.get("stop")):
        return {}
    out = {k: st[k] for k in ("draws", "stop", "library", "budget", "seconds", "protected") if k in st}
    if st.get("stop") and not stopped_before:
        out["stopped_now"] = True
    return {"dig": out}


def enters_tapped(b: Board, name: str) -> bool:
    """The land enters tapped as things stand ('enters tapped', '... unless you control a Forest'); a shock land
    (pay 2 life) does not count: its prompt is answered separately."""
    e = (b.catalogue.get(name) if b.catalogue is not None else None) or {}
    for r in e.get("rules") or []:
        r = str(r).lower()
        if "enters tapped" not in r or "you may pay" in r:
            continue
        m = re.search(r"unless you control an? (\w+)", r)
        if m:
            kind = m.group(1).capitalize()
            return not any(kind in (getattr(q, "subtypes", None) or []) or kind in str(getattr(q, "type_line", ""))
                           or q.name == kind for q in b.perms.values())
        return True
    return False


def land_order(spec: Any, ctx: Context, b: Board) -> list[Recommendation]:
    """The land drop: an untapped land over one that enters tapped when a spell in hand needs that mana this turn
    (tr-r04 gf 06ff RogThras1 row 3: Shifting Woodland tapped on turn 1 with Deserted Temple and Sol Ring in hand)."""
    if not b.land_drop or not ctx.p("rog_land_order", 1):
        return []
    lands = [c for c in b.choices if c.get("action") == "land"]
    tapped = [c for c in lands if enters_tapped(b, str(c.get("name")))]
    untapped = [c for c in lands if c not in tapped]
    if not tapped or not untapped:
        return []
    avail = sum(b.pool.values()) + sum(max(len(t.units) for t in opts) for opts in b.taps.values())
    wants = []
    for h in b.hand:
        e = (b.catalogue.get(h) if b.catalogue is not None else None) or {}
        if "Land" in (e.get("types") or []) or not e:
            continue
        if int(e.get("mana_value") or 0) <= avail + 1:
            wants.append(h)
    if not wants:
        return []
    c = untapped[0]
    why = f"rog lines: {c.get('name')} enters untapped ({', '.join(sorted(wants)[:3])} castable this turn); " \
          f"{', '.join(str(t.get('name')) for t in tapped)} would enter tapped"
    return [spec.rec({"choice": choice_key(c)}, 60.0, why, csi_level=5, rog_lines=why)]


SHARED_DRAW = re.compile(r"^(\{[^:]*\}): Each player draws a card\.", re.I)


def _veil_answers(ctx: Context, e: dict[str, Any]) -> bool:
    """Whether Veil of Summer does something about an opponent's object on the stack: a blue or black spell (a card drawn, and our own
    spells and permanents safe from it), or a blue or black ability aimed at us or ours. A Treasure trigger is neither (tr-r20 ia-seen-07
    s0 row 125: Elvish Spirit Guide's mana and Veil for nothing)."""
    card = (ctx.catalogue.get(str(e.get("source_card") or e.get("name") or "")) if ctx.catalogue is not None else None) or {}
    if not {"U", "B"} & set(re.findall(r"[UB]", str(card.get("mana_cost") or "")) + list(card.get("colors") or [])):
        return False
    me = ctx.view.me
    ours = {str(p.id) for p in me.battlefield} | {str(x.get("id")) for x in ctx.view.stack or [] if isinstance(x, dict) and x.get("owner") == me.name}
    return not e.get("ability_text") or any(str(t.get("id")) in ours or "(yours)" in str(t.get("name")) or t.get("name") in ("you", me.name)
                                            for t in e.get("targets") or [] if isinstance(t, dict))


def held_back(spec: Any, ctx: Context, recs: list[Recommendation]) -> list[Recommendation]:
    """Two plays a general reason would make at no gain, at every prompt. Veil of Summer with nothing on the stack that it answers: it
    draws only once an opponent has cast a blue or black spell, and it is the protection of a win (tr-r19 ia-fresh-07 row 14: turn 1,
    no card). A draw for every player beside Thrasios, who takes no more mana and draws for us alone (ia-fresh-08 rows 472 to 476)."""
    chosen, me = {str(r.action.get("choice")) for r in recs if r.score > 0}, str(ctx.view.me.name)
    theirs = [e for e in ctx.view.stack or [] if isinstance(e, dict) and str(e.get("owner") or "") not in ("", me)]
    needed, now, mem = any(_veil_answers(ctx, e) for e in theirs), (ctx.view.turn, ctx.view.active_player), ctx.memory.__dict__
    if any(not e.get("ability_text") and _veil_answers(ctx, e) for e in theirs):
        mem["rog_veil_draws"] = now
    needed = needed or mem.get("rog_veil_draws") == now         # it draws for the rest of a turn in which they cast such a spell
    ours = {str(p.id): p for p in ctx.view.me.battlefield}
    offers = [c for c in ctx.choices or [] if choice_key(c) not in chosen]
    out = [(c, "Veil of Summer is kept to protect a win or to answer a spell") for c in offers
           if c.get("name") == "Veil of Summer" and c.get("action") == "cast" and not needed]
    if any(c.get("name") == THRASIOS and c.get("action") == "activate" for c in ctx.choices or []):
        out += [(c, f"Thrasios draws for us alone, {c.get('name')} for every player") for c in offers if c.get("action") == "activate"
                and any(SHARED_DRAW.match(str(x)) for x in getattr(ours.get(str(c.get("id"))), "rules", None) or [])]
    return [spec.rec({"choice": choice_key(c)}, -SCORE, f"rog lines: {why}", csi_level=4, any_payment=True, rog_lines=why) for c, why in out]


def with_finale_veto(spec: Any, ctx: Context, b: Board, recs: list[Recommendation]) -> list[Recommendation]:
    """Finale of Devastation is the finisher: a level-2 veto on the reference casting it as a development tutor
    (tr-r04 gf 5b36 X=1, 6ae9 X=3, ia 8a16, 45b7, 6076 X=3-7). It stays castable when the planner chose it (its own
    rec carries the action) or when it wins outright (the reference's level-1/2 support)."""
    if not ctx.p("rog_finale_veto", 1):
        return recs
    c = b.castable(FINALE)
    if c is None:
        return recs
    got = safe_x(b, FINALE, 1)
    if got is not None and got[0] >= 10 and len(attacker_ids(b)) + 1 >= finale_need(b) \
            and finale_payment(b, max([10] + list(b.lives))) is not None:
        # X >= 10: haste and +X/+0, the reference's finishing cast stands, when a payment that leaves the attackers
        # kills (M2, round 9 fresh-08 row 788: X=59 with every creature tapped fetched Kinnan and attacked with none)
        return recs
    act = {"choice": choice_key(c)}
    if any(str(r.action.get("choice")) == act["choice"] and r.score > 0 for r in recs):
        return recs
    why = "rog lines: Finale of Devastation is kept for the finish (no line chose it as a tutor this step)"
    return recs + [spec.rec(act, -1000.0, why, csi_level=2, rog_lines=why)]


def budget_prompt(spec: Any, ctx: Context, mem: dict[str, Any], left: int) -> list[Recommendation] | None:
    """Mana spent outside the line on our own turn, answered from the planner's budget (tr-r04 F-090, F-091):
    Mystic Remora's cumulative upkeep is declined when the chosen line or the nearest line's next play needs that
    mana this turn; Ragavan is hard-cast for {R} (a permanent creature for Gaea's Cradle and Finale's count) rather
    than dashed for {1}{R} every turn, unless the line's finisher is an attack this turn."""
    msg = (ctx.req.message or "").lower()
    stack = ctx.view.stack or []
    names = {str(e.get("source_card") or e.get("name") or "") for e in stack if isinstance(e, dict)
             and str(e.get("owner") or "") == str(ctx.view.me.name)}
    if ctx.kind == "choose_choice" and "alternative cost" in msg and RAGAVAN in names:
        dash = next((c for c in ctx.choices if "dash" in str(c.get("description") or c.get("name") or "").lower()), None)
        plain = next((c for c in ctx.choices if "no alternative cost" in str(c.get("description") or c.get("name") or "").lower()), None)
        if dash is None or plain is None:
            return None
        b = read_board(ctx, left)
        plan = simulate(b)
        if plan.finisher == "attack":
            return None
        return [spec.rec({"choice": choice_key(plain)}, SCORE, "rog lines: Ragavan hard-cast for {R}: it stays as a "
                         "creature (Cradle, Finale's count); dash costs {1}{R} again every turn", csi_level=3)]
    if ctx.kind == "ask" and msg.startswith("pay ") and REMORA in names and "upkeep" in str(ctx.view.step).lower():
        n = msg.count("{")
        b = read_board(ctx, left)
        plan = simulate(b)
        need = ""
        if plan.line:
            need = f"{plan.line} is assembled"
        else:
            ds = [d for d in distances(b, offered=False) if d.missing and len(d.missing) <= 2 and d.actions]
            for d in ds[:1]:
                a = sorted(d.actions, key=lambda a: ({"land": 0, "cast": 1, "tutor": 2}[a[0]], a[1]))[0]
                cost = _cost_of(b, a[1]) if a[0] == "cast" else (table()[1][a[1]].cost if a[0] == "tutor" else "")
                if cost:
                    p = pay(b, "{" + "}{".join(["1"] * n) + "}")
                    if p is None or pay(b, cost, pool=p.pool, used=p.used, x=a[5]) is None:
                        need = f"{a[1]} for {d.line} needs this mana"
        if not need:
            return None
        return [spec.rec({"choice": "no"}, SCORE, f"rog lines: Mystic Remora's upkeep declined: {need}", csi_level=3)]
    return None


def _hold_stack(spec: Any, ctx: Context, mem: dict[str, Any]) -> list[Recommendation]:
    """Our loop's own object on top of the stack: let it resolve (no response from the reference's advisers)."""
    if not mem.get("active"):
        return []
    stack = [it for it in (ctx.view.stack or []) if isinstance(it, dict)]
    if not stack or any(str(it.get("owner") or it.get("controller") or "") != ctx.view.me.name for it in stack):
        # an opponent's trigger over our loop (Smothering Tithe, Mystic Remora): with no interaction to answer, everything
        # resolves (tr-r10b seen-03: Valley Floodcaller and Finale were cast over one, tapping the 38 attackers it needed)
        return [spec.rec({"choice": "no"}, SCORE, "rog lines: let the stack resolve, the loop goes on after it",
                         csi_level=3)] if stack and ctx.p("csi_goldfish", 0) else []
    top = _top(ctx)
    # all of it is ours: nothing to respond to. (A trigger of a creature our plan had copied was no "loop object", and with a
    # verified Finale in hand the reference spent 352 mana on Wan Shi Tong over it: bench r11rog rs03 row 627)
    return [spec.rec({"choice": "no"}, SCORE, f"rog lines: let {top.get('source_card') or top.get('name')} resolve", csi_level=3)]


def _pick(ctx: Context, spec: Any, c: dict[str, Any] | None, why: str, level: int = 3) -> list[Recommendation] | None:
    if c is None:
        return None
    return [spec.rec({"choice": choice_key(c)}, SCORE, f"rog lines: {why}", csi_level=level)]


COPIERS = ("Phantasmal Image", "Flesh Duplicate", "Mockingbird")
OWN_AURAS = {NANTUKO: "creature", "Wild Growth": "land"}         # Auras of ours whose gain is their controller's


def _top(ctx: Context) -> dict:
    """The object that resolves next (the view keeps the stack's top last)."""
    return next((it for it in reversed(ctx.view.stack or []) if isinstance(it, dict)), {})


def _aim(spec: Any, ctx: Context, mem: dict[str, Any]) -> list[Recommendation] | None:
    """Prompts of our own cards that any cast of theirs brings, planned or not: untaps, copies, Auras, Vibrance's mana."""
    msg, kind = (ctx.req.message or "").lower(), ctx.kind
    mine = {str(p.id): p for p in ctx.view.me.battlefield}
    top = _top(ctx)
    name = str(top.get("source_card") or top.get("name") or "")
    ours = str(top.get("controller") or top.get("owner") or ctx.view.me.name) == ctx.view.me.name
    if kind == "ask" and name == REMORA and ours and re.match(r"pay (\{1\})+\?", msg) and ctx.p("csi_goldfish", 0):
        # round 10 seen-02: the upkeep took the mana that Vibrance's land search needed on turn 2
        b = read_board(ctx, 0)
        due = msg.count("{1}")
        have = b.mana_total() + any("Land" in ((ctx.catalogue or {}).get(h) or {}).get("types", []) for h in b.hand)
        known = set(table()[1]) | {pc for ln in table()[0].values() for pc in ln.pieces} | set(REDUCERS)

        def price(h):
            t = table()[1].get(h)
            return _sym_mv(t.cost, 2 if t.x else 0) if t is not None else _mv(b, h)
        lost = [h for h in sorted(b.hand) if (h in known or mana_card(b, h)) and h not in (FINALE, SNAP)
                and "Land" not in ((ctx.catalogue or {}).get(h) or {}).get("types", []) and have - due < price(h) <= have]
        if lost:
            return [spec.rec({"choice": "no"}, SCORE, f"rog lines: Remora's upkeep would cost us {lost[0]} this turn",
                             csi_level=3)]
    if kind == "ask" and name == NANTUKO and "make a copy of" in msg:
        st = mem.get("step") or {}
        yes = st.get("copy", True) or st.get("n", 0) > 3        # a step that spends this mana otherwise says so
        return [spec.rec({"choice": "yes" if yes else "no"}, SCORE, "rog lines: a copy of what Springheart Nantuko is on" if yes else
                         "rog lines: an Insect, the mana is planned for something else", csi_level=3)]
    if kind == "ask" and "tapped lands to untap" in msg:
        return [spec.rec({"choice": "yes" if any(p.is_land and p.tapped for p in mine.values()) else "no"}, SCORE,
                         "rog lines: untap our tapped lands", csi_level=3)]
    if kind == "target" and msg.startswith("select land(s) to untap"):
        # our lands only (round 10 fresh-06: an opponent's Hedge Maze, seven times over)
        from .rog_setup import best_lands
        ids = {str(c.get("id")): c for c in ctx.choices or []}
        pos = SimpleNamespace(bf=[p for p in mine.values() if str(p.id) in ids or not p.is_land])
        for i in best_lands(pos) + sorted(i for i in ids if i in mine and mine[i].is_land and mine[i].tapped):
            if i in ids:
                return _pick(ctx, spec, ids[i], f"untap our {mine[i].name}")
        return [spec.rec({"choice": "no"}, SCORE, "rog lines: no other land of ours to untap", csi_level=3)]
    if name == VIBRANCE and ours and kind == "choose_choice" and ctx.choices:
        if "alternative cost" in msg:
            # three mana more for a 4/4 is a Thrasios draw less (tr-r08 8de6)
            c = next((c for c in ctx.choices if "evoke" in str(c.get("description") or "").lower()), None)
            return _pick(ctx, spec, c, "Vibrance evoked: the land search is what we want")
        if "color of mana" in msg:
            # its hybrid pips ask which colour was spent: {G}{G} searches for a land (round 11: {R}, and nothing happened)
            c = next((c for c in ctx.choices if str(c.get("description") or c.get("name") or "").lower() == "green"), None)
            return _pick(ctx, spec, c, "Vibrance searches only if {G}{G} was spent")
    if kind != "target" or not ctx.choices or not ours or top.get("ability_text"):
        return None
    aimed = _own_target(spec, ctx, name)
    if aimed is not None:
        return aimed
    if name in COPIERS and "creature" in msg:
        from .win_search import grants_mana
        cat = ctx.catalogue or {}
        held = {p.name for p in mine.values() if "Legendary" in ((cat.get(p.name) or {}).get("supertypes") or [])}
        lines, tutors = table()
        pieces = {c for ln in lines.values() if ln.kind == "engine" for pc in ln.pieces for c in ln.slot_cards(pc)} - \
            {p.name for p in mine.values()}

        # every creature of ours taps for mana already: a copy's own mana, and a second Enduring Vitality, add nothing (tr-r23 ia-fresh-10 s1 row 112)
        every = any(grants_mana((cat.get(p.name) or {}).get("rules")) for p in mine.values())
        from .specialist import draws_on
        from .turn_order import YIELDS

        def worth(c):
            n = str(c.get("name") or "")
            text = " ".join(str(r) for r in (cat.get(n) or {}).get("rules") or []).lower()
            return (n in pieces, n in ("Badgermole Cub", "Kinnan, Bonder Prodigy"), n in tutors and "enters" in text,
                    "add " in text and not every, bool(draws_on(cat, n) or any(YIELDS.search(str(r)) for r in (cat.get(n) or {}).get("rules") or [])))
        ok = [c for c in ctx.choices if str(c.get("name") or "") not in held]
        best = max(ok, key=lambda c: (worth(c), str(c.get("name"))), default=None)
        if best is not None and any(worth(best)):
            return _pick(ctx, spec, best, f"{name} copies {best.get('name')}")
        bad = [c for c in ctx.choices if c not in ok]
        return [spec.rec({"choice": choice_key(c)}, -1000.0, f"rog lines: we control {c.get('name')} already (legend rule)",
                         csi_level=2) for c in bad] or None
    if name in OWN_AURAS:
        own = [c for c in ctx.choices if str(c.get("id")) in mine]
        if not own:
            return None
        cat = ctx.catalogue or {}

        def fit(c):
            p = mine[str(c.get("id"))]
            text = " ".join(str(r) for r in p.rules or []).lower()
            if OWN_AURAS[name] == "land":           # a basic Earthcraft untaps, then a land that makes mana and stays
                super_ = (cat.get(p.name) or {}).get("supertypes") or []
                return "Basic" in super_, "add" in text and "sacrifice" not in text, not p.tapped, not p.is_creature, p.name
            # Springheart Nantuko copies what it is on at each landfall: a creature that searches or makes mana, no legend
            legend = "Legendary" in ((cat.get(p.name) or {}).get("supertypes") or [])
            return not legend, bool(CUB_TAP.search(text)), "search your library" in text, "add" in text, p.name
        planned = (mem.get("step") or {}).get("targets") or [] if (mem.get("step") or {}).get("kind") == "bestow" else []
        if OWN_AURAS[name] == "land":
            planned = [mem.get("grows")]           # the land ``growth`` left untapped to make the Aura's cost again
        best = next((c for c in own if str(c.get("id")) in planned), None) or max(own, key=fit)
        if OWN_AURAS[name] == "land":
            mem.setdefault("grown", {})[name] = str(best.get("id"))
        if name == NANTUKO:
            mem["nantuko"] = str(best.get("id"))
        return _pick(ctx, spec, best, f"{name} goes on our {best.get('name')}: its gain is ours")
    return None


def _prompt(spec: Any, ctx: Context, mem: dict[str, Any]) -> list[Recommendation] | None:
    out = _step_prompt(spec, ctx, mem)
    if out and ctx.kind == "target" and mem.get("active") and (mem.get("step") or {}).get("runs"):
        for r in out:
            r.features["engine_now"] = True         # the piece of an engine that runs this turn: no search of ours brings anything else (interact/fetch.py)
    return out if out is not None else _aim(spec, ctx, mem)


def _step_prompt(spec: Any, ctx: Context, mem: dict[str, Any]) -> list[Recommendation] | None:
    """Answers to the prompts that follow our own steps and planned tutors; None when the prompt is not ours."""
    msg = (ctx.req.message or "").lower()
    kind = ctx.kind
    # Talon Gates of Madara's 'up to one target creature phases out' with only our own objects on the stack: no target.
    # bench rog-routes-3 (drawall-witness-magus row 151, chatterstorm-finale-blockers row 449): Thrasios's draw put Talon
    # Gates onto the battlefield and the frozen Staple adviser read its own trigger as a threat, phasing out Thrasios
    # (the dig's outlet), so the dig stalled. The Staple package is frozen (reference-v1): answered here.
    # Nor one of ours in goldfish mode, whatever trigger waits below (tr-r11b fresh-09 row 66: Rograkh, over Smothering Tithe's).
    if kind == "target" and not getattr(ctx.req.legal, "required", True):
        stack = [it for it in (ctx.view.stack or []) if isinstance(it, dict)]
        top = _top(ctx)
        if str(top.get("source_card") or top.get("name") or "") == TALON and "phases out" in str(
                top.get("ability_text") or "").lower() and (ctx.p("csi_goldfish", 0) or all(
                str(it.get("controller") or it.get("owner") or "") == ctx.view.me.name for it in stack)):
            return [spec.rec({"choice": "no"}, 1000.0, "rog lines: Talon Gates phases out nothing (only our own "
                                                         "objects on the stack)", csi_level=2)]
    # Candelabra of Tawnos / Magus of the Candelabra: X = 1, the target Gaea's Cradle (601.2b-c: X, then targets,
    # then the payment that taps Cradle itself)
    un = mem.get("untap")
    if un and un.get("turn") == ctx.view.turn and not un.get("done"):
        card = str(un.get("card") or "").lower()
        if kind == "amount" and "{x}" in msg and (not card or card in msg or "source:" not in msg):
            return [spec.rec({"amount": 1}, 1000.0, f"rog lines: {un.get('card')} X=1 (untap Gaea's Cradle)",
                             csi_level=2)]
        if kind == "target" and ("land" in msg or "permanent" in msg) and ctx.choices:
            c = next((c for c in ctx.choices if str(c.get("id") or "") == un.get("target")), None)
            if c is not None:
                un["done"] = not un.get("back")
                un["target"], back = un.get("back") or un["target"], un.pop("back", None)       # Oboro's cost is asked after her target
                return _pick(ctx, spec, c, f"{un.get('card')} {'untaps' if back or not un.get('cost') else 'returns'} {c.get('name')}")
    # Mox Diamond's land, settled before the cast (tr-r13 fresh-05 row 20: declined, and the Mox was gone)
    mox, st = mem.get("mox") or {}, mem.get("step") or {}
    if "discard land?" in msg and kind == "ask" and st.get("kind") == "setup" and str(st.get("card")).lower() in msg and mem.get("active"):
        mox = mem["mox"] = {"turn": ctx.view.turn, "card": st["card"],            # the land the set-up's model gave up
                            "land": min((h.name for h in ctx.view.hand if h.is_land), default="")}
    if mox.get("turn") == ctx.view.turn and mox.get("land"):
        if kind == "ask" and "discard land?" in msg and mox["card"].lower() in msg:
            return [spec.rec({"choice": "yes"}, 1000.0, f"rog lines: {mox['land']} for {mox['card']}, as planned", csi_level=2)]
        if kind == "target" and msg.startswith("select a land card"):
            c = next((c for c in ctx.choices or [] if str(c.get("name")) == mox["land"]), None)
            if c is not None:
                mem["mox"] = None
                return _pick(ctx, spec, c, f"{mox['land']} is given up for {mox['card']}, as planned")
    # X-cost tutors: the X planned at the cast
    xc = mem.get("xcast")
    if kind == "amount" and xc and xc.get("turn") == ctx.view.turn and xc.get("x") is not None \
            and f"source: {xc['card'].lower()}" in msg:
        xc["announced"] = True
        for_ = xc.get("target") or ("the reference's cast (no piece of a line)" if xc.get("by") == "reference"
                                    else "the finish")
        return [spec.rec({"amount": int(xc["x"])}, 1000.0, f"rog lines: {xc['card']} X={xc['x']} for {for_}",
                         csi_level=2)]
    if kind == "amount" and "announce the value for {x}" in msg:
        card = next((t for t in X_TUTORS if f"source: {t.lower()}" in msg), None)
        if card is not None:
            # an X tutor the reference cast: remembered so a rolled-back cast is retried once (_x_retry)
            mem["xcast"] = {"card": card, "x": None, "target": "", "tries": 1, "turn": ctx.view.turn, "plan": "",
                            "announced": True, "by": "reference"}
        return None
    if kind == "target" and "land you control" in msg and ctx.choices:
        # Badgermole Cub's earthbend, whoever put it onto the battlefield: a land that taps for mana, one more now
        top = _top(ctx)
        if str(top.get("source_card") or top.get("name") or "") == "Badgermole Cub":
            from .rog_setup import earthbend
            ids = {str(c.get("id") or "") for c in ctx.choices}
            land = earthbend([p for p in ctx.view.me.battlefield if str(p.id) in ids])
            c = next((c for c in ctx.choices if land is not None and str(c.get("id")) == str(land.id)), None)
            if c is not None:
                return _pick(ctx, spec, c, f"earthbend {land.name}: it taps for one more")
    tut = mem.get("tutor")
    top = _top(ctx)
    said = [top.get("ability_text"), *((ctx.catalogue.get(str(top.get("name"))) or {}).get("rules") or () if getattr(ctx, "catalogue", None) is not None and not top.get("ability_text") else ())]
    if tut and str(tut.get("by")) not in (str(top.get("name")), str(top.get("source_card"))) and not any("search your library" in str(t).lower() for t in said):
        tut = None                                  # another object asks (tr-v9 ia-seen-04 row 293: Gamble was countered, and Thrasios's scry put
        #                                             the card it was for on the bottom)
    if tut and tut.get("turn") == ctx.view.turn and kind in ("target", "choose_choice") and ctx.choices:
        want = [w for w in tut.get("want", []) if w]
        names = [str(c.get("name") or "") for c in ctx.choices]
        if any(w in names for w in want) and ("card" in msg or "select a" in msg):
            for w in want:
                c = next((c for c in ctx.choices if str(c.get("name") or "") == w), None)
                if c is not None:
                    # a planned search that puts Spellseeker onto the battlefield is followed by hers
                    after = want[want.index(w) + 1:] if w == SPELLSEEKER and (mem.get("step") or {}).get("names") == want else []
                    mem["tutor"] = dict(tut, by=w, want=after) if after else None
                    return _pick(ctx, spec, c, f"{tut['by']} finds {w} for {tut['line']}")
    if tut and tut.get("give") and tut.get("turn") == ctx.view.turn and kind == "target" and "sacrifice" in msg:
        c = next((c for c in ctx.choices or [] if str(c.get("id") or "") == tut["give"]), None)
        if c is not None:
            return _pick(ctx, spec, c, f"{tut['by']} gives up {c.get('name')}: the hand keeps its colours")
    if kind == "ask" and tut and tut.get("turn") == ctx.view.turn and "search your library" in msg:
        return [spec.rec({"choice": "yes"}, SCORE, "rog lines: search for the planned piece", csi_level=3)]
    st = mem.get("step") or {}
    if not st or not mem.get("active") or not _ours(ctx, mem):
        return _scry(spec, ctx, mem) if kind == "target" else None
    st["n"] = st.get("n", 0) + 1
    k = st.get("kind")
    if st.get("give") and k in ("tutor", "setup"):
        if kind == "ask" and "discard a card" in msg:
            return [spec.rec({"choice": "yes"}, SCORE, "rog lines: discard for the planned search", csi_level=3)]
        if kind in ("target", "choose_choice") and ("sacrifice" in msg or "discard" in msg) and ctx.choices:
            c = next((c for c in ctx.choices if str(c.get("name") or "") == st["give"]), None)
            if c is not None:
                return _pick(ctx, spec, c, f"{st['give']} is given up as planned")
    if k == "tutor" and st.get("card") == VIBRANCE and kind == "choose_choice" and "alternative cost" in msg:
        c = next((c for c in ctx.choices or [] if "evoke" in str(c.get("description") or "").lower()), None)
        return _pick(ctx, spec, c, "Vibrance evoked for {G}{G}, as paid")
    if k == "harmonize" and "graveyard" not in msg:
        crew = (st.get("targets") or [""])[0]
        if kind == "ask" and "tap a creature" in msg:
            return [spec.rec({"choice": "yes" if crew else "no"}, SCORE, "rog lines: harmonize, as planned", csi_level=3)]
        if kind == "target" and "harmonize" in msg:
            c = next((c for c in ctx.choices or [] if str(c.get("id") or "") == crew), None)
            return _pick(ctx, spec, c, f"{(c or {}).get('name')} is tapped for harmonize")
    if st.get("paying") and kind == "target" and "untapped creature you control" in msg and k != "harmonize":
        # Springleaf Drum's cost: a creature the rest of the payment does not tap
        own = {str(p.id): p for p in ctx.view.me.battlefield if p.is_creature and not p.tapped}
        free = [c for c in ctx.choices or [] if str(c.get("id")) in own and str(c.get("id")) not in st["paying"]]
        makes = lambda c: any("add " in str(r).lower() for r in own[str(c.get("id"))].rules or [])  # noqa: E731
        c = min(free, key=lambda c: (makes(c), int(own[str(c.get("id"))].power or 0), str(c.get("name"))), default=None)
        return _pick(ctx, spec, c, f"{(c or {}).get('name')} is tapped for the cost")
    if k == "town" and kind == "target" and ctx.choices:
        for t in list(st["targets"]):
            c = next((c for c in ctx.choices if str(c.get("id") or "") == t), None)
            if c is not None:
                st["targets"] = [x for x in st["targets"] if x != t]
                return _pick(ctx, spec, c, f"{c.get('name')} back to hand, to be cast again")
        return [spec.rec({"choice": "no"}, SCORE, "rog lines: no other permanent goes back", csi_level=3)]
    if k == "earth" and kind == "target" and ctx.choices:
        c = next((c for t in st["targets"] for c in ctx.choices if str(c.get("id") or "") == t), None)
        return _pick(ctx, spec, c, f"Earthcraft: {(c or {}).get('name')}")
    if k in ("setup", "witness") and st.get("card") in COPIERS + ("Gilded Drake",) and st.get("card", "").lower() in (
            msg + str(_top(ctx).get("source_card") or _top(ctx).get("name") or "").lower()):
        if kind == "ask" and "use effect" in msg:
            return [spec.rec({"choice": "yes" if st["targets"] else "no"}, SCORE, f"rog lines: {st['card']} enters as planned", csi_level=3)]
        if kind == "target" and ctx.choices and st["targets"]:
            c = next((c for c in ctx.choices if str(c.get("id") or "") == st["targets"][0]), None)
            if c is not None:
                return _pick(ctx, spec, c, f"{st['card']}: {c.get('name')}, as planned")
    clone = next((n for n in (st.get("names") or [])[:1] if n in COPIERS), "") if k in ("tutor", "harmonize") else ""
    if clone and str(_top(ctx).get("name")) == st.get("card"):          # the search puts a clone beside Eternal Witness (return_ways)
        if kind == "ask" and "use effect" in msg and clone.lower() in msg:
            return [spec.rec({"choice": "yes"}, SCORE, f"rog lines: {clone} enters as a copy, as planned", csi_level=3)]
        if kind == "target" and msg.startswith("select a creature") and "card" not in msg:
            return _pick(ctx, spec, next((c for c in ctx.choices or [] if str(c.get("name")) == WITNESS), None), f"{clone} copies {WITNESS}")
    if kind == "choose_ability" and st.get("ability"):
        for c in ctx.choices:
            d = str(c.get("description") or c.get("text") or "").lower()
            if st["ability"] in d or (st["ability"] == "create x" and "squirrel creature tokens" in d):
                return _pick(ctx, spec, c, f"{st.get('card')}'s ability")
        return None
    if kind == "choose_choice" and ("color of mana" in msg or "mana color" in msg or st.get("colours") and msg.startswith("choose color")):
        # Gemstone Caverns with its luck counter asks "Choose color" (tr-r11d fresh-02 row 78: green, and Thrasios had no blue)
        want = (st.get("colours") or ["G"]).pop(0) if st.get("colours") else "G"
        word = {v: k2 for k2, v in COLOUR_WORDS.items()}.get(want, "green")
        c = next((c for c in ctx.choices if str(c.get("description") or c.get("name") or "").lower() == word), None)
        return _pick(ctx, spec, c, f"the plan taps this for {want}")
    if kind == "ask":
        if "eternal witness" in msg and "return target card" in msg:
            return [spec.rec({"choice": "yes"}, SCORE, "rog lines: Witness returns a card", csi_level=3)]
        if "search your library" in msg and k == "finale":
            return [spec.rec({"choice": "yes"}, SCORE, "rog lines: Finale searches", csi_level=3)]
        if "command zone" in msg and k == "snap":
            return None
        if k == "snap" and "lands to untap" in msg:
            # Snap's 'Include your tapped lands to untap?': yes every time, before the repeated-question cap declines
            # it (bench cush-r1 rows 67 and 77)
            return [spec.rec({"choice": "yes"}, SCORE, "rog lines: Snap untaps our tapped lands", csi_level=3)]
        return None
    if kind == "target" and ctx.choices:
        ids = {str(c.get("id") or ""): c for c in ctx.choices}
        if k == "snap":
            if msg.startswith("select a creature") and st["targets"]:
                return _pick(ctx, spec, ids.get(st["targets"][0]), f"Snap returns our {(ids.get(st['targets'][0]) or {}).get('name')}")
            if "untap" in msg and "land" in msg:
                for t in st["targets"][1:]:
                    if t in ids:
                        st["targets"] = [st["targets"][0]] + [x for x in st["targets"][1:] if x != t]
                        return _pick(ctx, spec, ids[t], f"Snap untaps our {ids[t].get('name')}")
                return [spec.rec({"choice": "no"}, SCORE, "rog lines: Snap's untaps are chosen", csi_level=3)]
        if k == "copy":
            c = next((c for c in ctx.choices if str(c.get("name") or "") in st.get("names", [])), None)
            return _pick(ctx, spec, c, f"{st.get('card')} becomes {(c or {}).get('name')}")
        if k in ("witness", "tutor", "harmonize") and "graveyard" in msg:
            c = next((c for c in ctx.choices if str(c.get("name") or "") in st.get("names", [])), None)
            return _pick(ctx, spec, c, f"Witness returns {(c or {}).get('name')}")
        if k == "oboro":
            # the activation's target first (601.2c: the land to untap), then its cost (the land returned)
            want = st["targets"][1] if ("return" in msg or st.get("oboro_n", 0) >= 1) else st["targets"][0]
            st["oboro_n"] = st.get("oboro_n", 0) + 1
            return _pick(ctx, spec, ids.get(want), f"Oboro: {'return' if want == st['targets'][1] else 'untap'} "
                                                   f"{(ids.get(want) or {}).get('name')}")
        if k == "unlock" and st["targets"] and st["targets"][0] in ids:
            return _pick(ctx, spec, ids[st["targets"][0]], f"{ids[st['targets'][0]].get('name')} goes, then the win")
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
    """Thrasios's scry during our dig: keep a finisher (or its tutor) on top, bottom anything else. A deck drawn for a win that is found already
    is drawn against opponents for what protects it: that stays on top as well (tr-v9 ia-seen-05 s1 rows 302 and 406: Swan Song and Flare of
    Denial went to the bottom)."""
    msg = (ctx.req.message or "").lower()
    if "(scry)" not in msg or "bottom" not in msg or not mem.get("active") or not ctx.choices:
        return None
    if "dig" not in str(mem.get("plan") or ""):
        return None
    want = {FINALE, SAMUT, GIRL, CHORD, RHYTHM, GSZ, CHATTERSTORM} | set(finisher_in_library(read_board(ctx, 0)))
    c = ctx.choices[0]
    name = str(c.get("name") or "")
    if name in want or not ctx.p("csi_goldfish", 0) and "digs the deck first" in str(mem["plan"]) and (stops_spells(name) or name in PROTECT_SPELLS):
        return [spec.rec({"choice": "no"}, SCORE, f"rog lines: keep {name} on top", csi_level=3)]
    return _pick(ctx, spec, c, f"bottom {c.get('name')} (the dig wants a finisher)")


# ---- X-cost tutors: a rolled-back cast is retried once ------------------------------------------------------------------

def _note_cast(ctx: Context) -> None:
    """Priority with our announced X spell on the stack: it is cast and paid for. Back in hand after that, an opponent returned it,
    and no payment failed (real-game replay of round 11 fresh-02 row 698: Hullbreaker Horror returned Finale of Devastation, and
    the retry tapped every attacker for X = 130): the turn is planned anew."""
    xc = (ctx.memory.__dict__.get("rog_lines") or {}).get("xcast")
    if xc and ctx.kind == "priority" and xc.get("announced") and any(
            str(it.get("name") or "") == xc["card"] and str(it.get("owner") or it.get("controller") or "") == ctx.view.me.name
            for it in ctx.view.stack or [] if isinstance(it, dict) and not it.get("ability_text")):
        xc["paid"] = True


def _x_retry(spec: Any, ctx: Context, mem: dict[str, Any], b: Board) -> list[Recommendation]:
    """An X tutor we cast is back in hand after its X was announced (the engine rolled the cast back, tr-r02 g01-ca4a
    rows 81-83, g01-93e0 rows 268-270): one retry with a fresh payment and X recomputed from the mana the payer can
    really use; never a second retry."""
    xc = mem.get("xcast")
    if not xc or xc.get("turn") != ctx.view.turn or not xc.get("announced"):
        return []
    card = xc["card"]
    if card not in b.hand or xc.get("paid"):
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
    cost = t.cost if t is not None else (_cost_of(b, card) or "{X}{G}{G}")
    # the failed payment's suspects stay out: Mox Amber (it made no usable mana in g01-ca4a) and Shang-Chi (its two
    # mana are for creature abilities: pay() never spends them on a spell anyway)
    suspects = x_suspects(b)
    if xc.get("x") is None:
        # the reference's cast: X as large as the explicit payment allows (its own rule was 'X from exact mana')
        x = max(0, b.mana_total(exclude=suspects) - (len(re.findall(r"\{[WUBRGC]\}", cost))))
    else:
        x = int(xc["x"])
    floor = int(xc.get("min_x", 0) or 0)
    p = pay_tutor(b, card, cost, x, suspects)
    while p is None and x > floor:
        x -= 1
        p = pay_tutor(b, card, cost, x, suspects)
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


def pay_tutor(b: Board, card: str, cost: str, x: int = 0, avoid: set[str] = frozenset()) -> Payment | None:
    """``pay`` for a tutor; one with convoke is also paid with creatures we can spare, once the bridge can tap them for it."""
    p = pay(b, cost, x=x, avoid=avoid)
    if p is not None or b.convoke is None:
        return p
    from . import convoke
    drums = {s.id for s in _sources(b) if s.rank == (1,)}             # Springleaf Drum taps a creature as well
    got = convoke.split(b.convoke, (b.catalogue.get(card) if b.catalogue is not None else None) or {}, cost, x,
                        lambda c: pay(b, c, avoid=set(avoid) | drums) if c.total else Payment([], [], Counter(b.pool), set()))
    if got is None:
        return None
    p, entries, tapped = got
    return replace(p, entries=p.entries + entries, used=p.used | tapped)


def x_suspects(b: Board) -> set[str]:
    """Sources an X tutor's explicit payment leaves out: Shang-Chi (its two mana are for creature abilities) and
    Mox Amber unless we control a coloured legendary creature other than Shang-Chi. g01-ca4a's Mox Amber made no
    usable mana beside Shang-Chi alone; tr-r06 c30d RogThras1 row 107 had Thrasios and Kinnan, Bonder Prodigy and
    the left-out Mox Amber cost Green Sun's Zenith the X Squirrel Girl needed (X=3 for mana value 4)."""
    def coloured_legend(q) -> bool:
        e = (b.catalogue.get(q.name) if b.catalogue is not None else None) or {}
        return q.is_creature and q.name != SHANGCHI and "Legendary" in (e.get("supertypes") or []) \
            and bool(e.get("color_identity"))
    amber_ok = any(coloured_legend(q) for q in b.perms.values())
    return {sid for sid, q in b.perms.items() if q.name == SHANGCHI or (q.name == "Mox Amber" and not amber_ok)}


def _helpers(b: Board, card: str) -> int:
    """How far creatures tapped for a convoke tutor can raise its X: to the dearest creature it could find, no further."""
    from . import convoke
    if b.convoke is None or not convoke.has(b.catalogue.get(card) if b.catalogue is not None else None):
        return 0
    return min(sum(p.is_creature and not p.tapped for p in b.perms.values()), max((_mv(b, n) for n in b.library if _is_creature(b, n)), default=99) + 3)


def safe_x(b: Board, card: str, floor: int = 0) -> tuple[int, Payment] | None:
    """The largest X an explicit payment covers for X tutor ``card`` without the suspect sources (Mox Amber,
    Shang-Chi), and that payment; None below ``floor``."""
    t = table()[1].get(card)
    cost = t.cost if t is not None else (_cost_of(b, card) or "{X}{G}{G}")
    suspects = x_suspects(b)
    x = max(0, b.mana_total(exclude=suspects) + _helpers(b, card) - len(re.findall(r"\{[WUBRGC]\}", cost)))
    while x >= floor:
        p = pay_tutor(b, card, cost, x, suspects)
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
        if ch is None or ch.get("action") != "cast":
            return None
        card = str(ch.get("name"))
        own = ctx.memory.__dict__.setdefault(MEM, {}).get("xcast") or {}
        if own.get("card") == card and own.get("turn") == ctx.view.turn and own.get("plan") and (
                own.get("by") == "setup" or card in X_TUTORS):
            # our own cast (set-up, planner or retry): its X is set. The payment may come back in another order (tr-r12 fresh-05
            # row 79: Mockingbird's X=2 became 1 and copied Kinnan); it goes out in ours, which the colour answers follow
            from .payment import in_order_of
            mine = in_order_of(action.get("mana_plan"), own["plan"])
            if mine is not None:
                return None if mine == action.get("mana_plan") else (mine, f"{card} X={own.get('x')}: its own payment, in its own order")
        if card not in X_TUTORS:
            # any other X spell (F-075, tr-r08 6068 RogThras1 row 155: Wan Shi Tong cast with a one-source plan
            # computed for X = 0 and announced at X = 4 from 'available mana'; the engine undid the cast, no event,
            # on four turns): an explicit payment and the largest X it covers, announced at the X prompt
            return guard_x_spell(ctx, card)
        mem = ctx.memory.__dict__.setdefault(MEM, {})
        b = read_board(ctx, 0)
        got = safe_x(b, card, 1)
        if got is None:
            return None
        x, p = got
        # the planner's piece for this tutor (the target line first), at X = its mana value
        target = ""
        t = table()[1].get(card)
        ds = [d for d in distances(b) if d.missing]
        ds.sort(key=lambda d: (d.line != mem.get("target"), d.score))
        lines = table()[0]
        for d in ds:
            for pc in d.missing:
                for c in lines[d.line].slot_cards(pc):
                    if not target and c in b.library and t is not None and tutor_finds(t, c, b.catalogue) \
                            and _mv(b, c) <= x and (card != FINALE or len(d.missing) == 1):
                        target = c
                        want = [c] + [y for y in lines[d.line].slot_cards(pc) if y != c]
                        mem["tutor"] = {"by": card, "want": want, "line": d.line, "turn": ctx.view.turn}
        if target:
            q = pay_tutor(b, card, t.cost, _mv(b, target), x_suspects(b))
            if q is not None:
                x, p = _mv(b, target), q
        mem["xcast"] = {"card": card, "x": x, "target": target, "tries": 1, "turn": ctx.view.turn, "plan": p.plan,
                        "announced": False, "by": "reference", "min_x": 1}
        return p.plan, f"{card} X={x} paid by {p.plan}" + (f" for {target}" if target else "")
    except Exception:  # noqa: BLE001 - the reference's own payment stands if this breaks
        return None


def _x_cost(ctx: Context, card: str) -> str:
    e = (ctx.catalogue.get(card) if ctx.catalogue is not None else None) or {}
    cost = str(e.get("mana_cost") or "")
    return cost if "{X}" in cost.upper() else ""


def guard_x_spell(ctx: Context, card: str) -> tuple[str, str] | None:
    """A non-tutor X spell the reference casts: the planner's payer (suspects left out) picks the largest X it can
    pay and the explicit plan; the X prompt announces that X (_prompt) and a rolled-back cast is retried once
    (_x_retry). None when the card has no X or nothing pays it (x_vetoes then keeps it uncast)."""
    if not _x_cost(ctx, card):
        return None
    mem = ctx.memory.__dict__.setdefault(MEM, {})
    b = read_board(ctx, 0)
    got = safe_x(b, card, 0)
    if got is None:
        return None
    x, p = got
    if card in COPIERS:
        # a clone's X is what its copy asks and no more (tr-r11e fresh-09: X = 6 for a two-mana Kinnan took the whole turn)
        from .rog_setup import _wanted_bodies
        theirs = [q for o in ctx.view.opponents for q in o.battlefield if q.is_creature]
        need = [max(0, _mv(b, q.name) - 1) for q in _wanted_bodies(
                SimpleNamespace(bf=ctx.view.me.battlefield), list(ctx.view.me.battlefield) + theirs)]
        less = next((n for n in need if n <= x), None)
        q = pay(b, _x_cost(ctx, card), x=less, avoid=x_suspects(b)) if less is not None else None
        if q is not None:
            x, p = less, q
    mem["xcast"] = {"card": card, "x": x, "target": "", "tries": 1, "turn": ctx.view.turn, "plan": p.plan,
                    "announced": False, "by": "reference", "min_x": 0}
    return p.plan, f"{card} X={x} paid by {p.plan}"


def x_vetoes(spec: Any, ctx: Context) -> list[Recommendation]:
    """F-075 (tr-r08 60c6 RogThras1 rows 53/73: Wan Shi Tong's {U}{U} from Minamo and Talon Gates, whose any-colour
    mana costs {1} more; the engine offered the cast and undid it, no event, every turn): an X spell whose cost at
    X = 0 the planner's payer cannot cover is not cast (level-2 veto). Convoke spells are left alone (the payer
    does not model convoke)."""
    if not ctx.p("rog_x_veto", 1) or ctx.kind != "priority" or not ctx.view.my_turn:
        return []
    cands = [c for c in ctx.choices if c.get("action") == "cast" and _x_cost(ctx, str(c.get("name") or ""))]
    if not cands:
        return []
    b = read_board(ctx, 0)
    out = []
    for c in cands:
        name = str(c.get("name") or "")
        e = (ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}
        if any("convoke" in str(r).lower() for r in e.get("rules") or []):
            continue
        if safe_x(b, name, 0) is None:
            why = f"rog lines: {name} cannot be paid even at X=0 ({_x_cost(ctx, name)} from {b.mana_total()} " \
                  "usable mana): not cast"
            out.append(spec.rec({"choice": choice_key(c)}, -1000.0, why, csi_level=2, rog_lines=why))
    return out


CHEAPER = re.compile(r"rather than pay|without paying|convoke|delve|improvise|affinity|emerge|costs? .*less|alternative cost", re.I)
OTHER_COST = re.compile(r"^[a-z' ]{3,25}(?:&mdash;|\u2014)? ?((?:\{[0-9WUBRGCXP/]+\})+)", re.I)    # a keyword and its cost: evoke, cycling, channel


OWN_TARGET = re.compile(r"costs \{(\d+)\} less to cast if it targets a permanent you control", re.I)


def own_target_cost(ctx: Context, name: str) -> tuple[str, str]:
    """(mana cost, its cost with a permanent of ours among the targets) of a spell that is cheaper then, or ('', '')."""
    card = (ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}
    m = next((m for m in (OWN_TARGET.search(str(r)) for r in card.get("rules") or []) if m), None)
    if m is None:
        return "", ""
    cost = str(card.get("mana_cost") or "")
    return cost, re.sub(r"\{(\d+)\}", lambda g: "{%d}" % max(0, int(g.group(1)) - int(m.group(1))), cost, count=1).replace("{0}", "")


def _own_target(spec: Any, ctx: Context, name: str) -> list[Recommendation] | None:
    """This Town Ain't Big Enough, its full cost out of reach: the first target is a permanent of ours, the cheapest to cast again, and
    the second is chosen as ever (tr-r15 ia-seen-04 rows 188-195: two opposing permanents, {4}{U} from three mana, undone twice)."""
    full, less = own_target_cost(ctx, name)
    if not less or "selected 0" not in (ctx.req.message or "").lower():
        return None
    b = read_board(ctx, 0)
    card = ctx.catalogue.get(name) or {}
    if _payable(ctx, b, full, card) or not _payable(ctx, b, less, card):
        return None
    ids = {str(c.get("id")): c for c in ctx.choices or []}
    mine = [p for p in ctx.view.me.battlefield if str(p.id) in ids and not p.is_land and not getattr(p, "is_token", False)]
    p = min(mine, key=lambda p: (_mv(b, p.name), not p.is_creature, p.name), default=None)
    if p is None:
        return None
    # before the target that the interaction part has for it: that one is the second (F-011, tr-v9 ia-seen-02 rows 141-144: Thrasios and Kinnan
    # across the table, {1}{U} up, undone)
    return [spec.rec({"choice": choice_key(ids[str(p.id)])}, 1000.0, f"rog lines: {name} at our {p.name}: {less} instead of {full}", csi_level=2, pays=True)]


def _payable(ctx: Context, b: Board, cost: str, card: dict | None, payer: Any = None) -> bool:
    """Whether our mana pays ``cost`` exactly: a spell's (``card``) with the restricted mana that may go to it, an ability's of
    ``payer``, which the bridge never taps for it. Filters, spirit guides in hand and the pool count."""
    from . import resources
    from .payment import legal_sources, spell_pool
    out = [str(payer.id)] if payer is not None else [str((card or {}).get("name") or "")]
    srcs = resources.read(ctx, exclude=out, hand=True)
    srcs += [s for s in _sources(b) if s.id not in {x.id for x in srcs} and s.id not in out and (s.id in b.perms or s.name not in out)]      # Mox Amber's red from Rograkh
    if card is not None:
        return resources.pay(cost, legal_sources(ctx, card, srcs), spell_pool(ctx),
                             legendary="Legendary" in (card.get("supertypes") or [])) is not None
    return resources.pay(cost, srcs, resources.floating(ctx), creature_ability=bool(payer.is_creature)) is not None


def unpaid_vetoes(spec: Any, ctx: Context, recs: list) -> list[Recommendation]:
    """A spell or an ability no payment covers is not started: the engine lists what the count of our mana reaches, whatever that
    mana may be spent on and whatever its colours, taps sources for it and undoes it (tr-r13b: Vibrance on Shang-Chi's mana for
    abilities, Elvish Spirit Guide without green, Thrasios' {4} with Training Grounds on one source and Thrasios). What the planner
    itself sends has its payment; a card with a cheaper way of its own is left alone, evoke, cycling and the like are read."""
    if not ctx.p("rog_unpaid_veto", 1):
        return []
    from .payment import CAULDRON, activated, spell_sent
    from ..competitive.mana import parse_cost
    if any(p.name == CAULDRON or any("cost" in str(r).lower() and "less to cast" in str(r).lower() for r in p.rules or [])
           for p in ctx.view.me.battlefield):
        return []
    ours = {str(r.action.get("choice")) for r in recs if r.score > 0}
    b, out = None, []
    for c in ctx.choices:
        key = choice_key(c)
        if str(key) in ours:
            continue
        action = {"choice": key}
        act, sent = activated(ctx, action), spell_sent(ctx, action)
        if act is not None:
            cost, card, payer = act[1], None, act[2]
            if payer.is_creature and any(p.name in REDUCERS for p in ctx.view.me.battlefield):
                k = parse_cost(cost)
                cost = "".join("{%s}" % "/".join(sorted(p)) for p in k.pips) + "{%d}" % max(k.generic - 2, 0 if k.pips else 1)
            ways = [cost]
        elif sent is not None and sent[1]:
            card, payer = (ctx.catalogue.get(sent[0]) if ctx.catalogue is not None else None) or {}, None
            text = [str(r) for r in card.get("rules") or []]
            other = [t for t in map(str, c.get("playable_abilities") or []) if not t.lower().startswith("cast ") and ": add" not in t.lower()]
            less = own_target_cost(ctx, sent[0])[1]
            if not card or other or not less and any(CHEAPER.search(r) for r in text):
                continue                                # a channel or transmute of the same card may be what is wanted
            own = less and any(not p.is_land for p in ctx.view.me.battlefield)
            ways = [sent[1]] + ([less] if own else []) + [m.group(1) for m in map(OTHER_COST.match, text) if m]
        else:
            continue
        if any((k := parse_cost(w)).x or k.phyrexian or not k.total for w in ways):
            continue
        b = b or read_board(ctx, 0)
        if any(_payable(ctx, b, w, card, payer) for w in ways):
            continue
        why = f"rog lines: {c.get('name')}: no payment covers {' or '.join(ways)}: not started"
        out.append(spec.rec({"choice": key}, -1000.0, why, csi_level=2, rog_lines=why))
    return out


# ---- the development planner ---------------------------------------------------------------------------------------------

UNREACHABLE = 5.0          # a missing piece no tutor in hand reaches: found only by drawing it (Thrasios digs)
DRAW_BASE, DRAW_OUTS = 3.0, 4.0     # a draw's cost: DRAW_BASE + DRAW_OUTS / outs (the piece or a tutor for it in the library)
SWITCH_MARGIN = 1.0        # the committed line is left only for one estimated at least this much nearer
# Gaea's Cradle loops: creatures needed for an iteration to net at least one (rogthras.engines)
CRADLE_LINES = ("witness_snap_cradle", "oboro_talon_cradle", COPIES)
CREATURE_PIECES = (WITNESS, OBORO)


@dataclass
class Distance:
    line: str
    missing: list[str]                      # slots (piece names) not yet in place
    have: list[str]
    actions: list[tuple]                    # (kind, card, piece, choice, payment, x) castable now towards the line
    score: tuple = ()                       # (eta, -priority): the sort key
    eta: float = 0.0                        # seat-visible estimate of the steps (about half a turn each) to assemble
    deficit: int = 0                        # creatures short of a net-positive Cradle iteration once assembled
    unreachable: list[str] = field(default_factory=list)   # missing slots no tutor in hand reaches
    impossible: bool = False                # a missing slot has no card left anywhere we can get it from
    costs: dict = field(default_factory=dict)              # slot -> (cost, how)
    why: str = ""                           # target_line: held / switched, and why
    this_turn: bool = False                 # every missing piece is payable now, in hand or by a tutor in hand,
    #                                         within this turn's mana: the line can be assembled this turn


def body_need(b: Board, line_id: str) -> int:
    """Creatures an assembled Cradle loop needs to net one an iteration (engines(): Witness N - 4, Oboro N - 5 or
    N - 4 with a reducer; Springheart Nantuko grows N each iteration, so break-even is enough)."""
    if line_id == "witness_snap_cradle":
        return 5
    if line_id == "oboro_talon_cradle":
        k = 4 if any(b.has(r) for r in REDUCERS) else 5
        grows = b.has(NANTUKO)                  # landfall makes an Insect whether or not it is attached
        return k + (0 if grows else 1)
    return 0


def _is_creature(b: Board, card: str) -> bool:
    e = (b.catalogue.get(card) if b.catalogue is not None else None) or {}
    return "Creature" in (e.get("types") or [])


def body_actions(b: Board, exclude: set[str] = frozenset()) -> list[tuple]:
    """Creatures castable now as bodies for Gaea's Cradle (cheapest first, mana creatures first; Rograkh is free,
    Thrasios is the outlet), as planner actions ("body", card, "creatures", choice, payment, 0)."""
    from .goldfish import interaction_cards
    inter = interaction_cards()
    out = []
    for h in sorted(b.hand):
        if h in exclude or h == SNAP or not _is_creature(b, h) or h in inter:
            continue
        e = (b.catalogue.get(h) if b.catalogue is not None else None) or {}
        if any("exchange control" in str(r).lower() for r in e.get("rules") or []):
            continue                        # Gilded Drake leaves our side as it enters
        if any(CLONE.search(str(r)) for r in e.get("rules") or []) and not copy_worth(b.perms.values(), b.opps, b.catalogue):
            continue
        c = b.castable(h)
        p = pay(b, _cost_of(b, h)) if c is not None else None
        if p is not None:
            out.append((0 if mana_card(b, h) else 1, _mv(b, h), ("body", h, "creatures", c, p, 0)))
    for name in (ROGRAKH, THRASIOS):
        c = b.castable(name)
        if c is not None and not b.has(name) and name not in exclude:
            p = pay(b, _commander_cost(b, name), legendary=True)
            if p is not None:
                out.append((0 if name == ROGRAKH else 1, 0 if name == ROGRAKH else 2 + 2 * int(b.tax.get(name, 0)),
                            ("body", name, "creatures", c, p, 0)))
    return [a for _, _, a in sorted(out, key=lambda t: (t[0], t[1], t[2][1]))]


def earth_cast(b: Board) -> Step | None:
    """With Earthcraft and a basic Forest every creature makes {G} at once, so one more is a mana source like an elf; and a grant of
    creature mana gives the colours Earthcraft does not (tr-r11e fresh-03: {C} floating and Rograkh idle, Cryptolith Rite stayed in
    hand). The next step of the cheapest such cast that this turn's mana, Earthcraft's {G} included, pays in full."""
    n = earth_mana(b)
    f = earth_basic(b)
    if f is None:
        return None
    from .goldfish import interaction_cards
    inter = interaction_cards()

    def fits(h):
        text = " ".join(str(r) for r in ((b.catalogue.get(h) if b.catalogue is not None else None) or {}).get("rules") or []).lower()
        return h in (VITALITY, RITE) and not (b.has(VITALITY) or b.has(RITE)) or _is_creature(b, h) and h not in inter and \
            "exchange control" not in text
    more = replace(b, pool=b.pool + Counter({"G": n}))
    for h in sorted((h for h in b.hand if fits(h)), key=lambda h: (not _is_creature(b, h), _mv(b, h), h)):
        cost = _cost_of(b, h)
        if not cost or "{X}" in cost or noncreature_ok(b, h):
            continue
        p = pay(b, cost)
        if p is None and pay(more, cost) is not None:
            step = earth_step(b)
            if step is not None:
                step.text += f" for {h} [mana: {h}]"
                return step
        c = b.castable(h) if p is not None else None
        if c is not None:
            return Step("setup", c, p, f"cast {h} [mana: {h}]")
    return None


def earth_dig(b: Board) -> Step | None:
    """Earthcraft's {G} for each idle creature counted for a Thrasios draw nothing else uses the mana for (tr-r16 gf-fresh-04 row 61:
    a Forest and three creatures were {4}, and two of them attacked for 1). One step at a time, until the pool pays."""
    thrasios = b.perm(THRASIOS)
    if thrasios is None or b.library_size < 1 or any("can't use activated abilities" in str(r).lower() for r in thrasios.rules or []):
        return None
    step = earth_for(b, draw_ability(b), creature_ability=True, by=THRASIOS)
    if step is not None:
        step.text += " for Thrasios' draw"
    return step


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
    cost = str(e.get("mana_cost") or "")
    if parts.on("sources") and card in HAND_GUIDES:
        cost = Price(cost)
        cost.of = card
    return cost


def _mv(b: Board, card: str) -> int:
    e = (b.catalogue.get(card) if b.catalogue is not None else None) or {}
    return int(e.get("mana_value") or 0)


def distances(b: Board, offered: bool = True) -> list[Distance]:
    """Engine lines by missing pieces, with what can be done now towards each. ``offered=False`` (upkeep prompts):
    a card in hand counts as castable if the payer covers it, whether or not the engine offers it now."""
    lines, tutors = table()
    out = []
    lk = b.locks or {}

    def offer(card, action=None):
        if offered:
            return b.castable(card) if action is None else b.choice(card, action)
        return {"name": card, "id": "", "action": action or "cast"}

    for line in lines.values():
        if line.kind != "engine" or not line.steps:
            continue
        blocked = line.id == "witness_snap_cradle" and bool(lk.get("deafening") or (lk.get("lavinia") is not None
                                                                                    and lk["lavinia"] < 2)) \
            or line.id in ("oboro_talon_cradle", COPIES, "squirrel_vitality_shangchi", "squirrel_earthcraft") and bool(lk.get("creatures_off"))
        missing = [pc for pc in line.pieces if not _in_place(b, line, pc)]
        have = [pc for pc in line.pieces if pc not in missing]
        acts: list[tuple] = []
        for pc in missing:
            for card in line.slot_cards(pc):
                if card in b.hand:
                    e = (b.catalogue.get(card) if b.catalogue is not None else None) or {}
                    if "Land" in (e.get("types") or []):
                        c = offer(card, "land")
                        if c is not None and b.land_drop:
                            acts.append(("land", card, pc, c, None, 0))
                        continue
                    if card == SNAP:
                        continue           # Snap is a loop step, never cast for development
                    c = offer(card)
                    p = pay(b, _cost_of(b, card)) if c is not None and not noncreature_ok(b, card) else None
                    if p is not None:
                        acts.append(("cast", card, pc, c, p, 0))
            if lk.get("agent"):
                continue                # Opposition Agent: its controller takes what our search finds
            tut_acts = []
            if pc == "basic land" and not basic_worth_a_search(b):
                continue
            for tname, t in tutors.items():
                if tname not in b.hand:
                    continue
                targets = [card for card in line.slot_cards(pc) if card in b.library and tutor_finds(t, card, b.catalogue)]
                if not targets:
                    continue
                c = offer(tname)
                if c is None:
                    continue
                target = targets[0]
                x = _mv(b, target) if t.x else 0
                if noncreature_ok(b, tname, x):
                    continue
                p = pay_tutor(b, tname, t.cost, x, x_suspects(b) if t.x else frozenset())
                if p is not None:
                    tut_acts.append(("tutor", tname, pc, c, p, x, target))
            # Finale of Devastation is the finisher: a development tutor only when no other tutor in hand finds the
            # piece, and only for the line's last missing creature (tr-r04 5b36, 6ae9, 8a16, 45b7, 6076: spent at
            # X = 1 to 7)
            if not tut_acts and not any(c in b.hand for c in line.slot_cards(pc)):
                tut_acts = _hop_acts(b, line, pc, tutors, offer)
            others = [a for a in tut_acts if a[1] != FINALE]
            acts += others or (tut_acts if len(missing) == 1 else [])
        d = Distance(line.id, missing, have, acts)
        _estimate(b, line, d, tutors, acts, blocked)
        d.score = (d.eta, -line.priority)
        out.append(d)
    return sorted(out, key=lambda d: d.score)


def basic_worth_a_search(b: Board) -> bool:
    """A tutor is spent on the basic Forest only with Earthcraft in play, whose creatures untap it. Before that a fetch land or a draw
    brings one in time, and the same search finds Gaea's Cradle or Talon Gates."""
    return b.has(EARTHCRAFT)


def _hop_acts(b: Board, line: Line, pc: str, tutors: dict, offer) -> list[tuple]:
    """No tutor in hand finds ``pc``: one that finds a tutor for it is a step too (round 11 fresh-02: Spellseeker for Crop Rotation
    or Nature's Rhythm, held for two turns while the turn's mana went to creatures no line asks for)."""
    out = []
    for tname, t in tutors.items():
        if tname not in b.hand or tname in (FINALE, GAMBLE):
            continue
        seconds = [t2 for t2 in tutors if t2 not in (FINALE, GAMBLE) and t2 in b.library and t2 not in b.hand
                   and chain_finds(t, t2, b.catalogue)
                   and any(c in b.library and tutor_finds(tutors[t2], c, b.catalogue) for c in line.slot_cards(pc))]
        c = offer(tname) if seconds else None
        if c is None:
            continue
        second = min(seconds, key=lambda n: (_mv(b, n), n))
        x = _mv(b, second) if t.x else 0
        p = None if noncreature_ok(b, tname, x) else pay_tutor(b, tname, t.cost, x, x_suspects(b) if t.x else frozenset())
        if p is not None:
            out.append(("tutor", tname, pc, c, p, x, second))
    return out


FETCH_FOREST = re.compile(r"search your library for an? [^.]*(forest|basic land)", re.I)


def _fetches(b: Board) -> list[str]:
    """Lands we hold or have untapped that can find a basic Forest."""
    return [n for n in sorted(set(b.hand) | {n for n, ps in b.bf.items() if any(p.is_land and not p.tapped for p in ps)})
            if "Land" in (((b.catalogue.get(n) if b.catalogue is not None else None) or {}).get("types") or [])
            and any(FETCH_FOREST.search(str(r)) for r in b.catalogue.get(n).get("rules") or [])]


def _sym_mv(cost: str, x: int) -> int:
    """Mana value of a cost string with X = ``x`` ('{X}{G}{G}' with x = 3: 5)."""
    n = 0
    for sym in re.findall(r"\{([^}]+)\}", cost or ""):
        n += x if sym == "X" else (int(sym) if sym.isdigit() else 1)
    return n


def _lasting(b: Board) -> list:
    """What pays every turn: ``b.taps`` without a spirit guide in hand, which pays once."""
    return [(sid, opts) for sid, opts in b.taps.items() if not parts.on("sources") or sid not in b.hand.values()]


def mana_per_turn(b: Board) -> int:
    """Mana our permanents make in one of our turns (seat-visible): every untapped source's best ability, plus one
    for each tapped land or mana permanent (Gaea's Cradle counts our creatures either way)."""
    n = sum(b.pool.values())
    seen = set()
    for sid, opts in _lasting(b):
        seen.add(sid)
        n += max((len(t.units) for t in opts), default=0)
    for sid, p in b.perms.items():
        if sid in seen or not p.tapped:
            continue
        if p.name == CRADLE:
            n += b.creatures
        elif p.is_land or any(re.match(r"^\{T\}[^:]*: Add", str(r)) for r in (p.rules or [])):
            n += 1
    # Candelabra of Tawnos / Magus of the Candelabra untap Gaea's Cradle once each: N - 1 more (primer gap 4.3)
    return n + untap_bonus(b)


def _draw_cost(b: Board, line: Line, pc: str, tutors: dict) -> float:
    """The cost of a missing slot no tutor in hand reaches: DRAW_BASE + DRAW_OUTS / outs, outs = the cards in the
    library that fill it or are a tutor that finds one of them (a creature piece has many: Chord of Calling, Green
    Sun's Zenith, Nature's Rhythm, Formidable Speaker, Gamble...; Gaea's Cradle or Talon Gates few). Seat-visible: the
    list minus what we see. No out: 2 * UNREACHABLE (impossible)."""
    lib = [c for c in line.slot_cards(pc) if c in b.library]
    if not lib:
        return 2 * UNREACHABLE
    outs = len(lib) + sum(1 for t, tt in tutors.items() if t in b.library and t != FINALE
                          and any(tutor_finds(tt, c, b.catalogue) for c in lib))
    return round(DRAW_BASE + DRAW_OUTS / outs, 2)


def _assign(opts: dict[str, list[tuple]], unserved: dict[str, float] | None = None) -> dict[str, tuple]:
    """Each tutor in hand serves one missing slot: the assignment with the least total cost, an unserved slot
    costing its draw cost (``unserved``, default UNREACHABLE; exhaustive: at most four slots and a handful of
    tutors)."""
    slots = list(opts)
    best: tuple[float, dict] = (float("inf"), {})

    def walk(i, used, cost, chosen):
        nonlocal best
        if cost >= best[0]:
            return
        if i == len(slots):
            best = (cost, dict(chosen))
            return
        pc = slots[i]
        for o in opts[pc]:
            if o[1] not in used:
                chosen[pc] = o
                walk(i + 1, used | {o[1]}, cost + o[0], chosen)
                del chosen[pc]
        walk(i + 1, used, cost + (unserved or {}).get(pc, UNREACHABLE), chosen)

    walk(0, frozenset(), 0.0, {})
    return best[1]


def _estimate(b: Board, line: Line, d: Distance, tutors: dict, acts: list[tuple], blocked: bool) -> None:
    """The seat-visible estimate of how far ``line`` is (I-001 / F-119: lines were ranked by the count of missing
    pieces, so a line whose pieces no tutor reaches looked as near as one with a tutor in hand). Each missing slot
    costs: in hand 0.5 (castable or the land drop now) or 1 (next turn; a second land in hand waits another turn); a
    tutor in hand that finds it 0.5 to the battlefield or 1 to the hand, +0.5 if not payable now, +0.5 for Gamble's
    random discard (each tutor serves one slot); a tutor in hand that finds a tutor in the library that finds it 2;
    otherwise UNREACHABLE (a draw: Thrasios digs) if a card for it is still in the library, else the line is
    impossible. A Gaea's Cradle line adds the creatures it is short of a net-positive iteration (0.25 each for a
    creature in hand, 0.5 for one not yet in hand). Opposing locks that stop the line add 10."""
    lk = b.locks or {}
    payable = {(a[1], a[2]) for a in acts}
    land_now = {a[2] for a in acts if a[0] == "land"}
    used: set[str] = set()
    lands_held = 0
    eta = 0.0
    mana = 0
    opts: dict[str, list[tuple[float, str, str, int]]] = {}
    now = bool(d.missing)                   # this_turn, until a slot or the mana says otherwise
    for pc in d.missing:
        cards = line.slot_cards(pc)
        inhand = [c for c in cards if c in b.hand]
        if inhand:
            e = (b.catalogue.get(inhand[0]) if b.catalogue is not None else None) or {}
            if "Land" in (e.get("types") or []):
                cost = (0.5 if pc in land_now and lands_held == 0 else 1.0) + lands_held
                lands_held += 1
            else:
                cost = 0.5 if any(a[2] == pc and a[0] == "cast" for a in acts) else 1.0
            now = now and cost == 0.5
            d.costs[pc] = (cost, f"in hand: {inhand[0]}")
            eta += cost
            mana += 0 if "Land" in (e.get("types") or []) else _mv(b, inhand[0])
            continue
        lib = [c for c in cards if c in b.library]
        o = []
        if not lk.get("agent") and (pc != "basic land" or basic_worth_a_search(b)):
            for tname, t in tutors.items():
                if tname not in b.hand or (tname == FINALE and len(d.missing) > 1):
                    continue
                if any(tutor_finds(t, c, b.catalogue) for c in lib):
                    cost = (0.5 if t.kind == "battlefield" else 1.0) + (0.0 if (tname, pc) in payable else 0.5) + \
                        (0.5 if tname == GAMBLE else 0.0)
                    tm = _sym_mv(t.cost, min((_mv(b, c) for c in lib), default=0) if t.x else 0) + \
                        (min((_mv(b, c) for c in lib), default=0) if t.kind == "hand" else 0)
                    o.append((cost, tname, f"{tname} finds it", tm))
            if not o and lib:
                for tname, t in tutors.items():
                    if tname not in b.hand or tname == FINALE:
                        continue
                    for t2name, t2 in tutors.items():
                        if t2name != FINALE and t2name in b.library and chain_finds(t, t2name, b.catalogue) and \
                                any(tutor_finds(t2, c, b.catalogue) for c in lib):
                            o.append((2.0, tname, f"{tname} finds {t2name}, which finds it",
                                      _sym_mv(t.cost, _mv(b, t2name) if t.x else 0) + _sym_mv(t2.cost, 0) +
                                      min((_mv(b, c) for c in lib), default=0)))
                            break
        if pc == "basic land" and lib:
            o += [(0.5, f, f"{f} finds it", 0) for f in _fetches(b)]
        if pc == TALON and CRADLE in d.missing and CRADLE not in b.hand:
            # one land search and both lands missing: Gaea's Cradle, which makes mana meanwhile and serves two lines
            o = [(c + 0.01, *rest) for c, *rest in o]
        opts[pc] = sorted(o)
    draw = {pc: _draw_cost(b, line, pc, tutors) for pc in opts}
    picks = _assign(opts, draw)
    for pc in opts:
        pick = picks.get(pc)
        now = now and pick is not None and (pick[1], pc) in payable and pick[1] != GAMBLE and \
            not pick[2].endswith("which finds it")
        if pick is not None:
            used.add(pick[1])
            d.costs[pc] = (pick[0], pick[2])
            eta += pick[0]
            mana += pick[3]
            continue
        if any(c in b.library for c in line.slot_cards(pc)):
            d.costs[pc] = (draw[pc], "no tutor in hand reaches it: a draw")
            d.unreachable.append(pc)
            eta += draw[pc]
            mana += min((_mv(b, c) for c in line.slot_cards(pc) if c in b.library), default=0)
        else:
            d.costs[pc] = (2 * UNREACHABLE, "no card for it left in the library")
            d.impossible = True
            eta += 2 * UNREACHABLE
    if line.id in CRADLE_LINES:
        coming = sum(1 for pc in line.pieces if pc in CREATURE_PIECES and not b.has(pc))
        d.deficit = max(0, body_need(b, line.id) - b.creatures - coming)
        if d.deficit:
            bodies = sum(1 for h in b.hand if h not in line.pieces and h != SNAP and _is_creature(b, h)) + \
                sum(1 for c in (ROGRAKH, THRASIOS) if c in b.command)
            cost = 0.25 * min(d.deficit, bodies) + 0.5 * max(0, d.deficit - bodies)
            d.costs["creatures"] = (cost, f"{d.deficit} creatures short of a net-positive iteration")
            eta += cost
            now = False
    per_turn = max(1, mana_per_turn(b))
    k = 1
    while k * per_turn + k * (k - 1) // 2 < mana and k < 10:
        k += 1                              # our mana grows by about one a turn (the land drop)
    if k > 1:
        # the steps cost more mana than this turn makes: each further turn of mana counts one
        d.costs["mana"] = (k - 1, f"about {mana} mana for the steps, {per_turn} this turn")
        eta += k - 1
        now = False
    d.this_turn = now and not blocked
    d.eta = round(eta + (10 if blocked else 0), 2)


def at_risk(b: Board) -> list[str]:
    """Cards in hand a random discard should not take: any line's pieces, the finishers and the tutors."""
    lines, tutors = table()
    keep = {c for ln in lines.values() for pc in ln.pieces for c in ln.slot_cards(pc)} | set(tutors) | {FINALE, SAMUT}
    return sorted(h for h in b.hand if h in keep)


def deploy_first(b: Board, cards: list[str], after: str = ""):
    """A way to get one of ``cards`` (permanents only) out of the hand now: the land drop, or a cast that leaves
    Gamble's {R} and then ``after`` (the fetched piece's cost) payable. None otherwise."""
    for card in cards:
        e = (b.catalogue.get(card) if b.catalogue is not None else None) or {}
        types = e.get("types") or []
        if "Land" in types:
            c = b.choice(card, "land")
            if c is not None and b.land_drop:
                return ("land", card, c, None)
            continue
        if not types or "Instant" in types or "Sorcery" in types:
            continue
        c = b.castable(card)
        p = pay(b, _cost_of(b, card)) if c is not None and not noncreature_ok(b, card) else None
        if p is None:
            continue
        g = pay(b, "{R}", pool=p.pool, used=p.used)
        if g is not None and (not after or pay(b, after, pool=g.pool, used=g.used) is not None):
            return ("cast", card, c, p)
    return None


COLOURS = {"Forest": "G", "Island": "U", "Mountain": "R", "Plains": "W", "Swamp": "B"}


def land_colours(b: Board, name: str) -> set[str]:
    """Colours a land makes (fetch lands: the basic types they find), from the catalogue rules."""
    e = (b.catalogue.get(name) if b.catalogue is not None else None) or {}
    out: set[str] = set()
    for r in e.get("rules") or []:
        r = str(r)
        if "Add" in r:
            r = r.split("If {this} has a luck counter")[0]      # Gemstone Caverns played from the hand makes {C}
            if "any color" in r or "any one color" in r:
                out |= set("WUBRG")
            out |= set(re.findall(r"\{([WUBRGC])\}", r.split("Add", 1)[1]))
        m = re.findall(r"\b(Forest|Island|Mountain|Plains|Swamp)\b", r)
        if "search" in r.lower() and m:
            out |= {COLOURS[x] for x in m}
    return out - {"C"} if out - {"C"} else out


def new_colours(b: Board, name: str) -> int:
    """What land ``name`` adds to our mana: one for each colour the deck uses that our lands (in play and in hand) do
    not make, and one for each card in hand whose cost asks for it."""
    have: set[str] = set()
    for land in [p.name for ps in b.bf.values() for p in ps if p.is_land] + [
            h for h in b.hand if "Land" in (((b.catalogue.get(h) if b.catalogue is not None else None) or {})
                                            .get("types") or [])]:
        have |= set(land_colours(b, land))
    if any(v for ps in b.bf.values() for p in ps if p.is_land for n, v in (p.counters or {}).items() if "luck" in str(n).lower()):
        have |= set("WUBRG")
    deck = set(re.findall(r"\{([WUBRG])\}", " ".join(_cost_of(b, c) for c in (*b.hand, *b.library))))
    asked = Counter(col for h in b.hand for col in set(re.findall(r"\{([WUBRG])\}", _cost_of(b, h))))
    return sum(1 + asked[col] for col in (set(land_colours(b, name)) & deck) - have)


def by_colours(b: Board, lands) -> list[str]:
    """Lands that fill the same slot, the one that adds most to our colours first, then the cheapest to enter."""
    from .model import land_cost_rank
    return sorted(lands, key=lambda c: (-new_colours(b, c), land_cost_rank(c, b.catalogue)))


def colour_first(b: Board, names, card: str) -> str:
    """The land a search takes in place of ``card``, the basic that Earthcraft untaps: while Earthcraft itself is still to be found, one that makes
    a colour the hand or a commander asks for and no land of ours has (F-111, tr-r22 ia-seen-02 s3 row 11: Forest beside Boseiju, Who Endures, with
    Rhystic Study and Force of Will in hand; another fetch land or a draw brings the basic in time)."""
    utility = card in (CRADLE, TALON)
    if not utility and (not b.interactive or card not in COLOURS or b.has(EARTHCRAFT) or EARTHCRAFT in b.hand):
        return card
    asked = set(re.findall(r"\{([WUBRG])\}", " ".join(_cost_of(b, c) for c in (*b.hand, *b.command))))
    have = set().union(set(), *(land_colours(b, n) for n in [p.name for ps in b.bf.values() for p in ps if p.is_land] +
                                [h for h in b.hand if "Land" in _types(b, h)]))
    lands = [n for n in names if n in b.library and "Land" in _types(b, n)]
    if utility:                                 # no land of ours makes a colour: the piece of the line casts nothing (F-350, tr-r24 gf-seen-11 s3 row 42: Crop Rotation
        #                                         was cast for a red source, gave up Tropical Island, and took Gaea's Cradle; two turns passed with a full hand)
        # (Gaea's Cradle beside creatures is a green source, and more than one: with green cards in hand it casts something, tests/test_rog_searches.py)
        if card == CRADLE and "G" in asked and sum(p.is_creature for ps in b.bf.values() for p in ps) > 1:
            return card
        wide = [n for n in by_colours(b, lands) if len(land_colours(b, n) & asked) > 1]
        return wide[0] if wide and not have and not any(b.has(n) for n in (VITALITY, RITE, EARTHCRAFT)) else card
    more = [n for n in by_colours(b, lands) if (land_colours(b, n) & asked) - have - land_colours(b, card) and new_colours(b, n) > new_colours(b, card)]
    if more:
        return more[0]
    # every colour is there, but tapped: the land that leaves an answer of our hand open until our next turn (F-111, tr-v9 ia-seen-06 s0 row 47:
    # Tropical Island had paid for Thrasios, the Forest came, and Flusterstorm could not be cast at the Consultation of that round)
    opened = {n: answers_open(b, n) for n in (card, *lands)}
    best = max(by_colours(b, lands), key=lambda n: opened[n], default=card)
    return best if opened[best] > opened[card] else card


def open_land(b: Board, card: str) -> str:
    """How far the land a line asks a search for is open to what our hand casts (land_choice.py): 'casts', another one that casts more in two turns goes first;
    'colours', one that only brings more of our colours as well: the basic for Earthcraft with neither half of that pair in reach (tr-r23 gf-seen-09 row 8)."""
    if card not in COLOURS and card not in BLUE_LANDS or card in COLOURS and (b.has(EARTHCRAFT) or EARTHCRAFT in b.hand):
        return ""
    return "colours" if card in COLOURS and not (b.has(GIRL) or GIRL in b.hand) else "casts"


def answers_open(b: Board, land: str) -> int:
    """The answers of our hand that our untapped mana and ``land``, come into play untapped, pay for."""
    from . import capability as K
    from .model import land_cost_rank
    if land_cost_rank(land, b.catalogue) > 1:
        return 0
    up = [set().union(*(u.colors for t in opts for u in t.units if not u.restricted)) for _sid, opts in _lasting(b)] + [{c} for c, k in b.pool.items() for _ in range(k)]
    up = [c for c in up if c] + [land_colours(b, land)]
    return sum(1 for n in b.hand if K.facts(n, b.catalogue).answers() and "Land" not in _types(b, n) and K.facts(n, b.catalogue).mana_value <= len(up)
               and all(any(c in have for have in up) for c in re.findall(r"\{([WUBRG])\}", _cost_of(b, n))))


_CHANNEL_ANSWER = re.compile(r"discard \{?this[^:]*:\s*(?:destroy|return|exile) target", re.I)


def _answers_from_hand(b: Board, name: str) -> bool:
    """A land whose channel answers a permanent (Otawara, Boseiju): the last to be played as a land (tr-r20 ia-seen-04 s3 row 91)."""
    rules = ((b.catalogue.get(name) if b.catalogue is not None else None) or {}).get("rules") or []
    return any(_CHANNEL_ANSWER.search(str(r)) for r in rules)


def land_choice(b: Board, want_blue: bool = False) -> tuple[dict[str, Any], str] | None:
    """The land drop: a land that enters untapped and adds a colour the hand's spells need that our untapped
    sources lack; never Talon Gates while Oboro's loop can use it from the hand. (choice, why) or None."""
    if not b.land_drop:
        return None
    lands = [c for c in b.choices if c.get("action") == "land" and str(c.get("name")) != TALON
             and not (str(c.get("name")) == CRADLE and b.creatures == 0)]
    if not lands:
        return None
    have: set[str] = set()
    for _sid, opts in _lasting(b):
        for t in opts:
            for u in t.units:
                have |= set(u.colors)
    need: Counter = Counter()
    for h in b.hand:
        for col in re.findall(r"\{([WUBRG])\}", _cost_of(b, h)):
            need[col] += 1

    def score(c):
        name = str(c.get("name"))
        cols = land_colours(b, name)
        e = (b.catalogue.get(name) if b.catalogue is not None else None) or {}
        pain = any("damage to you" in str(r) for r in e.get("rules") or [])
        return (0 if enters_tapped(b, name) else 1, sum(need[x] for x in cols - have) + (2 if want_blue and "U" in cols else 0),
                not (b.interactive and _answers_from_hand(b, name)),
                name == CRADLE and b.creatures >= 2, not pain, len(cols - {"C"}), name)

    best = max(lands, key=score)
    name = str(best.get("name"))
    gates = next((c for c in b.choices if c.get("action") == "land" and str(c.get("name")) == TALON), None)
    if gates is not None and b.interactive and _answers_from_hand(b, name) and not (land_colours(b, name) - have) & set(need):
        # an answer stays in hand: Talon Gates in play saves its own {4}, and Oboro returns it all the same (tr-r18 ia-seen-06 row 97)
        return gates, f"land drop {TALON} ({name} is kept for its channel)"
    cols = land_colours(b, str(best.get("name")))
    new = sorted((cols - have) & set(need))
    why = f"land drop {best.get('name')}" + (f" (adds {''.join(new)} for the hand)" if new else "") + \
        ("" if not enters_tapped(b, str(best.get("name"))) else " (enters tapped: no untapped choice)")
    return best, why


def _drop_makes(b: Board, name: str) -> list[Counter]:
    """What land ``name`` pays with this turn once it is dropped: one way a colour, none when it enters tapped."""
    if name == CRADLE:
        return [Counter({"G": b.creatures + (ROGRAKH in b.command and not b.has(ROGRAKH))})]
    if enters_tapped(b, name):
        return []
    rules = _rules(b, name)
    cols, m = land_colours(b, name), re.search(r"search your library for an? (\w+) or (\w+) card", rules)
    if m:
        kinds = {m[1].capitalize(), m[2].capitalize()}
        found = [n for n in b.library if "Land" in _types(b, n) and kinds & set((b.catalogue.get(n) or {}).get("subtypes") or [])
                 and not enters_tapped(b, n)]
        cols = {c for n in found for c in land_colours(b, n)}
    return [Counter({c: 1}) for c in sorted(cols)]


def casting_land(b: Board, first: str) -> tuple[dict[str, Any], str] | None:
    """(the land, why) when the land chosen, ``first``, casts nothing of ours this turn and another in hand casts Thrasios or a creature:
    that one goes now and ``first`` next turn (F-111: tr-r18 gf-fresh-05 row 17, Gaea's Cradle with one creature; F-112: tr-r17 gf-fresh-02
    row 5, Forest with Ragavan and Flooded Strand)."""
    costs = {h: _cost_of(b, h) for h in b.hand if "Land" not in _types(b, h) and _cost_of(b, h) and "{X}" not in _cost_of(b, h)
             and not noncreature_ok(b, h)}                      # an {X} spell for 0 is no use of the turn
    if THRASIOS in b.command and not b.has(THRASIOS):
        costs[THRASIOS] = _commander_cost(b, THRASIOS)
    costs = {n: k for n, k in costs.items() if parse_mv(k)}

    def casts(name: str) -> set[str]:
        ways = [replace(b, pool=Counter(b.pool) + w) for w in _drop_makes(b, name)]
        return {n for n, k in costs.items() if any(pay(w, k) is not None for w in ways)}
    now = {n for n, k in costs.items() if pay(b, k) is not None}
    if casts(first) - now or now:
        return None
    found = []
    for c in b.choices:
        name = str(c.get("name"))
        if c.get("action") != "land" or name in (first, CRADLE, TALON):
            continue
        new = {n for n in casts(name) if n == THRASIOS or _is_creature(b, n)}
        if new and not (b.interactive and _answers_from_hand(b, name)):
            found.append((THRASIOS not in new, -len(new), name, c, min(new, key=lambda n: (n != THRASIOS, n))))
    if not found:
        return None
    *_rank, name, c, spell = min(found, key=lambda f: f[:3])
    return c, f"land drop {name}: it casts {spell} this turn, {first} casts nothing"


def parse_mv(cost: str) -> int:
    from .resources import parse
    return parse(cost).total


def mana_card(b: Board, name: str) -> str:
    """'free' for a rock that pays for itself this turn (a Mox, Sol Ring), 'rock'/'dork' for other mana permanents,
    '' otherwise (Lotus Petal, Elvish Spirit Guide and other one-shot mana are not development)."""
    if name == CANDELABRA:
        # {1}: with Gaea's Cradle and two creatures its X = 1 untap pays for itself this turn (N - 1 more)
        return "free" if b.has(CRADLE) and b.creatures >= 2 else ("rock" if b.has(CRADLE) else "")
    if name == MAGUS:
        return "dork" if b.has(CRADLE) or CRADLE in b.hand else ""
    e = (b.catalogue.get(name) if b.catalogue is not None else None) or {}
    types = e.get("types") or []
    if "Land" in types or not ({"Artifact", "Creature"} & set(types)):
        return ""
    rules = [str(r) for r in e.get("rules") or []]
    mana = [r for r in rules if re.match(r"^\{T\}[^:]*: Add", r)]
    if not mana or any("Sacrifice" in r.split(":")[0] for r in mana):
        return ""
    mv = int(e.get("mana_value") or 0)
    if name == "Mox Diamond" and not any("Land" in (((b.catalogue.get(h) if b.catalogue is not None else None) or {})
                                                   .get("types") or []) for h in b.hand):
        return ""                           # its land discard: with no land in hand it goes to the graveyard
    if name == "Chrome Mox":
        return "rock"                       # costs a card (imprint): not before the line's own plays
    makes = max(len(re.findall(r"\{[WUBRGC]\}", r.split("Add", 1)[1])) or 1 for r in mana)
    if "Artifact" in types and "Creature" not in types and mv <= makes:
        return "free"
    if mv > 2:
        return ""
    return "dork" if "Creature" in types else "rock"


LAND_FOR_IT = "you may discard a land card instead"          # Mox Diamond
UNTAPS_ON_ENTER = re.compile(r"when \{this\} enters, untap up to (one|two|three) lands?")
RETURNS = re.compile(r"when \{this\} enters, (you may )?return target card from your graveyard")
CREATURE_MANA = re.compile(r"creatures you control have \"\{t\}: add one mana")


from .resources import GROWS, HAND_GUIDES  # noqa: E402  (an Aura that adds to its land's mana)


def growth(b: Board) -> tuple | None:
    """(card, choice, payment, host id) of an Aura for a land that costs {G} and makes it again this turn: it goes on a land still untapped after
    its cost is paid, and every spell in hand payable before stays payable (tr-r16 gf-fresh-05 row 12: Dryad Arbor and Minamo paid for
    Badgermole Cub, and Wild Growth stayed in hand; Arbor pays for it, and Minamo, enchanted, for the Cub)."""
    for h in sorted(b.hand):
        if not GROWS.search(_rules(b, h)) or noncreature_ok(b, h) or (b.locks or {}).get("noncreature_left", 99) < 2 or \
                (b.locks or {}).get("spells_left", 99) < 2:
            continue
        c = b.castable(h)
        host = growth_host(b.perms.values(), b.taps) if c is not None else None
        p = pay(b, _cost_of(b, h), avoid={str(host.id)}) if host is not None else None
        if p is None or str(host.id) in p.used:
            continue
        # after it: the host's mana still to come, and one {G} more with it
        rest = replace(b, taps={sid: t for sid, t in b.taps.items() if sid not in p.used}, pool=Counter(p.pool) + Counter({"G": 1}))
        costs = [_cost_of(b, x) for x in b.hand if x != h and _cost_of(b, x) and "{X}" not in _cost_of(b, x)]
        costs += [_commander_cost(b, n) for n in (THRASIOS,) if n in b.command]
        if all(pay(rest, k) is not None for k in costs if pay(b, k) is not None):
            return h, c, p, str(host.id)
    return None


def growth_host(perms: Any, taps: dict) -> Any:
    """The untapped land of ours a mana Aura goes on: a basic (Earthcraft), then one that stays; it taps for mana again this turn."""
    lands = [p for p in perms if p.is_land and str(p.id) in taps and not any("sacrifice" in str(r).lower() for r in p.rules or [])]
    return max(lands, key=lambda p: ("Basic" in ((p.card or {}).get("supertypes") or []), not p.is_creature, p.name), default=None)


def _rules(b: Board, name: str) -> str:
    e = (b.catalogue.get(name) if b.catalogue is not None else None) or {}
    return " ".join(str(r) for r in e.get("rules") or []).lower()


def _types(b: Board, name: str) -> set[str]:
    return set(((b.catalogue.get(name) if b.catalogue is not None else None) or {}).get("types") or [])


def discard_land(b: Board) -> str | None:
    """The land a Mox Diamond takes, settled before it is cast: None when none can be spared (it stays in hand: cast, it would go to
    the graveyard), "" when several can (the usual choice). The last land in hand goes when it is no Cradle or Talon Gates and the mana
    casts a piece, a tutor, a mana card or Thrasios this turn that is out of reach without it: the Mox then makes the mana that land
    would have made next turn, one turn sooner. A land that answers from the hand is no spare one once three lands are in play (F-080, tr-r22
    ia-fresh-03 s1 row 95: Otawara, whose channel cost {U} beside three legends, for Marwyn a turn sooner)."""
    from .turn_order import ANSWER_LAND
    lands = sorted(h for h in b.hand if "Land" in _types(b, h))
    mine = sum(p.is_land for p in b.perms.values())
    if b.interactive and mine >= 3 and lands and all(ANSWER_LAND.search(_rules(b, h)) for h in lands):
        return None
    if len(lands) >= 2 or lands and (mine >= 5 or not b.land_drop and mine >= 3):
        return ""
    if not lands or lands[0] in (CRADLE, TALON):
        return None
    known = set(table()[1]) | {pc for ln in table()[0].values() for pc in ln.pieces} | set(REDUCERS)
    costs = [(_cost_of(b, h), False) for h in sorted(b.hand) if (h in known or mana_card(b, h)) and h not in (FINALE, SNAP)
             and "Land" not in _types(b, h)]
    if not b.has(THRASIOS) and b.castable(THRASIOS) is None and THRASIOS in b.command:
        costs.append((_commander_cost(b, THRASIOS), True))
    for cost, legend in costs:
        if cost and "{X}" not in cost and pay(b, cost, legendary=legend) is None and any(
                pay(replace(b, pool=b.pool + Counter({c: 1})), cost, legendary=legend) is not None for c in "WUBRG"):
            return lands[0]
    return None


def untap_body(b: Board) -> tuple[str, dict, "Payment", int] | None:
    """A creature in hand that untaps lands as it enters (Cloud of Faeries) and so gives back at least what it costs: tapped
    for it are the lands it untaps, Gaea's Cradle then counting one more creature. (card, choice, payment, mana gained)."""
    best = None
    for h in sorted(b.hand):
        m = UNTAPS_ON_ENTER.search(_rules(b, h))
        c = b.castable(h) if m else None
        if c is None:
            continue
        lands = {i: p for i, p in b.perms.items() if p.is_land}
        makes = {i: (max((len(t.units) for t in b.taps.get(i, [])), default=0) or _land_makes(p, b.creatures)) + (p.name == CRADLE)
                 for i, p in lands.items()}                              # untapped with this creature in play
        for best_first in (True, False):
            order = tuple(sorted((i for i in b.taps if i in lands), key=lambda i: (-makes[i], i))) if best_first else ()
            p = pay(b, _cost_of(b, h), prefer=order)
            if p is None:
                continue
            again = sorted((makes[i] for i in lands if lands[i].tapped or i in p.used), reverse=True)
            left = sum(p.pool.values()) + sum(max((len(t.units) for t in ts), default=0) + (i in lands and lands[i].name == CRADLE)
                                              for i, ts in b.taps.items() if i not in p.used)
            gain = left + sum(again[:("", "one", "two", "three").index(m.group(1))]) - b.mana_total(creature_ability=True)
            if gain >= 0 and (best is None or gain > best[3]):
                best = (h, c, p, gain)
    return best


def kinnan_gain(b: Board) -> int:
    """What a Kinnan adds each turn: our permanents that are no lands and tap for mana, tapped now or not, and himself where our
    creatures tap for mana."""
    return (b.has(VITALITY) or b.has(RITE)) + sum(1 for i, p in b.perms.items() if not p.is_land and (i in b.taps or any(
        re.match(r"^\{T\}[^:]*: Add", str(r)) for r in p.rules or [])))


def _land_makes(p: Any, creatures: int) -> int:
    """What a tapped land makes once untapped."""
    adds = [str(r).split("Add", 1)[1] for r in p.rules or [] if re.match(r"^\{T\}: Add", str(r))]
    if p.name == CRADLE:
        return creatures
    return max((len(re.findall(r"\{[WUBRGC]\}(?! or|,)", a)) or 1 for a in adds), default=0)


KIND_ORDER = {"land": 0, "cast": 1, "tutor": 2, "body": 3}


def assigned_tutors(d: Distance | None) -> set[tuple[str, str]]:
    """(tutor, slot) pairs of the estimate's assignment (_estimate / _assign: each tutor in hand serves one slot, the
    least total cost), so the step casts a tutor for the slot it was counted against."""
    if d is None:
        return set()
    return {(how.split(" finds ")[0], pc) for pc, (_cost, how) in d.costs.items()
            if isinstance(how, str) and " finds " in how and not how.startswith("in hand")}


def target_line(b: Board, prev: str = "") -> Distance | None:
    """The committed line to develop towards (I-001 / F-119). Lines are ranked by the seat-visible estimate
    (_estimate: pieces in hand, tutors in hand and what they reach, payable now or not, creatures a Cradle loop is
    short of), then the table's priority. The committed line (``prev``, kept across turns) is held unless another
    line is estimated at least SWITCH_MARGIN nearer or the committed one has become impossible. A Cradle line whose
    pieces are all in place but which is short of creatures stays a candidate (its step is a creature).

    Within the margin (tr-r07rp c548): a line all of whose missing pieces a tutor in hand reaches beats one blocked
    on a draw-only piece (fewer draw-only pieces first), for the first commitment as for holding; and when the
    committed line and a nearer-or-equal one have as many draw-only pieces and share one, the table's priority
    decides (fixed, so it cannot flap: witness 3 over oboro 2 when both wait on Gaea's Cradle)."""
    ds = [d for d in distances(b) if d.missing or d.deficit]
    if not ds:
        return None
    best = min(ds, key=lambda d: (d.eta, d.score[1], d.line))
    old = next((d for d in ds if d.line == prev), None)
    ready = [d for d in ds if d.this_turn and not d.impossible]
    if ready and not (old is not None and old.this_turn):
        # tr-r07rp2 seen-single g06: Squirrel Girl by Formidable Speaker with Samut in hand (Shang-Chi's slot) and
        # Enduring Vitality in play was a win this turn, 0.5 nearer than the held witness_snap_cradle (missing Snap,
        # a draw): the margin held witness, Speaker was cast as a side tutor and Samut was discarded to it
        pick = min(ready, key=lambda d: (d.eta, d.score[1], d.line))
        pick.why = (f"switched from {prev} (estimate {old.eta}) to {pick.line} ({pick.eta}): assembled this turn"
                    if old is not None and old is not pick else
                    f"committed (estimate {pick.eta}): assembled this turn" if not prev else
                    "held" if old is pick else f"switched from {prev} to {pick.line} ({pick.eta}): assembled this turn")
        return pick
    near = [d for d in ds if not d.impossible and d.eta < best.eta + SWITCH_MARGIN] or [best]
    fewest = min(len(d.unreachable) for d in near)
    near = [d for d in near if len(d.unreachable) == fewest]
    pick = min(near, key=lambda d: (d.eta, d.score[1], d.line))
    if old is None:
        if pick is not best:
            pick.why = f"committed (estimate {pick.eta}; {best.line} {best.eta} is blocked on a draw: " \
                       f"{', '.join(best.unreachable)})" if not prev else \
                f"switched from {prev} (no longer a candidate) to {pick.line} ({pick.eta}; reachable)"
        else:
            pick.why = f"committed (estimate {pick.eta})" if not prev else \
                f"switched from {prev} (no longer a candidate) to {pick.line} ({pick.eta})"
        return pick
    if old in near:
        rival = min((d for d in near if d is not old and set(d.unreachable) & set(old.unreachable)
                     and d.eta <= old.eta and d.score[1] < old.score[1]),
                    key=lambda d: (d.score[1], d.eta, d.line), default=None)
        if rival is not None and old.unreachable:
            shared = sorted(set(rival.unreachable) & set(old.unreachable))
            rival.why = f"switched from {prev} (estimate {old.eta}) to {rival.line} ({rival.eta}): both wait on " \
                        f"{', '.join(shared)}; table priority"
            return rival
        old.why = "held" if old is best else f"held (estimate {old.eta}; nearest other {best.line} {best.eta})"
        return old
    if not old.impossible and old.eta < best.eta + SWITCH_MARGIN:
        pick.why = f"switched from {prev} (estimate {old.eta}; blocked on a draw: {', '.join(old.unreachable)}) " \
                   f"to {pick.line} ({pick.eta}; reachable)"
        return pick
    pick.why = f"switched from {prev} (estimate {old.eta}" + (", impossible" if old.impossible else "") + \
               f") to {pick.line} ({pick.eta})"
    return pick


def _held_line(b: Board, mem: dict[str, Any], best: Distance | None) -> Distance | None:
    """The line this seat has called for the turn, while it can still be had and no other is assembled this turn; else ``best``."""
    call = mem.get("line_call")
    if call is None or best is None or best.line == call["line"] or best.this_turn or call["turn"] != mem.get("line_turn"):
        return best
    d = next((d for d in distances(b) if d.line == call["line"] and (d.missing or d.deficit) and not d.impossible), None)
    if d is not None:
        d.why = f"called: {d.line} (estimate {d.eta}; nearest by the rule {best.line} {best.eta})"
    return d or best


def called_line(ctx: Any, b: Board, mem: dict[str, Any], best: Distance | None) -> Distance | None:
    """``best`` is the rule's (target_line). Where the line under way and another are both sound, the seat's strategy says which (choice.py), once a turn, and
    the answer for two lines stands until a piece of either has come or gone. Sound: estimated less than SWITCH_MARGIN behind the other; a line that is
    farther and waits on more draws is beaten, and one that the switch betters in nothing is no reason to switch."""
    prev = mem.get("target")
    if choice.policy() == "baseline" or best is None or not prev or not ctx.view.my_turn:
        return best
    mem["line_turn"] = ctx.view.turn
    ds = [d for d in distances(b) if (d.missing or d.deficit) and not d.impossible]
    old = next((d for d in ds if d.line == prev), None)
    if old is None or any(d.this_turn for d in ds):
        return best
    if (mem.get("line_call") or {}).get("turn") == ctx.view.turn:
        return _held_line(b, mem, best)
    waits = len(old.unreachable)
    rivals = [d for d in ds if d is not old and d.eta < old.eta + SWITCH_MARGIN and (d.eta < old.eta or len(d.unreachable) < waits)]
    if best.line != prev:
        rivals = [d for d in rivals if d.line == best.line]
    if not rivals:
        return best
    new = min(rivals, key=lambda d: (d.eta, len(d.unreachable), d.score[1], d.line))
    stays = old.eta < new.eta + SWITCH_MARGIN and (old.eta < new.eta or waits <= len(new.unreachable))
    if not stays:
        return best
    pair, pieces = "|".join(sorted((old.line, new.line))), sorted((d.line, *d.missing) for d in (old, new))
    known = mem.setdefault("line_pairs", {}).get(pair)
    if known is not None and known[1] == pieces:
        line = known[0]
    else:
        said = choice.put(ctx, "line", "stay" if best.line == prev else "switch", lambda: choice.options("line", "stay", "switch"), (pair, pieces),
                          about={"stay": old.line, "switch": new.line})
        line = new.line if said == "switch" else old.line
        mem["line_pairs"][pair] = (line, pieces)
    mem["line_call"] = {"turn": ctx.view.turn, "line": line}
    return _held_line(b, mem, best)


def side_cub(b: Board, target: str) -> bool:
    """A Green Sun's Zenith that serves no line of this turn takes Badgermole Cub, not a piece of the same cost whose line still waits
    for others: from now on each creature that taps for mana makes one more, and its land does at once."""
    cub = "Badgermole Cub"
    return target != cub and cub in b.library and not b.has(cub) and _is_creature(b, target) and _mv(b, target) == _mv(b, cub)


def crop_gives(b: Board, target: str) -> str | None:
    """The land Crop Rotation should give up for ``target``, or None while it is better held: never the only source of a colour the
    hand asks for (round 10 fresh-07 and round 11 fresh-09 gave up Tropical Island for Talon Gates and cast nothing for two turns),
    and not for a Gaea's Cradle that makes less than the land did (a land already tapped costs nothing this turn)."""
    lands = [p for ps in b.bf.values() for p in ps if p.is_land and p.name not in (CRADLE, TALON)]
    asked = {col for h in b.hand if h != CROP for col in re.findall(r"\{([WUBRG])\}", _cost_of(b, h))} | \
        {col for n, cost in ((THRASIOS, "GU"),) if not b.has(n) for col in cost}
    gains = land_colours(b, target) if target != TALON else set()
    best = None
    for p in lands:
        rest = set(gains)
        for q in lands:
            if q is not p:
                rest |= set(land_colours(b, q.name))
        lost = (set(land_colours(b, p.name)) & asked) - rest
        if lost or (target == CRADLE and b.creatures < (1 if p.tapped else 2)):
            continue
        key = (not p.tapped, len(land_colours(b, p.name)), "add" not in " ".join(str(r) for r in p.rules or []).lower(), p.name)
        if best is None or key < best[0]:
            best = (key, str(p.id))
    return best[1] if best else None


def pay_kindly(b: Board, card: str, cost: str, **kw: Any) -> Payment | None:
    """``pay``, choosing among equal payments the one that leaves another card in hand castable (round 10 fresh-05: Shang-Chi took
    Birds of Paradise and Dryad Arbor, and Spellseeker lost its only blue)."""
    known = set(table()[1]) | {pc for ln in table()[0].values() for pc in ln.pieces} | set(REDUCERS)
    others = sorted((h for h in b.hand if h not in (card, FINALE, SNAP) and _cost_of(b, h) and "{X}" not in _cost_of(b, h)
                     and (h in known or mana_card(b, h))), key=lambda h: (h not in known, -_mv(b, h), h))
    for h in others[:4]:
        p = pay(b, cost, keep=(_cost_of(b, h),), **kw)
        if p is not None:
            return p
    return pay(b, cost, **kw)


def land_by_search(b: Board, best: Distance | None) -> tuple[dict[str, Any], Payment, str, str] | None:
    """Few lands in play and none in hand: a tutor at X = 0 for the land that is a creature (F-208, tr-r22 ia-seen-02 s3 rows 36-199: two lands from
    turn 2 to turn 7, a hand of three-drops, and Nature's Rhythm among them). Not Finale of Devastation, the finisher, nor Chord of Calling, which the
    creatures pay for; not a tutor that finds a missing piece of the line with the mana of our next turn."""
    if not b.interactive or (b.locks or {}).get("agent") or sum(1 for p in b.perms.values() if p.is_land) > 3 or \
            any("Land" in _types(b, h) for h in b.hand):
        return None
    lines, tutors = table()
    wanted = [c for pc in (best.missing if best is not None else []) for c in lines[best.line].slot_cards(pc) if c in b.library]
    for card in (GSZ, RHYTHM, INVASION):
        t = tutors.get(card)
        c = b.castable(card) if t is not None and card in b.hand and not noncreature_ok(b, card, 0) else None
        land = next((n for n in sorted(b.library) if {"Land", "Creature"} <= _types(b, n) and tutor_finds(t, n, b.catalogue)), None) if c is not None else None
        spare = mana_per_turn(b) - _sym_mv(t.cost, 0) if t is not None else 0
        if land is None or any(_mv(b, n) <= spare and tutor_finds(t, n, b.catalogue) for n in wanted):
            continue
        p = pay_tutor(b, card, t.cost, 0, x_suspects(b))
        if p is not None:
            return c, p, card, land
    return None


def develop(spec: Any, ctx: Context, mem: dict[str, Any], b: Board, plan: Plan) -> list[Recommendation]:
    """``_develop``, first without the mana of a card in our hand (part ``sources``: a spirit guide): that is a card for one mana, so it develops
    only where nothing else does. A win and a set-up that runs an engine count it from the start."""
    lean = {k: v for k, v in b.taps.items() if k in b.perms} if parts.on("sources") else b.taps
    if len(lean) < len(b.taps):
        before = dict(mem)
        recs = _develop(spec, ctx, mem, replace(b, taps=lean), plan)
        if recs or "kinnan_step" in mem:
            return recs
        mem.clear()
        mem.update(before)
    return _develop(spec, ctx, mem, b, plan)


def _develop(spec: Any, ctx: Context, mem: dict[str, Any], b: Board, plan: Plan) -> list[Recommendation]:
    """The development direction every own main phase (planner, level 5; tr-r06 review: 'no line this turn' on
    nearly every turn): a target line (target_line) and the next step towards it, in this order: the land drop
    (a line piece, else land_choice), rocks that pay for themselves, the line's piece, a tutor for a missing piece
    (X = the piece's mana value), other mana permanents, Rograkh, Thrasios, and a Thrasios draw with mana nothing
    else uses. Recorded in rog_lines (line, missing, next, turns) every time."""
    if not ctx.p("rog_planner", 1):
        return []
    if plan.line:
        return []                   # an engine is already assembled: another one adds nothing (its finisher is missing)
    kick = chatter_kick(b) if ctx.p("rog_chatter_kick", 1) else None
    if kick is not None:
        why = "rog lines: " + kick.text
        _record(ctx, dict(ctx.memory.__dict__.get("rog_record") or {}, develop={"line": "squirrel_vitality_shangchi",
                                                                               "next": "Chatterstorm kick"}))
        act = {"choice": choice_key(kick.choice)}
        if kick.payment is not None and kick.payment.plan:
            act["mana_plan"] = kick.payment.plan
        return [spec.rec(act, 60.0, why, csi_level=5, rog_lines=why)]
    cub = next((p for p in b.perms.values() if _is_cub(p)), None)
    held = cub is not None and NANTUKO in b.hand and not noncreature_ok(b, NANTUKO) and ctx.p("rog_copies", 1)
    c, p = b.castable(NANTUKO) if held else None, pay(b, "{1}{G}") if held else None
    if p is not None and c is None and p.entries and b.land_drop:
        # payable with the Cub's additional {G}, which the engine does not count: it floats, and the bestow is listed
        from .rog_setup import _float_step
        entry = max(p.entries, key=lambda e: max((len(t.units) for t in b.taps.get(e.split(":")[0], [])), default=0))
        f = _float_step(b, entry.split(":")[0], entry, "G", "Springheart Nantuko's bestow")
        mem["step"] = {"kind": "float", "targets": [], "names": [], "x": 0, "colours": ["G"], "ability": f.ability, "card": "", "n": 0}
        mem["active"] = True
        if (ctx.view.turn, entry) not in mem.setdefault("bestow_floats", []):
            mem["bestow_floats"].append((ctx.view.turn, entry))
            return [spec.rec(f.action(), 60.0, "rog lines: " + f.text, csi_level=5, rog_lines=f.text)]
    if p is not None and c is not None:
        # before the land drop: from now on each land is another Badgermole Cub for {1}{G}, or an Insect
        why = "rog lines: Springheart Nantuko bestowed on Badgermole Cub: each land copies it"
        _record(ctx, dict(ctx.memory.__dict__.get("rog_record") or {}, develop={"line": COPIES, "next": "bestow Springheart Nantuko"}))
        return [spec.rec({"choice": choice_key(c), "mana_plan": p.plan, "text": "bestow"}, 60.0, why, csi_level=5, rog_lines=why)]
    if _answers_held(ctx):
        _record(ctx, dict(ctx.memory.__dict__.get("rog_record") or {}, develop="interaction castable: left to the reference"))
        return []
    best = called_line(ctx, b, mem, target_line(b, mem.get("target", "")))
    rec: dict[str, Any] = {}
    if best is not None:
        if mem.get("target") != best.line:
            mem["target_since"] = ctx.view.turn
        mem["target"] = best.line
        best.actions = [a for a in best.actions if a[1] not in mem.get("xfailed", [])]
        if best.deficit and not best.missing:
            # an assembled Cradle loop short of creatures: bodies are the line's step (tr-r07 a374, e90e, c548: the
            # loop netted 0 or less and the planner switched to another line). Not while pieces are missing: then the
            # pieces, their tutors and Thrasios come first, and the reference casts other creatures as it would.
            best.actions += body_actions(b, exclude={a[1] for a in best.actions})
        rec = {"line": best.line, "missing": best.missing, "have": best.have,
               "options": [f"{a[0]}:{a[1]}->{a[2]}" for a in best.actions],
               "turns": max(0, len(best.missing) - (1 if best.actions else 0)),
               "eta": best.eta, "commit": best.why}
        if best.deficit:
            rec["creatures_short"] = best.deficit
        if best.unreachable:
            rec["unreachable"] = best.unreachable

    def done(act: dict[str, Any], why: str, nxt: str, **marks: Any) -> list[Recommendation]:
        _record(ctx, dict(ctx.memory.__dict__.get("rog_record") or {}, develop=dict(rec, next=nxt)))
        why = "rog lines: " + (f"towards {best.line} (missing {', '.join(best.missing)}): " if best else "") + why
        return [spec.rec(act, 60.0, why, csi_level=5, rog_lines=why, **marks)]

    def act_of(c, p) -> dict[str, Any]:
        a: dict[str, Any] = {"choice": choice_key(c)}
        if p is not None and p.plan:
            a["mana_plan"] = p.plan
        return a

    acts = best.actions if best is not None else []
    gives = {a[6]: crop_gives(b, a[6]) for a in acts if a[0] == "tutor" and a[1] == CROP}
    acts = [a for a in acts if not (a[0] == "tutor" and a[1] == CROP and gives[a[6]] is None)]
    # each tutor goes to the slot the estimate assigned it (tr-r08 c11b row 259: Nature's Rhythm, first by name, took
    # Enduring Vitality, which Pia also finds, and Shang-Chi, which only Nature's Rhythm found, stayed missing)
    assigned = assigned_tutors(best)

    def act_key(a):
        second = a[0] == "tutor" and a[6] == TALON and any(o[0] == "tutor" and o[1] == a[1] and o[6] == CRADLE for o in acts)
        return (KIND_ORDER[a[0]], second, a[0] == "tutor" and (a[1], a[2]) not in assigned, a[1] in (GAMBLE, FINALE),
                acts.index(a) if a[0] == "body" else 0, a[1])
    # 1. the land drop: a line piece, else the land the hand needs
    other_land = any(c.get("action") == "land" and str(c.get("name")) not in (CRADLE, TALON) for c in b.choices)
    for a in acts:
        if a[0] == "land" and a[1] not in BLUE_LANDS and not (a[1] == CRADLE and b.creatures == 0 and other_land):
            sooner = casting_land(b, a[1])
            if sooner is not None:
                return done(act_of(sooner[0], None), sooner[1], f"land {sooner[0].get('name')}", land_open=True)
            if a[1] in (CRADLE, TALON):
                mem["tutor"] = None
            return done(act_of(a[3], None), f"play {a[1]}", f"land {a[1]}", land_open=a[1] in COLOURS)       # (a basic for Earthcraft is as good next turn)
    if acts and b.land_drop and sorted(acts, key=act_key)[0][1] == GAMBLE:
        # Gamble is the next tutor: the line's own land in hand goes down first, out of the random discard's reach
        ln = table()[0][best.line]
        for pc in ln.pieces:
            for x in ln.slot_cards(pc):
                c = b.choice(x, "land") if x in b.hand and x not in BLUE_LANDS else None
                if c is not None:
                    return done(act_of(c, None), f"play {x} before Gamble (its random discard could take it)",
                                f"land {x}")
    lc = land_choice(b, want_blue=bool(best and "blue land" in best.missing))
    if lc is not None and lc[0].get("name") in spec.interact.waiting_land(ctx):
        lc = None                                               # an answer to a win that is near: the turn goes on without it
    if lc is not None and not held_for_gamble(b, sorted(acts, key=act_key)):
        lc = casting_land(b, str(lc[0].get("name"))) or lc
        return done(act_of(lc[0], None), lc[1], f"land {lc[0].get('name')}", land_open=str(lc[0].get("name")) != TALON)
    # 2. rocks that pay for themselves this turn, and Rograkh (free)
    c = b.castable(ROGRAKH)
    if c is not None and not b.has(ROGRAKH) and not noncreature_ok(b, ROGRAKH):
        p = pay(b, _commander_cost(b, ROGRAKH), legendary=True)
        if p is not None and not b.tax.get(ROGRAKH):
            return done(act_of(c, p), "cast Rograkh (free: a creature for Gaea's Cradle and Mox Amber)", "cast Rograkh")
    for h in sorted(b.hand):
        if mana_card(b, h) == "free":
            c = b.castable(h)
            if c is not None and LAND_FOR_IT in _rules(b, h):
                land = discard_land(b)
                if land is None:
                    continue
                mem["mox"] = {"turn": ctx.view.turn, "card": h, "land": land}
            p = pay(b, _cost_of(b, h)) if c is not None else None
            if p is not None:
                return done(act_of(c, p), f"cast {h} (mana now, nothing lost this turn)", f"cast {h}")
    aura = growth(b)
    if aura is not None:
        mem["grows"] = aura[3]
        return done(act_of(aura[1], aura[2]), f"cast {aura[0]}: the land it goes on makes its cost again this turn", f"cast {aura[0]}")
    free = untap_body(b)
    if free is not None:
        return done(act_of(free[1], free[2]), f"cast {free[0]}: the lands it untaps make {free[3]} more than it costs", f"cast {free[0]}")
    cub_card = next((h for h in sorted(b.hand) if CUB_TAP.search(" ".join(str(r) for r in ((b.catalogue.get(h) if b.catalogue is not None
                     else None) or {}).get("rules") or []).lower())), None) if NANTUKO in b.hand and cub is None else None
    c = b.castable(cub_card) if cub_card and ctx.p("rog_copies", 1) else None
    p = pay_kindly(b, cub_card, _cost_of(b, cub_card)) if c is not None else None
    if p is not None:
        # with Springheart Nantuko in hand the Cub comes first, before Thrasios: next turn it is enchanted and each land copies it
        return done(act_of(c, p), f"cast {cub_card}: Springheart Nantuko goes on it next", f"cast {cub_card}")
    if plan.kind == "none" and not _answers_held(ctx) and ctx.p("rog_kinnan", 1):
        from . import rog_setup
        from .specialist import _commander_cost as cost_of
        kin = rog_setup.kinnan(ctx, b, mem, sorted(b.library), (ROGRAKH, THRASIOS), cost_of)
        if kin is not None:
            mem["kinnan_step"] = kin            # played as a set-up step: its copy and its payment are answered as planned
            return []
    # 3. the line's piece, then a tutor for a missing piece
    if acts:
        order = sorted(acts, key=act_key)
        a = order[0]
        if a[1] == GAMBLE:
            # Gamble discards at random: the line pieces in hand that can be deployed (lands, permanents) go first,
            # with Gamble's {R} and the fetched piece still payable (tr-r04 0a8b lost Talon Gates, b5cf lost Samut).
            ln = table()[0][best.line]
            own = {x for pc in ln.pieces for x in ln.slot_cards(pc) if x not in BLUE_LANDS}
            held = [h for h in at_risk(b) if h != GAMBLE]
            # the line's own land first (tr-r06 4705 row 42: City of Brass took the land drop 'first', Talon Gates
            # stayed in hand); a generic land is not worth the land drop while the line's land waits
            held.sort(key=lambda h: h not in own)
            if any(h in own and h in b.hand and "Land" in (((b.catalogue.get(h) if b.catalogue is not None else None)
                                                            or {}).get("types") or []) for h in held):
                held = [h for h in held if h not in BLUE_LANDS]
            first = deploy_first(b, held, after=_cost_of(b, a[6]) if len(a) > 6 else "")
            lands = [h for h in held if h in own and "Land" in (((b.catalogue.get(h) if b.catalogue is not None
                                                                 else None) or {}).get("types") or [])]
            if first is None and lands and not b.land_drop:
                rec["gamble_held"] = f"{', '.join(lands)} in hand and the land drop is used: Gamble's random " \
                                     "discard could take it"
                order = [o for o in order if o[1] != GAMBLE]
                a = order[0] if order else None
            elif first is not None:
                _, card2, c2, p2 = first
                return done(act_of(c2, p2), f"{card2} first, so Gamble's random discard cannot take it",
                            f"cast {card2}")
        if a is not None:
            kind, card, piece, c, p = a[0], a[1], a[2], a[3], a[4]
            if kind == "tutor":
                target = a[6]
                mem["tutor"] = {"by": card, "want": [target] + [x for x in table()[0][best.line].slot_cards(piece)
                                                                 if x != target], "line": best.line, "turn": ctx.view.turn,
                                "give": gives.get(target) if card == CROP else None}
                if card in X_TUTORS:
                    mem["xcast"] = {"card": card, "x": a[5], "target": target, "tries": 1, "turn": ctx.view.turn,
                                    "plan": p.plan if p else "", "min_x": a[5]}
                return done(act_of(c, p), f"{card} for {target}" + (f" (X={a[5]})" if card in X_TUTORS else ""),
                            f"tutor {card} -> {target}")
            if card in (CRADLE, TALON):
                mem["tutor"] = None
            if kind == "body":
                return done(act_of(c, p), f"cast {card} (a creature for Gaea's Cradle: {best.deficit} short of a "
                                          "net-positive iteration)", f"body {card}")
            return done(act_of(c, pay_kindly(b, card, _cost_of(b, card)) or p), f"cast {card}", f"cast {card}")
    # 3b. nothing payable for the committed line, but Candelabra / Magus untapping Gaea's Cradle (N - 1 more) pays its
    # next piece or tutor: the untap first, the cast on the next decision (primer gap 4.3)
    if best is not None and not acts and untappers(b):
        b2 = replace(b, pool=b.pool + Counter({"G": max(0, b.creatures - 1)}))
        d2 = next((d for d in distances(b2, offered=False) if d.line == best.line), None)
        u = untap_step(b) if d2 is not None and d2.actions else None
        if u is not None:
            mem["untap"] = {"turn": ctx.view.turn, "target": u.targets[0], "card": str(u.choice.get("name") or ""),
                            "done": False}
            return done(act_of(u.choice, u.payment), f"{u.text}: pays {d2.actions[0][1]} next",
                        f"untap Gaea's Cradle for {d2.actions[0][1]}")
    # 4. other mana permanents (the line still needs mana: its pieces and tutors cost more than we make)
    for kind in ("rock", "dork"):
        for h in sorted(b.hand):
            if mana_card(b, h) == kind:
                c = b.castable(h)
                p = pay_kindly(b, h, _cost_of(b, h)) if c is not None else None
                if p is not None:
                    return done(act_of(c, p), f"cast {h} (mana for the line)", f"cast {h}")
    # 4b. nothing to do for the committed line this turn: a tutor in hand for the next line's piece (it does not
    # reach the committed line, or it would be among the line's actions), so the turn's mana is not left to
    # off-line casts (tr-r07 e9ea RogThras1 R3-R4: Chord of Calling held for two turns). The commitment stays.
    if best is not None and not acts:
        for d2 in sorted((x for x in distances(b) if x.line != best.line and x.missing), key=lambda x: x.score):
            side = [a for a in sorted(d2.actions, key=lambda a: a[0] == "tutor" and a[6] == TALON) if a[0] == "tutor" and a[1] not in (FINALE, GAMBLE)
                    and not (a[1] == CROP and crop_gives(b, a[6]) is None)
                    and a[1] not in mem.get("xfailed", [])]
            if side:
                a = side[0]
                kind, card, piece, c, p, target = a[0], a[1], a[2], a[3], a[4], a[6]
                if card == GSZ and side_cub(b, target):
                    target, a = "Badgermole Cub", a[:6] + ("Badgermole Cub",)
                mem["tutor"] = {"by": card, "want": [target] + [x for x in table()[0][d2.line].slot_cards(piece)
                                                                 if x != target], "line": d2.line, "turn": ctx.view.turn}
                if card in X_TUTORS:
                    mem["xcast"] = {"card": card, "x": a[5], "target": target, "tries": 1, "turn": ctx.view.turn,
                                    "plan": p.plan if p else "", "min_x": a[5]}
                rec["side"] = d2.line
                return done(act_of(c, p), f"nothing castable for {best.line} this turn: {card} for {target} "
                                          f"({d2.line})" + (f" (X={a[5]})" if card in X_TUTORS else ""),
                            f"side tutor {card} -> {target}")
    zero = land_by_search(b, best)
    if zero is not None:
        c, p, card, land = zero
        mem["tutor"] = {"by": card, "want": [land], "line": "mana", "turn": ctx.view.turn}
        mem["xcast"] = {"card": card, "x": 0, "target": land, "tries": 1, "turn": ctx.view.turn, "plan": p.plan, "min_x": 0}
        return done(act_of(c, p), f"{card} for {land} (X=0): few lands in play and none in hand", f"tutor {card} -> {land}")
    # 4c. creatures that make mana: before Thrasios, who they then help to pay for; with him out where those awake pay it back this turn (tr-r23 gf-fresh-20
    # rows 61 to 68: Enduring Vitality stayed in hand beside four of them, and one dig was all the turn had)
    awake = sum(bool(q.is_creature and not q.tapped and (b.ability_haste or not q.summoning_sick or q.has("haste"))) for q in b.perms.values())
    if b.creatures >= 2:
        for h in sorted(b.hand):
            c = b.castable(h) if CREATURE_MANA.search(_rules(b, h)) and (not b.has(THRASIOS) or awake >= _mv(b, h)) and not b.has(h) else None
            p = pay_kindly(b, h, _cost_of(b, h)) if c is not None else None
            if p is not None:
                return done(act_of(c, p), f"cast {h} (our {b.creatures} creatures make mana)", f"cast {h}")
    # what adds a mana to every nonland tap costs nothing where two such taps are left after it: before Thrasios and his draws (tr-r23 gf-fresh-22 s3 rows 36 and
    # 52: Kinnan beside Cryptolith Rite and three creatures came last, after four mana for a draw)
    for h in sorted(b.hand):
        c = b.castable(h) if KINNAN_TAP.search(_rules(b, h)) and not b.has(h) and not (b.locks or {}).get("creatures_off") else None
        others = sorted(k for k in b.taps if k in b.perms and not b.perms[k].is_land) if c is not None else []
        if c is None or len(others) < _mv(b, h):
            continue
        ways = (pay(b, _cost_of(b, h), legendary=True, avoid=set(others) - {k}) for k in ("", *others))     # the lands first, or one of those taps beside them
        p = next((p for p in ways if p is not None and sum(k not in p.used for k in others) >= _mv(b, h)), None)
        if p is not None:
            return done(act_of(c, p), f"cast {h}: the taps left this turn give its mana back", f"cast {h}")
    # 5. Thrasios onto the battlefield, then a Thrasios draw with mana no other spell of ours uses
    c = b.castable(THRASIOS)
    if c is not None and not b.has(THRASIOS) and not (b.locks or {}).get("creatures_off"):
        p = pay(b, _commander_cost(b, THRASIOS), legendary=True)
        if p is None:
            p = filter_pay(ctx, b, _commander_cost(b, THRASIOS), legendary=True)
        if p is not None:
            return done(act_of(c, p), "cast Thrasios (the outlet that digs for the missing pieces)", "cast Thrasios")
    c = b.choice(THRASIOS, "activate")
    others = [x for x in b.choices if str(x.get("name")) not in (THRASIOS, ROGRAKH) and (
        x.get("action") in ("cast", "land") or any("search" in str(a).lower() for a in x.get("playable_abilities") or []))]
    if best is not None and best.missing and (len(best.unreachable) == len(best.missing) or not acts) \
            and ctx.p("rog_dig_first", 1):
        # nothing payable advances the committed line (every missing piece a draw, or its tutor not payable now): the
        # dig comes before casts that serve no line (tr-r07 75b8; tr-r08 F-119 c11b T5, ecdf T4, 6068 T6-T9: Samut,
        # Rhystic Study, Ragavan, Flesh Duplicate and a Wan Shi Tong that never resolved took the mana and the turn
        # ended with no dig or one). Still first: lands, mana permanents, line pieces, tutors and Oboro's cost
        # reducers; a Cradle line's creature only while the loop is short of creatures and it is cheap (mana value
        # 2 or less): a dearer body waits until the missing piece is found.
        lines_ = table()[0]
        keep = {x for ln in lines_.values() for pc in ln.pieces for x in ln.slot_cards(pc)} | set(table()[1])

        draw = c is not None and pay(b, draw_ability(b), creature_ability=True, by=THRASIOS) is not None

        def useful(x):
            n = str(x.get("name"))
            if draw and not b.gy and x.get("action") == "cast" and RETURNS.search(_rules(b, n)):
                return False        # nothing to return yet: the draw first (tr-r16 gf-seen-03 row 29: Eternal Witness as a bare 2/1)
            if draw and not acts and n in X_TUTORS and n != FINALE:
                return False        # no X we can pay finds anything a line asks for (same row: Chord of Calling at X=1 held the draw back)
            e = (b.catalogue.get(n) if b.catalogue is not None else None) or {}
            # lasting mana only: Elvish Spirit Guide's 'Exile ... from your hand: Add {G}' is one-shot (c11b T5); a
            # land's own mana ability is not ramp when the offer is its channel (Boseiju, e91e RogThras2 row 251)
            ramp = "Land" not in (e.get("types") or []) and any(
                re.search(r"\badds? (an additional |one additional )?(\{|mana)", str(r), re.I)
                and "from your hand" not in str(r).lower() for r in e.get("rules") or [])
            # a card that searches the library is a tutor the line table may not list (Vibrance's land search found
            # Talon Gates in tr-r08 8de6, RogThras's one goldfish win; the c66d467 replay dug instead and lost it)
            search = any("search your library" in str(r).lower() for r in e.get("rules") or [])
            return x.get("action") == "land" or n in keep or bool(mana_card(b, n)) or n in REDUCERS or ramp or search or (
                best.line in CRADLE_LINES and best.deficit > 0 and _is_creature(b, n) and _mv(b, n) <= 2)
        stray = [x for x in others if not useful(x) and x.get("action") == "cast"]
        others = [x for x in others if useful(x)]
        if others and stray and c is not None:
            # the reference would choose among both (tr-r08fix c11b replay T6: Rhystic Study before Wild Growth and
            # the dig): the planner casts the development permanent itself (a land, mana, a cost reducer or the cheap
            # body), so the rest of the turn's mana stays for the digs
            for x in others:
                n = str(x.get("name"))
                if n in (FINALE, SNAP, GAMBLE, CHATTERSTORM) or x.get("action") not in ("cast", "land"):
                    continue
                if x.get("action") == "land":
                    return done(act_of(x, None), f"play {n} (development before the digs)", f"land {n}")
                px = pay(b, _cost_of(b, n)) if not noncreature_ok(b, n) else None
                if px is not None:
                    # no explicit plan: the usual payment and its prompts (tr-r08 8de6 paid Vibrance by its alternative
                    # cost; an explicit full-cost plan took the mana of one dig and the win moved from T5 to T7)
                    return done(act_of(x, None), f"cast {n} (development before the digs; not {stray[0].get('name')})",
                                f"cast {n}")
    # Oboro's untap pays for a draw the engine does not list yet, too (tr-r17 ia-fresh-06 row 147: two mana left, {4} a draw, Cradle for six)
    # with every piece in play or in hand and too few creatures, a draw is still what is missing (tr-r18 ia-seen-06 row 133: Oboro,
    # Talon Gates and Cradle for five, one creature short; one draw of the five that the untaps paid for was taken)
    short = best is not None and bool(best.missing or best.deficit > 0)
    ob = oboro_step(b, best.line) if short and b.has(THRASIOS) and ctx.p("rog_dig_first", 1) else None
    if (c is not None or ob is not None) and best is not None and best.missing:
        shot = shot_piece(b, best.line)
        if shot:
            _record(ctx, dict(ctx.memory.__dict__.get("rog_record") or {}, develop=dict(rec, next=f"no draw: it costs us {shot}")))
            return []
    if (c is not None or ob is not None) and others:
        # a card held for its own moment does not hold the draws back: Finale (the finisher), Snap (the loop's),
        # Chatterstorm (the storm count) and, in goldfish, interaction that is never cast (round 10 fresh-04 T4-T6:
        # Finale in hand, nine mana and Thrasios at {2} a draw, and three turns passed without one)
        held = {SNAP, CHATTERSTORM} | ({FINALE} if ctx.p("rog_finale_veto", 1) else set())
        from .goldfish import interaction_cards
        held |= {n for n in interaction_cards() if ctx.p("csi_goldfish", 0) or not {"Creature", "Artifact", "Enchantment"} & set(
            ((b.catalogue.get(n) if b.catalogue is not None else None) or {}).get("types") or [])}      # Collector Ouphe is a body, too
        others = [x for x in others if str(x.get("name")) not in held or x.get("action") == "land"]
    if (c is not None or ob is not None) and not others:
        u = untap_step(b) if short and b.creatures >= 3 and ctx.p("rog_dig_first", 1) else None
        if u is None and short and b.has(THRASIOS) and ctx.p("rog_dig_first", 1):
            t = land_untap_step(b)
            u = t if t is not None and b.mana_total(creature_ability=True) + t.x >= int(draw_ability(b)[1]) else None
        if u is not None:
            # the digs take the turn's mana: Candelabra / Magus untaps Gaea's Cradle first (N - 1 more for them;
            # tr-r08 e91e RogThras2 T6: Candelabra and Cradle with five creatures, one dig and the untap unused)
            if u.kind == "float":
                mem["step"] = {"kind": "float", "targets": [], "names": [], "x": 0, "colours": [], "ability": "", "card": "", "n": 0}
                return done(u.action(), f"{u.text}: more mana for Thrasios draws", "untap for digs")
            mem["untap"] = {"turn": ctx.view.turn, "target": u.targets[0], "card": str(u.choice.get("name") or ""),
                            "done": False}
            return done(act_of(u.choice, u.payment), f"{u.text}: more mana for Thrasios draws", "untap for digs")
        # the target line's reserve kept where possible (M1 replay of tr-r08fix-int g03-29e9 row 189: the shared
        # payer's narrow-first order tapped Island, the Witness loop's only blue land, with Snap cast seven rows later)
        p = None if c is None else draw_payment(ctx, b, best.line if best is not None else "")
        if p is None and c is not None and best is not None and best.deficit > 0:
            # short of creatures, the loop does not run this turn whatever is drawn: its blue land pays too (tr-r16 gf-seen-03 row 29)
            p = pay(b, draw_ability(b), creature_ability=True, by=THRASIOS)
        # Oboro's untap when no draw is payable without it; before the draw only when the draw would leave too little for it, and it
        # makes one draw more
        if ob is not None and (p is None or (b.mana_total(creature_ability=True) + ob.x) // int(draw_ability(b)[1]) > b.mana_total(
                creature_ability=True) // int(draw_ability(b)[1]) and oboro_step(replace(b, pool=p.pool, taps={
                    s: t for s, t in b.taps.items() if s not in p.used}), best.line) is None):
            mem["untap"] = {"turn": ctx.view.turn, "target": ob.targets[0], "back": ob.targets[1], "cost": True, "card": OBORO, "done": False}
            return done(act_of(ob.choice, ob.payment), f"{ob.text}: more mana for Thrasios draws", "untap for digs")
        if p is not None:
            return done(act_of(c, p), "Thrasios: dig for the missing pieces with spare mana", "Thrasios draw")
        own = own_float(b, THRASIOS, draw_ability(b)) if c is not None else None
        if own is not None and mem.get("own_float") != ctx.view.turn:
            # his own mana, which the bridge does not tap for his ability, is the last of it (tr-r17 ia-seen-03 row 143); asked once a turn
            mem["own_float"] = ctx.view.turn
            mem["step"] = {"kind": "float", "targets": [], "names": [], "x": 0, "colours": own.payment.colours, "ability": own.ability, "card": "",
                           "n": 0}
            return done(own.action(), "Thrasios's own mana first: it pays for his draw", "Thrasios draw")
    _record(ctx, dict(ctx.memory.__dict__.get("rog_record") or {}, develop=dict(rec, next="nothing in hand advances a line")))
    return []


def held_for_gamble(b: Board, acts: list[tuple]) -> bool:
    """Whether the land drop waits until Gamble has resolved: what this turn casts before it and Gamble itself are paid without the land,
    which is then one more card for the random discard to take instead of what was searched for (tr-r17 ia-fresh-06 row 84: Windswept
    Heath went first, and Talon Gates was lost at one in two instead of one in three). The land comes down after it."""
    if GAMBLE not in b.hand or not any(a[0] == "tutor" and a[1] == GAMBLE for a in acts):
        return False
    q, spent = b, set()
    for a in acts:
        if a[1] == GAMBLE or a[1] in spent or a[0] not in ("cast", "tutor"):
            continue
        spent.add(a[1])
        tutor = a[0] == "tutor"
        p = pay(q, table()[1][a[1]].cost if tutor else _cost_of(b, a[1]), x=(a[5] or 0) if tutor else 0)
        if p is None:
            return False
        q = replace(q, pool=Counter(p.pool), taps={s: t for s, t in q.taps.items() if s not in p.used})
    return pay(q, _cost_of(b, GAMBLE)) is not None


def search_pick(b: Board, names: dict[str, Any], mem: dict[str, Any]):
    """A search's pick (I-001 / F-119): the offered line piece or tutor after which the nearest line is nearest by
    the planner's estimate (_estimate, with the committed line's SWITCH_MARGIN), so a search follows the commitment
    unless the card it can take makes another line clearly nearer; ties and no improvement: _search_pick_slots."""
    ds = distances(b)
    if not any(d.missing or d.deficit for d in ds):
        return None
    lands = land_search(b, names, ds)
    if lands is not None:
        return lands
    lines, tutors = table()
    prev = mem.get("target", "")
    now = _held_line(b, mem, target_line(b, prev))              # the line the planner develops on this board (its tie rules applied)
    prev = now.line if now is not None else prev
    useful = {c for ln in lines.values() if ln.kind == "engine" and ln.steps for pc in ln.pieces
              for c in ln.slot_cards(pc)} | set(tutors)

    def value(bb):
        # the line target_line would develop afterwards: fewer draw-only pieces first, then its estimate (the
        # committed line with SWITCH_MARGIN's bonus); tr-r07rp c548: Formidable Speaker follows the same choice
        t = target_line(bb, prev)
        if t is None:
            return (0, -SWITCH_MARGIN)
        return (len(t.unreachable), t.eta - (SWITCH_MARGIN if t.line == prev else 0.0))

    base = value(b)
    scored = {}
    for card in names:
        if card in b.library and card in useful:
            b2 = replace(b, hand={**b.hand, card: ""}, library=set(b.library) - {card})
            scored[card] = value(b2)
    slots = _search_pick_slots(b, names, {**mem, "target": prev})
    if not scored or not min(scored.values()) < (base[0], base[1] - 1e-9):
        return slots
    top = min(scored.values())
    best = [c for c in scored if scored[c][0] == top[0] and abs(scored[c][1] - top[1]) < 1e-9]
    if slots is not None and slots[0] in best:
        return slots
    card = sorted(best, key=lambda c: (c == GAMBLE, c == FINALE, c))[0]
    b2 = replace(b, hand={**b.hand, card: ""}, library=set(b.library) - {card})
    d2 = target_line(b2, prev)
    d = next(x for x in ds if x.line == d2.line)
    return card, f"{d.line} (estimate {d.eta} -> {d2.eta}): find {card}", d


def land_search(b: Board, names: Any, ds: list):
    """What a search takes towards Gaea's Cradle while we have none, or None. One that finds any land takes the Cradle before Talon
    Gates and before a basic: it makes mana from now on and serves two lines. One that finds a card (Spellseeker) takes the land search
    itself when three creatures wait that nothing taps for mana yet (with Enduring Vitality out the mana is there, and a piece wins
    sooner): Crop Rotation while a land can be given up for it, else Sylvan Scrying.
    (card, why, Distance)"""
    if CRADLE not in b.library or b.has(CRADLE) or CRADLE in b.hand:
        return None
    d = next((x for x in ds if CRADLE in x.missing), None)
    if d is None:
        return None
    if CRADLE in names:
        if any("Land" not in _types(b, n) for n in names if n in b.library):
            return None                     # any card at all (Gamble): the estimate decides
        if EARTHCRAFT in b.bf and "Forest" in names and earth_basic(b) is None:
            return None                     # Earthcraft waits for its basic: the estimate decides
        return CRADLE, f"{d.line}: find Gaea's Cradle (mana for each of our creatures)", d
    held = {n for n, t in table()[1].items() if n in b.hand and n not in (GAMBLE, FINALE) and tutor_finds(t, CRADLE, b.catalogue)}
    if b.creatures < 3 or held or b.has(VITALITY) or b.has(RITE) or b.has(EARTHCRAFT):
        return None
    for card in (CROP, SCRYING):
        if card in names and card in b.library and (card != CROP or crop_gives(b, CRADLE)):
            return card, f"{d.line}: find {card} for Gaea's Cradle ({b.creatures} creatures tap for it)", d
    return None


def _search_pick_slots(b: Board, names: dict[str, Any], mem: dict[str, Any]):
    """A search's pick for the target line (tr-r06 1704, 65ff, c30d: Spellseeker took Snap while the line's other
    missing piece had no tutor in hand and a tutor that finds it was offered): a missing piece no tutor in hand
    reaches first (the piece itself, else a tutor that finds it), then the piece, then a tutor. (card, why, Distance)
    or None."""
    ds = [d for d in distances(b) if d.missing]
    if not ds:
        return None
    d = next((x for x in ds if x.line == mem.get("target")), None) or min(ds, key=lambda x: x.score)
    lines, tutors = table()
    line = lines[d.line]
    slot = {c: pc for pc in d.missing for c in line.slot_cards(pc)}
    finds = lambda t: {slot[c] for c in slot if c in b.library and tutor_finds(tutors[t], c, b.catalogue)}  # noqa: E731
    reach = set()
    for t in tutors:
        if t in b.hand:
            reach |= finds(t)
    direct = [c for c in names if c in slot and c in b.library]
    # lands equal for the slot: untapped and free first, a shockland after (tr-r07acc gf-seen-single g03 row 9:
    # Breeding Pool fetched over Tropical Island by name)
    from .model import land_cost_rank
    direct.sort(key=lambda c: land_cost_rank(c, b.catalogue) if "Land" in ((b.catalogue or {}).get(c) or {})
                .get("types", []) else 0)
    # any land of the role fills a colour slot, so it is chosen for the colours the hand still lacks (five round 10
    # seats fetched a basic Island for the 'blue land' over Tropical Island and Breeding Pool, and three then held
    # green cards for turns)
    ranked = iter(by_colours(b, [c for c in direct if slot[c] == "blue land"]))
    direct = [next(ranked) if slot[c] == "blue land" else c for c in direct]
    tut = [t for t in names if t in tutors and t in b.library and finds(t)
           and (t != FINALE or len(d.missing) == 1)]
    tut.sort(key=lambda t: (t == GAMBLE, t == FINALE, t))
    if CRADLE in direct and TALON in direct:            # either fits: the one that makes mana and serves two lines
        direct.sort(key=lambda c: c == TALON)
    for c in direct:
        if slot[c] not in reach:
            return c, f"{d.line} is missing {slot[c]} and no tutor in hand finds it: find {c}", d
    for t in tut:
        open_ = finds(t) - reach - {slot[c] for c in direct}
        if open_:
            return t, f"{d.line} is missing {', '.join(sorted(open_))}: find {t} (a tutor for it)", d
    if direct:
        return direct[0], f"{d.line} is missing {slot[direct[0]]}: find {direct[0]}", d
    if tut:
        return tut[0], f"{d.line} is missing {', '.join(sorted(finds(tut[0])))}: find {tut[0]}", d
    return None


SEARCH = re.compile(r"^select (a|an|up to one) [a-z ,'-]*card")
NOT_SEARCH = ("graveyard", "discard", "sacrifice", "bottom", "exile", "reveal", "hand", "to put on top")


def discard_keep(spec: Any, ctx: Context) -> list[Recommendation]:
    """A discard we choose (cleanup's hand size, a discard cost): never a line piece, a tutor or a finisher (Finale,
    Samut, Chatterstorm) while another card can go (F-074: tr-r08 e91e RogThras1 row 189 and RogThras2 row 194
    discarded Chatterstorm at cleanup as 'the least useful'). Goldfish: an interaction card first (it is never
    cast), then a non-land, the dearest first; interactive: the kept cards are vetoed and the reference chooses
    among the rest."""
    msg = (ctx.req.message or "").lower()
    if not ctx.p("rog_discard_keep", 1) or ctx.kind != "target" or "discard" not in msg or not ctx.choices:
        return []
    hand = {h.name for h in ctx.view.hand}
    names = [str(c.get("name") or "") for c in ctx.choices]
    if not names or any(n not in hand for n in names):
        return []
    lines, tutors = table()
    keep = {c for ln in lines.values() for pc in ln.pieces for c in ln.slot_cards(pc)} | set(tutors) | \
        {FINALE, SAMUT, CHATTERSTORM}
    top = next(iter(ctx.view.stack or []), {})
    if not ctx.p("csi_goldfish", 0) and SPEAKER in str(top.get("ability_text")):
        # Formidable Speaker's own discard with no plan for it (F-274: the plan before it had been another one): in the order of the set-up
        from .rog_setup import given
        card = given(SimpleNamespace(goldfish=False, card=lambda n: ctx.catalogue.get(n) or {}, hand=[h.name for h in ctx.view.hand], bf=ctx.view.me.battlefield),
                     [n for n in names if n not in keep] or names, True)
        c = next((c for c in ctx.choices if str(c.get("name") or "") == card), None)
        if c is not None:
            return [spec.rec({"choice": choice_key(c)}, 60.0, f"rog lines: {card} is missed least by the lines", csi_level=5)]
    spare = [c for c in ctx.choices if str(c.get("name") or "") not in keep]
    kept = [c for c in ctx.choices if str(c.get("name") or "") in keep]
    if not spare or not kept:
        return []
    out = [spec.rec({"choice": choice_key(c)}, -1000.0, f"rog lines: {c.get('name')} is kept (a line piece, tutor or "
                    "finisher)", csi_level=2) for c in kept]
    if ctx.p("csi_goldfish", 0):
        from .goldfish import interaction_cards
        inter = interaction_cards()

        def order(c):
            n = str(c.get("name") or "")
            e = (ctx.catalogue.get(n) if ctx.catalogue is not None else None) or {}
            return (n not in inter, "Land" in (e.get("types") or []), -int(e.get("mana_value") or 0), n)
        pick = min(spare, key=order)
        why = f"rog lines: discard {pick.get('name')} (kept: {', '.join(str(c.get('name')) for c in kept)})"
        out.append(spec.rec({"choice": choice_key(pick)}, 60.0, why, csi_level=5, rog_lines=why))
    return out


def tap_cost_target(spec: Any, ctx: Context, left: int) -> list[Recommendation]:
    """'Select an untapped creature you control' (the tap cost of Springleaf Drum and the like) with Squirrel Girl on
    the battlefield: the creature that matters least, never Squirrel Girl, Samut, a commander or another piece of the
    army's engine (tr-r07 e90e row 349 tapped Squirrel Girl for Thrasios's mana, so the second activation was lost)."""
    msg = (ctx.req.message or "").lower()
    if ctx.kind != "target" or "untapped creature you control" not in msg or not ctx.view.my_turn:
        return []
    keep = {GIRL, SAMUT, SHANGCHI, VITALITY, THRASIOS, ROGRAKH}
    cands = []
    for c in ctx.choices:
        p = ctx.view.perms_by_id.get(str(choice_key(c)))
        if p is None or not p.is_creature or p.tapped or str(c.get("controller") or ""):
            continue
        cands.append((p.name in keep, not p.summoning_sick or p.has("haste"), max(0, int(p.power or 0)), p.name, c))
    if not cands or not any(p.name == GIRL for p in ctx.view.me.battlefield):
        return []
    cands.sort(key=lambda t: t[:4])
    best = cands[0]
    if best[0]:
        return []
    return [spec.rec({"choice": choice_key(best[4])}, SCORE,
                     f"rog lines: tap {best[3]} for the cost, not Squirrel Girl or the army's pieces", csi_level=3)]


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
    pick = search_pick(b, names, mem)
    if pick is not None:
        card, why, d = pick
        if (land := colour_first(b, names, card)) != card:
            card, why = land, f"{land} makes a colour our hand waits for; {card} waits" + (" for Earthcraft" if card in COLOURS else "")
        _record(ctx, {"develop": {"line": d.line, "missing": d.missing, "find": card}})
        return [spec.rec({"choice": choice_key(names[card])}, SCORE, f"rog lines: {why}", csi_level=3, land_open=open_land(b, card))]
    for d in distances(b):
        line = table()[0][d.line]
        for pc in d.missing:
            cards = line.slot_cards(pc)
            for card in by_colours(b, cards) if pc == "blue land" else cards:
                if card in names and card in b.library:
                    land = colour_first(b, names, card)
                    why = f"{d.line} is missing {pc}: find {card}" if land == card else f"{land} makes a colour our hand waits for; {card} waits" + (" for Earthcraft" if card in COLOURS else "")
                    _record(ctx, {"develop": {"line": d.line, "missing": d.missing, "find": land}})
                    return [spec.rec({"choice": choice_key(names[land])}, SCORE, f"rog lines: {why}", csi_level=3, land_open=open_land(b, land))]
    return []


__all__ = ["table", "Line", "Tutor", "tutor_finds", "Board", "read_board", "pay", "engines", "simulate", "Plan",
           "next_step", "engine_step", "distances", "develop", "evaluate", "piece_target", "Step", "guard_x_cast", "safe_x"]
