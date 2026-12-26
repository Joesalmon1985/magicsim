"""One resource model and one payer for every CSI deck (architecture migration step M1, docs/cedh/architecture/AUDIT.md).

Before M1 about sixteen places (AUDIT.md 2.1) each read the board into their own structure and paid costs with their
own matcher, and each fixed the same facts separately (Chrome Mox's imprint, spell-only mana, the permanent being
paid for, Collector Ouphe, summoning sickness, pain). This module is the shared contract:

``Source``
    One mana ability of one permanent (alternatives of a permanent share its ``group``): the plan entry the bridge
    takes (``id`` or ``id:index``, the index among the permanent's ``{T}: Add`` lines, competitive.mana._taps's
    order), the units one activation makes (a unit is the frozenset of colours that mana may be: ``{'G'}``,
    ``{'C'}``, WUBRG), the mana it costs to activate (filters: Simic Signet's {1}, Talon Gates' {1}, Selvala's {G}),
    the life it costs, whether it is sacrificed, what its mana may be spent on, whether the engine asks for its colour,
    and Kinnan's extra mana.

``read(ctx, ...)``
    The sources of our untapped permanents with the facts each consumer used to re-derive: Chrome Mox by its imprinted
    card's colours, Mox Amber by our legends' colours, Mox Opal's metalcraft, Gemstone Caverns without a luck counter
    ({C}), Bloom Tender by the colours among our permanents, Exotic Orchard by the opponents' lands, Gaea's Cradle per
    creature, Selvala's X, Collector Ouphe (no artifact mana), summoning sickness unless haste or a "as though it had
    haste" permanent (Samut, Shang-Chi, Tyvar), "can't use activated abilities", creatures tapped by Enduring Vitality
    or Cryptolith Rite (their granted line), Treasures and Lotus Petal (sacrificed), City of Brass / Mana Confluence /
    Mount Doom / Ancient Tomb / Talismans (life), and Kinnan's extra mana for a nonland source (of the type it made).

``pay(cost, sources, pool, keep=[later costs], exclude=...) -> Payment | None``
    An exact payment: coloured pips matched to units (bipartite, backtracking), generic from what is left, so that
    every later cost in ``keep`` stays payable, in order, from what remains. Never a source in ``exclude`` (the
    permanent being activated), never spell-only mana for an ability, legendary-only mana only for a legendary spell.
    Unbounded supplies are three distinct types (brief s.3): unbounded {G} pays only green pips and generic,
    unbounded {C} only generic and {C}, unbounded FLEX anything. The payment reports which it drew on.

``pay_units(units, pips, generic)``
    The same exact matching on plain units (sisay_dev's units, the keep rule's units, optional payments).
"""

from __future__ import annotations

import itertools
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from functools import lru_cache
from itertools import product
from typing import Any, Callable, Iterable

from . import capability as K, parts, spelltax, work

WUBRG = "WUBRG"
ANY = frozenset(WUBRG)
COLOURLESS = frozenset("C")
GENERIC = frozenset("*")            # pays generic only (an extra of unknown colour)
POOL_WORDS = {"W": "WHITE", "U": "BLUE", "B": "BLACK", "R": "RED", "G": "GREEN", "C": "COLORLESS"}
WORD_COLOUR = {v: k for k, v in POOL_WORDS.items()}
HASTE_FOR_ABILITIES = {"Samut, Hazoret's Champion", "Shang-Chi, Master of Kung Fu", "Tyvar, Jubilant Brawler"}
OUPHE = "Collector Ouphe"
CRADLE = "Gaea's Cradle"
UNBOUNDED = ("G", "C", "FLEX")      # the three unbounded mana types, never interchangeable
NODE_CAP = 4000
KEEP_TRIES = 200                    # choices of the generic part tried against the costs kept, one payment

Unit = frozenset


# ---- costs --------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Cost:
    pips: tuple = ()                # each a frozenset of the colours that pay it ({C}: COLOURLESS)
    generic: int = 0

    @property
    def total(self) -> int:
        return len(self.pips) + self.generic


def parse(cost: str | Cost | None, x: int = 0) -> Cost:
    """'{2}{U}{U}' -> Cost((U, U), 2). Hybrid {W/U} either colour, {2/W} as W, Phyrexian {U/P} as U, {C} colourless
    only, {X} = ``x``."""
    if isinstance(cost, Cost):
        return cost
    pips: list[frozenset] = []
    generic = 0
    for sym in re.findall(r"\{([^}]+)\}", cost or ""):
        s = sym.upper()
        if s.isdigit():
            generic += int(s)
        elif s in ("X", "Y"):
            generic += x
        elif s == "C":
            pips.append(COLOURLESS)
        elif s in ("S",):
            generic += 1
        else:
            cols = frozenset(c for c in s.split("/") if c in WUBRG)
            if cols:
                pips.append(cols)
            elif "/" in s:
                generic += int(next((p for p in s.split("/") if p.isdigit()), "1"))
    return Cost(tuple(pips), generic)


# ---- the unit matcher ---------------------------------------------------------------------------------------------

def _unit_key(u: Unit) -> tuple:
    return (len(u), "".join(sorted(u)))


def fits(u: Unit, pip: frozenset, any_colour: bool = False) -> bool:
    """Whether a mana unit pays a pip: {C} only from colourless, GENERIC never a pip, else a shared colour (or any
    colour under Agatha's Soul Cauldron for a creature's ability)."""
    if u == GENERIC:
        return False
    if pip == COLOURLESS:
        return u == COLOURLESS
    if any_colour:
        return u != COLOURLESS or False
    return bool(u & pip)


def pay_units(units: Iterable[Unit], pips: Iterable[frozenset], generic: int, *,
              any_colour: bool = False) -> tuple | None:
    """Pay ``pips`` (exact matching, narrowest units first) and ``generic`` from ``units``; the units left (sorted
    narrowest first), or None. Generic takes the narrowest units left (colourless first). ``any_colour``: every
    coloured unit pays any coloured pip (Agatha's Soul Cauldron, creature abilities)."""
    units = tuple(units)
    order = sorted(range(len(units)), key=lambda i: _unit_key(units[i]))
    pips = sorted(pips, key=len)

    def ok(u: Unit, pip: frozenset) -> bool:
        if pip == COLOURLESS:
            return u == COLOURLESS
        if u == GENERIC:
            return False
        return any_colour or bool(u & pip)

    used: set[int] = set()

    def assign(k: int) -> bool:
        if k == len(pips):
            return True
        for i in order:
            if i not in used and ok(units[i], pips[k]):
                used.add(i)
                if assign(k + 1):
                    return True
                used.discard(i)
        return False

    if not assign(0):
        return None
    rest = [i for i in order if i not in used]
    if len(rest) < generic:
        return None
    return tuple(sorted((units[i] for i in rest[generic:]), key=_unit_key))


# ---- sources ------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Source:
    id: str                         # permanent id ('' for a source no plan can name: Relic of Legends' legends)
    name: str
    entry: str                      # the bridge's mana_plan entry: 'id' or 'id:index'
    units: tuple = ()               # what one activation makes
    group: str = ""                 # the permanent: one activation of one of its abilities at most
    cost: Cost = Cost()             # mana the activation costs (filters, Selvala's {G})
    life: int = 0                   # life the activation costs (pay N life, N damage to you, City of Brass's trigger)
    sac: bool = False               # sacrificed (Treasure, Lotus Petal): never back
    spend: str = ""                 # '' | 'legendary' | 'creature_ability' | 'other': where its mana may go
    prompt: bool = False            # the engine asks which colour (an any-colour line, a two-colour imprint)
    extra: bool = False             # Kinnan: one more mana of a type it made (a nonland permanent)
    land: bool = False
    creature: bool = False
    artifact: bool = False
    index: int = 0
    rank: tuple = ()                # a consumer's own preference among equals (lower first)
    one: bool = False               # its any-colour units are all the one colour named as it is tapped ("of any one color",
    #                                 Birds of Paradise under Nyxbloom Ancient)
    plus: int = 0                   # units at the end that a trigger adds (Badgermole Cub): no multiplier of the tap counts them
    crew: frozenset | None = None   # its cost taps one of these untapped creatures besides (Springleaf Drum)

    @property
    def key(self) -> str:
        return self.group or self.id or self.name

    @property
    def amount(self) -> int:
        return len(self.units) + (1 if self.extra and self.units else 0)

    @property
    def colours(self) -> frozenset:
        return frozenset().union(*self.units) if self.units else frozenset()

    @property
    def pain(self) -> bool:
        return self.life > 0


def mana_lines(rules: Iterable[str]) -> list[str]:
    """A permanent's mana abilities in the bridge's order: rules lines with {T} in the cost and 'add' in the effect
    (competitive.mana._taps, payment._mana_lines)."""
    return [str(r) for r in rules if ":" in str(r) and "add" in str(r).split(":", 1)[1].lower()
            and "{t}" in str(r).split(":", 1)[0].lower()]


def _rules(p: Any) -> list[str]:
    card = getattr(p, "card", None) or {}
    return [str(r) for r in (list(getattr(p, "rules", None) or []) or list(card.get("rules", []) or []))]


def _types(ctx: Any, p: Any) -> list[str]:
    e = getattr(p, "card", None) or ((ctx.catalogue.get(p.name) if getattr(ctx, "catalogue", None) is not None else None) or {})
    return list(e.get("types") or [])


def stays_tapped(p: Any) -> bool:
    """It does not untap in our untap step (Mana Vault, Grim Monolith, Basalt Monolith)."""
    return _stays(tuple(_rules(p)))


@lru_cache(maxsize=4096)
def _stays(rules: tuple) -> bool:
    return any("doesn't untap during your untap step" in r.lower() for r in rules)


_OF_OTHERS = re.compile(r"activated abilities of (?!\{this\}|this\b)", re.I)


def restricted(p: Any) -> bool:
    return _restricted(tuple(_rules(p)))


@lru_cache(maxsize=4096)
def _restricted(rules: tuple) -> bool:
    """By what it says of itself: a card that switches off the abilities of others (Collector Ouphe, Cursed Totem, Phyrexian Revoker) still taps for mana."""
    return any("can't use activated abilities" in r.lower() or "can't be activated" in r.lower() and not _OF_OTHERS.search(r) for r in rules)


def lands_colourless(view: Any) -> bool:
    """A land tapped for two or more mana makes one {C} (Damping Sphere, whoever controls it)."""
    return any(_lands_c(tuple(map(str, p.rules or ()))) for pl in [view.me] + list(view.opponents) for p in pl.battlefield)


@lru_cache(maxsize=4096)
def _lands_c(rules: tuple) -> bool:
    return spelltax.read([(rules, False)]).lands_c


def ouphe_out(view: Any) -> bool:
    return any(p.name == OUPHE for pl in [view.me] + list(view.opponents) for p in pl.battlefield)


@lru_cache(maxsize=4096)
def _adds(rules: tuple) -> bool:
    from .modules import tap_bonus
    return bool(tap_bonus(rules))


def kinnan_out(view: Any) -> bool:
    """Our nonland permanents tapped for mana make one more: Kinnan's words, whoever has them (textswap: Deadpool may). It triggers,
    so what stops activated abilities (Cursed Totem) leaves it alone."""
    return any(_adds(tuple(_rules(q))) for q in view.me.battlefield)


def haste_for_abilities(view: Any) -> bool:
    return any(q.name in HASTE_FOR_ABILITIES for q in view.me.battlefield)


def own_haste(view: Any) -> None:
    """Takes "haste" from the keywords of a creature that has it only in a reminder text or gives it to others: Badgermole Cub's
    earthbend, Ragavan's dash (tr-r11b fresh-03: a sick Cub was counted as mana and the engine undid the cast twice)."""
    work.begin(view)                    # a decision starts with this
    for p in view.me.battlefield:
        if p.is_creature and p.has("haste"):
            lines = [re.sub(r"\([^)]*\)", "", str(r)).lower() for r in p.rules or []]
            if lines and not any(w.strip(" .") == "haste" for r in lines for w in r.split(",")):
                p.keywords = set(p.keywords) - {"haste"}


def token_cards(view: Any) -> None:
    """A Treasure or a Food of ours is an artifact, for whose name the catalogue has no card (tr-r21 ia-seen-09 s2 row 139: Mox Opal, The
    Underworld Cookbook and a Treasure read as two artifacts; the Opal's mana was not counted and Praetor's Grasp was undone)."""
    from .state import ARTIFACT_TOKENS
    for p in view.me.battlefield:
        if p.card is None and p.name in ARTIFACT_TOKENS:
            p.card = {"name": p.name, "mana_cost": "", "mana_value": 0, "types": ["Artifact"], "subtypes": [p.name.split()[0]], "supertypes": [],
                      "rules": list(p.rules or []), "pips": {}, "color_identity": [], "classes": [], "keywords": [], "abilities": []}


def can_tap_now(view: Any, p: Any) -> bool:
    """Not summoning sick, or hasted, or under Samut / Shang-Chi / Tyvar (their abilities as though they had haste)."""
    return not (p.is_creature and p.summoning_sick and not (p.has("haste") or haste_for_abilities(view)))


def imprint_colours(ctx: Any, p: Any) -> frozenset:
    """Chrome Mox: the colours of the card the engine shows as '[Imprinted card - X]' (empty without one)."""
    out: set[str] = set()
    for r in _rules(p):
        if r.startswith("[Imprinted card") and "-" in r:
            name = r.split("-", 1)[1].strip(" ]")
            e = (ctx.catalogue.get(name) if getattr(ctx, "catalogue", None) is not None else None) or {}
            out |= K.of(e).colours if parts.on("card_facts") else set(re.findall(r"[WUBRG]", str(e.get("mana_cost") or "")))
    return frozenset(out)


def legend_colours(ctx: Any) -> frozenset:
    """Mox Amber's colours: those among our legendary creatures' and planeswalkers' mana costs, and Rograkh's red, which his {0} does not show."""
    from .cardfacts import INDICATOR
    out: set[str] = set()
    for q in ctx.view.me.battlefield:
        body = getattr(q, "body", q.name)               # its text box may be another card's (textswap.as_read)
        e = (ctx.catalogue.get(body) if getattr(ctx, "catalogue", None) is not None else None) or q.card or {}
        if "Legendary" not in (e.get("supertypes") or []):
            continue
        if not (q.is_creature or "Planeswalker" in (e.get("types") or [])):
            continue
        cost = str(e.get("mana_cost") or "")
        out |= {c for c in WUBRG if re.search(r"\{[^}]*" + c + r"[^}]*\}", cost)} | set(INDICATOR.get(body, ""))
    return frozenset(out)


COLOUR_WORDS = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}


def bloom_colours(ctx: Any, p: Any) -> frozenset:
    """Bloom Tender: the engine's hint ('Colors among permanents you control: 4 (blue, ...)'), else the colours of
    our nonland, nontoken permanents' mana costs (not colour identity)."""
    for line in _rules(p):
        m = re.search(r"colors among permanents you control:\s*\d+\s*\(([^)]*)\)", line, re.I)
        if m:
            return frozenset(COLOUR_WORDS[w.strip().lower()] for w in m.group(1).split(",")
                             if w.strip().lower() in COLOUR_WORDS)
        if re.search(r"colors among permanents you control:\s*0\b", line, re.I):
            return frozenset()
    out: set[str] = set()
    for q in ctx.view.me.battlefield:
        if q.is_land or q.is_token:
            continue
        cost = str(((ctx.catalogue.get(q.name) if ctx.catalogue is not None else None) or {}).get("mana_cost") or "")
        out |= {c for c in WUBRG if re.search(r"\{[^}]*" + c + r"[^}]*\}", cost)}
    return frozenset(out)


def greatest_power(view: Any, p: Any = None) -> int:
    for line in _rules(p) if p is not None else []:
        m = re.search(r"greatest power among creatures you control:\s*(-?\d+)", line, re.I)
        if m:
            return int(m.group(1))
    return max((int(q.power or 0) for q in view.me.battlefield if q.is_creature), default=0)


def _produced(rules: Iterable[str]) -> set[str]:
    out: set[str] = set()
    for r in rules or []:
        r = str(r)
        if ":" not in r or "add" not in r.split(":", 1)[1].lower():
            continue
        eff = r.split(":", 1)[1]
        if "any color" in eff.lower() and "could produce" not in eff.lower():
            return set(WUBRG)
        out |= set(re.findall(r"\{([WUBRG])\}", eff))
    return out


def opposing_land_colours(view: Any) -> frozenset:
    out: set[str] = set()
    for o in view.opponents:
        for q in o.battlefield:
            if q.is_land:
                out |= _produced(q.rules)
    return frozenset(out)


def commander_colours(ctx: Any) -> frozenset | None:
    """The colours of our own commanders' identity, wherever they are; one we took from an opponent is not ours. None: not known.
    Our deck's cards count too: none may lie outside that identity, and a colour indicator (Rograkh is red) is not in the card data."""
    known = getattr(ctx, "csi_identity", None)
    if known is not None:
        return known
    cat = getattr(ctx, "catalogue", None)
    cards, commanders = getattr(ctx, "csi_deck", None) or ((), ())
    own = [cat.get(n) for n in commanders or ()] if cat is not None else []
    if not own or not all(c and "color_identity" in c for c in own):
        return None
    out = frozenset(x for c in own + [cat.get(n) or {} for n in cards or ()] for x in c.get("color_identity") or ())
    ctx.csi_identity = out
    return out


@lru_cache(maxsize=4096)
def _life(cost: str, eff: str, rules: tuple) -> int:
    m = re.search(r"pay (\d+) life", cost)
    n = int(m.group(1)) if m else 0
    m = re.search(r"deals (\d+) damage to you", eff)
    n += int(m.group(1)) if m else 0
    for r in rules:
        m = re.search(r"becomes tapped, (?:it|\{this\}|[^,]+) deals (\d+) damage to you", r, re.I)
        if m:
            n += int(m.group(1))
            break
    return n


def _line_units(ctx: Any, p: Any, eff: str, creatures: int) -> tuple[tuple, bool] | None:
    """(units, prompt) one activation of a line makes, the facts applied; None when it makes nothing usable."""
    low = eff.lower()
    view = ctx.view
    if "target" in low:
        return None                 # not a mana ability (Deathrite Shaman's line uses the stack)
    if "luck counter" in low:
        luck = any("luck" in str(k).lower() and v for k, v in (getattr(p, "counters", None) or {}).items())
        return ((COLOURLESS,), False) if not luck else ((ANY,), True)
    if "exiled card" in low:
        cols = imprint_colours(ctx, p)
        return ((frozenset(cols),), len(cols) > 1) if cols else None
    if "in your commander's color identity" in low:
        # Command Tower, Arcane Signet (tr-r15 ia-seen-03 row 131: RogThras's Tower was to pay {W} or {B} for a Sisay it had taken)
        cols = commander_colours(ctx)
        if cols is not None:
            return ((cols,), len(cols) > 1) if cols else None
    if "any color among legendary" in low:
        cols = legend_colours(ctx)
        return ((cols,), len(cols) > 1) if cols else None
    if "a land an opponent controls could produce" in low:
        cols = opposing_land_colours(view)
        return ((cols,), len(cols) > 1) if cols else None
    if "for each color among permanents you control" in low:
        cols = bloom_colours(ctx, p)
        return (tuple(frozenset(c) for c in sorted(cols)), False) if cols else None
    if re.search(r"add x mana in any combination of colors, where x is the greatest power", low):
        n = greatest_power(view, p)
        return ((ANY,) * n, False) if n > 0 else None
    m = re.search(r"add \{(\w)\} for each creature you control", low)
    if m:
        return ((frozenset(m.group(1).upper()),) * creatures, False) if creatures > 0 else None
    if "three mana of any one color" in low:
        return ((ANY,) * 3, True)
    if "two mana of any one color" in low:
        return ((ANY,) * 2, True)
    if "one mana of any color" in low or "one mana of any one color" in low:
        return ((ANY,), True)
    ma = re.search(r"add ((?:\{[^}]+\})+)", eff, re.I)
    if not ma:
        return None
    out: list[frozenset] = []
    for s in re.findall(r"\{([^}]+)\}", ma.group(1)):
        s = s.upper()
        if s.isdigit():
            out += [COLOURLESS] * int(s)
        elif s in WUBRG or s == "C":
            out.append(frozenset(s))
    if not out:
        return None
    # "{T}: Add {B} or {R}." lines: XMage prints them as separate abilities (one each); a single 'or' line is one unit
    if " or {" in eff and len(out) > 1:
        return ((frozenset().union(*out),), True)
    return tuple(out), False


def _spend(eff: str) -> str:
    low = eff.lower()
    if "spend this mana only" not in low:
        return ""
    if "legendary" in low:
        return "legendary"
    if "abilities of creature" in low or "activate abilities" in low:
        return "creature_ability"
    return "other"


CUB_RE = re.compile(r"whenever you tap a creature for mana, add an additional \{g\}")


@lru_cache(maxsize=4096)
def _cub(rules: tuple) -> bool:
    return CUB_RE.search(" ".join(rules).lower()) is not None


def _cubs(view: Any) -> int:
    return sum(_cub(tuple(_rules(q))) for q in view.me.battlefield)


cubs = _cubs


# an Aura on a land of ours: "Whenever enchanted land is tapped for mana, its controller adds an additional {G}" (Wild Growth). The seat
# is not told which land it is on, so whoever chose the land says so with a line on it (``grow``).
GROWS = re.compile(r"whenever enchanted land is tapped for mana, its controller adds an additional \{(\w)\}")
GROWN = re.compile(r"an aura on this land adds an additional \{(\w)\}")


def grow(p: Any, aura: Any) -> None:
    """Land ``p`` carries ``aura``: its taps make the Aura's mana too. Said once."""
    got = [m.group(1).upper() for r in _rules(aura) for m in [GROWS.search(r.lower())] if m]
    if got and not any(GROWN.search(r.lower()) for r in _rules(p)):
        p.rules = [*(p.rules or []), *(f"An Aura on this land adds an additional {{{c}}} when it is tapped for mana." for c in got)]


def settle(ctx: Any) -> None:
    """Part ``sources``: an Aura of ours that makes its land's taps richer (Wild Growth) is on the land we chose for it, or on the only one we had
    while it was in play, which is noted. Any other land is a guess: we count nothing then."""
    me = ctx.view.me
    auras = [q for q in me.battlefield if not q.is_land and _grows(tuple(_rules(q)))]
    if not auras:
        return
    lands = [q for q in me.battlefield if q.is_land]
    mem = getattr(getattr(ctx, "memory", None), "__dict__", {})
    chosen, noted = (mem.get("rog_lines") or {}).get("grown") or {}, mem.setdefault("csi_grown", {})
    for a in auras:
        on = [q for q in lands if str(q.id) in (str(chosen.get(a.name)), noted.get(str(a.id)))] or lands
        if len(on) == 1:
            noted[str(a.id)] = str(on[0].id)
            grow(on[0], a)


@lru_cache(maxsize=4096)
def _grows(rules: tuple) -> bool:
    return any(GROWS.search(r.lower()) for r in rules)


def perm_sources(ctx: Any, p: Any, *, creatures: int | None = None, kinnan: bool | None = None,
                 ouphe: bool | None = None, check_tap: bool = True, cubs: int | None = None, later: bool = False) -> list[Source]:
    """Every mana ability of our permanent ``p`` as a Source (tapped or not; empty when it makes no usable mana). ``later``: for a turn to come,
    when any creature of ours will be there to tap for a Springleaf Drum."""
    work.spend(work.READ)
    view = ctx.view
    rules = _rules(p)
    if restricted(p):
        return []
    types = _types(ctx, p)
    artifact = "Artifact" in types or p.name in ("Treasure Token", "Treasure")
    if (ouphe if ouphe is not None else ouphe_out(view)) and artifact:
        return []                   # Collector Ouphe: activated abilities of artifacts can't be activated
    if check_tap and not can_tap_now(view, p):
        return []
    if p.name == "Mox Opal" and sum(1 for q in view.me.battlefield if "Artifact" in _types(ctx, q)) < 3:
        return []
    if p.name == "Lion's Eye Diamond":
        return []                   # discards the hand: never a payment source
    if creatures is None:
        creatures = sum(1 for q in view.me.battlefield if q.is_creature)
    if kinnan is None:
        kinnan = kinnan_out(view)
    land = bool(getattr(p, "is_land", False) or "Land" in types)
    lines = mana_lines(rules)
    # an ability granted to others (Cryptolith Rite's own text) is none of this permanent's, and the engine does not count it
    granted = ['"' in line and line.index('"') < line.index(":") for line in lines]
    creature = bool(getattr(p, "is_creature", False))
    if not creature:
        cubs = 0
    elif cubs is None:
        cubs = _cubs(view)
    aura = tuple(frozenset(m.group(1).upper()) for r in rules for m in [GROWN.search(r.lower())] if m)
    out: list[Source] = []
    for i, line in enumerate(lines):
        cost_part, eff = line.split(":", 1)
        if granted[i]:
            continue
        got = _line_units(ctx, p, eff, creatures)
        if got is None:
            continue
        units, prompt = got
        cl = cost_part.lower()
        # Badgermole Cub: an additional {G} for each creature tapped; an Aura's on the land
        more = ((frozenset("G"),) * cubs if creature else ()) + aura
        units = tuple(units) + more
        crew = None
        if "tap an untapped creature you control" in cl:
            crew = frozenset(str(q.id) for q in view.me.battlefield if q.is_creature and (later or not q.tapped) and q is not p)
            if not crew:
                continue            # Springleaf Drum: a creature to tap (summoning sickness does not matter)
        pips = [s for s in re.findall(r"\{([^}]+)\}", cost_part) if s.upper() != "T"]
        cost = parse("".join("{" + s + "}" for s in pips))
        out.append(Source(id=str(p.id), name=p.name, entry=f"{p.id}:{i - sum(granted[:i])}" if len(lines) - sum(granted) > 1 else str(p.id),
                          units=units, group=str(p.id), cost=cost, life=_life(cl, eff.lower(), tuple(rules)),
                          sac="sacrifice" in cl, spend=_spend(eff), prompt=prompt, extra=kinnan and not land,
                          land=land, creature=bool(getattr(p, "is_creature", False)), artifact=artifact,
                          index=i, rank=(1,) if crew else (), crew=crew, one=prompt,        # Drum: its crew last
                          plus=len(more)))
    if land and any(len(s.units) - s.plus > 1 for s in out) and lands_colourless(view):
        out = [times(s, 1, True) for s in out]
    return out


def relic_sources(ctx: Any, *, now: bool = True, ouphe: bool | None = None) -> list[Source]:
    """Relic of Legends: 'Tap an untapped legendary creature you control: Add one mana of any color.' One WUBRG
    source per legendary creature of ours that makes no mana of its own (no {T} in the cost: summoning sickness does
    not matter). No plan names them (``id`` empty): they count, the engine pays them."""
    view = ctx.view
    if (ouphe if ouphe is not None else ouphe_out(view)) or not any(
            p.name == "Relic of Legends" and not restricted(p) for p in view.me.battlefield):
        return []
    out = []
    for q in view.me.battlefield:
        e = q.card or ((ctx.catalogue.get(q.name) if ctx.catalogue is not None else None) or {})
        if not q.is_creature or "Legendary" not in (e.get("supertypes") or []) or (now and q.tapped):
            continue
        if any(not x.cost.total for x in perm_sources(ctx, q, check_tap=False)):
            continue                # it taps for its own mana instead (Selvala's {G}, {T} line does not count)
        out.append(Source(id="", name="Relic of Legends", entry="", units=(ANY,), group=f"relic:{q.id}",
                          prompt=True, artifact=True))
    return out


GUIDE, LAST = (9,), (10,)           # the ranks of what is spent only when nothing else pays: a card of our hand, then a land of ours
RAIN = re.compile(r"sacrifice this land: add \{(\w)\}", re.I)


def rain_sources(view: Any, exclude: Iterable[str] = ()) -> list[Source]:
    """Rain of Filth: "Sacrifice this land: Add {B}.", which a tapped land still has. The mana_plan names the ability by its index among all the
    land's mana abilities while it is untapped, by the land alone once it is its only one left. An untapped land pays with its tap or
    with this, not with both in one payment."""
    ex = {str(x) for x in exclude}
    out = []
    for p in view.me.battlefield:
        if not p.is_land or str(p.id) in ex or p.name in ex or restricted(p):
            continue
        adds = [r for r in _rules(p) if ":" in r and "add" in r.split(":", 1)[1].lower()]
        i = next((i for i, r in enumerate(adds) if RAIN.match(r)), None)
        if i is not None:
            out.append(Source(id=str(p.id), name=p.name, entry=str(p.id) if p.tapped or len(adds) == 1 else f"{p.id}:{i}",
                              units=(frozenset(RAIN.match(adds[i])[1].upper()),), group=str(p.id), sac=True, index=i, rank=LAST))
    return out


FETCH_RE = re.compile(r"search your library for an? (plains|island|swamp|mountain|forest) or "
                      r"(plains|island|swamp|mountain|forest) card")


def fetch_source(ctx: Any, p: Any) -> Source | None:
    """A fetch land counts as one mana of the colours its targets still in the library make (the land fetched makes
    one of them, untapped): sisay_dev's count. No plan names it (``id`` empty): it is cracked, not tapped."""
    text = " ".join(_rules(p)).lower()
    m = FETCH_RE.search(text)
    if not m or "sacrifice" not in text:
        return None
    st = getattr(ctx, "cedh", None)
    try:
        library = set(st.zones.library_assumed) if st is not None else set()
    except AttributeError:
        library = set()
    types = {m.group(1).capitalize(), m.group(2).capitalize()}
    out: set[str] = set()
    for n in library:
        e = (ctx.catalogue.get(n) if ctx.catalogue is not None else None) or {}
        if "Land" in (e.get("types") or []) and types & set(e.get("subtypes") or []):
            out |= _produced(list(e.get("rules") or []))
    if not out:
        return None
    return Source(id="", name=p.name, entry="", units=(frozenset(out),), group=str(p.id), sac=True, land=True,
                  prompt=len(out) > 1)


HAND_GUIDES = {"Elvish Spirit Guide": "G", "Simian Spirit Guide": "R"}


def hand_sources(ctx: Any, exclude: Iterable[str] = ()) -> list[Source]:
    """Spirit guides in hand: 'Exile this card from your hand: Add {G}' ({R}), one-shot sources the mana_plan names by
    the card's id (XMage activates the ability from the hand zone; the bridge's auto-pay never does). Ranked last:
    a guide is spent only when nothing on the battlefield pays (tr-m1-s5 g01-e236 Sisay row 37: Rhystic Study with
    Command Tower and Exotic Orchard untapped went with no plan; the engine's auto-pay found two mana and rolled the
    cast back, then the guide itself was cast for {2}{G})."""
    ex = {str(x) for x in exclude}
    return [Source(id=str(h.id), name=h.name, entry=str(h.id), units=(frozenset(HAND_GUIDES[h.name]),),
                   group=str(h.id), sac=True, rank=GUIDE)
            for h in getattr(ctx.view, "hand", None) or [] if h.name in HAND_GUIDES and str(h.id) not in ex
            and h.name not in ex]


@lru_cache(maxsize=4096)
def _alone(name: str, rules: tuple) -> bool:
    """What it makes does not depend on the other permanents (but for Kinnan, Badgermole Cub and what forbids or hastens)."""
    return name != "Mox Opal" and not any(re.search(
        r"for each|among|greatest|opponent|number of|tap an untapped|exiled card|x mana", line.lower()) for line in mana_lines(rules))


def read(ctx: Any, *, exclude: Iterable[str] = (), tapped: bool = False, relic: bool = False,
         fetch: bool = False, skip: Callable[[Any], bool] | None = None, hand: bool = False, memo: dict | None = None,
         multiplied: bool = True) -> list[Source]:
    """Our usable mana sources now: untapped permanents (``tapped``: tapped ones too, for next-turn counts), the
    facts above applied. ``exclude``: permanent ids or names left out (the permanent being paid for). ``hand``:
    spirit guides in hand too (hand_sources). ``memo``: a search's own: a permanent that makes the same whatever else is in play
    is read once there. ``multiplied``: "it produces three times as much" (Nyxbloom Ancient) counted, what triggers add not."""
    view = ctx.view
    ours = parts.on("sources")
    if ours:
        settle(ctx)
    ex = {str(x) for x in exclude}
    creatures = sum(1 for q in view.me.battlefield if q.is_creature)
    kinnan = kinnan_out(view)
    ouphe = ouphe_out(view)
    cubs = _cubs(view)
    haste = memo is not None and haste_for_abilities(view)
    few = memo is not None and lands_colourless(view)
    out: list[Source] = []
    for p in view.me.battlefield:
        if (p.tapped and not tapped) or str(p.id) in ex or p.name in ex:
            continue
        if skip is not None and skip(p):
            continue
        key = ("perm", id(p), kinnan, ouphe, cubs, haste, tapped, few)
        kept = memo.get(key) if memo is not None else None
        if kept is not None:
            out += kept[0]
            continue
        got = perm_sources(ctx, p, creatures=creatures, kinnan=kinnan, ouphe=ouphe, check_tap=not tapped, cubs=cubs)
        if memo is not None and not fetch and _alone(p.name, tuple(_rules(p))):
            memo[key] = (got, p)                # ``p`` is held, so that no other object takes over its id
        if not got and fetch and not restricted(p):
            f = fetch_source(ctx, p)
            got = [f] if f is not None else []
        out += got
    if multiplied:
        from .modules import tap_multiplier
        m = 1
        for q in view.me.battlefield:
            m *= tap_multiplier(_rules(q))
        if m > 1:
            few = lands_colourless(view)
            out = [times(s, m, few) for s in out]
    if relic:
        out += relic_sources(ctx, now=not tapped, ouphe=ouphe)
    if ours and not tapped:
        rain = [s for s in rain_sources(view, ex) if skip is None or not any(str(p.id) == s.id and skip(p) for p in view.me.battlefield)]
        both = {s.id for s in rain}
        # beside that ability a land's only {T} ability has an index too
        out = [replace(s, entry=f"{s.id}:{s.index}") if s.id in both and ":" not in s.entry else s for s in out] + rain if rain else out
    if hand and not tapped:
        out += hand_sources(ctx, exclude=ex)
    return out


def times(s: Source, m: int, few: bool = False) -> Source:
    """``s`` when its tap makes ``m`` times as much; a filter keeps its count, a trigger's own mana is added once. ``few``: a land that
    would make two or more makes one {C} (lands_colourless)."""
    n = len(s.units) - s.plus
    m = 1 if s.cost.total else m
    if few and s.land and n * m > 1:
        return replace(s, units=(COLOURLESS,) + s.units[n:], prompt=False, one=False)
    return s if m == 1 or not s.units else replace(s, units=s.units[:n] * m + s.units[n:])


def floating(ctx: Any) -> Counter:
    """Our floating mana by symbol (W U B R G C), from our own board entry."""
    for pl in (ctx.req.observation or {}).get("board") or []:
        if isinstance(pl, dict) and (pl.get("is_you") or pl.get("name") == ctx.view.me.name):
            return Counter({k: int(v) for k, v in (pl.get("mana_pool") or {}).items()
                            if isinstance(v, (int, float)) and v and k in POOL_WORDS})
    return Counter()


# ---- the payer ----------------------------------------------------------------------------------------------------

@dataclass
class Payment:
    words: list[str]                # pool words paid from floating mana
    entries: list[str]              # tap entries, in tap order
    colours: list[str]              # the colour each prompting tap is answered with, in tap order
    used: set[str]                  # groups (permanents) tapped
    left: Counter                   # floating after paying: the pool's rest and taps' surplus
    life: int = 0                   # life the taps cost
    unbounded: Counter = field(default_factory=Counter)   # mana drawn from unbounded supplies, by type (G, C, FLEX)
    taps: list = field(default_factory=list)              # (Source, colour or '') per tap, in order
    order: list = field(default_factory=list)   # pool words and tap entries as the engine must meet them, when a tap costs mana itself

    @property
    def plan(self) -> str:
        return ",".join(self.order or self.words + [e for e in self.entries if e])

    @property
    def explicit(self) -> bool:
        """Every tap can be named in a mana_plan (no Relic of Legends legend)."""
        return all(e for e in self.entries)


@dataclass
class _St:
    pool: Counter                   # spendable floating mana by colour (pool and taps' surplus)
    words: Counter                  # of which: mana that was floating before (paid with words); never changed, shared by every copy
    used: set
    taps: list                      # (Source, colour)
    extras: list                    # surplus units from taps not yet spent (frozensets)
    life: int
    unb: Counter
    seq: list = field(default_factory=list)     # as the engine pays: ("word", colour), ("tap", i), ("out", i) when tap i's mana is made


def _dup(c: Counter) -> Counter:
    """``Counter(c)`` without its general constructor: a payment copies its pool at every choice, millions of times a decision."""
    out = Counter.__new__(Counter)
    dict.update(out, c)
    return out


def _allowed(s: Source, ability: bool, legendary: bool, creature_ability: bool) -> bool:
    if not s.spend:
        return True
    if s.spend == "legendary":
        return legendary and not ability
    if s.spend == "creature_ability":
        return creature_ability
    return False


def pay(cost: str | Cost, sources: Iterable[Source], pool: Counter | dict | None = None, *,
        keep: Iterable[str | Cost] = (), exclude: Iterable[str] = (), ability: bool = False,
        legendary: bool = False, creature_ability: bool = False, any_colour: bool = False,
        unbounded: Iterable[str] = (), life: int | None = None, floor: int | None = None,
        prefer: Iterable[str] = (), x: int = 0, pool_first: bool = True,
        generic_order: Callable[[Counter, set], list[str]] | None = None,
        fresh: Counter | dict | None = None, gone: Iterable[str] = (), manning: dict | None = None) -> Payment | None:
    """``_pay``; a source that taps a creature besides (Springleaf Drum) may stand in the way of the creatures' own mana, so
    without a payment it is tried without those; and once more with every permanent making the most it can. With the part ``sources``, what is
    kept for last (a spirit guide, then Rain of Filth's lands) pays only when nothing else does, and then two life pay for a Phyrexian symbol, as few as will do,
    where the caller tells our ``life``."""
    srcs = list(sources)
    kw: dict = dict(keep=keep, exclude=exclude, ability=ability, legendary=legendary, creature_ability=creature_ability,
                    any_colour=any_colour, unbounded=unbounded, life=life, floor=floor, prefer=prefer, x=x, pool_first=pool_first,
                    generic_order=generic_order, fresh=fresh, gone=gone, manning=manning)
    if parts.on("sources"):
        last = max((s.rank for s in srcs), default=())
        if last >= GUIDE and (got := pay(cost, [s for s in srcs if s.rank != last], pool, **kw)) is not None:
            return got
        if life is not None and isinstance(cost, str) and "/P}" in cost.upper():
            for n, k in enumerate(by_life(cost, life, floor or 0)):
                if (got := pay(k.replace("/P", "").replace("/p", ""), srcs, pool, **{**kw, "life": life - 2 * n})) is not None:
                    got.life += 2 * n
                    return got
            return None
    got = _pay(cost, srcs, pool, **kw)
    if got is None and any(s.crew is not None for s in srcs):
        got = _pay(cost, [s for s in srcs if s.crew is None], pool, **kw)
    if got is None:
        # the generic part takes a permanent's cheap ability first (Phyrexian Tower's {C}, its {B}{B} costs a creature): each at its most
        most: dict[str, int] = {}
        for s in srcs:
            most[s.key] = max(most.get(s.key, 0), s.amount - s.cost.total)
        rich = [s for s in srcs if s.amount - s.cost.total == most[s.key]]
        if any(s.sac and most[s.key] > 1 for s in rich) and len(rich) < len(srcs):
            got = _pay(cost, rich, pool, **kw)
    return got


def by_life(cost: str, life: int, floor: int = 0) -> list[str]:
    """``cost``, and the same with one Phyrexian symbol more paid by two life each time, while we stay above ``floor``."""
    out = [cost]
    while life - 2 > floor and (less := re.sub(r"\{[WUBRG]/P\}", "", out[-1], count=1, flags=re.I)) != out[-1]:
        life -= 2
        out.append(less)
    return out


def _pay(cost: str | Cost, sources: Iterable[Source], pool: Counter | dict | None = None, *,
         keep: Iterable[str | Cost] = (), exclude: Iterable[str] = (), ability: bool = False,
         legendary: bool = False, creature_ability: bool = False, any_colour: bool = False,
         unbounded: Iterable[str] = (), life: int | None = None, floor: int | None = None,
         prefer: Iterable[str] = (), x: int = 0, pool_first: bool = True,
         generic_order: Callable[[Counter, set], list[str]] | None = None,
         fresh: Counter | dict | None = None, gone: Iterable[str] = (), manning: dict | None = None) -> Payment | None:
    """An exact payment of ``cost`` (see the module docstring), or None.

    Order of spending: mana already floating (when ``pool_first``) and a tap's surplus before a new tap; pips with
    the fewest candidates first; among sources ``prefer`` first, painless, not sacrificed, the narrowest unit, a
    consumer's ``rank``. Generic: floating mana (colourless, then colours no ``keep`` cost needs, most plentiful
    first; ``generic_order`` overrides), then sources that make colourless, painless, largest first. ``life`` and
    ``floor``: a painful source only while life stays above the floor. Every cost in ``keep`` must still be payable,
    in order, from what is left; otherwise the next assignment is tried (None when none keeps them). ``fresh``: mana
    in the pool from taps already in the plan (spent like floating mana, but paid by those taps' entries: no words).
    ``gone``: permanents an earlier payment tapped, a crewed source's own among them. ``manning``: the crewed sources among those, each with the
    creatures it may have tapped: one of them is spent too, and makes no mana for this cost (tr-v9 ia-fresh-08 s0 row 451: Springleaf Drum paid for
    Rhystic Study, the creature beside it was counted for the answer we held, and that answer was not payable any more)."""
    work.spend(work.PAY)
    c = parse(cost, x)
    ex = {str(e) for e in exclude}
    pref = {str(p) for p in prefer}
    srcs = [s for s in sources if s.key not in ex and s.id not in ex and s.name not in ex
            and _allowed(s, ability, legendary, creature_ability)]
    keeps = [parse(k) for k in keep]
    keep_cols = {col for k in keeps for p in k.pips for col in p}
    unb = set(unbounded)
    pool0 = Counter({k: int(v) for k, v in (pool or {}).items() if v and k in POOL_WORDS})
    fresh0 = Counter({k: int(v) for k, v in (fresh or {}).items() if v and k in POOL_WORDS})
    pool0.update(fresh0)
    if not unb:                         # more than every permanent tapped once can add: no assignment needs trying
        most: dict[str, int] = {}
        for s in srcs:
            most[s.key] = max(most.get(s.key, 0), s.amount - s.cost.total)
        if sum(most.values()) + sum(pool0.values()) < c.total + sum(k.total for k in keeps):
            return None
    nodes = [0]
    tries = [0]
    gone = frozenset(gone)
    crewed = {**(manning or {}), **{s.key: s.crew for s in srcs if s.crew is not None}}
    filters = [s for s in srcs if s.cost.total and len(s.units) + bool(s.extra) > s.cost.total]

    def manned(st: _St, s: Source) -> bool:
        """The creatures left untapped still crew every Springleaf Drum tapped, ``s`` tapped too."""
        if not crewed:
            return True
        used = st.used | gone | {s.key}
        drums = [k for k in crewed if k in used]
        return len(frozenset().union(*crewed.values()) - used) >= len(drums)

    def ok(u: Unit, pip: frozenset) -> bool:
        return fits(u, pip, any_colour)

    def src_key(s: Source, pip: frozenset | None) -> tuple:
        best = min((len(u) for u in s.units if pip is None or ok(u, pip)), default=9)
        return (s.key not in pref and s.id not in pref, s.life > 0, s.sac, s.cost.total > 0, best,
                len(s.units) > 1 if pip is not None else 0, s.rank, s.index)

    _able: dict = {}

    def able(pip: frozenset) -> list[Source]:
        """The sources that can pay ``pip``, in the order they are tried."""
        got = _able.get(pip)
        if got is None:
            got = _able[pip] = sorted((s for s in srcs if any(ok(u, pip) for u in s.units)), key=lambda s: src_key(s, pip))
        return got

    def life_ok(st: _St, s: Source) -> bool:
        if not s.life or floor is None:
            return True
        base = life if life is not None else 99
        return base - st.life - s.life > floor

    def activate(st: _St, s: Source) -> _St:
        return made(tapped(st, s), s)

    def tapped(st: _St, s: Source) -> _St:
        """``s`` tapped, nothing made yet: what it costs is paid from everything but itself."""
        st2 = _St(_dup(st.pool), st.words, set(st.used) | {s.key}, list(st.taps), list(st.extras),
                  st.life + s.life, st.unb, list(st.seq))
        st2.taps.append([s, ""])
        st2.seq.append(("tap", len(st2.taps) - 1))
        return st2

    def made(st: _St, s: Source) -> _St:
        st2 = _St(_dup(st.pool), st.words, set(st.used), [list(t) for t in st.taps], list(st.extras), st.life, st.unb,
                  list(st.seq))
        at = next(i for i, t in enumerate(st2.taps) if t[0] is s)
        st2.seq.append(("out", at))
        same = sum(u == s.units[0] for u in s.units[:len(s.units) - s.plus]) if s.one and s.units and len(s.units[0]) > 1 else 0
        if same > 1 or same and (s.extra or s.plus):        # one colour is named for all of them, Kinnan's one more too
            st2.extras = list(s.units[same:]) + st2.extras + [("one", at)] * same    # what is fixed pays its pip first
        elif s.plus:
            st2.extras = list(s.units[len(s.units) - s.plus:]) + st2.extras + list(s.units[:len(s.units) - s.plus])
        else:
            st2.extras += list(s.units)
        if _any_made(s):
            st2.extras.append(frozenset().union(*s.units))      # Kinnan: the engine asks which of the types it made
        elif s.extra and s.units:
            st2.extras.append(("extra", at))     # Kinnan: a copy of the type the first unit made
        return st2

    def take_extra(st: _St, pip: frozenset | None) -> _St | None:
        """Spend a tap's surplus unit on ``pip`` (generic when None)."""
        for i, u in enumerate(st.extras):
            if isinstance(u, tuple):            # Kinnan's extra: the type its source's first unit made
                src, col = st.taps[u[1]]
                if not col:
                    made = src.units[0]
                    if pip is not None:
                        if not ok(made, pip):
                            continue
                        col = next(iter(sorted(made & pip))) if (made & pip) else "C"
                        st.taps[u[1]][1] = col
                    u2 = frozenset(col) if col else made
                else:
                    u2 = frozenset(col)
                if pip is not None and not ok(u2, pip):
                    continue
            else:
                u2 = u
                if pip is not None and not ok(u2, pip):
                    continue
            st2 = _St(_dup(st.pool), st.words, set(st.used), [list(t) for t in st.taps],
                      st.extras[:i] + st.extras[i + 1:], st.life, st.unb, list(st.seq))
            if not isinstance(u, tuple) and pip is not None:
                # the tap that made this unit is answered with the pip's colour when it prompts
                for t in reversed(st2.taps):
                    if u in t[0].units and t[0].prompt and not t[1] and not (t[0].plus and len(u) == 1):
                        t[1] = next(iter(sorted(u & pip))) if (u & pip) and pip != COLOURLESS else ""
                        break
            return st2
        return None

    def from_pool(st: _St, pip: frozenset) -> _St | None:
        for col in sorted(st.pool, key=lambda k: (k not in pip, len(pip), k)):
            if st.pool[col] > 0 and ok(frozenset(col), pip):
                st2 = _St(_dup(st.pool), st.words, set(st.used), [list(t) for t in st.taps],
                          list(st.extras), st.life, st.unb, list(st.seq))
                st2.pool[col] -= 1
                st2.seq.append(("word", col))
                return st2
        return None

    def from_unbounded(st: _St, pip: frozenset | None) -> _St | None:
        for kind in ("C", "G", "FLEX"):
            if kind not in unb:
                continue
            u = COLOURLESS if kind == "C" else (frozenset("G") if kind == "G" else ANY)
            if pip is None or ok(u, pip) or (kind == "FLEX" and pip == COLOURLESS):
                st2 = _St(_dup(st.pool), st.words, set(st.used), [list(t) for t in st.taps],
                          list(st.extras), st.life, st.unb, list(st.seq))
                st2.unb = _dup(st.unb)
                st2.unb[kind] += 1
                return st2
        return None

    def candidates(st: _St, pip: frozenset) -> list[Source]:
        return [s for s in able(pip) if s.key not in st.used and life_ok(st, s) and manned(st, s)]

    def feed(st: _St, s: Source, then: Callable[[_St], _St | None]) -> _St | None:
        """``s`` tapped for mana that costs mana (Simic Signet, Selvala): its cost first, from the pool, other taps' surplus and other
        sources, never from what it makes itself (tr-r12 fresh-01: Breeding Pool paid Dramatic Reversal's {U} and left the Signet
        nothing), then ``then`` with its mana made."""
        return pay_pips(tapped(st, s), list(s.cost.pips), s.cost.generic, lambda st2: then(made(st2, s)))

    def fed(st: _St, gen: int, then: Callable[[_St], _St | None]) -> _St | None:
        """The generic part of a source's own cost, then the rest of the payment: the usual choice, else any one mana first."""
        got = pay_generic(st, gen)
        got = then(got) if got is not None else None
        if got is not None or not gen:
            return got
        for col in [k for k in gen_order(st) if st.pool[k] > 0]:
            st2 = _St(_dup(st.pool), st.words, set(st.used), [list(t) for t in st.taps], list(st.extras), st.life,
                      st.unb, list(st.seq))
            st2.pool[col] -= 1
            st2.seq.append(("word", col))
            st2 = pay_generic(st2, gen - 1)
            got = then(st2) if st2 is not None else None
            if got is not None:
                return got
        for s in [s for s in srcs if s.key not in st.used and s.units and not s.cost.total and life_ok(st, s) and manned(st, s)]:
            nodes[0] += 1
            if nodes[0] > NODE_CAP:
                return None
            st2 = activate(st, s)
            st2 = take_extra(st2, None)
            st2 = pay_generic(st2, gen - 1) if st2 is not None else None
            got = then(st2) if st2 is not None else None
            if got is not None:
                return got
        return None

    def pay_pips(st: _St, pips: list[frozenset], gen: int, then: Callable[[_St], _St | None] | None = None) -> _St | None:
        """``then``: these are the cost of a source tapped on the way, and the payment goes on with it."""
        nodes[0] += 1
        if nodes[0] > NODE_CAP:
            return None
        if not pips:
            return leaf(st, gen) if then is None else fed(st, gen, then)
        if len(pips) > 1:
            pips = sorted(pips, key=lambda p: (sum(s.key not in st.used for s in able(p)), len(p)))
        pip, rest = pips[0], pips[1:]

        def floats() -> Iterable[Any]:
            for q in (from_pool(st, pip), from_unbounded(st, pip)):
                if q is not None:
                    yield q

        def ways() -> Iterable[Any]:
            """Each way to pay ``pip``, made when its turn comes: most often the first one stands."""
            e = take_extra(st, pip)
            if e is not None:
                yield e
            if pool_first:
                yield from floats()
            for s in candidates(st, pip):
                st3 = take_extra(activate(st, s), pip) if not s.cost.total else None
                if st3 is not None or s.cost.total:
                    yield st3, s
            if not pool_first:
                yield from floats()
        for t in ways():
            if isinstance(t, tuple):
                st3, s = t

                def goes_on(st4: _St) -> _St | None:
                    st5 = take_extra(st4, pip)
                    return pay_pips(st5, rest, gen, then) if st5 is not None else None
                got = pay_pips(st3, rest, gen, then) if st3 is not None else feed(st, s, goes_on)
            else:
                got = pay_pips(t, rest, gen, then)
            if got is not None:
                return got
        return None

    def gen_order(st: _St) -> list[str]:
        if generic_order is not None:
            return generic_order(st.pool, keep_cols)
        return ["C"] + sorted((k for k in WUBRG if k not in keep_cols), key=lambda k: -st.pool[k]) + \
            sorted((k for k in WUBRG if k in keep_cols), key=lambda k: -st.pool[k])

    def leaf(st: _St, gen: int) -> _St | None:
        """Generic paid, then ``keep`` checked: a failure backtracks into the pip assignment."""
        if not keeps:
            return pay_generic(st, gen)
        for avoid in (False, True):
            got = pay_generic(st, gen, avoid)
            got = kept(got) if got is not None else None
            if got is not None:
                return got
        # the choice above is one guess at which sources the generic part can spare (tr-r11e fresh-07: Basalt Monolith from two
        # blue lands' neighbours, not from the lands): every other choice, when one payment of all the costs exists
        if gen and joint() is not None:
            return pay_generic_all(st, gen)
        return None

    both: list = []

    def joint() -> Payment | None:
        """One payment of the cost and all that is kept, together."""
        if not both:
            both.append(_pay(Cost(c.pips + tuple(p for k in keeps for p in k.pips), c.generic + sum(k.generic for k in keeps)), srcs, pool,
                             ability=ability, legendary=legendary, creature_ability=creature_ability, any_colour=any_colour,
                             unbounded=unb, life=life, floor=floor, fresh=fresh, gone=gone, manning=manning))
        return both[0]

    def pay_generic_all(st: _St, gen: int) -> _St | None:
        """``gen`` paid from every different choice of floating mana and of the taps the joint payment made (they do pay for all
        of it), the fewest taps first."""
        taps = {s.entry for s, _c in both[0].taps}
        seen: set = set()
        level = [(st, gen)]
        order = sorted((s for s in srcs if s.entry in taps and s.units and not s.cost.total), key=lambda s: (
            s.key not in pref and s.id not in pref, s.life > 0, s.sac, len(s.colours & keep_cols), len(s.colours), s.rank, s.index))
        while level and tries[0] < KEEP_TRIES:
            after = []
            for st1, need in level:
                key = (need, frozenset(st1.used), tuple(sorted((k, v) for k, v in st1.pool.items() if v)),
                       tuple(sorted(str(u) if isinstance(u, tuple) else "".join(sorted(u)) for u in st1.extras)))
                if key in seen:
                    continue
                seen.add(key)
                if need <= 0:
                    tries[0] += 1
                    got = kept(st1)
                    if got is not None or tries[0] >= KEEP_TRIES:
                        return got
                    continue
                for col in [k for k in gen_order(st1) if st1.pool[k] > 0]:
                    st2 = _St(_dup(st1.pool), st1.words, set(st1.used), [list(t) for t in st1.taps], list(st1.extras),
                              st1.life, st1.unb, list(st1.seq))
                    st2.pool[col] -= 1
                    st2.seq.append(("word", col))
                    after.append((st2, need - 1))
                for i, u in enumerate(st1.extras):
                    if u not in st1.extras[:i]:
                        after.append((_St(_dup(st1.pool), st1.words, set(st1.used), [list(t) for t in st1.taps],
                                          st1.extras[:i] + st1.extras[i + 1:], st1.life, st1.unb, list(st1.seq)), need - 1))
                q = from_unbounded(st1, None)
                if q is not None:
                    after.append((q, need - 1))
                for s in order:
                    if s.key not in st1.used and life_ok(st1, s) and manned(st1, s):
                        st2 = activate(st1, s)
                        for i in range(len(st2.extras)):
                            if st2.extras[i] not in st2.extras[:i] and st2.extras[i] not in st1.extras:
                                after.append((_St(_dup(st2.pool), st2.words, set(st2.used), [list(t) for t in st2.taps],
                                                  st2.extras[:i] + st2.extras[i + 1:], st2.life, st2.unb, list(st2.seq)), need - 1))
            level = after
        return None

    def pay_generic(st: _St, gen: int, avoid_keep: bool = False) -> _St | None:
        """The usual choice; when it fails, a source that costs mana first, while what feeds it is still there."""
        got = plain_first(st, gen, avoid_keep)
        if got is not None or not filters:
            return got
        for s in filters:
            if s.key in st.used or not life_ok(st, s) or not manned(st, s):
                continue
            nodes[0] += 1
            if nodes[0] > NODE_CAP:
                return None
            got = feed(st, s, lambda st2: pay_generic(st2, gen, avoid_keep))
            if got is not None:
                return got
        return None

    def plain_first(st: _St, gen: int, avoid_keep: bool = False) -> _St | None:
        st = _St(_dup(st.pool), st.words, set(st.used), [list(t) for t in st.taps], list(st.extras),
                 st.life, st.unb, list(st.seq))
        need = gen
        dead: set = set()                       # sources whose own cost nothing else pays
        while need > 0:
            # a tap's surplus first (it floats otherwise), colourless and narrow units first
            if st.extras:
                st.extras.sort(key=lambda u: _unit_key(u) if not isinstance(u, tuple) else (0, "") if u[0] == "extra" else
                               _unit_key(frozenset(st.taps[u[1]][1]) or st.taps[u[1]][0].units[0]))
                got = take_extra(st, None)
                if got is not None:
                    st, need = got, need - 1
                    continue
            if pool_first or not [s for s in srcs if s.key not in st.used]:
                col = next((k for k in gen_order(st) if st.pool[k] > 0), None)
                if col is not None:
                    st.pool[col] -= 1
                    st.seq.append(("word", col))
                    need -= 1
                    continue
                q = from_unbounded(st, None)
                if q is not None:
                    st, need = q, need - 1
                    continue
            cands = [s for s in srcs if s.key not in st.used and s.entry not in dead and s.units and life_ok(st, s) and manned(st, s)
                     and len(s.units) + (1 if s.extra else 0) > s.cost.total]
            if not cands:
                col = next((k for k in gen_order(st) if st.pool[k] > 0), None)
                if col is not None:
                    st.pool[col] -= 1
                    st.seq.append(("word", col))
                    need -= 1
                    continue
                q = from_unbounded(st, None)
                if q is not None:
                    st, need = q, need - 1
                    continue
                return None

            def gkey(s: Source) -> tuple:
                cols = s.colours
                useful = len(cols & keep_cols) if avoid_keep else 0
                return (s.key not in pref and s.id not in pref, s.life > 0, s.sac, s.cost.total > 0, useful,
                        not cols <= COLOURLESS, 0 if s.amount <= need else 1, -min(s.amount, need), len(cols),
                        s.rank, s.index)
            s = min(cands, key=gkey)
            if s.cost.total:
                got = feed(st, s, lambda st2, n=need: pay_generic(st2, n, avoid_keep))
                if got is not None:
                    return got
                dead.add(s.entry)
                continue
            st = activate(st, s)
        return st

    def kept(st: _St) -> _St | None:
        """``st`` with every later cost still payable, or None. A tap whose colour is still open is named as they need it: what
        is left of it is that one colour."""
        ask = sorted({u[1] for u in st.extras if isinstance(u, tuple) and not st.taps[u[1]][1] and len(st.taps[u[1]][0].units[0]) > 1})
        for cols in product(*([k for k in "GUWBR" if k in st.taps[i][0].units[0] and k in keep_cols] or [""] for i in ask[:3])):
            st2 = _St(st.pool, st.words, st.used, [list(t) for t in st.taps], st.extras, st.life, st.unb, st.seq) if ask else st
            for i, col in zip(ask, cols):
                st2.taps[i][1] = col
            if keeps_paid(st2):
                return st2
        return None

    def keeps_paid(st: _St) -> bool:
        left_srcs = [s for s in srcs if s.key not in st.used]
        left_pool = _dup(st.pool)
        for u in st.extras:
            if isinstance(u, tuple):
                src, col = st.taps[u[1]]
                u = frozenset(col) if col else src.units[0] if u[0] == "extra" else frozenset("G" if "G" in src.units[0] else min(src.units[0]))
            if len(u) == 1:
                left_pool[next(iter(u))] += 1
            else:
                left_pool["*" + "".join(sorted(u))] += 1
        used = st.used | gone
        for k in keeps:
            got = _pay_rest(k, left_srcs, left_pool, used)
            if got is None:
                return False
            left_srcs, left_pool, used = got
        return True

    def _pay_rest(k: Cost, left_srcs: list[Source], left_pool: Counter, used: set):
        # surplus multi-colour units ('*GU') count as one unit of either colour
        plain = Counter({kk: v for kk, v in left_pool.items() if kk in POOL_WORDS})
        multi = [frozenset(kk[1:]) for kk, v in left_pool.items() if kk.startswith("*") for _ in range(v)]
        srcs2 = left_srcs + [Source(id=f"~{i}", name="surplus", entry="", units=(u,), group=f"~{i}")
                             for i, u in enumerate(multi)]
        p = pay(k, srcs2, plain, ability=ability, legendary=legendary, creature_ability=creature_ability,
                any_colour=any_colour, unbounded=unb, life=(life - 0) if life is not None else None, floor=floor,
                gone=used, manning={k: who for k, who in crewed.items() if k in used})
        if p is None:
            return None
        rest_srcs = [s for s in left_srcs if s.key not in p.used]
        return rest_srcs, Counter({kk: v for kk, v in p.left.items() if v}), used | p.used

    start = _St(Counter(pool0), Counter(pool0), set(), [], [], 0, Counter())
    final = pay_pips(start, list(c.pips), c.generic)
    if final is None and c.pips:                # the surplus of one that costs mana may feed another that makes the colour
        for s in filters:
            if final is None and life_ok(start, s) and manned(start, s) and nodes[0] <= NODE_CAP:
                final = feed(start, s, lambda st: pay_pips(st, list(c.pips), c.generic))
    if final is None:
        return None
    words: list[str] = []
    spent = pool0 - final.pool
    used_words = Counter()
    for col in "CWUBRG":
        n = min(spent[col], pool0[col] - fresh0[col])
        used_words[col] = n
    # pool words in pip order is not needed by the engine: colours, then colourless
    for col in WUBRG + "C":
        words += [POOL_WORDS[col]] * used_words[col]
    entries = [t[0].entry for t in final.taps]
    colours = []
    order: list[str] = []
    if any(s.cost.total for s, _c in final.taps):       # one that costs mana, then what feeds it: else the outer cost takes that
        named = Counter(used_words)
        for what, i in final.seq:
            if what == "tap":
                order.append(final.taps[i][0].entry)
            elif what == "word" and named[i] > 0:
                named[i] -= 1
                order.append(POOL_WORDS[i])
    for s, col in [final.taps[i] for what, i in final.seq if what == "out"]:    # asked when its mana is made
        if s.prompt:
            colours.append(col or ("G" if "G" in s.colours else sorted(s.colours - {"C"})[0] if s.colours - {"C"}
                                   else "C"))
    stood = Counter({k: v for k, v in final.pool.items() if v > 0})
    left = Counter()
    for u in final.extras:
        if isinstance(u, tuple):
            src, col = final.taps[u[1]]
            u = frozenset(col) if col else src.units[0]
        k = "G" if "G" in u else ("C" if "C" in u else sorted(u)[0])
        left[k] += 1
    if left and len(final.taps) > 1 and not order and not fresh0 and not final.unb:
        def keeps_all(over: Counter) -> bool:
            rest, pool1, used = [s for s in srcs if s.key not in final.used], stood + over, final.used | gone
            for k in keeps:
                got = _pay_rest(k, rest, pool1, used)
                if got is None:
                    return False
                rest, pool1, used = got
            return True
        got = _surplus_order(c, used_words, final.taps, left, keeps_all if keeps else None)
        if got is not None:
            seq, left = got
            if seq:
                order = words + [final.taps[i][0].entry for i in seq]
                colours = [_asked(*final.taps[i]) for i in seq if final.taps[i][0].prompt]
    return Payment(words, entries, colours, set(final.used), stood + left, final.life, Counter(final.unb),
                   [(t[0], t[1]) for t in final.taps], order)


def _any_made(s: Source) -> bool:
    """Kinnan's one more from a tap that makes different types (Simic Signet's {G}{U}): one of any of them."""
    return s.extra and len(set(s.units)) > 1 and all(len(u) == 1 for u in s.units)


def _asked(s: Source, col: str) -> str:
    return col or ("G" if "G" in s.colours else sorted(s.colours - {"C"})[0] if s.colours - {"C"} else "C")


def _surplus_order(c: Cost, words: Counter, taps: list, left: Counter,
                   good: Callable[[Counter], bool] | None = None) -> tuple[list[int], Counter] | None:
    """The order the engine must meet the taps in for ``left`` to be what they leave, and what they do leave. The engine spends a
    tap's mana on whatever is still owed at once, coloured pips first: a spare blue made before the generic part is paid is gone
    (tr-r13 fresh-05: Birds of Paradise named before Grim Monolith left three colourless, and Fabricate had no blue). [] when the
    order written already does it. When none does: one whose rest is ``good`` (pays what is kept), and the most of ``left``, colours
    before colourless. None when a tap's mana is more than this can tell."""
    first = sorted(range(len(taps)), key=lambda i: taps[i][0].sac)         # as plan_of writes them
    made = []
    for i in first:
        s, col = taps[i]
        if _any_made(s) or len(s.units) > 1 and not s.one and any(len(u) > 1 for u in s.units):
            return None
        got = [col if col in u else "G" if "G" in u else "C" if "C" in u else min(u) for u in s.units]
        made.append("".join(got + got[:1] * bool(s.extra)))
    pips, generic = list(c.pips), c.generic
    for col, n in words.items():
        for _ in range(n):
            p = next((p for p in pips if col in p), None)
            if p is not None:
                pips.remove(p)
            else:
                generic -= 1
    rests = _rests(tuple(made), tuple("".join(sorted(p)) for p in pips), generic)
    if not rests or rests[0][0] != tuple(range(len(first))):
        return None                         # the order written pays nothing here: more than this can tell
    want = "".join(m * left[m] for m in sorted(left) if left[m] > 0)
    for seq, rest in rests:
        if rest == want:
            return ([first[i] for i in seq] if seq != rests[0][0] else []), left
    best: tuple = ()
    for n, (seq, rest) in enumerate(rests):
        got = Counter(rest)
        both = got & left
        rank = (good is None or good(got), sum(both.values()) - both["C"], len(rest) - got["C"], -n)
        if not best or rank > best[0]:
            best = (rank, seq, got)
    return ([first[i] for i in best[1]] if best[1] != rests[0][0] else []), best[2]     # the later steps are promised only what is left


@lru_cache(maxsize=65536)
def _rests(made: tuple, pips: tuple, generic: int) -> tuple:
    """Each different rest that some order of these taps leaves, with the first order that leaves it: the order given comes first,
    if it pays. ``made``: the mana of each tap; pips and rests as sorted letters."""
    n = len(made)
    orders = itertools.permutations(range(n)) if n <= 5 else (tuple(range(n)), tuple(sorted(range(n), key=lambda i: set(made[i]) != {"C"})))
    out: dict[str, tuple] = {}
    for seq in orders:
        owed, gen, pool = list(pips), generic, ""
        for i in seq:
            pool += made[i]
            for p in list(owed):
                m = next((m for m in p if m in pool), None)
                if m is not None:
                    pool = pool.replace(m, "", 1)
                    owed.remove(p)
            for m in "CBUWGR" if gen > 0 else "":                          # ManaCostImpl.assignGeneric
                k = min(gen, pool.count(m))
                pool = pool.replace(m, "", k) if k else pool
                gen -= k
        if not owed and gen <= 0:
            out.setdefault("".join(sorted(pool)), seq)
        elif not out:
            return ()
    return tuple((seq, rest) for rest, seq in out.items())


def payable(cost: str | Cost, sources: Iterable[Source], pool: Counter | dict | None = None, **kw: Any) -> bool:
    return pay(cost, sources, pool, **kw) is not None


# ---- plans and unbounded mana -------------------------------------------------------------------------------------

def plan_units(plan: str, sources: Iterable[Source]) -> list[Unit] | None:
    """The units a mana_plan's entries make (pool words by colour), or None when an entry names no known source."""
    by_entry: dict[str, list[Source]] = {}
    for s in sources:
        by_entry.setdefault(s.entry, []).append(s)
        by_entry.setdefault(s.id, []).append(s)
    out: list[Unit] = []
    for e in (e for e in plan.split(",") if e):
        if e.isupper():
            if e not in WORD_COLOUR:
                return None
            out.append(frozenset(WORD_COLOUR[e]))
            continue
        opts = by_entry.get(e)
        if not opts:
            return None
        if ":" in e:
            s = opts[0]
            out += list(s.units)
        else:
            # XMage picks the ability: any colour one of them makes, as many units as the largest
            best = max(opts, key=lambda s: len(s.units))
            cols = frozenset().union(*(u for s in opts for u in s.units))
            out += [cols] * len(best.units)
    return out


def plan_pays(plan: str, sources: Iterable[Source], cost: str | Cost) -> bool | None:
    """Whether the taps a mana_plan names pay ``cost`` (None when an entry cannot be judged)."""
    sources = list(sources)
    units = plan_units(plan, sources)
    if units is None:
        return None
    c = parse(cost)
    named = {e.partition(":")[0] for e in plan.split(",") if e and not e.isupper()}
    crews = {s.key: s.crew for s in sources if s.crew is not None and s.key in named}
    if crews and len(frozenset().union(*crews.values()) - named) < len(crews):
        return False                # Springleaf Drum and the only creature it could tap (tr-r10e seen-09: Kinnan was undone)
    return pay_units(units, c.pips, c.generic) is not None


@dataclass(frozen=True)
class Mana:
    """A resource a module produces (brief s.3): ``kind`` 'G', 'C' or 'FLEX' for unbounded engines (never
    interchangeable: unbounded green pays no blue pip, unbounded colourless no coloured pip), or a colour letter;
    ``n`` None when unbounded this turn."""
    kind: str
    n: int | None = None

    @property
    def unbounded(self) -> bool:
        return self.n is None

    def pays(self, pip: frozenset) -> bool:
        if self.kind == "FLEX":
            return True
        if self.kind == "C":
            return pip == COLOURLESS
        return self.kind in pip


def unbounded_covers(kinds: Iterable[str], cost: str | Cost) -> tuple[bool, list[str]]:
    """Whether unbounded supplies of ``kinds`` alone pay ``cost``; the pips they leave unpaid (by colour)."""
    c = parse(cost)
    have = [Mana(k) for k in kinds]
    missing = ["".join(sorted(p)) for p in c.pips if not any(m.pays(p) for m in have)]
    return (not missing and (bool(have) or c.generic == 0)), missing


def replace_units(s: Source, units: tuple) -> Source:
    return replace(s, units=units)


# ---- the bridge's mana_plan ---------------------------------------------------------------------------------------

def plan_of(p: Payment, *, words: bool = True) -> str | None:
    """A payment as the bridge's mana_plan: pool words, then taps, sacrificed sources last (an artifact leaving first
    can switch off Mox Opal's metalcraft: competitive.mana.explicit_mana_plan). None when a tap cannot be named."""
    if not p.explicit:
        return None
    if p.order:
        return ",".join(e for e in p.order if words or e not in POOL_WORDS.values()) or None
    taps = [t for t, _c in p.taps]
    order = sorted(range(len(taps)), key=lambda i: taps[i].sac)
    return ",".join((p.words if words else []) + [taps[i].entry for i in order]) or None


def explicit_plan(ctx: Any, cost: str | Cost, *, exclude: Iterable[str] = (), ability: bool = False,
                  legendary: bool = False, creature_ability: bool = False, any_colour: bool = False,
                  keep: Iterable[str | Cost] = (), with_pool: bool = False) -> str | None:
    """An explicit mana_plan of ``cost`` from our untapped sources (and the pool with ``with_pool``), or None."""
    c = parse(cost)
    if not c.total:
        return None
    p = pay(c, read(ctx, exclude=exclude, hand=True), floating(ctx) if with_pool else None, keep=keep, ability=ability,
            legendary=legendary, creature_ability=creature_ability, any_colour=any_colour)
    return plan_of(p) if p is not None else None


# ---- unit lists (counting consumers: sisay_dev, optional payments, the keep rule) --------------------------------

def group_units(srcs: Iterable[Source]) -> list[tuple[str, list[Unit]]]:
    """(name, units) per permanent: its largest production, single-unit alternatives merged into one unit of either
    colour (Tropical Island: one {G, U} unit), and Kinnan's one extra a tap (of the source's colour when it makes one
    colour, else a generic unit: its colour is the one the first unit made)."""
    by: dict[str, list[Source]] = {}
    for s in srcs:
        if s.cost.total:
            continue                # a filter nets nothing a count can rely on without its input
        if s.spend in ("other", "creature_ability"):
            continue                # Cavern of Souls' chosen type is not observed (its {C} line counts); Shang-Chi's
            #                         mana casts no spell (pay(..., creature_ability=True) still uses it)
        by.setdefault(s.key, []).append(s)
    out = []
    for _k, alts in by.items():
        longest = max(len(s.units) for s in alts)
        if longest == 0:
            continue
        tops = [s for s in alts if len(s.units) == longest]
        if longest == 1 and len(tops) > 1:
            units = [frozenset().union(*(s.units[0] for s in tops))]
        else:
            units = list(max(tops, key=lambda s: sum(len(u) for u in s.units)).units)
        if any(s.extra for s in tops):
            units.append(units[0] if len(units[0]) == 1 else GENERIC)
        out.append((alts[0].name, units))
    return out


def pool_units(pool: Counter | dict) -> list[Unit]:
    out: list[Unit] = []
    for c, n in (pool or {}).items():
        if c in POOL_WORDS:
            out += [frozenset(c)] * int(n)
    return out
