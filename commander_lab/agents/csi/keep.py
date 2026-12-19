"""The opening-hand keep rule shared by every CSI config (BlueFarm, Kinnan, RogThras, Sisay).

It reads only what the seat sees at the mulligan prompt: the hand, the deck's own list, the commander's colours and
the size of the hand being judged. It never looks at the library's order or at later draws.

The rule can only ask for a mulligan or insist on a keep; "None" leaves the decision to the pilot's own logic (the
Blue Farm planner, the reference's cedh_mulligan score). The reasons are the ones a cEDH player would give:

  * floor: a hand of four cards or fewer is always kept (mulligan to oblivion loses more than it fixes);
  * no mana: no land that makes mana and no free mana source is a mulligan (down to five cards);
  * one land: refused on the free first seven unless cheap accelerants give two further mana sources, one castable on
    turn 1 from the land, and two cards cast by turn 3 (or a tutor / win-line piece comes with a turn-1 source);
    on the paid second seven only with no other mana source at all; never at six cards or fewer (F-040, loosened
    after tr-r03's mulligan chains);
  * colours (six or seven cards): nothing in the hand can be paid for in colour by the lands and mana pieces in it,
    whatever the turn, is a mulligan (F-070);
  * five cards: only a hand with no mana at all goes back; six or five cards with two mana lands and two cards
    castable by turn 3 are never thrown back (F-076);
  * the paid second seven (I-035 / F-076): a mulligan swaps this hand for a random six, which has about 2.4 lands and
    four spells, so a seven with two mana lands is kept when it casts three plays by turn 3 (two, when one is a cheap
    card-draw engine). A partner commander castable by turn 3 is a play: the commander is the first thing it casts.

Mana is counted per unit with its colours: a Gemstone Caverns or Cavern of Souls is colourless, Gaea's Cradle makes
nothing without a creature, Chrome Mox needs a coloured nonartifact card to exile, Mox Diamond a land to discard,
dorks wait a turn, rituals and Lotus Petal are one-shot and never count as a second source.

Arcane Signet, the Signets and the Talismans cost {2}: they are cast only from two mana (two lands, or a land and Sol
Ring or a Mox), never from one land alone, so a one-lander holding only a Signet gets no turn-2 mana from it and it is
not counted; with Sol Ring or a Mox beside the land it is. Lion's Eye Diamond counts only in the Breach line (_led_line).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from itertools import combinations, permutations
from typing import Any, Iterable

ALL = frozenset("WUBRG")
C = frozenset("C")
SYM = re.compile(r"\{([^}]+)\}")

# lands whose catalogue "any colour" is not usable for a spell in the hand
COLOURLESS_LANDS = {"Gemstone Caverns", "Cavern of Souls", "Talon Gates of Madara"}
# free or one-shot mana, never counted as a persistent source
BURSTS = {"Lotus Petal": (0, "", ["any"]), "Dark Ritual": (1, "B", ["B", "B", "B"]), "Cabal Ritual": (2, "1B", ["B", "B", "B"]),
          "Rite of Flame": (1, "R", ["R", "R"]), "Elvish Spirit Guide": (0, "", ["G"]), "Simian Spirit Guide": (0, "", ["R"])}
# cards that tap for mana only under a condition the opening hand does not meet (not counted, not a play)
CONDITIONAL = {"Mox Amber", "Springleaf Drum", "Cryptolith Rite", "Deathrite Shaman", "Lion's Eye Diamond", "Rain of Filth",
               "Culling the Weak", "Bloom Tender", "Selvala, Heart of the Wilds", "Gaea's Cradle"}


def _entry(cat: Any, name: str) -> dict[str, Any]:
    e = cat.get(name) if hasattr(cat, "get") else None
    return e or {}


def _cost(entry: dict[str, Any]) -> tuple[int, list[frozenset]]:
    """(generic, pips) of a mana cost; hybrid pips list their alternatives, Phyrexian pips are free, X is zero."""
    generic, pips = 0, []
    for s in SYM.findall(entry.get("mana_cost") or ""):
        if s.isdigit():
            generic += int(s)
        elif s.upper() == "X" or s.endswith("/P"):
            continue
        elif s == "C":
            generic += 1
        else:
            alts = frozenset(a for a in s.split("/") if a in "WUBRG")
            if alts:
                pips.append(alts)
            else:
                generic += int(s.split("/")[0]) if s.split("/")[0].isdigit() else 1
    return generic, pips


def _pay(pool: list[frozenset], generic: int, pips: list[frozenset]) -> list[frozenset] | None:
    """The pool left after paying the cost, or None. Coloured pips take the least flexible unit that fits."""
    units = sorted(pool, key=len)

    def go(i: int, left: list[frozenset]) -> list[frozenset] | None:
        if i == len(pips):
            return left[generic:] if len(left) >= generic else None
        for j, u in enumerate(left):
            if u & pips[i]:
                got = go(i + 1, left[:j] + left[j + 1:])
                if got is not None:
                    return got
        return None
    return go(0, units)


@dataclass
class Source:
    name: str
    cost: tuple[int, list[frozenset]]
    out: list[frozenset]
    creature: bool = False              # waits a turn
    burst: bool = False                 # one shot: Lotus Petal, rituals, the Monoliths, Mana Vault
    note: str = ""


@dataclass
class Verdict:
    mulligan: bool
    why: str
    level: str = ""                     # the clause that decided


@dataclass
class HandReport:
    n: int
    lands: int                          # land cards that make mana from turn 1-2 on their own
    land_cards: int
    sources: list[str] = field(default_factory=list)       # persistent non-land mana the hand can cast by turn 2
    t1_sources: list[str] = field(default_factory=list)    # of those, castable on turn 1
    bursts: list[str] = field(default_factory=list)
    plays: dict[int, list[str]] = field(default_factory=dict)   # turn -> cards castable that turn (not mana pieces)
    colours: str = ""                   # colours the lands and sources can make by turn 3
    colour_ok: list = field(default_factory=list)   # nonland cards and commanders the hand's colours pay for
    feasible: list[str] = field(default_factory=list)   # cards whose coloured pips the hand's mana can make at all
    cmdr_plays: list[str] = field(default_factory=list)  # commanders (cost over 0) the turn-3 mana casts
    engines: list[str] = field(default_factory=list)     # castable-by-turn-3 card-draw cards in the hand


class KeepRule:
    """Built once per deck: the catalogue, the deck's lands and the commander colours."""

    def __init__(self, catalogue: Any, deck_cards: Iterable[str] = (), commanders: Iterable[str] = (), params: Any = None):
        self.cat = catalogue
        self.cards = list(deck_cards or [])
        self.commanders = list(commanders or [])
        ident: set[str] = set()
        for c in self.commanders:
            ident |= set(_entry(catalogue, c).get("color_identity") or [])
        self.dc = frozenset(ident) if ident else ALL
        self.p = params or (lambda k, d: d)
        self._fetch: dict[str, frozenset] = {}
        self._pieces: set[str] | None = None

    # -- parameters -----------------------------------------------------------------------------------------
    def param(self, key: str, default: float) -> float:
        return float(self.p(key, default))

    # -- land and source models -----------------------------------------------------------------------------
    def _basic_colours(self, types: set[str]) -> frozenset:
        out: set[str] = set()
        for name in self.cards:
            e = _entry(self.cat, name)
            if "Land" in (e.get("types") or []) and set(e.get("subtypes") or []) & types:
                out |= {c for c in (e.get("produces") or []) if c in "WUBRG"}
        return frozenset(out)

    def land_units(self, name: str) -> tuple[list[frozenset], bool]:
        """(units one tap makes, enters tapped). A fetch land's unit is the colours of the deck's lands it can find."""
        e = _entry(self.cat, name)
        rules = " ".join(str(r) for r in e.get("rules") or []).lower()
        tapped = bool(e.get("enters_tapped")) and "pay 2 life" not in rules
        if name in COLOURLESS_LANDS:
            return [C], tapped
        if name == "Gaea's Cradle":
            return [], tapped
        if "add {c}{c}" in rules:
            return [C, C], tapped
        prod = [c for c in (e.get("produces") or [])]
        if "any" in prod:
            return [self.dc], tapped
        cols = frozenset(c for c in prod if c in "WUBRG")
        if cols:
            return [cols], tapped
        if "search your library" in rules and "sacrifice" in rules:
            types = set(re.findall(r"(Plains|Island|Swamp|Mountain|Forest)", " ".join(str(r) for r in e.get("rules") or [])))
            key = ",".join(sorted(types))
            if key not in self._fetch:
                self._fetch[key] = self._basic_colours(types)
            got = self._fetch[key]
            return ([got] if got else [C]), tapped
        return ([C] if "add {c}" in rules else []), tapped

    def source_of(self, name: str, hand: list[str]) -> Source | None:
        """A non-land mana source the opening hand can use, or None."""
        e = _entry(self.cat, name)
        types = e.get("types") or []
        if "Land" in types or name in CONDITIONAL:
            return None
        if name in BURSTS:
            mv, cost, outs = BURSTS[name]
            gen = sum(int(ch) for ch in cost if ch.isdigit())
            pips = [frozenset(ch) for ch in cost if ch in "WUBRG"]
            return Source(name, (gen, pips), [self.dc if o == "any" else frozenset(o) for o in outs], burst=True)
        cost = _cost(e)
        if name == "Chrome Mox":
            # imprint: a nonland, nonartifact card of colour leaves the hand
            pitch = [h for h in hand if h != name and "Land" not in (_entry(self.cat, h).get("types") or [])
                     and "Artifact" not in (_entry(self.cat, h).get("types") or []) and _cost(_entry(self.cat, h))[1]]
            if len(hand) - 1 < 3 or not pitch:
                return None
            cols = frozenset(c for h in pitch for p in _cost(_entry(self.cat, h))[1] for c in p)
            return Source(name, cost, [cols], note="exiles a coloured card")
        if name == "Mox Diamond":
            lands = [h for h in hand if "Land" in (_entry(self.cat, h).get("types") or [])]
            if len(lands) < 3:                    # the hand must keep two lands after the discard
                return None
            return Source(name, cost, [self.dc], note="discards a land")
        if name == "Mox Opal":
            arts = [h for h in hand if "Artifact" in (_entry(self.cat, h).get("types") or [])]
            return Source(name, cost, [self.dc]) if len(arts) >= 3 else None
        rules = " ".join(str(r) for r in e.get("rules") or []).lower()
        prod = set(e.get("produces") or [])
        classes = e.get("classes") or []
        if "mana_production" not in classes and "ramp" not in classes:
            return None
        mv = int(e.get("mana_value") or 0)
        creature = "Creature" in types
        if mv > 3 or (creature and mv > 2):
            return None
        if "any" in prod:
            outs = [self.dc]
        elif prod:
            outs = [frozenset(prod & ALL) or C]          # Talisman, Signet: one unit of either colour
        else:
            add = re.search(r"\{t\}[^:]*: add ((?:\{c\})+)", rules)
            if not add:
                return None
            outs = [C] * len(SYM.findall(add.group(1)))
        if "doesn't untap" in rules:                      # Mana Vault, the Monoliths: this turn's mana
            return Source(name, cost, outs, burst=True)
        return Source(name, cost, outs, creature=creature)

    # -- the turn-by-turn model -----------------------------------------------------------------------------
    def analyse(self, hand: list[str]) -> HandReport:
        cat = self.cat
        n = len(hand)
        land_names = [h for h in hand if "Land" in (_entry(cat, h).get("types") or [])]
        discard = None
        srcs = [x for x in (self.source_of(h, hand) for h in hand) if x]
        if any(x.name == "Mox Diamond" for x in srcs):
            # the least useful land goes: a tapped one, then the one making the fewest colours
            discard = sorted(land_names, key=lambda x: (not self.land_units(x)[1], sum(len(u) for u in self.land_units(x)[0])))[0]
            land_names = list(land_names)
            land_names.remove(discard)
        mana_lands = [x for x in land_names if self.land_units(x)[0]]
        pay_cards = [h for h in hand if h != discard and not any(s.name == h for s in srcs) and h not in CONDITIONAL
                     and "Land" not in (_entry(cat, h).get("types") or [])]
        rep = HandReport(n=n, lands=len(mana_lands), land_cards=len(land_names))
        # a commander that costs something is a play too (partner pairs: Thrasios, Tymna), tried with the hand's cards
        cmdrs = [c for c in self.commanders if c not in hand and sum(map(len, _cost(_entry(cat, c))[1])) + _cost(_entry(cat, c))[0] > 0]
        pay_cards = pay_cards + cmdrs
        best: dict[int, tuple[int, list[str], list[frozenset], list[str], list[str]]] = {}
        for t in (1, 2, 3):
            k = min(t, len(mana_lands))
            subsets = set(combinations(sorted(range(len(mana_lands))), k)) if mana_lands else {()}
            tried: set[tuple[str, ...]] = set()
            for sub in subsets:
                for order in permutations(mana_lands[i] for i in sub):      # which land is played first matters
                    if order in tried:
                        continue
                    tried.add(order)
                    got = self._run(list(order), srcs, pay_cards, t)
                    if t not in best or (len(got[1]), got[0], len(got[2])) > (len(best[t][1]), best[t][0], len(best[t][2])):
                        best[t] = got
            rep.plays[t] = best[t][1]
        rep.sources = best[2][3]
        rep.t1_sources = best[1][3]
        rep.bursts = [s.name for s in srcs if s.burst and s.name in BURSTS]
        cols: set[str] = set()
        for x in (mana_lands[:3]):
            for u in self.land_units(x)[0]:
                cols |= set(u) - {"C"}
        for s in srcs:
            if s.name in best[3][3]:
                for u in s.out:
                    cols |= set(u) - {"C"}
        rep.colours = "".join(sorted(cols, key="WUBRG".index))
        # colour feasibility: every land in the hand and every mana piece it can cast, cost in generic mana ignored
        everything = [u for x in mana_lands for u in self.land_units(x)[0]]
        for x in srcs:
            if x.name in best[3][3] or (x.burst and x.name in BURSTS):
                everything += x.out
        rep.engines = [h for h in best[3][1] if "card_draw" in (_entry(cat, h).get("classes") or [])]
        rep.cmdr_plays = [c for c in cmdrs if c in best[3][1]]
        rep.plays = {t: [h for h in v if h not in cmdrs] for t, v in rep.plays.items()}
        rep.feasible = [h for h in pay_cards if h not in cmdrs and _pay(everything, 0, _cost(_entry(cat, h))[1]) is not None or self._alt_cost(h, hand)]
        # the colour test also counts the hand's coloured mana pieces (Birds of Paradise, Bloom Tender) and the
        # commander; a colourless cost (Sol Ring, Springleaf Drum) proves nothing about colours: a hand that casts them in colour casts something (tr-r08 gf 2c4f Sisay row 1: four lands, Birds,
        # Bloom Tender and Mox Amber, colours WUBRG, thrown back as 'cast nothing'; it casts Sisay on turn 2)
        rep.colour_ok = [h for h in [x for x in hand if x != discard and "Land" not in (_entry(cat, x).get("types") or [])] + cmdrs
                         if _cost(_entry(cat, h))[1] and _pay(everything, 0, _cost(_entry(cat, h))[1]) is not None]
        return rep

    def _run(self, lands: list[str], srcs: list[Source], payload: list[str], turns: int):
        """Play the hand forward `turns` turns with these land drops: (n sources, castable plays on the last turn,
        pool left, persistent sources cast, ...)."""
        cast: list[Source] = []
        pending: list[tuple[int, list[frozenset]]] = []     # dorks: (turn they can tap, units)
        perm: list[frozenset] = []                           # units persistent non-creature rocks make each turn
        pool: list[frozenset] = []
        plays: set[str] = set()
        for t in range(1, turns + 1):
            pool = []
            for i, ln in enumerate(lands[:t]):
                units, tapped = self.land_units(ln)
                if tapped and i == t - 1:
                    continue
                pool += list(units)
            pool += list(perm)
            for ready, units in pending:
                if ready <= t:
                    pool += units
            if t == turns:
                plays |= self._castable(pool, srcs, payload)          # before any mana piece is cast
            progress = True
            while progress:
                progress = False
                for s in sorted((x for x in srcs if x not in cast and not (x.burst and x.name in BURSTS)),
                                key=lambda x: (x.cost[0] + len(x.cost[1]), -len(x.out))):
                    left = _pay(pool, *s.cost)
                    if left is None:
                        continue
                    cast.append(s)
                    pool = left
                    if s.burst:                   # Mana Vault, the Monoliths: this turn's mana only
                        pool = pool + list(s.out)
                    elif s.creature:
                        pending.append((t + 1, list(s.out)))
                    else:
                        perm += list(s.out)
                        pool = pool + list(s.out)
                    progress = True
                    break
        plays |= self._castable(pool, srcs, payload)
        return (len(cast), [h for h in payload if h in plays], pool, [s.name for s in cast], [])

    def _castable(self, pool: list[frozenset], srcs: list[Source], payload: list[str]) -> set[str]:
        """The payload cards this pool pays for, with one-shot bursts (Lotus Petal, rituals) added where payable."""
        spare = list(pool)
        for s in srcs:
            if s.burst and s.name in BURSTS:
                left = _pay(spare, *s.cost)
                if left is not None and len(s.out) > s.cost[0] + len(s.cost[1]):
                    spare = left + list(s.out)
        out = set()
        for h in payload:
            g, pips = _cost(_entry(self.cat, h))
            if _pay(spare, g, pips) is not None or self._alt_cost(h, payload):
                out.add(h)
        return out

    def _alt_cost(self, name: str, hand: list[str]) -> bool:
        """"Exile a blue card from your hand rather than pay" (Force of Will, Force of Negation, Commandeer): castable
        when another card of that colour is in the hand."""
        rules = " ".join(str(r) for r in _entry(self.cat, name).get("rules") or [])
        m = re.search(r"[Ee]xile (a|two) (white|blue|black|red|green) cards? from your hand", rules)
        if not m or "rather than pay" not in rules:
            return False
        letter = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}[m.group(2)]
        need = 2 if m.group(1) == "two" else 1
        return sum(1 for h in hand if h != name and any(letter in p for p in _cost(_entry(self.cat, h))[1])) >= need

    def _led_line(self, hand: list[str]) -> bool:
        """Lion's Eye Diamond is not a mana source for the keep: it taps only by discarding the hand, so it develops
        nothing (it is in CONDITIONAL). The one hand where it is mana is the deck's own Breach line (breach.py):
        a land plus Underworld Breach, LED and Brain Freeze. The land and LED's three mana (cracked while Breach is
        on the stack) pay {1}{R}; the discarded hand, Brain Freeze included, is the fuel Breach then escapes. A
        one-lander of that kind is kept; LED with anything less is judged as if LED were not there."""
        need = {"Underworld Breach", "Lion's Eye Diamond", "Brain Freeze"}
        if not need <= set(self.cards) or not need <= set(hand):
            return False
        return any("Land" in (_entry(self.cat, h).get("types") or []) and self.land_units(h)[0] for h in hand)

    def _has_piece(self, hand: list[str]) -> bool:
        """A tutor or a piece of one of the deck's win lines (data/lines)."""
        if self._pieces is None:
            pieces: set[str] = set()
            try:
                from ..competitive.plans import load_lines
                deck = set(self.cards)
                for ln in load_lines():
                    if ln.pieces and set(ln.pieces) <= deck:
                        pieces |= set(ln.pieces)
            except Exception:  # noqa: BLE001 - the tutor class alone still applies
                pass
            self._pieces = pieces
        def counts(h: str) -> bool:
            e = _entry(self.cat, h)
            if "mana_production" in (e.get("classes") or []) or h in CONDITIONAL or h in BURSTS:
                return False                          # a mana piece is not what the exemption is for
            return h in self._pieces or "tutor" in (e.get("classes") or [])
        return any(counts(h) for h in hand)

    # -- the decision ---------------------------------------------------------------------------------------
    def decide(self, hand: list[str], free: bool = False) -> Verdict | None:
        """A mulligan or a keep with the reason, or None when the pilot's own logic should decide."""
        n = len(hand)
        floor = int(self.param("csi_keep_floor", 4))
        if n <= floor:
            return Verdict(False, f"keep: {n} cards is the floor ({floor}); no further mulligan", "floor")
        rep = self.analyse(hand)
        t3 = rep.plays.get(3, [])
        mana = (f"{rep.lands} mana land(s) of {rep.land_cards}, rocks/dorks by turn 2: {rep.sources or 'none'}, "
                f"colours: {rep.colours or 'colourless only'}")
        if n <= floor + 1:
            # five cards: only a hand with no mana at all goes back (to the floor); anything that casts something stays
            if rep.lands == 0 and len(rep.t1_sources) < 2:
                return Verdict(True, f"mulligan: {n} cards and no land or free source of mana ({mana})", "no-mana")
            if rep.lands >= 2 and len(t3) >= 2:
                return Verdict(False, f"keep: {n} cards, {mana}; castable by turn 3: {t3}", "keep-small")
            return None
        if rep.lands == 0:
            return Verdict(True, f"mulligan: no land that makes mana ({mana})", "no-land")
        if rep.lands == 1:
            # one land: refused hardest while the mulligan is free (the first seven); the second seven costs a card, so
            # only a hand with no other mana at all goes back; six cards or fewer are not refused for it (tr-r03: three
            # one-land refusals in a row ended on dead fives and fours)
            down_to = int(self.param("csi_keep_one_land_down_to", 7))
            if n >= down_to:
                strict = free and n == 7
                if strict:
                    need = int(self.param("csi_keep_one_land_sources", 2))
                    ok = len(rep.sources) >= need and rep.t1_sources and len(t3) >= int(self.param("csi_keep_one_land_plays", 2))
                    if not ok and self.param("csi_keep_exempt_pieces", 1) and rep.t1_sources and \
                            self._has_piece([h for h in hand if h in rep.feasible]):
                        # a tutor or a win-line piece with a turn-1 mana source, castable in the hand's colours
                        # (tr-r08 ia 2d4b RogThras1 row 1: one blue land, Sol Ring and Petal; the exempting tutor
                        # was Chord of Calling, {X}{G}{G}{G}, with no green source but the Petal)
                        ok = True
                else:
                    ok = bool(rep.sources or rep.t1_sources or rep.bursts) or not self.param("csi_keep_one_land_paid", 1)
                if not ok and self._led_line(hand):
                    ok = True                          # land + Breach + LED + Brain Freeze: the deck's own line
                if not ok:
                    return Verdict(True, f"mulligan: one land and {'too little else' if strict else 'no other mana at all'} ({mana}; castable by turn 3: {len(t3)})", "one-land")
        if not rep.feasible and not rep.colour_ok:
            return Verdict(True, f"mulligan: the colours this hand makes cast nothing in it ({mana})", "colours")
        if n == 6 and rep.lands >= 2 and len(t3) >= 2:
            return Verdict(False, f"keep: six cards, {mana}; castable by turn 3: {t3}", "keep-six")
        if n == 7 and not free and 2 <= rep.lands <= 4 and self.param("csi_keep_paid_seven", 1):
            # the paid second seven is compared with a random six, not a free seven: a mulligan costs a card
            plays = list(t3) + rep.cmdr_plays
            need = int(self.param("csi_keep_paid_seven_plays", 3))
            if len(plays) >= need or (rep.engines and len(plays) >= need - 1):
                return Verdict(False, f"keep: paid seven (the next hand is a six), {mana}; plays by turn 3: {plays}"
                               + (f"; draw engine(s) {rep.engines}" if rep.engines else ""), "keep-paid-seven")
        return None
