"""Sisay development planner: works backwards from the loop the executor can finish (sisay_convert.py) and decides
what Sisay fetches, when she is cast, and what the mana is kept for (training round 2: F-061, F-062, F-067).

The win this module builds towards is the one ``sisay_convert`` already executes: Derevi, Empyrial Tactician and
Emiel the Blessed on the battlefield with a net-positive repeatable source (Gaea's Cradle with four or more creatures,
or Bloom Tender making four or more colours), and Sisay on the battlefield to fetch Mount Doom (or Mount Doom already
out). Once Derevi and Emiel are both out and the executor has a useful plan, this module is silent: the board is
handed over to ``sisay_convert`` unchanged.

The model (seat-visible only)
-----------------------------
* Sisay's power: the engine's own number when she is on the battlefield; otherwise 2 + the colours among our other
  legendary permanents. Her search, in the engine's words: "{W}{U}{B}{R}{G}: Search your library for a legendary
  permanent card with mana value less than {this}'s power, put that card onto the battlefield". So power p reaches
  mana value p - 1. The planner keeps the engine's surplus (counters, pumps) as a constant bonus.
* Mana: one ``unit`` per mana a source makes in one tap, as the set of colours that unit can be (a dual land
  {U, B}, a Treasure WUBRG, Sol Ring two {C} units, Gaea's Cradle one {G} per creature, Bloom Tender one unit of each
  colour it reports). Units available now: untapped, usable sources and the floating pool. Next turn: every
  source we control except sacrificial ones (Treasures, Lotus Petal: may be spent now) and tapped "doesn't untap"
  rocks (Mana Vault); plus one land from hand per turn. Payment is an exact matching of the coloured pips to units,
  then generic from the rest. With Agatha's Soul Cauldron out, Sisay's search may use any unit for any colour (it
  is an activated ability of a creature). Under a Collector Ouphe (any player's) artifacts make no mana.
* Not modelled: draws (no hindsight), Kinnan's bonus mana, Selvala's X, Shang-Chi's creature-only mana, Mox Amber,
  Chrome Mox, opposing interaction beyond the hate pieces below. Each of these only makes the plan later than the
  truth, never sooner.

The fetch-plan search
---------------------
A uniform-cost search over abstract states (turn offset, our legends on the battlefield, Sisay out or not, the
library's legends, the relevant cards in hand, the mana units left this turn). Actions: Sisay fetches a library
legend whose mana value is below her power (paid {W}{U}{B}{R}{G}); a legend, Derevi, Emiel or Bloom Tender is cast
from hand (paid by its mana cost); Sisay is cast from the command zone ({2}{W} plus tax); the turn ends (the units
refill from next turn's sources, Gaea's Cradle with the creatures then out). Candidates for a fetch are the loop
pieces (Derevi, Emiel, Gaea's Cradle) and the legends that add a colour Sisay does not have yet (one per new colour
set: a creature first, because creatures feed Gaea's Cradle). Cost order: turns first, then steps. The first goal
state found is the shortest plan; with none inside the horizon the plan is the path to the best reachable board
(pieces, then power). Every card in it comes from the decklist via the library-assumed, hand and battlefield
zones; mana values and colours from the catalogue.

Behaviour (own turn, main phase, empty stack)
---------------------------------------------
(a) Sisay is cast as soon as the engine offers her, unless a mana source in hand, cast first, makes Sisay on the
    battlefield AND a fetch payable on an earlier turn than casting Sisay now does (then that source is cast).
    While a land play is offered and the land drop is unused, the land comes first unless the plan's step is
    payable without it.
(b) The search is activated whenever the plan's next step is a fetch and the engine offers it, and also when the
    plan takes no step this turn but the search is payable (its next piece is fetched early). At "Select a
    legendary permanent card with mana value less than N" (also for searches the reference pilot started) every
    candidate is put on the board in turn and the search run from there: the shortest plan wins (ties: Mount Doom
    once the loop board is reachable). With no loop board in sight, power counts up to 5 (Emiel's mana value is 4),
    then loop pieces, Gaea's Cradle, Mount Doom, other legends, Deadpool and Ertai last. Bodies from hand are only
    pushed when the plan reaches the loop board.
(c) With the plan's next step not available now, mana goes to plan pieces in hand, then to a tutor (Demonic Tutor,
    Eladamri's Call, Worldly Tutor) for the plan's next piece, before bodies or digs.
(d) In our upkeep and draw step a tutor that would leave the plan's main-phase step (Sisay's cast or her search)
    unpayable is vetoed.
(e) The plan's step is recommended at level 5, above the reference pilot's bodies and digs (level 6).
Interactive mode: an opposing Opposition Agent on the battlefield (BlueFarm's list) makes every search ours give
the card to its controller: no search and no library tutor, and the reference's own activations are vetoed. An
opposing Collector Ouphe (RogThras's list) removes our artifacts from the mana model. Grand Abolisher (BlueFarm)
only matters on its controller's turn and is not handled. Opposing counterspells and removal are not modelled.

Design only: Selvala as converter
---------------------------------
Training round 2 ia g06-6265 (rows 246 onwards) had Derevi, Emiel and Selvala out. Selvala's "{G}, {T}: Add X mana
in any combination of colors" with Derevi untapping her nets X - 4 per blink (X = greatest power: Sisay's power
counts) and makes B and R directly. sisay_convert cannot steer the colour split prompt yet (its docstring), so it is
not a goal here; when that prompt has an intent answer, add Selvala with X > 4 as a third net-positive source.
"""

from __future__ import annotations

import heapq
import re
from dataclasses import dataclass, field
from typing import Any

from ..generalist.core import Context, Recommendation, choice_key

SISAY, DEREVI, EMIEL, DOOM = ("Sisay, Weatherlight Captain", "Derevi, Empyrial Tactician", "Emiel the Blessed",
                              "Mount Doom")
CRADLE, BLOOM, CAULDRON = "Gaea's Cradle", "Bloom Tender", "Agatha's Soul Cauldron"
OUPHE, AGENT = "Collector Ouphe", "Opposition Agent"
LOOP = (DEREVI, EMIEL)
WUBRG = "WUBRG"
ANY = frozenset(WUBRG)
COLOURLESS = frozenset("C")
GENERIC = frozenset("*")          # pays generic costs only (Kinnan's extra mana)
SEARCH_PROMPT = "select a legendary permanent card with mana value less than"
TUTORS = {"Demonic Tutor": "any", "Eladamri's Call": "creature", "Worldly Tutor": "creature",
          "Vampiric Tutor": "any", "Enlightened Tutor": "artifact_enchantment", "Chord of Calling": "creature",
          "Green Sun's Zenith": "green_creature"}
CAST_TUTORS = ("Demonic Tutor", "Eladamri's Call", "Worldly Tutor")   # (c): fixed cost, the piece by name
LOW_VALUE = ("Deadpool, Trading Card", "Ertai Resurrected")      # competitive/sisay.py LOW_VALUE_FETCHES
MEM = "sisay_dev"
HORIZON = 4
NODE_CAP = 6000
SCORE = 60.0
COLOUR_WORDS = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}

Unit = frozenset


# ---- cards ----------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Card:
    name: str
    cost: str
    mv: int
    colours: frozenset
    types: tuple
    legendary: bool

    @property
    def creature(self) -> bool:
        return "Creature" in self.types

    @property
    def permanent(self) -> bool:
        return any(t in self.types for t in ("Creature", "Artifact", "Enchantment", "Land", "Planeswalker", "Battle"))


def card(ctx: Context, name: str) -> Card | None:
    e = ctx.catalogue.get(name) if ctx.catalogue else None
    if not e:
        return None
    cost = str(e.get("mana_cost") or "")
    return Card(str(e.get("name") or name), cost, int(e.get("mana_value") or 0),
                frozenset(re.findall(r"[WUBRG]", cost)), tuple(e.get("types") or ()),
                "Legendary" in (e.get("supertypes") or []))


def parse_cost(cost: str) -> tuple[list[frozenset], int]:
    """Coloured pips (each the set of colours that pays it; hybrid {W/U} either) and the generic amount."""
    pips: list[frozenset] = []
    generic = 0
    for sym in re.findall(r"\{([^}]+)\}", cost or ""):
        s = sym.upper()
        if s.isdigit():
            generic += int(s)
        elif s in ("X", "Y"):
            continue
        elif s == "C":
            pips.append(COLOURLESS)
        else:
            cols = frozenset(c for c in s if c in WUBRG)
            if "P" in s.split("/") and cols:
                pips.append(cols)
            elif cols:
                pips.append(cols)
            elif "/" in s:
                generic += int(next((x for x in s.split("/") if x.isdigit()), "1"))
    return pips, generic


# ---- mana units -----------------------------------------------------------------------------------------------------

def _colourless_units(rules: list[str]) -> int:
    """'{T}: Add {C}{C}.' style abilities (Sol Ring, Mana Vault): the largest colourless tap."""
    best = 0
    for r in rules or []:
        if ":" not in r:
            continue
        cost, eff = r.split(":", 1)
        if "{t}" not in cost.lower() or not eff.strip().lower().startswith("add"):
            continue
        if re.search(r"\{[wubrg]\}|\{\d", cost.lower()):
            continue
        n = len(re.findall(r"\{C\}", eff))
        if n and not re.search(r"\{[WUBRG]\}|any color", eff):
            best = max(best, n)
    return best


def perm_units(ctx: Context, p: Any, *, ouphe: bool) -> tuple[list[Unit], bool]:
    """The units one tap of ``p`` makes (empty when it makes none we model) and whether it is sacrificed."""
    from .sisay_convert import _bloom_colours, _one_shot
    rules = list(p.rules or [])
    if ouphe and ("Artifact" in ((p.card or {}).get("types") or []) or p.name == "Treasure Token"
                  or "Artifact" in (card(ctx, p.name).types if card(ctx, p.name) else ())):
        return [], False
    if p.name == CRADLE:
        n = sum(1 for q in ctx.view.me.battlefield if q.is_creature)
        return [Unit("G")] * n, False
    if p.name == BLOOM:
        return [Unit(c) for c in sorted(_bloom_colours(ctx, p))], False
    special = _special_land(ctx, rules)
    if special is not None:
        return ([Unit(special)] if special else []), False
    s = _one_shot(p, True)
    if s is not None:
        return [Unit(s.colours)], bool(s.sac)
    n = _colourless_units(rules)
    return [COLOURLESS] * n, False


def _produced(rules: list[str]) -> set[str]:
    out: set[str] = set()
    for r in rules or []:
        if ":" not in r or "add" not in r.split(":", 1)[1].lower():
            continue
        eff = r.split(":", 1)[1]
        if "any color" in eff.lower() and "could produce" not in eff.lower():
            return set(WUBRG)
        out |= set(re.findall(r"\{([WUBRG])\}", eff))
    return out


def _special_land(ctx: Context, rules: list[str]) -> frozenset | None:
    """Exotic Orchard (the colours the opponents' lands could produce) and fetch lands (the colours of the deck's
    lands of the named types still in the library: the one fetched makes one of them). None: not such a land."""
    text = " ".join(str(r) for r in rules or []).lower()
    if "that a land an opponent controls could produce" in text:
        out: set[str] = set()
        for o in ctx.view.opponents:
            for q in o.battlefield:
                if q.is_land:
                    out |= _produced(q.rules)
        return frozenset(out)
    m = re.search(r"search your library for an? (plains|island|swamp|mountain|forest) or (plains|island|swamp|mountain|forest) card", text)
    if m and "sacrifice" in text:
        types = {m.group(1).capitalize(), m.group(2).capitalize()}
        out = set()
        for n in _library(ctx):
            e = ctx.catalogue.get(n) or {}
            if "Land" in (e.get("types") or []) and types & set(e.get("subtypes") or []):
                out |= _produced(list(e.get("rules") or []))
        return frozenset(out)
    return None


def _haste(ctx: Context) -> bool:
    from ..competitive.combo import HASTE_FOR_ABILITIES
    return any(q.name in HASTE_FOR_ABILITIES for q in ctx.view.me.battlefield)


def _restricted(p: Any) -> bool:
    return any("can't use activated abilities" in str(r).lower() for r in (p.rules or []))


def ouphe_out(ctx: Context) -> bool:
    return any(p.name == OUPHE for pl in [ctx.view.me] + list(ctx.view.opponents) for p in pl.battlefield)


def agent_out(ctx: Context) -> str:
    """The opponent whose Opposition Agent is on the battlefield ('' for none)."""
    for o in ctx.view.opponents:
        if o.alive and any(p.name == AGENT for p in o.battlefield):
            return o.name
    return ""


def units_now(ctx: Context) -> list[Unit]:
    from ..competitive.combo import pool
    ouphe = ouphe_out(ctx)
    haste = _haste(ctx)
    out: list[Unit] = []
    for c, n in pool(ctx).items():
        out += [COLOURLESS if c == "C" else Unit(c)] * int(n)
    kinnan = _kinnan(ctx)
    for p in ctx.view.me.battlefield:
        if p.tapped or _restricted(p):
            continue
        if p.is_creature and p.summoning_sick and not (haste or p.has("haste")):
            continue
        u, _ = perm_units(ctx, p, ouphe=ouphe)
        out += u + (([GENERIC] * len(u)) if kinnan and not p.is_land else [])
    return out


def _kinnan(ctx: Context) -> bool:
    """Kinnan, Bonder Prodigy out: each tap of a nonland permanent for mana adds one more of a type it produced,
    counted as a generic-only unit (its colour is the one the first unit made, which the model does not track)."""
    return any(p.name == "Kinnan, Bonder Prodigy" and not _restricted(p) for p in ctx.view.me.battlefield)


def units_next(ctx: Context) -> list[Unit]:
    """Next turn's units from the permanents we control now (no draws assumed)."""
    ouphe = ouphe_out(ctx)
    out: list[Unit] = []
    for p in ctx.view.me.battlefield:
        if _restricted(p) or p.name == CRADLE:
            continue                       # Gaea's Cradle is counted by the search with the creatures then out
        if p.tapped and any("doesn't untap during your untap step" in str(r).lower() for r in p.rules or []):
            continue
        u, sac = perm_units(ctx, p, ouphe=ouphe)
        if not sac:
            out += u + (([GENERIC] * len(u)) if _kinnan(ctx) and not p.is_land else [])
    return out


def hand_land_units(ctx: Context) -> list[list[Unit]]:
    """Units of each land in hand (one land drop a turn), most colours first; Gaea's Cradle left to the search."""
    out = []
    for h in ctx.view.hand:
        if not h.is_land or h.name == CRADLE:
            continue
        from .sisay_convert import _one_shot

        class _P:  # a stand-in permanent for _one_shot
            id, name, rules, counters, tapped = "h", h.name, list(h.rules or []), {}, False
        special = _special_land(ctx, list(h.rules or []))
        if special is not None:
            out.append([Unit(special)] if special else [])
            continue
        s = _one_shot(_P, True)
        if s is not None and not any("enters tapped" in str(r).lower() for r in h.rules or []):
            out.append([Unit(s.colours)])
        elif s is not None:
            out.append([])
    return sorted(out, key=lambda u: -sum(len(x) for x in u))


def pay(units: tuple, pips: list[frozenset], generic: int, *, any_colour: bool = False) -> tuple | None:
    """Pay ``pips`` (exact matching, narrowest units first) and ``generic`` from ``units``; the units left (sorted),
    or None. ``any_colour``: every unit pays any coloured pip (Agatha's Soul Cauldron, creature abilities)."""
    order = sorted(range(len(units)), key=lambda i: (len(units[i]), "".join(sorted(units[i]))))
    pips = sorted(pips, key=len)

    def ok(u: Unit, pip: frozenset) -> bool:
        if pip == COLOURLESS:
            return u == COLOURLESS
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
    left = rest[generic:]                     # generic takes the narrowest (colourless first)
    return tuple(sorted((units[i] for i in left), key=lambda u: (len(u), "".join(sorted(u)))))


# ---- the board model ------------------------------------------------------------------------------------------------

@dataclass
class Board:
    sisay_out: bool
    sisay_castable: bool            # the engine offers 'Cast Sisay' now
    sisay_cost: str
    power_bonus: int                # engine power minus 2 + colours (counters, pumps)
    colours: frozenset              # colours among our other legendary permanents now
    legends: frozenset              # our legendary permanents' names now
    creatures: int
    cradle_out: bool
    bloom_ready: bool               # Bloom Tender out, usable, four or more colours
    doom_out: bool
    library: dict                   # name -> Card: legendary permanents in our library (assumed)
    hand: dict                      # name -> Card: plan-relevant cards in hand
    now: tuple                      # units usable now
    nxt: tuple                      # units next turn (before Gaea's Cradle and land drops)
    lands: list                     # land units from hand, one a turn
    land_drop: bool                 # our land drop is unused this turn
    cauldron: bool
    agent: str = ""                 # an opposing Opposition Agent's controller
    perm_colours: frozenset = frozenset()   # colours of our nonland, nontoken permanents' costs (Bloom Tender)

    def power(self, colours: frozenset) -> int:
        return 2 + len(colours) + self.power_bonus


def _sisay_plays(ctx: Context) -> int:
    """Times Sisay has been cast from the command zone (the engine's 'Commander N time played' line, remembered)."""
    mem = ctx.memory.__dict__.setdefault(MEM, {})
    for p in ctx.view.me.battlefield:
        if p.name == SISAY:
            for r in p.rules or []:
                m = re.search(r"Commander (\d+) times? played from the command zone", str(r))
                if m:
                    mem["plays"] = int(m.group(1))
    return int(mem.get("plays", 0))


def _engine_colours(p: Any) -> frozenset | None:
    for r in p.rules or []:
        m = re.search(r"colors among other legendary permanents you control:\s*(\d+)(?:\s*\(([^)]*)\))?", str(r), re.I)
        if m:
            words = [w.strip().lower() for w in (m.group(2) or "").split(",") if w.strip()]
            return frozenset(COLOUR_WORDS[w] for w in words if w in COLOUR_WORDS)
    return None


def _library(ctx: Context) -> set[str]:
    st = getattr(ctx, "cedh", None)
    try:
        return set(st.zones.library_assumed) if st is not None else set()
    except AttributeError:
        return set()


def read_board(ctx: Context) -> Board:
    me = ctx.view.me
    sisay = next((p for p in me.battlefield if p.name == SISAY), None)
    legends = []
    colours: set[str] = set()
    for p in me.battlefield:
        c = card(ctx, p.name)
        if p.name != SISAY and c is not None and c.legendary:
            legends.append(p.name)
            colours |= c.colours
    bonus = 0
    if sisay is not None:
        eng = _engine_colours(sisay)
        if eng is not None:
            colours = set(eng)
        try:
            bonus = int(sisay.power) - 2 - len(colours)
        except (TypeError, ValueError):
            bonus = 0
    cast = any(str(c.get("name") or "") == SISAY and any(str(a).lower().startswith("cast ")
                                                         for a in c.get("playable_abilities") or [])
               for c in ctx.choices)
    lib = {}
    for n in sorted(_library(ctx)):
        c = card(ctx, n)
        if c is not None and c.legendary and c.permanent:
            lib[c.name] = c
    hand = {}
    for h in ctx.view.hand:
        c = card(ctx, h.name)
        if c is None or h.is_land:
            continue
        if c.legendary and c.permanent or c.name in (DEREVI, EMIEL, BLOOM) or c.name in TUTORS:
            hand[c.name] = c
    bloom = next((p for p in me.battlefield if p.name == BLOOM), None)
    bloom_ready = False
    if bloom is not None:
        from .sisay_convert import _bloom_colours
        sick = bloom.summoning_sick and not (_haste(ctx) or bloom.has("haste"))
        bloom_ready = len(_bloom_colours(ctx, bloom)) > 3 and not sick and not _restricted(bloom)
    cradle_hand = any(h.name == CRADLE for h in ctx.view.hand)
    if cradle_hand:
        hand[CRADLE] = card(ctx, CRADLE) or Card(CRADLE, "", 0, frozenset(), ("Land",), True)
    return Board(
        sisay_out=sisay is not None, sisay_castable=cast,
        sisay_cost="{%d}{2}{W}" % (2 * _sisay_plays(ctx)) if _sisay_plays(ctx) else "{2}{W}",
        power_bonus=bonus, colours=frozenset(colours), legends=frozenset(legends),
        creatures=sum(1 for p in me.battlefield if p.is_creature),
        cradle_out=any(p.name == CRADLE for p in me.battlefield), bloom_ready=bloom_ready,
        doom_out=any(p.name == DOOM for p in me.battlefield), library=lib, hand=hand,
        now=tuple(units_now(ctx)), nxt=tuple(units_next(ctx)), lands=hand_land_units(ctx),
        land_drop=int(getattr(ctx.view, "land_drops_used", 0) or 0) == 0,
        cauldron=any(p.name == CAULDRON for p in me.battlefield) and not ouphe_out(ctx),
        agent=agent_out(ctx), perm_colours=_perm_colours(ctx))


def _perm_colours(ctx: Context) -> frozenset:
    out: set[str] = set()
    for p in ctx.view.me.battlefield:
        if p.is_land or p.is_token:
            continue
        c = card(ctx, p.name)
        if c is not None:
            out |= c.colours
    return frozenset(out)


# ---- the search -----------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Node:
    t: int
    sisay: bool
    legends: frozenset
    colours: frozenset
    library: frozenset
    hand: frozenset
    units: tuple
    creatures: int
    cradle: bool
    bloom_turn: int                 # first turn offset Bloom Tender taps (99: none)
    lands_used: int


@dataclass
class Plan:
    goal: bool
    steps: list                     # (turn offset, kind, name)
    turns: int                      # turn offset of the loop board (goal) or of the best board found
    power: int
    reason: str
    nodes: int = 0

    @property
    def first(self) -> tuple | None:
        return self.steps[0] if self.steps else None

    def next_now(self) -> tuple | None:
        """The plan's first step if it is to be taken this turn."""
        f = self.first
        return f if f is not None and f[0] == 0 else None

    def record(self) -> dict[str, Any]:
        f = self.first
        return {"goal": self.goal, "next": (f"{f[1]} {f[2]}" + ("" if f[0] == 0 else f" (turn +{f[0]})")) if f else None,
                "steps": [f"+{t} {k} {n}" for t, k, n in self.steps], "turns_to_loop": self.turns if self.goal else None,
                "power": self.power, "reason": self.reason}

    def summary(self) -> str:
        if not self.steps and self.goal:
            return "loop board assembled"
        head = "; ".join(f"+{t} {k} {n}" for t, k, n in self.steps[:6])
        return (f"loop board in {self.turns} turn(s)" if self.goal else f"no loop board in {HORIZON} turns") + \
            f": {head}" + (" ..." if len(self.steps) > 6 else "")


def _goal(b: Board, n: Node) -> bool:
    if not set(LOOP) <= n.legends:
        return False
    if not (n.sisay or b.doom_out):
        return False
    if n.cradle and n.creatures > 3:
        return True
    if n.bloom_turn <= n.t:
        return n.bloom_turn == 0 or len(b.perm_colours | n.colours | {"G"} | ({"W"} if n.sisay else set())) > 3
    return False


def _value(n: Node) -> tuple:
    pieces = sum(1 for x in LOOP if x in n.legends) + (1 if n.cradle else 0)
    return (n.sisay, pieces, len(n.colours), -n.t)


def _fetch_candidates(b: Board, n: Node) -> list[Card]:
    p = b.power(n.colours)
    legal = [b.library[x] for x in sorted(n.library) if b.library[x].mv < p]
    out = [c for c in legal if c.name in LOOP or (c.name == CRADLE and not n.cradle)]
    by_new: dict[frozenset, Card] = {}
    for c in legal:
        if c in out:
            continue
        new = c.colours - n.colours
        if not new:
            continue
        cur = by_new.get(new)
        if cur is None or (c.creature, c.name != "Deadpool, Trading Card") > (cur.creature, cur.name != "Deadpool, Trading Card"):
            by_new[new] = c
    out += [by_new[k] for k in sorted(by_new, key=lambda k: (-len(k), "".join(sorted(k))))]
    return out


def _add(b: Board, n: Node, c: Card, units: tuple, hand: frozenset | None = None, library: frozenset | None = None,
         sisay: bool | None = None) -> Node:
    legends = n.legends | ({c.name} if c.legendary and c.name != SISAY else set())
    colours = n.colours | (c.colours if c.legendary and c.name != SISAY else frozenset())
    creatures = n.creatures + (1 if c.creature else 0)
    cradle = n.cradle or c.name == CRADLE
    if c.name == CRADLE:
        units = tuple(sorted(units + (Unit("G"),) * creatures, key=lambda u: (len(u), "".join(sorted(u)))))
    bloom_turn = n.bloom_turn
    if c.name == BLOOM:
        bloom_turn = n.t + 1
    return Node(n.t, n.sisay if sisay is None else sisay, frozenset(legends), frozenset(colours),
                n.library if library is None else library, n.hand if hand is None else hand, units, creatures,
                cradle, bloom_turn, n.lands_used)


def _next_turn(b: Board, n: Node) -> Node:
    units = list(b.nxt)
    lands_used = min(n.lands_used + 1, len(b.lands))
    for land in b.lands[:lands_used]:          # lands played earlier stay, plus this turn's drop
        units += land
    if n.cradle:
        units += [Unit("G")] * n.creatures
    return Node(n.t + 1, n.sisay, n.legends, n.colours, n.library, n.hand,
                tuple(sorted(units, key=lambda u: (len(u), "".join(sorted(u))))), n.creatures, n.cradle,
                n.bloom_turn, lands_used)


def search(b: Board, *, horizon: int = HORIZON, cap: int = NODE_CAP, extra_now: tuple = (), extra_next: tuple = (),
           first_cast: Card | None = None, first_fetch: Card | None = None) -> Plan:
    """The shortest plan (turns, then steps) to the loop board. ``extra_*`` and ``first_cast`` are used by the
    Sisay-casting rule to try a mana source first."""
    bloom_turn = 0 if b.bloom_ready else 99
    units = tuple(sorted(b.now + extra_now, key=lambda u: (len(u), "".join(sorted(u)))))
    hand = frozenset(x for x in b.hand if x not in TUTORS)
    cradle_drop = b.land_drop and CRADLE in hand and not b.cradle_out
    if b.land_drop and b.lands and not cradle_drop:
        units = tuple(sorted(units + tuple(b.lands[0]), key=lambda u: (len(u), "".join(sorted(u)))))
    start = Node(0, b.sisay_out, b.legends, b.colours, frozenset(b.library), hand - {CRADLE}, units, b.creatures,
                 b.cradle_out, bloom_turn, 1 if (b.land_drop and b.lands and not cradle_drop) else 0)
    if cradle_drop:
        start = _add(b, start, b.hand[CRADLE], start.units)
    nxt_b = b
    if extra_next:
        nxt_b = Board(**{**b.__dict__, "nxt": b.nxt + extra_next})
    steps0: list = []
    if first_cast is not None:
        left = pay(start.units, *parse_cost(first_cast.cost))
        if left is None:
            return Plan(False, [], 99, b.power(b.colours), f"{first_cast.name} not payable")
        start = Node(**{**start.__dict__, "units": left,
                        "creatures": start.creatures + (1 if first_cast.creature else 0)})
        steps0 = [(0, "cast", first_cast.name)]
    if first_fetch is not None:
        # a fetch already paid for (the search prompt): its card joins the board
        start = _add(b, start, first_fetch, start.units, library=start.library - {first_fetch.name})
        steps0 = [(0, "fetch", first_fetch.name)]
    if _goal(b, start):
        return Plan(True, steps0, 0, b.power(start.colours), "loop board assembled")
    counter = 0
    heap: list = [((0, 0, 0, counter), start, steps0)]
    seen: set = set()
    best = (start, steps0)
    while heap and counter < cap:
        _, n, steps = heapq.heappop(heap)
        key = (n.t, n.sisay, n.legends, n.library, n.hand, n.units, n.creatures, n.cradle, n.bloom_turn)
        if key in seen:
            continue
        seen.add(key)
        if _goal(b, n):
            return Plan(True, steps, n.t, b.power(n.colours), "shortest plan to the loop board", counter)
        if _value(n) > _value(best[0]):
            best = (n, steps)

        def push(m: Node, step: tuple | None) -> None:
            nonlocal counter
            counter += 1
            s = steps + ([step] if step else [])
            heapq.heappush(heap, ((m.t, len(s), sum(x[0] for x in s), counter), m, s))

        # cast Sisay
        if not n.sisay:
            left = pay(n.units, *parse_cost(b.sisay_cost))
            if left is not None:
                sc = Card(SISAY, b.sisay_cost, 3, frozenset("W"), ("Creature",), True)
                push(_add(b, n, sc, left, sisay=True), (n.t, "cast", SISAY))
        # fetch with Sisay
        if n.sisay and not b.agent:       # an opposing Opposition Agent takes what we search for
            left = pay(n.units, [Unit(c) for c in WUBRG], 0, any_colour=b.cauldron)
            if left is not None:
                for c in _fetch_candidates(b, n):
                    push(_add(b, n, c, left, library=n.library - {c.name}), (n.t, "fetch", c.name))
        # cast a plan card from hand
        for name in sorted(n.hand):
            c = b.hand[name]
            if name == CRADLE:
                continue
            useful = name in LOOP or name == BLOOM or (c.legendary and bool(c.colours - n.colours))
            if not useful:
                continue
            left = pay(n.units, *parse_cost(c.cost))
            if left is not None:
                push(_add(b, n, c, left, hand=n.hand - {name}), (n.t, "cast", name))
        if n.t < horizon:
            push(_next_turn(nxt_b, n), None)
    n, steps = best
    why = f"no loop board within {horizon} turns: best board found"
    if b.agent:
        why += f" (no searches: {b.agent}'s Opposition Agent)"
    return Plan(False, steps, n.t, b.power(n.colours), why, counter)


# ---- the Sisay casting rule -----------------------------------------------------------------------------------------

def first_fetch_turn(b: Board, plan: Plan) -> int:
    """The turn offset of the plan's first fetch (99 if none)."""
    return next((t for t, k, _ in plan.steps if k == "fetch"), 99)


def mana_sources_in_hand(ctx: Context) -> list[tuple[Any, Card, list[Unit], bool]]:
    """Castable mana permanents in hand: (choice, card, units a tap, usable this turn)."""
    out = []
    ouphe = ouphe_out(ctx)
    for c in ctx.choices:
        if c.get("action") != "cast":
            continue
        h = next((h for h in ctx.view.hand if h.name == c.get("name")), None)
        cd = card(ctx, str(c.get("name") or ""))
        if h is None or cd is None or not cd.permanent or "Land" in cd.types:
            continue

        class _P:
            id, name, rules, counters, tapped = "h", h.name, list(h.rules or []), {}, False
            card = {"types": list(cd.types)}
        u, sac = perm_units(ctx, _P, ouphe=ouphe)
        if not u or sac:
            continue
        out.append((c, cd, u, not cd.creature))
    return out


# ---- the executor ---------------------------------------------------------------------------------------------------

def _choice(ctx: Context, name: str, cast: bool) -> dict[str, Any] | None:
    for c in ctx.choices:
        if str(c.get("name") or "") != name:
            continue
        texts = [str(a).lower() for a in c.get("playable_abilities") or []]
        if cast and (c.get("action") == "cast" or any(t.startswith("cast ") for t in texts)):
            return c
        if not cast and c.get("action") == "activate" and any("search your library" in t for t in texts):
            return c
    return None


def _convert_active(ctx: Context) -> bool:
    mem = ctx.memory.__dict__.get("sisay_convert") or {}
    return bool(mem.get("active")) and mem.get("key") == [ctx.view.turn, str(ctx.req.active_player or "")]


def plan_now(ctx: Context) -> tuple[Board, Plan]:
    b = read_board(ctx)
    return b, search(b)


def _note(ctx: Context, plan: Plan, extra: dict[str, Any] | None = None) -> None:
    rec = dict(plan.record(), **(extra or {}))
    ctx.sisay_dev = rec  # type: ignore[attr-defined]   (written to the decision's plan JSON by player.py)
    ctx.memory.__dict__.setdefault(MEM, {})["last"] = rec


def _target(spec: Any, ctx: Context) -> list[Recommendation]:
    """Sisay's search prompt: the plan's piece among the engine's legal cards."""
    msg = (ctx.req.message or "").lower()
    m = re.search(r"mana value less than (\d+)", msg)
    if not m:
        return []
    from ..competitive.combo import current_intent
    it = current_intent(ctx) or {}
    if it.get("by") == "sisay_convert":
        return []                               # the executor's own fetch (Mount Doom, Gaea's Cradle)
    b = read_board(ctx)
    names = {str(c.get("name") or ""): c for c in ctx.choices}
    # the library as the engine lists it (we are searching it), the power as the prompt states it
    lib = {}
    for n in names:
        cd = card(ctx, n)
        if cd is not None:
            lib[cd.name] = cd
    eng_power = int(m.group(1))
    b = Board(**{**b.__dict__, "library": lib, "power_bonus": eng_power - 2 - len(b.colours), "sisay_out": True,
                 "agent": ""})
    # the search's own payment is spent: plan from the units left now, with each candidate fetched
    want, plan = best_fetch(b)
    if want is None or want not in names:
        return []
    _note(ctx, plan, {"target": want})
    return [spec.rec({"choice": choice_key(names[want])}, SCORE,
                     f"sisay dev: fetch {want} ({plan.summary()})", csi_level=5)]


def _hate_veto(spec: Any, ctx: Context, b: Board) -> list[Recommendation]:
    if not b.agent:
        return []
    out = []
    for c in ctx.choices:
        name = str(c.get("name") or "")
        if (name == SISAY and _choice(ctx, SISAY, cast=False) is c) or (c.get("action") == "cast" and name in TUTORS):
            out.append(spec.rec({"choice": choice_key(c)}, -100.0,
                                f"sisay dev: {b.agent}'s Opposition Agent would take the card we search for",
                                csi_level=4))
    return out


def step_cost(b: Board, step: tuple) -> tuple[list, int, bool]:
    """(pips, generic, any colour) of a plan step: Sisay's search, Sisay's cast, a card from hand."""
    if step[1] == "fetch":
        return [Unit(c) for c in WUBRG], 0, b.cauldron
    if step[2] == SISAY:
        return (*parse_cost(b.sisay_cost), False)
    cd = b.hand.get(step[2])
    return (*parse_cost(cd.cost if cd else ""), False)


def _upkeep_veto(spec: Any, ctx: Context, b: Board) -> list[Recommendation]:
    """(d): no tutor in our upkeep or draw step that leaves the plan's main-phase step unpayable."""
    plan = search(b)
    step = plan.next_now()
    if step is None or step[1] not in ("fetch", "cast"):
        return []
    pips, generic, anyc = step_cost(b, step)
    out = []
    for c in ctx.choices:
        name = str(c.get("name") or "")
        if c.get("action") != "cast" or name not in TUTORS:
            continue
        cd = card(ctx, name)
        left = pay(b.now, *parse_cost(cd.cost if cd else ""))
        if left is None or pay(left, pips, generic, any_colour=anyc) is None:
            if pay(b.now, pips, generic, any_colour=anyc) is not None:
                out.append(spec.rec({"choice": choice_key(c)}, -100.0,
                                    f"sisay dev: {name} now taps the mana for the main phase's {step[1]} {step[2]}",
                                    csi_level=4))
    if out:
        _note(ctx, plan, {"held": "upkeep tutor"})
    return out


def evaluate(spec: Any, ctx: Context) -> list[Recommendation]:
    view = ctx.view
    if not view.my_turn:
        return []
    names = {p.name for p in view.me.battlefield}
    if set(LOOP) <= names and _convert_active(ctx):
        return []                               # the loop board is the executor's
    if ctx.kind == "target" and SEARCH_PROMPT in (ctx.req.message or "").lower():
        return _target(spec, ctx)
    if ctx.kind != "priority":
        return []
    b = read_board(ctx)
    veto = _hate_veto(spec, ctx, b)
    if view.step in ("UPKEEP", "DRAW"):
        return veto + _upkeep_veto(spec, ctx, b)       # also in response to our own tutor (0db7 row 67)
    if not view.is_main_phase or view.stack:
        return veto
    plan = search(b)
    out = list(veto)
    step = plan.next_now()
    if b.land_drop and any(c.get("action") == "land" for c in ctx.choices) and (
            step is None or pay(b.now, *step_cost(b, step)[:2], any_colour=step_cost(b, step)[2]) is None):
        return veto                             # the land first: the plan's step needs it (or there is none)
    if step is not None and step[1] == "cast" and step[2] == SISAY and b.sisay_castable:
        alt = _sisay_rule(ctx, b, plan)
        if alt is not None:
            c, cd, why = alt
            _note(ctx, plan, {"rule": why})
            return out + [spec.rec({"choice": choice_key(c)}, SCORE, f"sisay dev: {why}", csi_level=5)]
    if step is not None:
        rec = _step_rec(spec, ctx, b, plan, step)
        if rec:
            _note(ctx, plan)
            return out + rec
    # (b): the search is payable and the plan takes no step now: fetch its next piece early (else the best
    # candidate: a loop piece, Gaea's Cradle, or the legend adding the most colours)
    rec = _spare_fetch(spec, ctx, b, plan)
    if rec:
        _note(ctx, plan, {"spare_fetch": True})
        return out + rec
    # (c): the plan's step is not available now: a tutor for the plan's next piece
    rec = _tutor_rec(spec, ctx, b, plan)
    _note(ctx, plan, {"tutor": bool(rec)})
    return out + rec


def _sisay_rule(ctx: Context, b: Board, plan: Plan) -> tuple[Any, Card, str] | None:
    """(a): cast Sisay now unless a mana source in hand, cast first, gets Sisay out AND a fetch payable sooner."""
    base = first_fetch_turn(b, plan)
    best = None
    for c, cd, u, now in mana_sources_in_hand(ctx):
        alt = search(b, extra_now=tuple(u) if now else (), extra_next=tuple(u), first_cast=cd, cap=NODE_CAP // 2)
        t = first_fetch_turn(b, alt)
        if t < base and (best is None or t < best[3]):
            best = (c, cd, f"cast {cd.name} before Sisay: first fetch on turn +{t}, not +{base}", t)
    return None if best is None else best[:3]


def _step_rec(spec: Any, ctx: Context, b: Board, plan: Plan, step: tuple) -> list[Recommendation]:
    from ..competitive.combo import intent
    _, kind, name = step
    if kind == "fetch":
        c = _choice(ctx, SISAY, cast=False)
        if c is None:
            return []
        it = dict(intent(SISAY, "search your library", targets=[name]), by=MEM)
        return [spec.rec({"choice": choice_key(c)}, SCORE, f"sisay dev: Sisay fetches {name} ({plan.summary()})",
                         csi_level=5, combo_intent=it)]
    if not plan.goal and name not in (SISAY, DEREVI, EMIEL, BLOOM):
        return []       # no loop board in sight: a body from hand is the reference pilot's call (1fb4 row 95)
    c = _choice(ctx, name, cast=True)
    if c is None:
        return []
    return [spec.rec({"choice": choice_key(c)}, SCORE, f"sisay dev: cast {name} ({plan.summary()})", csi_level=5)]


def _start(b: Board) -> Node:
    return Node(0, b.sisay_out, b.legends, b.colours, frozenset(b.library), frozenset(), b.now, b.creatures,
                b.cradle_out, 0 if b.bloom_ready else 99, 0)


def best_fetch(b: Board) -> tuple[str | None, Plan]:
    """The fetch (paid already, or payable now) whose resulting board has the shortest plan to the loop board:
    each candidate (loop pieces, Gaea's Cradle, a legend per new colour set, Mount Doom) is put on the board and
    the search run from there. Ties: Mount Doom once the loop board is reachable (the executor's first step),
    then the candidate order."""
    p = b.power(b.colours)
    cands = _fetch_candidates(b, _start(b))
    if DOOM in b.library and not b.doom_out and b.library[DOOM].mv < p:
        cands.append(b.library[DOOM])
    best = None
    for i, c in enumerate(cands):
        plan = search(b, first_fetch=c, cap=NODE_CAP // 3)
        if plan.goal:
            key = (0, plan.turns, len(plan.steps), 0 if c.name == DOOM else 1, i)
        else:
            # no loop board in sight: power matters only up to 5 (Emiel, mana value 4, is the deck's dearest
            # legend); then loop pieces, Gaea's Cradle, Mount Doom, other legends, the reference pilot's
            # low-value pair (Deadpool, Ertai) last
            rank = 0 if c.name in LOOP else 1 if c.name == CRADLE else 2 if c.name == DOOM else \
                4 if c.name in LOW_VALUE else 3
            after = b.power(b.colours | (c.colours if c.legendary else frozenset()))
            key = (1, -min(after, 5), -min(plan.power, 5), rank, i)
        if best is None or key < best[0]:
            best = (key, c.name, plan)
    if best is None:
        return None, search(b)
    return best[1], best[2]


def spare_target(b: Board, plan: Plan) -> str | None:
    """What a payable search takes when the plan has no step this turn."""
    if plan.goal and not plan.steps:
        return None
    return best_fetch(b)[0]


def _spare_fetch(spec: Any, ctx: Context, b: Board, plan: Plan) -> list[Recommendation]:
    from ..competitive.combo import intent
    if b.agent or not b.sisay_out:
        return []
    c = _choice(ctx, SISAY, cast=False)
    if c is None or pay(b.now, [Unit(x) for x in WUBRG], 0, any_colour=b.cauldron) is None:
        return []
    want = spare_target(b, plan)
    if want is None:
        return []
    it = dict(intent(SISAY, "search your library", targets=[want]), by=MEM)
    return [spec.rec({"choice": choice_key(c)}, SCORE, f"sisay dev: the search is payable, fetch {want} now "
                     f"({plan.summary()})", csi_level=5, combo_intent=it)]


def _tutor_rec(spec: Any, ctx: Context, b: Board, plan: Plan) -> list[Recommendation]:
    from ..competitive.combo import intent
    if b.agent:
        return []
    want = [n for _, k, n in plan.steps if k == "fetch" and n in b.library]
    if not want:
        return []
    piece = b.library[want[0]]
    for name in CAST_TUTORS:
        c = _choice(ctx, name, cast=True)
        if c is None:
            continue
        kind = TUTORS[name]
        if kind == "creature" and not piece.creature:
            continue
        it = dict(intent(name, "", targets=[piece.name]), by=MEM)
        return [spec.rec({"choice": choice_key(c)}, SCORE / 2,
                         f"sisay dev: {name} for {piece.name}, the plan's next piece ({plan.summary()})",
                         csi_level=5, combo_intent=it)]
    return []
