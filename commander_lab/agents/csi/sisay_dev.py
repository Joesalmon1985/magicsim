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
* Not modelled: draws (no hindsight), Kinnan's bonus mana, Selvala's X as payment for plan steps (she counts only
  as the loop's source), Shang-Chi's creature-only mana, Mox Amber, Chrome Mox, opposing interaction beyond the
  hate pieces below. Each of these only makes the plan later than the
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

Selvala as converter
--------------------
Selvala's "{G}, {T}: Add X mana in any combination of colors" with Derevi untapping her nets X - 4 per blink (X =
greatest power: Sisay's power counts) and makes B and R directly; sisay_convert answers her colour split. On the real
board the goal test is the executor's own simulation (which models her). On planned boards she is a third
net-positive source when she can tap on that turn (on the battlefield untapped now, or a turn after she arrives),
a green source pays her first {G}, and her X makes the kill fit the turn's interaction budget: per ping one blink
for Mount Doom and ceil(6 / (X - 4)) blinks on Selvala (a ping's {1}{B}{R} and the blink after it). X on a planned
board is the greatest of Sisay's power (when she is out), our other creatures' engine powers and Emiel's 4. She is
a fetch candidate while the plan's board has no net-positive source.
"""

from __future__ import annotations

import heapq
import re
from dataclasses import dataclass, field
from typing import Any

from ..generalist.core import Context, Recommendation, choice_key
from . import searching, sis_ahead

SISAY, DEREVI, EMIEL, DOOM = ("Sisay, Weatherlight Captain", "Derevi, Empyrial Tactician", "Emiel the Blessed",
                              "Mount Doom")
CRADLE, BLOOM, CAULDRON = "Gaea's Cradle", "Bloom Tender", "Agatha's Soul Cauldron"
SELVALA = "Selvala, Heart of the Wilds"
OUPHE = "Collector Ouphe"
LOOP = (DEREVI, EMIEL)
RELIC = "Relic of Legends"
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
    mana: frozenset = frozenset()   # colours one tap of it makes once on the battlefield (empty: none)

    @property
    def creature(self) -> bool:
        return "Creature" in self.types

    @property
    def permanent(self) -> bool:
        return any(t in self.types for t in ("Creature", "Artifact", "Enchantment", "Land", "Planeswalker", "Battle"))


_NONE = Card("", "", 0, frozenset(), (), False)


def card(ctx: Context, name: str) -> Card | None:
    e = ctx.catalogue.get(name) if ctx.catalogue else None
    if not e:
        return None
    cost = str(e.get("mana_cost") or "")
    return Card(str(e.get("name") or name), cost, int(e.get("mana_value") or 0),
                frozenset(re.findall(r"[WUBRG]", cost)), tuple(e.get("types") or ()),
                "Legendary" in (e.get("supertypes") or []), _card_mana(list(e.get("rules") or [])))


def _card_mana(rules: list[str]) -> frozenset:
    """Colours a '{T}: Add' line makes (Gemstone Caverns fetched has no luck counter: colourless; Selvala's
    '{G}, {T}' line is not a plain tap)."""
    out: set[str] = set()
    for r in rules:
        if ":" not in r:
            continue
        cost, eff = r.split(":", 1)
        if "{t}" not in cost.lower() or "add" not in eff.lower() or re.search(r"\{[wubrg]\}", cost.lower()):
            continue
        low = eff.lower()
        if "luck counter" in low:
            out.add("C")
        elif "any color" in low and "could produce" not in low:
            out |= set(WUBRG)
        else:
            out |= set(re.findall(r"\{([WUBRGC])\}", eff))
    return frozenset(out)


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
    """The units one tap of ``p`` makes (empty when it makes none we model) and whether it is sacrificed: the shared
    source model (csi/resources.py, M1) without Kinnan's extra (``kinnan_extra`` adds it, one a tap). A fetch land
    counts one unit of the colours its targets in the library make (it is cracked, and the land it finds stays)."""
    from . import resources
    srcs = resources.perm_sources(ctx, p, ouphe=ouphe, check_tap=False, kinnan=False)
    if not srcs:
        f = None if resources.restricted(p) else resources.fetch_source(ctx, p)
        return ([f.units[0]] if f is not None else []), False
    groups = resources.group_units(srcs)
    return (list(groups[0][1]) if groups else []), any(x.sac for x in srcs)


def kinnan_extra(units: list[Unit]) -> list[Unit]:
    """Kinnan's one extra mana a tap of a nonland source, of the type it made: the source's colour when it makes one,
    else a generic unit (its colour is the one the first unit made). Before M1 each unit got an extra (Sol Ring with
    Kinnan counted four)."""
    if not units:
        return []
    return [units[0] if len(units[0]) == 1 else GENERIC]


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
    from .resources import haste_for_abilities
    return haste_for_abilities(ctx.view)


def _restricted(p: Any) -> bool:
    return any("can't use activated abilities" in str(r).lower() for r in (p.rules or []))


def ouphe_out(ctx: Context) -> bool:
    from .resources import ouphe_out as _ouphe
    return _ouphe(ctx.view)


def agent_out(ctx: Context) -> str:
    """The player whose Opposition Agent, or a card that forbids or limits our searches, is on the battlefield ('' for none)."""
    return searching.stopped(ctx.view)[1]


def units_now(ctx: Context) -> list[Unit]:
    """Floating mana and one tap of each untapped usable source (csi/resources.py: Kinnan's extra one a tap, Relic of
    Legends' legends, fetch lands)."""
    from . import resources
    out = resources.pool_units(resources.floating(ctx))
    for _name, u in resources.group_units(resources.read(ctx, relic=True, fetch=True)):
        out += u
    return out


def relic_units(ctx: Context, ouphe: bool, *, now: bool) -> list[Unit]:
    """Relic of Legends: "Tap an untapped legendary creature you control: Add one mana of any color." One WUBRG
    unit per legendary creature of ours that makes no mana of its own (resources.relic_sources), untapped now
    (``now``) or next turn. Under a Collector Ouphe nothing (Relic is an artifact)."""
    from .resources import relic_sources
    return [x.units[0] for x in relic_sources(ctx, now=now, ouphe=ouphe)]


def _kinnan(ctx: Context) -> bool:
    """Kinnan, Bonder Prodigy out: each tap of a nonland permanent for mana adds one more of a type it produced,
    counted as a generic-only unit (its colour is the one the first unit made, which the model does not track)."""
    from .modules import tap_bonus          # by its words: a creature that took Kinnan's text box (textswap.py) does the same
    return any(tap_bonus(p.rules) for p in ctx.view.me.battlefield)      # a trigger: Cursed Totem does not stop it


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
            out += u + (kinnan_extra(u) if _kinnan(ctx) and not p.is_land else [])
    return out + relic_units(ctx, ouphe, now=False)


def land_units(ctx: Context, h: Any) -> list[Unit] | None:
    """The units a land card from hand makes the turn it is played (None: not a land we model)."""
    from .sisay_convert import _one_shot

    class _P:  # a stand-in permanent for _one_shot
        id, name, rules, counters, tapped = "h", h.name, list(h.rules or []), {}, False
    special = _special_land(ctx, list(h.rules or []))
    if special is not None:
        return [Unit(special)] if special else []
    s = _one_shot(_P, True)
    if s is not None and (not any("enters tapped" in str(r).lower() for r in h.rules or []) or early_untapped(ctx, h)):
        return [Unit(s.colours)]
    return [] if s is not None else None


EARLY_TAPPED = "enters tapped unless it's your first, second, or third turn"


def early_untapped(ctx: Context, h: Any) -> bool:
    """Starting Town ("enters tapped unless it's your first, second, or third turn of the game") enters untapped
    now: our turn number (the round) is 3 or less. Human benchmark 2 game 3 baseline (g01-1932 Sisay row 14): it was
    read as a tapped land on turn 1, Wooded Foothills was played, and Starting Town came down tapped on turn 5;
    the human played it on turn 1 and had its any-colour mana every turn."""
    return any(EARLY_TAPPED in str(r).lower() for r in h.rules or []) and 0 < int(ctx.view.turn or 0) <= 3


def hand_land_units(ctx: Context) -> list[list[Unit]]:
    """Units of each land in hand (one land drop a turn), most colours first; Gaea's Cradle left to the search."""
    out = []
    for h in ctx.view.hand:
        if not h.is_land or h.name == CRADLE:
            continue
        u = land_units(ctx, h)
        if u is not None:
            out.append(u)
    return sorted(out, key=lambda u: -sum(len(x) for x in u))


def pay(units: tuple, pips: list[frozenset], generic: int, *, any_colour: bool = False) -> tuple | None:
    """Pay ``pips`` (exact matching, narrowest units first) and ``generic`` from ``units``; the units left (sorted),
    or None. ``any_colour``: every unit pays any coloured pip (Agatha's Soul Cauldron, creature abilities). The
    shared matcher: resources.pay_units."""
    from .resources import pay_units
    return pay_units(units, pips, generic, any_colour=any_colour)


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
    srcs: tuple = ()                # one unit per mana source we control (next turn: all untapped), for colours
    conv: dict = field(default_factory=dict)   # Derevi and Emiel out: {0: converts now, 1: converts next turn}
    conv_why: str = ""              # sisay_convert's reason when the real board does not convert
    doom_fetch: bool = True         # Mount Doom may still be in the library (Sisay can find it)
    doom_hand: bool = False         # Mount Doom in hand (a land drop puts the outlet out)
    drop_doom: bool = False         # this turn's land drop is Mount Doom (its mana is not a loop colour source)
    selvala: int = 99               # Selvala taps from this turn offset (0: out and untapped now, 1: out, 99: not out)
    max_power: int = 0              # greatest engine power among our creatures other than Sisay
    need: int = 40                  # Mount Doom pings that kill every living opponent (highest life)
    budget: int = 2990              # sisay_convert's interaction budget a turn
    conv_model: Any = None          # sisay_convert's model of the real board (M2: planned boards are checked with it)
    still: bool = False             # no creature's ability can be activated (Cursed Totem): Sisay finds nothing and no loop runs
    memo: dict = field(default_factory=dict)    # planned-board checks already made (key -> converts)

    def power(self, colours: frozenset) -> int:
        return 2 + len(colours) + self.power_bonus


def _sisay_plays(ctx: Context) -> int:
    """Times Sisay has been cast from the command zone: the count every deck shares (specialist.count_plays), countered casts included. A
    cast from hand counts for nothing: a bounced Sisay stays there."""
    from .specialist import count_plays
    count_plays(ctx)
    mem = ctx.memory.__dict__.setdefault(MEM, {})
    mem["plays"] = int((ctx.memory.__dict__.get("csi_cmd_tax") or {}).get(SISAY, 0))
    return mem["plays"]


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
    selvala = next((p for p in me.battlefield if p.name == SELVALA), None)
    sel_turn = 99
    if selvala is not None and not _restricted(selvala):
        sick = selvala.summoning_sick and not (_haste(ctx) or selvala.has("haste"))
        sel_turn = 0 if not (sick or selvala.tapped) else 1
    max_power = max((int(p.power or 0) for p in me.battlefield if p.is_creature and p.name != SISAY), default=0)
    lives = [int(o.life) for o in ctx.view.opponents if o.alive and int(o.life) > 0]
    budget = int(ctx.p("sisay_convert_budget", 2990)) if hasattr(ctx, "p") else 2990
    cradle_hand = any(h.name == CRADLE for h in ctx.view.hand)
    if cradle_hand:
        hand[CRADLE] = card(ctx, CRADLE) or Card(CRADLE, "", 0, frozenset(), ("Land",), True)
    return Board(
        sisay_out=sisay is not None, sisay_castable=cast,
        sisay_cost="{%d}{2}{W}" % (2 * _sisay_plays(ctx)) if _sisay_plays(ctx) and not any(h.name == SISAY for h in ctx.view.hand) else "{2}{W}",
        power_bonus=bonus, colours=frozenset(colours), legends=frozenset(legends),
        creatures=sum(1 for p in me.battlefield if p.is_creature),
        cradle_out=any(p.name == CRADLE for p in me.battlefield), bloom_ready=bloom_ready,
        doom_out=any(p.name == DOOM for p in me.battlefield), library=lib, hand=hand,
        now=tuple(units_now(ctx)), nxt=tuple(units_next(ctx)), lands=hand_land_units(ctx),
        land_drop=int(getattr(ctx.view, "land_drops_used", 0) or 0) == 0,
        cauldron=any(p.name == CAULDRON for p in me.battlefield) and not ouphe_out(ctx),
        agent=agent_out(ctx), perm_colours=_perm_colours(ctx), srcs=tuple(_sorted_units(source_units(ctx))),
        doom_fetch=_doom_fetchable(ctx), doom_hand=any(h.name == DOOM for h in ctx.view.hand),
        selvala=sel_turn, max_power=max_power, still=_creatures_still(ctx), need=max(lives, default=0), budget=budget,
        conv_model=_real_model(ctx, budget), **convert_checks(ctx))


def _real_model(ctx: Context, budget: int) -> Any:
    """sisay_convert's model of the real board (its sources), for the planned-board check (``planned_converts``)."""
    from . import sisay_convert as sc
    try:
        return sc.read_model(ctx, budget)
    except Exception:  # noqa: BLE001 - a board the executor's model cannot read: the planned check is skipped
        return None


def _sorted_units(units: Any) -> list:
    return sorted(units, key=lambda u: (len(u), "".join(sorted(u))))


def source_units(ctx: Context) -> list[Unit]:
    """One unit per mana source for the colour test (Gaea's Cradle one {G}; Mount Doom left out: tapping it for
    mana spends the outlet; Kinnan's generic extras left out)."""
    ouphe = ouphe_out(ctx)
    out: list[Unit] = []
    for p in ctx.view.me.battlefield:
        if _restricted(p) or p.name == DOOM:
            continue
        if p.name == CRADLE:
            out.append(Unit("G"))
            continue
        if p.tapped and any("doesn't untap during your untap step" in str(r).lower() for r in p.rules or []):
            continue
        u, sac = perm_units(ctx, p, ouphe=ouphe)
        if not sac or not p.tapped:
            out += [x for x in u if x != GENERIC]
    return out


def _doom_fetchable(ctx: Context) -> bool:
    from .sisay_convert import doom_zone
    return not any(p.name == DOOM for p in ctx.view.me.battlefield) and doom_zone(ctx) == ""


def convert_checks(ctx: Context) -> dict[str, Any]:
    """With Derevi and Emiel on the battlefield: does sisay_convert's simulation win now, and on our next turn with
    every source untapped (no draws assumed)? The planner's goal is exactly that simulation (training round 4:
    gf g01-b074 and g01-b5cf were called 'loop board assembled' while the executor could not kill)."""
    names = {p.name for p in ctx.view.me.battlefield}
    if not set(LOOP) <= names:
        return {}
    from collections import Counter
    from . import sisay_convert as sc
    budget = int(ctx.p("sisay_convert_budget", 496)) if hasattr(ctx, "p") else 496
    try:
        now = sc.read_model(ctx, budget)
    except Exception:  # noqa: BLE001 - a board the executor's model cannot read: leave the goal to the colours
        return {}
    p_now = sc.simulate(now)
    nxt = sc.Model(pool=Counter(), sources=[sc.Source(**{**x.__dict__, "tapped": False, "usable": True})
                                            for x in now.sources if not (x.sac and x.tapped)],
                   doom="ready" if now.doom != "absent" else "absent",
                   can_fetch=now.can_fetch or (now.hidden and not now.doom_gone),
                   lives=[int(o.life) for o in ctx.view.opponents if o.alive and int(o.life) > 0],
                   budget=budget, life=now.life, doom_pid=now.doom_pid, cradle_in_library=now.cradle_in_library,
                   creatures=now.creatures, floor=now.floor, doom_gone=now.doom_gone)
    for x in nxt.sources:
        if x.kind == "cradle":
            x.amount = now.creatures
    p_next = sc.simulate(nxt)
    why = "" if p_now.win else p_now.summary() + ("" if not p_next.win else "; converts next turn")
    if not p_now.win and not p_next.win:
        why = p_now.summary() + f"; next turn: {p_next.reason}"
    return {"conv": {0: p_now.win, 1: p_now.win or p_next.win}, "conv_why": why}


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
    srcs: tuple = ()                # one unit per mana source (the colour test)
    changed: bool = False           # the board differs from the real one (a step or a land was added)
    selvala: int = 99               # first turn offset Selvala taps (99: not on this board)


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
            return "loop board assembled" if self.turns == 0 else "loop board converts next turn (sources untap)"
        head = "; ".join(f"+{t} {k} {n}" for t, k, n in self.steps[:6])
        return (f"loop board in {self.turns} turn(s)" if self.goal else f"no loop board in {HORIZON} turns") + \
            f": {head}" + (" ..." if len(self.steps) > 6 else "")


def _goal(b: Board, n: Node) -> bool:
    """The loop board sisay_convert can turn into a kill. On the real board (nothing added) that is the executor's
    own simulation, now (turn 0) or with every source untapped (later turns); on a planned board: Derevi and Emiel,
    an outlet (Mount Doom out or in hand, or Sisay out with Mount Doom still in the library), a net-positive source,
    and the colours: {W}{U}{B}{R}{G} for Sisay's search (Mount Doom not out) and {B}{R} for a ping, each from its
    own source (Gaea's Cradle pays one {G}); or Selvala as the source (``selvala_closes``: her split makes the
    colours)."""
    return bool(_goal_via(b, n))


def _goal_via(b: Board, n: Node) -> str:
    """'' (no loop board), 'real' (the executor's own simulation), 'proven' (Gaea's Cradle or Bloom Tender) or
    'selvala' (Selvala is the only net-positive source on the planned board)."""
    if b.still or not set(LOOP) <= n.legends:
        return ""
    if not n.changed and b.conv:
        return "real" if b.conv.get(0 if n.t == 0 else 1) else ""
    doom = b.doom_out or b.doom_hand or DOOM in n.legends
    if not (doom or (n.sisay and b.doom_fetch)):
        return ""
    cradle = n.cradle and n.creatures > 3
    bloom = n.bloom_turn <= n.t and (n.bloom_turn == 0 or
                                     len(b.perm_colours | n.colours | {"G"} | ({"W"} if n.sisay else set())) > 3)
    if bloom and _convertible(b, n, doom):
        return "proven"
    if cradle and _convertible(b, n, doom) and planned_converts(b, n):
        return "proven"
    return "selvala" if selvala_closes(b, n) else ""


def planned_converts(b: Board, n: Node) -> bool:
    """M2 (the untap_loop prerequisite 'an outlet's colours each iteration'): a Gaea's Cradle loop board with no Bloom
    Tender is a loop board only when sisay_convert's own simulation kills on it, with every source untapped (a
    necessary condition for now, exact for a later turn): Cradle makes green only, so each ping's {B}{R} must come from
    sources Derevi untaps one a blink. Round 9 tr-r09 g01-9ab1 (Sisay rows 231-254): Derevi + Emiel + Cradle + Mount
    Doom with Avacyn's Pilgrim, Noble Hierarch and Starting Town was called 'loop board in 0 turn(s)' while the
    executor's simulation said '1/31 pings ... no progress', and the planner stopped looking for Selvala or Bloom
    Tender. Without a model of the real board the old colour rule stands."""
    m0 = b.conv_model
    if m0 is None:
        return True
    from collections import Counter
    from . import sisay_convert as sc
    doom_bf = b.doom_out or b.doom_hand or DOOM in n.legends
    key = (n.creatures, doom_bf, n.sisay, n.srcs, n.cradle)
    if key in b.memo:
        return b.memo[key]
    sources = [sc.Source(**{**x.__dict__, "tapped": False, "usable": True}) for x in m0.sources
               if not (x.sac and x.tapped)]
    cols = frozenset(b.perm_colours | n.colours | {"G"} | ({"W"} if n.sisay else set()))
    for x in sources:
        if x.kind == "cradle":
            x.amount = n.creatures
        elif x.kind == "bloom":
            # Bloom Tender on the planned board: one mana of each colour among our permanents then (as _goal_via)
            x.colours, x.amount = frozenset(x.colours) | cols, len(frozenset(x.colours) | cols)
    extra = Counter(n.srcs) - Counter(b.srcs)
    k = 0
    for u, cnt in sorted(extra.items(), key=lambda kv: "".join(sorted(kv[0]))):
        for _ in range(cnt):
            if u == Unit("G") and n.cradle and not any(x.kind == "cradle" for x in sources):
                sources.append(sc.Source("plan-cradle", CRADLE, "cradle", n.creatures, frozenset("G"), {},
                                         "plan-cradle", False, True))
                continue
            k += 1
            pid = f"plan-{k}"
            sources.append(sc.Source(pid, "planned source", "one", 1, frozenset(u), {c: pid for c in u}, "", False,
                                     True))
    m = sc.Model(pool=Counter(), sources=sources, doom="ready" if doom_bf else "absent",
                 can_fetch=bool(n.sisay and b.doom_fetch), lives=list(m0.lives) if (m0.lives or m0.protected) else [b.need], budget=b.budget,
                 life=m0.life, doom_pid=m0.doom_pid, cradle_in_library=m0.cradle_in_library, creatures=n.creatures,
                 floor=m0.floor, protected=dict(m0.protected), doom_gone=m0.doom_gone)
    ok = bool(sc.simulate(m).win)
    b.memo[key] = ok
    return ok


def selvala_x(b: Board, n: Node) -> int:
    """Selvala's X on a planned board: Sisay's power (out), our other creatures' engine powers, Emiel's 4."""
    return max(b.power(n.colours) if n.sisay else 0, b.max_power, 4 if EMIEL in n.legends else 0)


def selvala_closes(b: Board, n: Node) -> bool:
    """Selvala as the net-positive source: she taps this turn offset, a green source pays her first {G}, and the
    kill fits the interaction budget (per ping a blink for Mount Doom, ceil(6 / (X - 4)) blinks on her, the ping)."""
    if n.selvala > n.t:
        return False
    x = selvala_x(b, n)
    if x <= 4 or not any("G" in u for u in n.srcs):
        return False
    from .sisay_convert import COST
    per_ping = COST["blink"] * (1 + -(-6 // (x - 4))) + COST["ping"]
    return b.need * per_ping + COST["fetch"] <= b.budget


def _convertible(b: Board, n: Node, doom: bool) -> bool:
    srcs = n.srcs
    if not doom and pay(srcs, [Unit(c) for c in WUBRG], 0, any_colour=b.cauldron) is None:
        return False
    return pay(srcs, [Unit("B"), Unit("R")], 0) is not None


def _value(n: Node) -> tuple:
    pieces = sum(1 for x in LOOP if x in n.legends) + (1 if n.cradle else 0)
    return (n.sisay, pieces, len(n.colours), -n.t)


def _creatures_still(ctx: Context) -> bool:
    """tr-r21 ia-fresh-08 s2 rows 155 and 162 (F-178): Sisay's fetches were planned, and the turn's mana spent for them, under Cursed Totem."""
    from .win_search import read_hate
    return bool(read_hate(ctx.view).creatures_off)


REACHES = re.compile(r"(?:destroy|exile|return) (?:up to one )?target (?:[\w ,]*\bartifact\b|(?:nonland )?permanent)", re.I)


def _frees_sisay(spec: Any, ctx: Context) -> list[Recommendation]:
    """What a tutor finds while an opponent's artifact stops every creature's ability and no card in hand reaches it: one that does, a land before a
    spell (F-178, tr-r21 ia-fresh-08 s2 row 171: Derevi for the loop under Cursed Totem)."""
    from .turn_order import ANSWER_LAND
    if spec.p("csi_goldfish", 0) or not (ctx.req.message or "").lower().startswith("select a card") or not _creatures_still(ctx):
        return []

    def reach(name: str) -> bool:
        return any(REACHES.search(str(r)) for r in ((ctx.catalogue.get(name) if ctx.catalogue is not None else None) or {}).get("rules") or [])
    here = {str(p.id) for p in ctx.view.me.battlefield} | {str(h.id) for h in ctx.view.hand}
    offered = [c for c in ctx.choices if reach(str(c.get("name"))) and str(choice_key(c)) not in here]
    if not offered or any(reach(h.name) for h in ctx.view.hand):
        return []

    def order(c: dict) -> tuple:
        e = ctx.catalogue.get(str(c.get("name"))) or {}
        return not any(ANSWER_LAND.search(str(r)) for r in e.get("rules") or []), e.get("mana_value") or 0, str(c.get("name"))
    c = min(offered, key=order)
    return [spec.rec({"choice": choice_key(c)}, 200.0, f"{c.get('name')} reaches what stops Sisay's ability", csi_level=4)]


def _fetch_candidates(b: Board, n: Node) -> list[Card]:
    if b.still:
        return []
    p = b.power(n.colours)
    legal = [b.library[x] for x in sorted(n.library) if b.library[x].mv < p]
    out = [c for c in legal if c.name in LOOP or (c.name == CRADLE and not n.cradle)
           or (c.name == SELVALA and n.selvala == 99 and not (n.cradle and n.creatures > 3))]
    # a legendary mana source of a colour our sources lack (Otawara {U}, Boseiju {G}, Mount Doom {B}/{R}, Mox
    # Amber): the colour test needs one source per pip of Sisay's search and of a ping
    lack = set(WUBRG) - set().union(*n.srcs) if n.srcs else set(WUBRG)
    for c in legal:
        if c not in out and c.mana & lack and c.name != DOOM:
            out.append(c)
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
    srcs = n.srcs
    if c.name == CRADLE:
        units = tuple(sorted(units + (Unit("G"),) * creatures, key=lambda u: (len(u), "".join(sorted(u)))))
        srcs = srcs + (Unit("G"),)
    elif c.name == BLOOM:
        srcs = srcs + tuple(Unit(x) for x in sorted(b.perm_colours | colours | {"G"}))
    elif c.mana and c.name != DOOM and c.mana != COLOURLESS:
        srcs = srcs + (Unit(c.mana - COLOURLESS),)
    bloom_turn = n.bloom_turn
    if c.name == BLOOM:
        bloom_turn = n.t + 1
    selvala = n.t + 1 if c.name == SELVALA else n.selvala
    return Node(n.t, n.sisay if sisay is None else sisay, frozenset(legends), frozenset(colours),
                n.library if library is None else library, n.hand if hand is None else hand, units, creatures,
                cradle, bloom_turn, n.lands_used, tuple(_sorted_units(srcs)), True, selvala)


def _next_turn(b: Board, n: Node) -> Node:
    units = list(b.nxt)
    lands_used = min(n.lands_used + 1, len(b.lands))
    for land in b.lands[:lands_used]:          # lands played earlier stay, plus this turn's drop
        units += land
    if n.cradle:
        units += [Unit("G")] * n.creatures
    srcs = n.srcs + (tuple(b.lands[lands_used - 1]) if lands_used > n.lands_used else ())
    return Node(n.t + 1, n.sisay, n.legends, n.colours, n.library, n.hand,
                tuple(sorted(units, key=lambda u: (len(u), "".join(sorted(u))))), n.creatures, n.cradle,
                n.bloom_turn, lands_used, tuple(_sorted_units(srcs)), n.changed or lands_used > n.lands_used,
                n.selvala)


def search(b: Board, *, horizon: int = HORIZON, cap: int = NODE_CAP, extra_now: tuple = (), extra_next: tuple = (),
           first_cast: Card | None = None, first_fetch: Card | None = None, selvala: bool = True) -> Plan:
    """The shortest plan (turns, then steps) to the loop board. ``extra_*`` and ``first_cast`` are used by the
    Sisay-casting rule to try a mana source first."""
    bloom_turn = 0 if b.bloom_ready else 99
    units = tuple(sorted(b.now + extra_now, key=lambda u: (len(u), "".join(sorted(u)))))
    hand = frozenset(x for x in b.hand if x not in TUTORS)
    cradle_drop = b.land_drop and CRADLE in hand and not b.cradle_out
    if b.land_drop and b.lands and not cradle_drop:
        units = tuple(sorted(units + tuple(b.lands[0]), key=lambda u: (len(u), "".join(sorted(u)))))
    dropped = b.land_drop and b.lands and not cradle_drop
    srcs = b.srcs + (tuple(b.lands[0]) if dropped and not b.drop_doom else ())
    start = Node(0, b.sisay_out, b.legends, b.colours, frozenset(b.library), hand - {CRADLE}, units, b.creatures,
                 b.cradle_out, bloom_turn, 1 if dropped else 0, tuple(_sorted_units(srcs)),
                 bool(dropped and b.lands[0]), b.selvala)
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
        start = Node(**{**start.__dict__, "units": left, "changed": True,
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
        key = (n.t, n.sisay, n.legends, n.library, n.hand, n.units, n.creatures, n.cradle, n.bloom_turn, n.selvala)
        if key in seen:
            continue
        seen.add(key)
        via = _goal_via(b, n)
        if via == "selvala" and selvala:
            # a Selvala-only loop board is taken when no Gaea's Cradle or Bloom Tender board comes as soon (those
            # lines are proven in play): the same search without Selvala goals decides
            alt = search(b, horizon=n.t, cap=cap, extra_now=extra_now, extra_next=extra_next, first_cast=first_cast,
                         first_fetch=first_fetch, selvala=False)
            if alt.goal and alt.turns <= n.t:
                return alt
            return Plan(True, steps, n.t, b.power(n.colours),
                        "shortest plan to the loop board (Selvala as the source)", counter)
        if via and via != "selvala":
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
            useful = name in LOOP or name in (BLOOM, SELVALA) or (c.legendary and bool(c.colours - n.colours))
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


ROCK_TURNS = 4                      # how far ahead a fetched mana source's place is looked for


def rock_with_a_place(ctx: Context, names: list[str], top: bool) -> tuple[str, str] | None:
    """(mana source, why) among what a tutor offers: the one with which Sisay's five-colour search is payable soonest, with the lands
    and permanents we hold now and no draw counted; None when none makes it sooner than without (F-121: tr-r17 ia-seen-05 row 22, Mana
    Vault was found on turn 1 and never cast, all its mana colourless; Relic of Legends pays the search two turns later). ``top``: it
    is our next draw, else it comes to hand now. A tutor that can find a loop piece is left to the win's own order."""
    b = read_board(ctx)
    if b.agent or CRADLE in b.hand or set(LOOP) & set(names):
        return None
    hand = [h.name for h in ctx.view.hand]
    out_now = {p.name for p in ctx.view.me.battlefield}
    ready = sum(1 for p in ctx.view.me.battlefield if p.is_creature and p.name != SISAY)
    legends = 0 if RELIC in out_now else sum(1 for p in ctx.view.me.battlefield if p.is_creature and (card(ctx, p.name) or _NONE).legendary and p.name != SISAY)
    ours = ctx.view.my_turn and ctx.view.is_main_phase
    sisay_pay, search_pay, ouphe = parse_cost(b.sisay_cost), [Unit(c) for c in WUBRG], ouphe_out(ctx)

    def lands(t: int) -> list:
        k = min(len(b.lands), t + (1 if ours and b.land_drop else 0))
        return [u for land in b.lands[:k] for u in land]

    def first(cd: Card | None, own: list, granted: bool, tapped: bool) -> int:
        """The first turn the search is payable, over the turns Sisay and ``cd`` can be cast on."""
        best = ROCK_TURNS + 1
        start = 0 if ours else 1
        for s in [-1] if b.sisay_out else range(start, ROCK_TURNS + 1):
            for r in [ROCK_TURNS + 9] if cd is None else range(1 if top or not ours else 0, ROCK_TURNS + 1):
                for t in range(start, best):
                    left = tuple(_sorted_units((b.now if t == 0 else b.nxt) + tuple(lands(t))))
                    sisay_in = 1 if b.sisay_out or s <= t else 0

                    def made(at: int) -> list:
                        if at < r or cd is None:
                            return []
                        if granted:
                            return [ANY] * (ready + (1 if b.sisay_out or s < at else 0))
                        return list(own) + ([ANY] * (legends + sisay_in) if tapped else [])
                    for due, cost, here in sorted(((s, sisay_pay, 0), (r, parse_cost(cd.cost) if cd else ([], 0), 1)), key=lambda x: -x[2]):
                        if due == t:
                            got = pay(left, *cost)
                            if got is None:
                                break
                            left = got
                            if here:
                                left = tuple(_sorted_units(left + tuple(made(t))))
                    else:
                        if t > r:
                            left = tuple(_sorted_units(left + tuple(made(t))))
                        if (b.sisay_out or s <= t) and pay(left, search_pay, 0, any_colour=b.cauldron) is not None:
                            best = t
                            break
                        continue
                    break                                               # this turn's cast cannot be paid
        return best

    base = first(None, [], False, False)
    found = None
    for n in sorted(names):
        cd = card(ctx, n)
        if cd is None or "Land" in cd.types or n in hand or n in out_now and cd.legendary:
            continue
        rules = [str(r) for r in (ctx.catalogue.get(n) or {}).get("rules") or []]
        text = " ".join(rules).lower()
        granted = re.search(r"creatures you control have [\"']\{t\}: add one mana of any color", text) is not None
        if "Artifact" in cd.types and ouphe or not granted and ("you may discard" in text or "you may exile a" in text or cd.creature):
            continue

        class _P:
            id, name, counters, tapped = "h", n, {}, False
            card = {"types": list(cd.types)}
        _P.rules = rules
        own, sac = ([], False) if granted else perm_units(ctx, _P, ouphe=ouphe)
        if not own and not granted or sac or "doesn't untap during your untap step" in text:
            continue                                            # once is not a search a turn
        t = first(cd, own, granted, "tap an untapped legendary creature you control: add" in text)
        if t < base and (found is None or (t, cd.mv, n) < found[:3]):
            found = (t, cd.mv, n)
    return None if found is None else (found[2], f"it pays Sisay's search {found[0]} turn(s) from now")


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


def _search_choice(ctx: Context, action: dict[str, Any]) -> bool:
    """Whether ``action`` activates Sisay's search."""
    c = _choice(ctx, SISAY, cast=False)
    return c is not None and str(action.get("choice", "")) == choice_key(c)


def note_sent_plan(ctx: Context, action: dict[str, Any], plan: str | None) -> None:
    """Remember the payment sent with Sisay's search so a search that never prompts can be recognised
    (``check_failed_search``): training round 7 gf g01-77b9 paid with her own restricted mana, the bridge cancelled
    the payment, no target prompt came, and the same plan was sent again on later turns."""
    if _search_choice(ctx, action):
        ctx.memory.__dict__.setdefault(MEM, {})["sent"] = {"turn": ctx.view.turn, "plan": plan or "",
                                                           "prompted": False, "judged": False}


def mark_search_prompt(ctx: Context) -> None:
    sent = (ctx.memory.__dict__.get(MEM) or {}).get("sent")
    if sent:
        sent["prompted"] = True


def check_failed_search(ctx: Context) -> bool:
    """On a priority decision with an empty stack: the search we activated this turn drew no target prompt, so its
    payment failed. The plan is remembered as bad (``bad_plan``). True when a failure was newly recorded."""
    mem = ctx.memory.__dict__.get(MEM) or {}
    sent = mem.get("sent")
    if not sent or sent["judged"] or sent["prompted"] or sent["turn"] != ctx.view.turn or ctx.view.stack:
        return False
    sent["judged"] = True
    mem["failed_searches"] = int(mem.get("failed_searches", 0)) + 1
    mem["failed_turn"] = ctx.view.turn
    if sent["plan"]:
        mem.setdefault("bad_plans", []).append(sent["plan"])
    return True


def _failed(mem: dict, plan: str) -> bool:
    """The same sources failed before, in whatever order they were named."""
    from .payment import same_payment
    return any(same_payment(plan, b) for b in mem.get("bad_plans") or [])


def bad_plan(ctx: Context, action: dict[str, Any], plan: str | None) -> bool:
    """A payment for Sisay's search that already failed once this game: the bridge pays instead."""
    return bool(plan) and _failed(ctx.memory.__dict__.get(MEM) or {}, plan) \
        and _search_choice(ctx, action)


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
    # the library: the assumed library's legends plus every card the prompt lists (training round 4 S1: the prompt
    # lists only mana value below the power, so Derevi and Emiel were missing from the later fetches of every
    # candidate's plan and the prompt picked a power-raising legend over the planned Gaea's Cradle); the power as
    # the prompt states it; the fetch itself among the listed cards
    lib = dict(b.library)
    for n in names:
        cd = card(ctx, n)
        if cd is not None:
            lib[cd.name] = cd
    eng_power = int(m.group(1))
    b = Board(**{**b.__dict__, "library": lib, "power_bonus": eng_power - 2 - len(b.colours), "sisay_out": True,
                 "agent": ""})
    # the search's own payment is spent: plan from the units left now, with each candidate fetched
    want, plan = best_fetch(b, legal=set(names))
    if want is None or want not in names:
        return []
    mem = ctx.memory.__dict__.setdefault(MEM, {})
    planned = (mem.get("fetch") or {}).get("target") if (mem.get("fetch") or {}).get("turn") == ctx.view.turn else None
    _note(ctx, plan, {"target": want, "power_now": eng_power, "planned": planned})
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


def _clone_veto(spec: Any, ctx: Context) -> list[Recommendation]:
    """A clone whose X no payment covers for anything worth copying is held: the general count of mana does not see colours."""
    from . import payment
    return [spec.rec({"choice": choice_key(c)}, -100.0, f"sisay dev: {c.get('name')}: no payment reaches a creature worth copying", csi_level=4)
            for c in ctx.choices if c.get("action") == "cast" and payment.copies_by_mana(ctx, str(c.get("name") or ""))
            and payment.clone_payment(ctx, str(c.get("name")), str(c.get("mana_cost") or "")) is None]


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
    drops = [()] if ctx.view.land_drops_used else [tuple(u) for u in b.lands] or [()]    # the main phase has its land drop too (tr-r23 gf-fresh-07 row 32: Enlightened
    for c in ctx.choices:                                                              # Tutor took one of the three mana that Sisay asked for, and two stayed unused)
        name = str(c.get("name") or "")
        if c.get("action") != "cast" or name not in TUTORS:
            continue
        cd = card(ctx, name)
        left = pay(b.now, *parse_cost(cd.cost if cd else ""))
        if left is None or all(pay(tuple(left) + u, pips, generic, any_colour=anyc) is None for u in drops):
            if any(pay(tuple(b.now) + u, pips, generic, any_colour=anyc) is not None for u in drops):
                out.append(spec.rec({"choice": choice_key(c)}, -100.0,
                                    f"sisay dev: {name} now taps the mana for the main phase's {step[1]} {step[2]}",
                                    csi_level=4))
    if out:
        _note(ctx, plan, {"held": "upkeep tutor"})
    return out


def evaluate(spec: Any, ctx: Context) -> list[Recommendation]:
    view = ctx.view
    _sisay_plays(ctx)
    if ctx.kind == "target" and "discard" in (ctx.req.message or "").lower():
        return _discard_guard(spec, ctx)            # any turn: loots, cleanup, opposing discard effects
    if ctx.kind == "target" and SEARCH_PROMPT not in (ctx.req.message or "").lower():
        out = (sis_ahead.answer(spec, ctx) if view.my_turn else []) or sis_ahead.imprint(spec, ctx) or _frees_sisay(spec, ctx) or sis_ahead.tutor_pick(spec, ctx) or sis_ahead.unlock(spec, ctx)
        if out:
            return out
    if not view.my_turn:
        return []
    if ctx.kind == "target" and SEARCH_PROMPT in (ctx.req.message or "").lower():
        mark_search_prompt(ctx)
    elif ctx.kind == "priority":
        check_failed_search(ctx)
    names = {p.name for p in view.me.battlefield}
    if ctx.kind in ("target", "choose_choice", "multi_amount"):
        out = sis_ahead.answer(spec, ctx)
        if out:
            return out
    if ctx.kind in ("amount", "ask", "choose_ability"):
        return sis_ahead.upkeep_pay(spec, ctx) or sis_ahead.answer(spec, ctx) or _counter_can_wait(spec, ctx)          # X of a tutor the plan cast (coordinator._chain must ask for these)
    if ctx.kind == "choose_choice":
        return _colour_answer(spec, ctx)
    if ctx.kind == "multi_amount":
        return _split_answer(spec, ctx)
    if ctx.kind == "target" and DEREVI in names:
        out = _derevi_target(spec, ctx)
        if out:
            return out
    if set(LOOP) <= names and _convert_active(ctx):
        return []                               # the loop board is the executor's
    if ctx.kind == "target" and SEARCH_PROMPT in (ctx.req.message or "").lower():
        return _target(spec, ctx)
    if ctx.kind != "priority":
        return []
    b = read_board(ctx)
    veto = _hate_veto(spec, ctx, b) + _clone_veto(spec, ctx)
    if view.step in ("UPKEEP", "DRAW"):
        return veto + _upkeep_veto(spec, ctx, b)       # also in response to our own tutor (0db7 row 67)
    if not view.is_main_phase or view.stack:
        return veto + (sis_ahead.own_stack(spec, ctx) if not set(LOOP) <= names else [])
    out = list(veto) + failed_guard(spec, ctx, b) + sis_ahead.hold_mox(spec, ctx) + search_guard(spec, ctx, b) + ping_guard(spec, ctx)
    extra = {"convert": b.conv_why} if b.conv_why else {}
    rec = _recover_doom(spec, ctx, b)
    if rec:
        _note(ctx, search(b), dict(extra, recover=DOOM))
        return out + rec
    # the turns to the win with the win search's cards and mana (sis_ahead); this module's own plan when it is sooner
    own = search(b)
    rec, led = sis_ahead.recommend(spec, ctx, own.turns if own.goal else None)
    out += rec
    if led:
        return out
    # (S2) the land drop first, chosen for the plan, then the plan's step (training round 4: six goldfish seats
    # cast a spell or a tutor before the land and the commander slipped a turn)
    rec, lplan = _land_rec(spec, ctx, b)
    if rec:
        _note(ctx, lplan, extra)
        return out + rec
    plan = search(b)
    step = plan.next_now()
    if step is not None and step[1] == "cast" and step[2] == SISAY and b.sisay_castable:
        alt = _sisay_rule(ctx, b, plan)
        if alt is not None:
            c, cd, why = alt
            _note(ctx, plan, dict(extra, rule=why))
            return out + [spec.rec({"choice": choice_key(c)}, SCORE, f"sisay dev: {why}", csi_level=5)]
    if step is not None:
        rec = _step_rec(spec, ctx, b, plan, step)
        if rec:
            if step[1] != "fetch":
                _note(ctx, plan, extra)
            return out + rec
        rec = _crack_rec(spec, ctx, b, plan, step)
        if rec:
            _note(ctx, plan, dict(extra, crack=True))
            return out + rec
    # (b): the search is payable and the plan takes no step now: fetch its next piece early (else the best
    # candidate: a loop piece, Gaea's Cradle, or the legend adding the most colours)
    rec = _spare_fetch(spec, ctx, b, plan)
    if rec:
        return out + rec
    # (c): the plan's step is not available now: a tutor for the plan's next piece
    rec = _tutor_rec(spec, ctx, b, plan)
    _note(ctx, plan, dict(extra, tutor=bool(rec)))
    return out + rec


def _colour_answer(spec: Any, ctx: Context) -> list[Recommendation]:
    """'Select a color of mana' for an any-colour source our search's mana plan tapped: the planned colour."""
    from ..competitive.combo import current_intent
    msg = (ctx.req.message or "").lower()
    mem = ctx.memory.__dict__.setdefault(MEM, {})
    it = current_intent(ctx) or {}
    if not mem.get("colours") or not ("color of mana" in msg or "mana color" in msg or msg == "choose color") or it.get("by") != MEM \
            or it.get("step") != mem.get("pay_step"):
        return []
    top = (ctx.view.stack or [None])[-1]
    if top is not None and not top.get("ability_text") and it.get("card") and str(top.get("name")) != str(it["card"]):
        return []                                   # another spell is being paid for: its own cost says the colour
    from .payment import next_colour
    want = next_colour(ctx, mem)
    word = {v: k for k, v in COLOUR_WORDS.items()}[want]
    c = next((c for c in ctx.choices if str(c.get("description") or c.get("name") or "").lower() == word), None)
    if c is None:
        return []
    return [spec.rec({"choice": choice_key(c)}, 450.0, f"sisay dev: the search's plan taps this for {want}",
                     csi_level=3)]


def _split_answer(spec: Any, ctx: Context) -> list[Recommendation]:
    """Selvala's 'Distribute mana among colors' (GAME_GET_MULTI_AMOUNT) when our search's mana plan tapped her:
    one of each colour Sisay's {W}{U}{B}{R}{G} still needs (the plan's colours left first, then W, U, B, R, G),
    the rest green. M2 replay of tr-r09 seen-12 (Sisay rows 175-177): with Selvala fetched first, the general mana
    adviser made all 7 blue, the search could not be paid and Emiel was never fetched."""
    from collections import Counter
    from ..competitive.combo import current_intent
    from .sisay_convert import SPLIT_PROMPT
    mem = ctx.memory.__dict__.setdefault(MEM, {})
    it = current_intent(ctx) or {}
    if SPLIT_PROMPT not in (ctx.req.message or "").lower():
        return []
    top = (ctx.view.stack or [{}])[-1]             # the spell being paid is on the stack already
    spell = str(top.get("name") or "")
    cost = str(((ctx.catalogue.get(spell) if ctx.catalogue is not None else None) or {}).get("mana_cost") or "")
    cast = bool(cost) and bool(top.get("name")) and not top.get("ability_text") and top.get("owner") in (None, ctx.view.me.name)
    if not cast and (it.get("by") != MEM or it.get("step") != mem.get("pay_step")):
        return []
    legal = ctx.req.legal
    items = list(legal.items or [])
    total = int(legal.total_min or legal.total_max or 0)
    order = []
    if cast:
        # she pays a spell from our hand (tr-r10 fresh-07: the split of an earlier search, one of each colour, paid
        # Emiel's {W}{W} with one white; the cast was undone and the turn's win with it): its colours first
        return _spell_split(spec, ctx, spell, cost, items, total)
    for c in list(mem.get("colours") or []) + list(WUBRG):
        if c in WUBRG and c not in order:
            order.append(c)
    want = Counter(order[:total])
    want["G"] += total - sum(want.values())
    amounts = [int(want.get(str(i.get("description") or "").strip().upper(), 0)) for i in items]
    if not items or sum(amounts) != total:
        return []
    mem["colours"] = [c for c in (mem.get("colours") or []) if c not in want]
    split = " ".join(f"{n}{str(i.get('description'))}" for n, i in zip(amounts, items) if n)
    return [spec.rec({"amounts": amounts}, 450.0, f"sisay dev: Selvala's {total} as {split} for Sisay's search",
                     csi_level=3)]


def _derevi_target(spec: Any, ctx: Context) -> list[Recommendation]:
    """Derevi's 'tap or untap target permanent' untaps our tapped source that makes the most now. The general targeting
    reads the trigger as harmful and values an opposing commander above the reference's own answer (20): 14 triggers of
    five tr-r10 seats went to tapped Kraum and Tymna, and untapped them. The engines' own intents (90) still lead."""
    from dataclasses import replace as _replace
    from types import SimpleNamespace

    from ..generalist.specialists import pending_source
    from . import resources as R
    if pending_source(ctx) != DEREVI or "permanent" not in (ctx.req.message or "").lower():
        return []
    me = ctx.view.me
    up = SimpleNamespace(battlefield=[_replace(p, tapped=False) for p in me.battlefield], name=me.name)
    makes: dict[str, float] = {}
    for s in R.read(SimpleNamespace(view=SimpleNamespace(me=up, opponents=ctx.view.opponents), catalogue=ctx.catalogue,
                                    cedh=None)):
        if s.key and not s.sac:
            worth = s.amount - s.cost.total + 0.1 * len(s.colours - {"C"})
            makes[s.key] = max(makes.get(s.key, 0.0), worth)
    mem = ctx.memory.__dict__.setdefault("csi_derevi", {})
    stamp = (ctx.view.turn, ctx.req.step)
    if mem.get("stamp") != stamp:                   # several triggers at once: a source each
        mem.update(stamp=stamp, used=[])
    offered = {choice_key(c) for c in ctx.choices}
    best = max((p for p in me.battlefield if p.tapped and p.id in offered and p.id not in mem["used"]
                and makes.get(p.id, 0) > 0), key=lambda p: (str(p.id) in sis_ahead.back(ctx), makes[p.id], p.name), default=None)
    if best is None:
        return []
    mem["used"].append(best.id)
    return [spec.rec({"choice": best.id}, 80.0, f"Derevi: untap our tapped mana source {best.name} "
                     f"({makes[best.id]:g})", csi_level=4)]


def _spell_split(spec: Any, ctx: Context, spell: str, cost: str, items: list, total: int) -> list[Recommendation]:
    """Selvala's mana for a spell: the pips the pool lacks, then one of each other colour (Sisay's search), the rest
    green."""
    from collections import Counter
    from .resources import floating
    pool = floating(ctx)
    want: Counter = Counter()
    for c in re.findall(r"\{([WUBRG])\}", cost):
        if pool.get(c, 0) > 0:
            pool[c] -= 1
        else:
            want[c] += 1
    if sum(want.values()) > total:
        return []
    for c in WUBRG:
        if not want[c] and sum(want.values()) < total:
            want[c] += 1
    want["G"] += total - sum(want.values())
    amounts = [int(want.get(str(i.get("description") or "").strip().upper(), 0)) for i in items]
    if not items or sum(amounts) != total:
        return []
    split = " ".join(f"{n}{str(i.get('description'))}" for n, i in zip(amounts, items) if n)
    return [spec.rec({"amounts": amounts}, 460.0, f"sisay dev: Selvala's {total} as {split} for {spell}", csi_level=3)]


def _land_rec(spec: Any, ctx: Context, b: Board) -> tuple[list[Recommendation], Plan | None]:
    """With the land drop unused and a land offered: the land whose board gives the best plan (loop board soonest;
    else Sisay and her first fetch soonest), ties to Mount Doom (the outlet on the battlefield is safe from
    discards: ia g05-ad8b row 219 played Flooded Strand and the Mount Doom in hand was looted away at row 232),
    then the most colours."""
    if not b.land_drop:
        return [], None
    best = None
    # Gaea's Cradle makes nothing without a creature: another land first, Cradle a later drop (tr-r11 fresh-03, seen-08)
    later = not b.creatures and any(c.get("action") == "land" and c.get("name") != CRADLE for c in ctx.choices)
    for i, c in enumerate(ctx.choices):
        if c.get("action") != "land" or later and c.get("name") == CRADLE:
            continue
        name = str(c.get("name") or "")
        h = next((h for h in ctx.view.hand if h.name == name), None)
        if h is None:
            continue
        if name == CRADLE:
            b2, u = b, [Unit("G")]
        else:
            u = land_units(ctx, h)
            if u is None:
                u = []
            rest = list(b.lands)
            if u in rest:
                rest.remove(u)
            if CRADLE in b.hand and not b.cradle_out:
                rest.insert(0, [Unit("G")])             # a drop of a later turn: at least one creature by then
            b2 = Board(**{**b.__dict__, "lands": [u] + rest, "hand": {k: v for k, v in b.hand.items() if k != CRADLE},
                          "doom_out": b.doom_out or name == DOOM, "drop_doom": name == DOOM})
        plan = search(b2)       # the full cap (M1: Gemstone Caverns' {C} counted, 9b12 row 210 needs 3497 nodes)
        sisay_t = 0 if b.sisay_out else next((t for t, k, n in plan.steps if k == "cast" and n == SISAY), 99)
        # ties: Mount Doom, then a land that enters untapped only in our first three turns while it still does
        # (any other land is as good later; it is not)
        key = ((0, plan.turns, len(plan.steps)) if plan.goal else (1, sisay_t, first_fetch_turn(b2, plan))) + \
            (0 if name == DOOM else 1, 0 if early_untapped(ctx, h) else 1, -sum(len(x) for x in u), i)
        if best is None or key < best[0]:
            best = (key, c, plan, name)
    if best is None:
        return [], None
    _, c, plan, name = best
    return [spec.rec({"choice": choice_key(c)}, SCORE, f"sisay dev: land drop first: {name} ({plan.summary()})",
                     csi_level=5, land_open=not plan.goal)], plan


def _crack_rec(spec: Any, ctx: Context, b: Board, plan: Plan, step: tuple) -> list[Recommendation]:
    """The plan's step this turn is not offered because its mana counts an uncracked fetch land: crack it first
    (gf g06-d160 row 54: Misty Rainforest stayed uncracked, Sisay was not castable and Spider-Woman was cast)."""
    if step[0] != 0:
        return []
    for c in ctx.choices:
        if c.get("action") != "activate":
            continue
        p = ctx.view.perms_by_id.get(choice_key(c)) if hasattr(ctx.view, "perms_by_id") else None
        p = p or next((q for q in ctx.view.me.battlefield if q.name == c.get("name")), None)
        if p is None or p.tapped or not p.is_land:
            continue
        if _special_land(ctx, list(p.rules or [])) and "search your library" in " ".join(p.rules or []).lower():
            return [spec.rec({"choice": choice_key(c)}, SCORE,
                             f"sisay dev: crack {p.name} first: the plan's {step[1]} {step[2]} needs its land "
                             f"({plan.summary()})", csi_level=5)]
    return []


def _recover_doom(spec: Any, ctx: Context, b: Board) -> list[Recommendation]:
    """Mount Doom in our graveyard with Derevi and Emiel out: Colossal Skyturtle's channel ("{2}{G}, Discard this
    card: Return target card from your graveyard to your hand"), the deck's one card that returns it."""
    from .sisay_convert import doom_zone
    if b.doom_out or not set(LOOP) <= b.legends or doom_zone(ctx) != "graveyard":
        return []
    for c in ctx.choices:
        if "skyturtle" not in str(c.get("name") or "").lower():
            continue
        texts = " ".join(str(a) for a in c.get("playable_abilities") or []).lower()
        if c.get("action") == "activate" and "graveyard" in texts or "channel" in texts:
            it = dict(intent("Colossal Skyturtle", "return target card", targets=[DOOM]), by=MEM)
            return [spec.rec({"choice": choice_key(c)}, SCORE, "sisay dev: Colossal Skyturtle returns Mount Doom "
                             "from the graveyard (the loop's outlet)", csi_level=5, combo_intent=it)]
    return []


def _plan_pieces(ctx: Context) -> set[str]:
    keep = {DEREVI, EMIEL, CRADLE, BLOOM}
    if not any(p.name == DOOM for p in ctx.view.me.battlefield):
        keep.add(DOOM)
    last = (ctx.memory.__dict__.get(MEM) or {}).get("last") or {}
    for st in last.get("steps") or []:
        parts = str(st).split(" ", 2)
        if len(parts) == 3:
            keep.add(parts[2])
    return keep - {SISAY}


def _counter_can_wait(spec: Any, ctx: Context) -> list[Recommendation]:
    """Emiel's counter is not paid with mana that a spell of our hand needs in this main phase. (tr-r16 ia-seen-01 row 140: {G/W} from three
    lands, and Rhystic Study stayed in hand for a turn.)"""
    m = re.match(r"pay \{(\d+|[wubrg/]+)\} and put (a|one) \+1/\+1 counter", (ctx.req.message or "").lower())
    if ctx.kind != "ask" or m is None or not str(ctx.view.step or "").endswith("MAIN"):
        return []
    have, price = ctx.view.available_mana(), int(m[1]) if m[1].isdigit() else 1
    lost = [h.name for h in ctx.view.hand if not h.is_land and have - price < h.mana_value <= have]
    return [spec.rec({"choice": "no"}, 60.0, f"sisay dev: the mana is for {lost[0]}, not for a counter", csi_level=5)] if lost else []


def _loot_in_a_win(spec: Any, ctx: Context) -> list[Recommendation]:
    """A loot in the middle of our committed win (Gran-Gran tapped for the engine): last of all go the cards the rest of the line plays,
    then what keeps the win from being stopped where opponents play, then mana that costs nothing. (tr-r16 ia-seen-02 rows 116-194:
    Mental Misstep, Mox Diamond, Silence and Lotus Petal went and The Queen of Dale stayed; Force of Will stopped the win.)"""
    from .coordinator import win_plan
    plan = win_plan(ctx.memory)
    names = [str(c.get("name") or "") for c in ctx.choices]
    if plan is None or plan.turn != ctx.view.turn or not all(n in {h.name for h in ctx.view.hand} for n in names):
        return []
    line = {str(s.name) for s in plan.route.steps}
    gold = bool(ctx.p("csi_goldfish", 0))

    def worth(n: str) -> int:
        card = (ctx.catalogue.get(n) if ctx.catalogue else None) or {}
        text = " ".join(str(r) for r in card.get("rules") or []).lower()
        if n in line:
            return 3
        if not gold and re.search(r"counter target|opponents can't cast|can't be countered|(change the|choose) (new )?targets? (of|for) target", text):
            return 2
        free = "Artifact" in (card.get("types") or []) and int(card.get("mana_value") or 0) == 0
        return 1 if free and re.search(r"\{t\}[^:]*: add ", text) else 0
    least = min(map(worth, names))
    why = ("", "free mana in the middle of our win", "it guards the win under way", "the win under way plays it")
    return [spec.rec({"choice": choice_key(c)}, -100.0, f"sisay dev: keep {n}: {why[worth(n)]}", csi_level=4)
            for c, n in zip(ctx.choices, names) if worth(n) > least]


def _discard_guard(spec: Any, ctx: Context) -> list[Recommendation]:
    """A discard prompt: plan pieces in hand (Derevi, Emiel, Gaea's Cradle, Bloom Tender, Mount Doom while it is not
    on the battlefield, the plan's named steps) are vetoed while anything else can go (ia g05-ad8b row 232: 'Mount
    Doom is the least useful (0.5)')."""
    during = _loot_in_a_win(spec, ctx)
    if during:
        return during
    keep = _plan_pieces(ctx)
    pieces = [c for c in ctx.choices if str(c.get("name") or "") in keep]
    if len(pieces) == len(ctx.choices):
        return []
    return [spec.rec({"choice": choice_key(c)}, -100.0, f"sisay dev: keep {c.get('name')} (a plan piece)",
                     csi_level=4) for c in pieces] + _land_to_spare(spec, ctx, keep)


def _land_to_spare(spec: Any, ctx: Context, keep: set[str]) -> list[Recommendation]:
    """One land is played a turn: a land no turn has room for before the one after next goes before a spell that next turn's mana
    casts (F-105: tr-r17 gf-seen-01 rows 36 and 57, Rhystic Study and Spider-Woman went with two lands in hand)."""
    from . import card_worth
    from .goldfish import interaction_cards
    v = ctx.view
    open_drop = v.my_turn and v.is_main_phase and not int(getattr(v, "land_drops_used", 0) or 0)
    offered = {str(c.get("name") or "") for c in ctx.choices}
    lands = [h for h in v.hand if h.is_land]
    if len(lands) < 2 + open_drop or not any(h.name in offered - keep - card_worth.answers_too(ctx) for h in lands):
        return []
    here = {p.name for p in v.me.battlefield}
    units, drops = units_next(ctx), hand_land_units(ctx) or [[]]
    if len(units) + 1 < 4:
        return []                           # short of lands: every one is still needed
    out = []
    for c in ctx.choices:
        cd = card(ctx, str(c.get("name") or ""))
        if cd is None or cd.name in keep or "Land" in cd.types or not cd.cost or cd.legendary and cd.name in here or \
                ctx.p("csi_goldfish", 0) and cd.name in interaction_cards():
            continue
        if any(pay(tuple(units + u), *parse_cost(cd.cost)) is not None for u in drops):
            out.append(spec.rec({"choice": choice_key(c)}, -100.0, f"sisay dev: keep {cd.name}: next turn's mana casts it, and a land in hand "
                                "has no turn to be played before the one after", csi_level=4))
    return out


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


def _fetch_rec(spec: Any, ctx: Context, b: Board, c: dict[str, Any], want: str, fplan: Plan,
               text: str) -> list[Recommendation]:
    """Activate Sisay's search for ``want`` with an exact mana plan (training round 4 gf g01-0a8b rows 144-150:
    without one the generic payer tapped Tropical Island for {G}, the {U} could not be paid and the activation was
    rolled back) and the same target the prompt will compute."""
    mem = ctx.memory.__dict__.setdefault(MEM, {})
    mem["pay_step"] = mem.get("pay_step", 0) + 1
    mem["fetch"] = {"turn": ctx.view.turn, "target": want}
    action = {"choice": choice_key(c)}
    payment = search_payment(ctx, b)
    mem["colours"] = []
    if payment is not None and not _failed(mem, payment[0]):
        from .payment import askers
        action["mana_plan"], mem["colours"] = payment
        mem["askers"] = askers(ctx, payment[0])
    elif not b.cauldron:
        mem["pay_step"] -= 1
        mem.pop("fetch", None)
        return _no_plan_veto(spec, c, f"fetch {want}")
    it = dict(intent(SISAY, "search your library", targets=[want]), by=MEM, step=mem["pay_step"])
    _note(ctx, fplan, {"target": want, "mana_plan": action.get("mana_plan")})
    return [spec.rec(action, SCORE, f"sisay dev: {text} ({fplan.summary()})", csi_level=5, combo_intent=it)]


def _no_plan_veto(spec: Any, c: dict[str, Any], what: str) -> list[Recommendation]:
    """F-085 / I-027 (tr-r08 gf e91e Sisay1 rows 124-129): Sisay's search activated with no exact {W}{U}{B}{R}{G}
    payment leaves the colours to the generic payer; when it picks wrong the activation is rolled back and the bridge
    hides the search for the rest of the turn, and the turn's mana goes elsewhere. No exact plan: no activation (by
    this module or the reference pilot) until the board pays it."""
    return [spec.rec({"choice": choice_key(c)}, -100.0, f"sisay dev: no exact {{W}}{{U}}{{B}}{{R}}{{G}} payment for "
                     f"Sisay's search ({what}): not activated (the generic payer would roll it back and the search "
                     f"would be hidden for the turn)", csi_level=4)]


def search_guard(spec: Any, ctx: Context, b: Board) -> list[Recommendation]:
    """The reference pilot's own Sisay activations (card_adviser 'Sisay: tutor X') get the same rule."""
    if b.cauldron:
        return []
    c = _choice(ctx, SISAY, cast=False)
    if c is None or search_payment(ctx, b) is not None:
        return []
    return _no_plan_veto(spec, c, "any target")


def failed_guard(spec: Any, ctx: Context, b: Board | None = None) -> list[Recommendation]:
    """Sisay's search was undone this turn (no target prompt came): not again before the next turn. tr-r10b seen-02 rows
    201-218 activated it four times in one turn without the mana for it. An exact payment that has not failed is another try and
    stays open (tr-r15b fresh-02 row 85: the third one went through in round 15)."""
    c, mem = _choice(ctx, SISAY, cast=False), ctx.memory.__dict__.get(MEM) or {}
    if c is None or mem.get("failed_turn") != ctx.view.turn:
        return []
    payment = search_payment(ctx, b) if b is not None else None
    another = payment is not None and not _failed(mem, payment[0])
    return [spec.rec({"choice": choice_key(c)}, -200.0, "sisay dev: Sisay's search was undone this turn: not tried again", csi_level=3,
                     any_payment=not another)]


def ping_guard(spec: Any, ctx: Context) -> list[Recommendation]:
    """The same rule for a Mount Doom ping outside the loop executor: {1}{B}{R} with Doom itself tapping for the ping,
    so its own {B}/{R} lines do not pay. No payment from the pool and our other untapped sources: not activated (tr-r07
    ia bf9e Sisay1 row 366: Mox Amber read as red, the ping's payment failed and the bridge hid Doom for the turn)."""
    c = next((c for c in ctx.choices if str(c.get("name") or "") == DOOM and c.get("action") == "activate"
              and any("{1}{b}{r}, {t}" in str(a).lower() for a in c.get("playable_abilities") or [])), None)
    if c is None:
        return []
    from ..competitive.combo import pool
    ouphe = ouphe_out(ctx)
    haste = _haste(ctx)
    units: list[Unit] = []
    for k, n in pool(ctx).items():
        units += [COLOURLESS if k == "C" else Unit(k)] * int(n)
    for p in ctx.view.me.battlefield:
        if p.name == DOOM or p.tapped or _restricted(p):
            continue
        if p.is_creature and p.summoning_sick and not (haste or p.has("haste")):
            continue
        units += perm_units(ctx, p, ouphe=ouphe)[0]
    units += relic_units(ctx, ouphe, now=True)
    if pay(tuple(units), [Unit("B"), Unit("R")], 1) is not None:
        return []
    return [spec.rec({"choice": choice_key(c)}, -100.0, "sisay dev: Mount Doom's {1}{B}{R} has no payment from the pool "
                     "and our other untapped sources: no ping (a failed payment hides Doom for the turn)", csi_level=4)]


def intent(*a: Any, **k: Any) -> dict[str, Any]:
    from ..competitive.combo import intent as _intent
    return _intent(*a, **k)


def search_payment(ctx: Context, b: Board) -> tuple[str, list[str]] | None:
    """An exact {W}{U}{B}{R}{G} payment by the shared payer (csi/resources.py, M1): floating mana first, never Sisay
    herself (the bridge never taps the object it pays for) nor spell-only mana, Mount Doom's painful mana only while
    the Derevi + Emiel loop is not on the battlefield (it is the outlet then). Returns the mana_plan and the colours
    the prompting taps must be answered with, in tap order; None when no exact payment exists (the bridge pays)."""
    from . import reserve, resources
    if b.cauldron:
        return None
    bf = ctx.view.me.battlefield
    ex = [str(q.id) for q in bf if q.name == SISAY]
    if set(LOOP) <= {q.name for q in bf}:
        ex += [str(q.id) for q in bf if q.name == DOOM]
    try:
        p = reserve.pay_beside(ctx, "{W}{U}{B}{R}{G}", resources.read(ctx, exclude=ex), resources.floating(ctx), ability=True)
    except Exception:  # noqa: BLE001 - unreadable board: leave the payment to the bridge
        return None
    plan = resources.plan_of(p) if p is not None else None
    if not plan:
        return None
    return plan, [c for c in p.colours]


def _step_rec(spec: Any, ctx: Context, b: Board, plan: Plan, step: tuple) -> list[Recommendation]:
    _, kind, name = step
    if kind == "fetch":
        c = _choice(ctx, SISAY, cast=False)
        if c is None:
            return []
        want, fplan = fetch_choice(b)
        if want is None:
            want, fplan = name, plan
        return _fetch_rec(spec, ctx, b, c, want, fplan, f"Sisay fetches {want}")
    if not plan.goal and name not in (SISAY, DEREVI, EMIEL, BLOOM):
        return []       # no loop board in sight: a body from hand is the reference pilot's call (1fb4 row 95)
    c = _choice(ctx, name, cast=True)
    if c is None:
        return []
    return [spec.rec({"choice": choice_key(c)}, SCORE, f"sisay dev: cast {name} ({plan.summary()})", csi_level=5)]


def _start(b: Board) -> Node:
    return Node(0, b.sisay_out, b.legends, b.colours, frozenset(b.library), frozenset(), b.now, b.creatures,
                b.cradle_out, 0 if b.bloom_ready else 99, 0, b.srcs, False, b.selvala)


def paid_board(b: Board) -> Board | None:
    """The board once Sisay's {W}{U}{B}{R}{G} is paid from the units usable now (None: not payable)."""
    left = pay(b.now, [Unit(c) for c in WUBRG], 0, any_colour=b.cauldron)
    return None if left is None else Board(**{**b.__dict__, "now": left})


def best_fetch(b: Board, legal: set[str] | None = None) -> tuple[str | None, Plan]:
    """The fetch whose resulting board has the shortest plan to the loop board, on a board whose search is
    already paid (the prompt's board, or ``paid_board`` at activation: the same computation on the same state,
    training round 4 S1). Each candidate (loop pieces, Gaea's Cradle, a legend per new colour set, a legendary
    source of a missing colour, Mount Doom) is put on the board and the search run from there; ``legal``: the
    names the engine's prompt lists. Ties: a proven loop board before a Selvala-only one, Mount Doom once the loop
    board is reachable (the executor's first step), then the candidate order."""
    p = b.power(b.colours)
    cands = _fetch_candidates(b, _start(b))
    if DOOM in b.library and not b.doom_out and b.library[DOOM].mv < p and b.library[DOOM] not in cands:
        cands.append(b.library[DOOM])
    if legal is not None:
        cands = [c for c in cands if c.name in legal]
    best = None
    for i, c in enumerate(cands):
        plan = search(b, first_fetch=c, cap=NODE_CAP // 3)
        if plan.goal:
            # a Selvala-only loop board after a proven (Gaea's Cradle / Bloom Tender) one as soon, as in ``search``
            selv = 1 if plan.reason.endswith("(Selvala as the source)") else 0
            key = (0, plan.turns, len(plan.steps), selv, 0 if c.name == DOOM else 1, i)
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


def fetch_choice(b: Board) -> tuple[str | None, Plan]:
    """At activation: ``best_fetch`` on the board after the search's payment."""
    bp = paid_board(b)
    if bp is None:
        return None, search(b)
    return best_fetch(bp)


def spare_target(b: Board, plan: Plan) -> str | None:
    """What a payable search takes when the plan has no step this turn."""
    if plan.goal and not plan.steps:
        return None
    return fetch_choice(b)[0]


def _spare_fetch(spec: Any, ctx: Context, b: Board, plan: Plan) -> list[Recommendation]:
    if b.agent or not b.sisay_out:
        return []
    c = _choice(ctx, SISAY, cast=False)
    if c is None or pay(b.now, [Unit(x) for x in WUBRG], 0, any_colour=b.cauldron) is None:
        return []
    if plan.goal and not plan.steps:
        return []
    want, fplan = fetch_choice(b)
    if want is None:
        return []
    return _fetch_rec(spec, ctx, b, c, want, fplan, f"the search is payable, fetch {want} now")


def _tutor_rec(spec: Any, ctx: Context, b: Board, plan: Plan) -> list[Recommendation]:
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
