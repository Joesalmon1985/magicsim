"""Exact mana planning for CCA-001.

Replaces the generalist's colourless affordability count ("untapped lands + rocks") where a decision depends on
exact costs. Each untapped mana source this seat controls is read from the rules lines the seat can see on that
permanent ("{T}: Add {U} or {B}", "{T}: Add one mana of any color", "{T}: Add {G} for each creature you
control", ...), so granted abilities (Cryptolith Rite, Enduring Vitality) count too. A cost is affordable when its
coloured pips can be matched to individual mana units (bipartite matching) and the remaining units cover the
generic part. Unlimited colourless mana is never treated as coloured mana.

Everything here reads seat-visible information only: our own battlefield, our own hand and public card text.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable

COLORS = "WUBRG"
ANY = frozenset(COLORS)
_PIP = re.compile(r"\{([^}]+)\}")
_ADD = re.compile(r"add ((?:\{[^}]+\})+)", re.I)


@dataclass(frozen=True)
class Unit:
    """One mana a source can produce; ``colors`` is the set it may be (C means colourless only)."""

    source: str
    colors: frozenset[str]
    restricted: str = ""          # "legendary", "creature_ability", "creature_type": only for such costs


@dataclass
class Cost:
    pips: list[frozenset[str]] = field(default_factory=list)   # each coloured/hybrid/colourless-specific pip
    generic: int = 0
    phyrexian: int = 0            # pips payable with 2 life instead
    x: int = 0                    # number of {X} symbols

    @property
    def total(self) -> int:
        return len(self.pips) + self.generic

    def __str__(self) -> str:
        return f"{self.generic}+" + "".join("".join(sorted(p)) if len(p) == 1 else "(" + "/".join(sorted(p)) + ")"
                                             for p in self.pips)


def parse_cost(cost: str | None, x_value: int = 0) -> Cost:
    """'{2}{U}{U}' -> Cost(pips=[U,U], generic=2). Hybrid '{B/G}' -> pip {B,G}; '{2/W}' counts as generic 2 or W
    (we treat it as W); Phyrexian '{U/P}' -> a U pip that may be paid with life; '{C}' -> a colourless-only pip."""
    c = Cost()
    for sym in _PIP.findall(cost or ""):
        s = sym.upper()
        if s.isdigit():
            c.generic += int(s)
        elif s == "X":
            c.x += 1
            c.generic += x_value
        elif s in COLORS:
            c.pips.append(frozenset(s))
        elif s == "C":
            c.pips.append(frozenset("C"))
        elif "/P" in s:
            col = s.replace("/P", "")
            c.pips.append(frozenset(col))
            c.phyrexian += 1
        elif "/" in s:
            parts = [p for p in s.split("/") if p in COLORS]
            if parts:
                c.pips.append(frozenset(parts))
            else:
                c.generic += 1
        elif s in ("S",):
            c.generic += 1
    return c


def _symbols_to_units(source: str, syms: str, restricted: str = "") -> list[Unit]:
    out = []
    for s in _PIP.findall(syms):
        s = s.upper()
        if s.isdigit():
            out.extend(Unit(source, frozenset("C"), restricted) for _ in range(int(s)))
        elif s in COLORS or s == "C":
            out.append(Unit(source, frozenset(s), restricted))
    return out


def source_options(name: str, rules: Iterable[str], *, creatures: int = 1, greatest_power: int = 0,
                   identity: frozenset[str] = ANY, devotion_any: bool = False,
                   opposing_lands: bool = True) -> list[list[Unit]]:
    """Alternative productions of one untapped source (one list of units per mana ability), from its rules lines.

    Only abilities whose cost is just {T} (optionally with life payment) are counted: an ability that needs other
    mana ({1}, {T}: Add {G}{U}) is a filter, counted as net +1 of either colour."""
    opts: list[list[Unit]] = []
    for raw in rules:
        line = raw.replace("{this}", name)
        low = line.lower()
        if "add" not in low or ":" not in line:
            continue
        cost_part, _, effect = line.partition(":")
        cost_low = cost_part.lower()
        if "{t}" not in cost_low and not cost_low.strip().startswith("tap an untapped"):
            continue
        if "sacrifice" in cost_low and "lotus petal" not in low and "treasure" not in name.lower():
            # fetch lands etc. are not mana sources; Lotus Petal and Treasures are one-shot sources
            if "add" not in effect.lower():
                continue
        restricted = ""
        el = effect.lower()
        if "spend this mana only" in el:
            if "legendary" in el:
                restricted = "legendary"
            elif "abilities of creature" in el or "activate abilities" in el:
                restricted = "creature_ability"
            elif "creature spell of the chosen type" in el:
                restricted = "creature_type"
            else:
                restricted = "other"
        extra_generic = sum(int(s) for s in _PIP.findall(cost_part) if s.isdigit())
        if "a land an opponent controls could produce" in el:
            if opposing_lands:      # Exotic Orchard, Fellwar Stone: nothing without an opposing land (gate run g1,
                opts.append([Unit(name, ANY, restricted)])  # BlueFarm g03-c451 against inert seats)
            continue
        if "one mana of any color" in el or "one mana of any one color" in el:
            colors = identity if "commander's color identity" in el else ANY
            opts.append([Unit(name, frozenset(colors), restricted)])
            continue
        if "two mana of any one color" in el:
            opts.append([Unit(name, ANY, restricted), Unit(name, ANY, restricted)])
            continue
        if "three mana of any one color" in el:
            opts.append([Unit(name, ANY, restricted)] * 3)
            continue
        m = re.search(r"add x mana in any combination of colors, where x is the greatest power", el)
        if m:
            opts.append([Unit(name, ANY, restricted)] * max(0, greatest_power))
            continue
        m = re.search(r"add \{(\w)\} for each creature you control", el)
        if m:
            opts.append([Unit(name, frozenset(m.group(1).upper()), restricted)] * max(0, creatures))
            continue
        if "for each color among permanents you control" in el:
            opts.append([Unit(name, frozenset(c), restricted) for c in sorted(identity)])
            continue
        if "of any color among legendary creatures" in el:
            opts.append([Unit(name, frozenset(identity), restricted)])
            continue
        ma = _ADD.search(effect)
        if not ma:
            continue
        units = _symbols_to_units(name, ma.group(1), restricted)
        if not units:
            continue
        # " {T}: Add {B} or {R}." lines are printed as separate abilities by XMage; "Add {G}{U}" is one bundle
        if extra_generic:
            # filter (Simic Signet): pays extra_generic from elsewhere; net gain len(units)-extra_generic, any of them
            net = max(0, len(units) - extra_generic)
            cols = frozenset(c for u in units for c in u.colors)
            opts.append([Unit(name, cols, restricted)] * net)
        else:
            opts.append(units)
    return opts


@dataclass
class ManaSource:
    id: str
    name: str
    options: list[list[Unit]]
    nonland: bool = True
    one_shot: bool = False       # Lotus Petal, Treasure, LED: sacrificed when used

    @property
    def best_amount(self) -> int:
        return max((len(o) for o in self.options), default=0)


def _match(pips: list[frozenset[str]], units: list[Unit]) -> tuple[bool, list[int]]:
    """Bipartite matching of pips to units (Kuhn's algorithm). Returns (all matched, unit indexes used)."""
    owner: dict[int, int] = {}

    def try_pip(i: int, seen: set[int]) -> bool:
        for j, u in enumerate(units):
            if j in seen or not (pips[i] & u.colors):
                continue
            seen.add(j)
            if j not in owner or try_pip(owner[j], seen):
                owner[j] = i
                return True
        return False

    # most constrained pips first
    order = sorted(range(len(pips)), key=lambda i: len(pips[i]))
    for i in order:
        if not try_pip(i, set()):
            return False, list(owner)
    return True, list(owner)


@dataclass
class ManaPlan:
    """The mana this seat could make right now from untapped sources (plus listed hand resources)."""

    sources: list[ManaSource]
    life: int = 40
    kinnan: bool = False          # Kinnan, Bonder Prodigy: +1 mana per nonland permanent tapped for mana

    def units(self, *, legendary: bool = False, creature_ability: bool = False,
              exclude: set[str] | None = None) -> list[Unit]:
        """One unit list choosing, per source, its largest production (ties: the most flexible)."""
        out: list[Unit] = []
        for s in self.sources:
            if exclude and (s.id in exclude or s.name in exclude):
                continue
            usable = []
            for opt in s.options:
                ok = [u for u in opt if not u.restricted
                      or (u.restricted == "legendary" and legendary)
                      or (u.restricted == "creature_ability" and creature_ability)]
                usable.append(ok)
            if not usable:
                continue
            longest = max(len(o) for o in usable)
            if longest == 0:
                continue
            tops = [o for o in usable if len(o) == longest]
            if longest == 1 and len(tops) > 1:
                # "{T}: Add {B}." / "{T}: Add {R}." are alternatives of one mana: one unit of either colour
                merged = frozenset(c for o in tops for c in o[0].colors)
                best = [Unit(s.name, merged)]
            else:
                best = max(tops, key=lambda o: sum(len(u.colors) for u in o))
            out.extend(best)
            if self.kinnan and s.nonland and best:
                out.append(Unit(s.name + " (Kinnan)", best[0].colors))
        return out

    @property
    def total(self) -> int:
        return len(self.units())

    def colors_available(self) -> set[str]:
        return {c for u in self.units() for c in u.colors if c in COLORS}

    def can_pay(self, cost: Cost | str, *, legendary: bool = False, creature_ability: bool = False,
                reserve: Cost | None = None, exclude: set[str] | None = None) -> bool:
        """Can we pay ``cost`` (and, if given, still pay ``reserve`` afterwards) from the sources at once?"""
        if isinstance(cost, str):
            cost = parse_cost(cost)
        pips = list(cost.pips)
        generic = cost.generic
        if reserve is not None:
            pips += list(reserve.pips)
            generic += reserve.generic
        units = self.units(legendary=legendary, creature_ability=creature_ability, exclude=exclude)
        # Phyrexian pips may be paid with 2 life each while life stays comfortable.
        life_pips = 0
        if cost.phyrexian and self.life > 12:
            life_pips = min(cost.phyrexian, max(0, (self.life - 10) // 2))
        if len(units) + life_pips < len(pips) + generic:
            return False
        ok, used = _match(pips, units)
        if not ok:
            if not life_pips:
                return False
            # drop up to life_pips unmatched phyrexian-able pips and retry
            for k in range(1, life_pips + 1):
                ok, used = _match(pips[k:], units)
                if ok:
                    pips = pips[k:]
                    break
            if not ok:
                return False
        left = len(units) - len(used)
        return left >= generic

    def shortfall(self, cost: Cost | str) -> dict[str, int]:
        """What is missing for ``cost``: {'total': n, colour: n} (0s when affordable)."""
        if isinstance(cost, str):
            cost = parse_cost(cost)
        units = self.units()
        miss = {"total": max(0, cost.total - len(units))}
        for col in COLORS + "C":
            need = sum(1 for p in cost.pips if p == frozenset(col))
            have = sum(1 for u in units if col in u.colors)
            if need > have:
                miss[col] = need - have
        return miss


def build_plan(view, catalogue=None, identity: str = "") -> ManaPlan:
    """The ManaPlan for this seat's untapped permanents (summoning-sick creatures cannot tap unless hasted)."""
    me = view.me
    names = {p.name for p in me.battlefield}
    creatures = sum(1 for p in me.battlefield if p.is_creature)
    greatest = max((p.power for p in me.battlefield if p.is_creature), default=0)
    ident = frozenset(identity) if identity else ANY
    haste_all = "Samut, Hazoret's Champion" in names
    ability_haste = bool(names & {"Shang-Chi, Master of Kung Fu", "Tyvar, Jubilant Brawler"})
    sources: list[ManaSource] = []
    opposing_lands = any(q.is_land for o in view.opponents for q in o.battlefield)
    artifacts = sum(1 for q in me.battlefield if "Artifact" in ((q.card or {}).get("types") or []))
    for p in me.battlefield:
        if p.tapped:
            continue
        # gate run g1 (BlueFarm g03-c451, g04-61cc): about 30 spells chosen and never paid for, counting mana
        # from Mox Opal without metalcraft and from Lion's Eye Diamond, which the pilot never sacrifices
        if p.name == "Mox Opal" and artifacts < 3:
            continue
        if p.name == "Lion's Eye Diamond":
            continue
        if p.is_creature and p.summoning_sick and not (haste_all or ability_haste or p.has("haste")):
            continue
        rules = list(p.rules) or list((p.card or {}).get("rules", []))
        opts = source_options(p.name, rules, creatures=creatures, greatest_power=greatest, identity=ident,
                              opposing_lands=opposing_lands)
        if not opts:
            continue
        # a land creature (Dryad Arbor) is a land: no extra mana from Kinnan (gate run g1, RogThras g03-0b18: one
        # phantom mana, and Finale of Devastation's X one too high five turns running)
        land = p.is_land or "Land" in ((p.card or {}).get("types") or [])
        sources.append(ManaSource(id=p.id, name=p.name, options=opts, nonland=not land,
                                  one_shot=p.name in ("Lotus Petal", "Lion's Eye Diamond") or "Treasure" in p.name))
    return ManaPlan(sources=sources, life=me.life, kinnan="Kinnan, Bonder Prodigy" in names)


# Mana that cards in hand can add this turn without a land drop (fast mana): name -> (cost, produced units).
HAND_FAST_MANA: dict[str, tuple[str, str]] = {
    "Lotus Petal": ("", "any"),
    "Chrome Mox": ("", "any"),          # needs an imprint card; counted as one coloured mana
    "Mox Diamond": ("", "any"),         # needs a land to discard
    "Mox Opal": ("", "any"),            # needs metalcraft (checked by the caller)
    "Mox Amber": ("", "legendary"),     # colours of our legendary creatures
    "Dark Ritual": ("{B}", "{B}{B}{B}"),
    "Cabal Ritual": ("{1}{B}", "{B}{B}{B}"),
    "Culling the Weak": ("{B}", "{B}{B}{B}{B}"),
    "Rite of Flame": ("{R}", "{R}{R}"),
    "Simian Spirit Guide": ("", "{R}"),
    "Elvish Spirit Guide": ("", "{G}"),
    "Sol Ring": ("{1}", "{C}{C}"),
    "Mana Vault": ("{1}", "{C}{C}{C}"),
}


def hand_fast_mana_units(view, plan: ManaPlan, protect: frozenset[str] | set[str] = frozenset()
                         ) -> tuple[list[Unit], list[str]]:
    """Net extra units cards in hand could add this turn (deterministic, conservative). `protect` names cards that
    must not pay a cost (combination pieces): Chrome Mox counts only with something else to imprint. Culling the Weak
    needs a creature to sacrifice."""
    units: list[Unit] = []
    used: list[str] = []
    artifacts = sum(1 for p in view.me.battlefield if "Artifact" in ((p.card or {}).get("types") or []))
    legend_colors = set()
    for p in view.me.battlefield:
        card = p.card or {}
        if p.is_creature and "Legendary" in (card.get("supertypes") or []):
            legend_colors.update(card.get("color_identity") or [])
    for h in view.hand:
        spec = HAND_FAST_MANA.get(h.name)
        if not spec:
            continue
        cost, prod = spec
        if h.name == "Mox Opal" and artifacts < 2:
            continue
        if h.name == "Mox Diamond" and not any(x.is_land for x in view.hand):
            continue
        if h.name == "Chrome Mox" and not any(not x.is_land and x.name != "Chrome Mox" and x.name not in protect
                                              and "Artifact" not in ((x.card or {}).get("types") or [])
                                              for x in view.hand):
            continue
        if h.name == "Culling the Weak" and not any(p.is_creature for p in view.me.battlefield):
            continue
        if prod == "any":
            gain = [Unit(h.name, ANY)]
        elif prod == "legendary":
            if not legend_colors:
                continue
            gain = [Unit(h.name, frozenset(legend_colors))]
        else:
            gain = _symbols_to_units(h.name, prod)
        c = parse_cost(cost)
        net = len(gain) - c.total
        if net <= 0:
            continue
        units.extend(gain[:net] if c.total else gain)
        used.append(h.name)
    return units, used



def _pay_from(units: list[Unit], cost: Cost) -> list[Unit] | None:
    """The units left after paying `cost` from `units` (coloured pips matched first), or None."""
    pips = list(cost.pips)
    if len(units) < len(pips) + cost.generic:
        return None
    ok, used = _match(pips, units)
    if not ok:
        return None
    left = [u for j, u in enumerate(units) if j not in set(used)]
    if len(left) < cost.generic:
        return None
    # generic from the least flexible units
    left.sort(key=lambda u: (len(u.colors), u.source))
    return left[cost.generic:]


def can_pay_with_hand(plan: ManaPlan, cost: Cost | str, cards: list[str]) -> bool:
    """Can we pay `cost` after casting the fast-mana cards in hand, each paid from what we have at that point? The
    sources tapped for a Cabal Ritual are not there for the line (iteration 08, pod 3 g01-0856: Blue Farm counted
    Cabal Ritual's net B toward Thassa's Oracle's {U}{U}, called oracle_pact ready and burned the Ritual)."""
    if isinstance(cost, str):
        cost = parse_cost(cost)
    units = plan.units()
    if plan.can_pay(cost):
        return True
    for name in cards:
        spec = HAND_FAST_MANA.get(name)
        if not spec:
            continue
        c, prod = spec
        rest = _pay_from(units, parse_cost(c))
        if rest is None:
            continue
        gain = [Unit(name, ANY)] if prod in ("any", "legendary") else _symbols_to_units(name, prod)
        units = rest + gain
        if _pay_from(units, cost) is not None:
            return True
    return False


_FILTER_RE = re.compile(r"^\s*\{\d+\}\s*,\s*\{t\}\s*:\s*add", re.I)


def is_filter_source(rules: Iterable[str]) -> bool:
    """A mana ability that costs mana besides {T} ('{1}, {T}: Add {G}{U}', Simic Signet and the other Signets)."""
    return any(_FILTER_RE.match(str(r)) for r in rules)


def filter_mana_plan(view, plan: ManaPlan, cost: Cost | str, *, legendary: bool = False) -> str | None:
    """The bridge's mana_plan for a spell whose cost needs a filter source (a Signet), else None.

    The bridge's auto-tap never activates a mana ability that costs mana (BridgeDecisionFlowService
    handleGamePlayManaAuto skips '{1}, {T}: Add ...'), and cancels the spell once its other sources run out: gate
    run g1 (Kinnan g04-5c73) failed Kinnan, Wan Shi Tong, Mirrormade, Reshape and Finale of Devastation every turn
    for rounds 6-8 because their blue or their last mana could only come from Simic Signet. The plan taps each
    untapped filter first, paying its {1} from a colourless-only source where there is one; auto-tap pays the
    rest. X costs always get the plan (the X we announce counts the filter's mana)."""
    if isinstance(cost, str):
        has_x = "{X}" in cost.upper()
        cost = parse_cost(cost)
    else:
        has_x = False
    perms = {p.id: p for p in view.me.battlefield}
    filters = [s for s in plan.sources
               if s.id in perms and is_filter_source(list(perms[s.id].rules) or (perms[s.id].card or {}).get("rules", []))]
    if not filters:
        return None
    if not has_x and plan.can_pay(cost, legendary=legendary, exclude={s.id for s in filters}):
        return None     # the other sources pay it: auto-tap manages alone
    if not has_x and not plan.can_pay(cost, legendary=legendary):
        return None     # not payable at all: nothing a plan can fix
    colourless = [s for s in plan.sources if s not in filters and s.options
                  and all(u.colors <= frozenset("C") for o in s.options for u in o) and not s.one_shot]
    entries: list[str] = []
    for f in filters:
        entries.append(f.id)
        if colourless:
            entries.append(colourless.pop(0).id)
    return ",".join(entries)
