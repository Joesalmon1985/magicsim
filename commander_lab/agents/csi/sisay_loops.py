"""Sisay untap loops (I-037): build the Derevi + Emiel loop board THIS turn with Ioreth of the Healing House, Marvin,
Murderous Mimic, Tyvar, Emiel and Selvala, then hand the board to ``sisay_convert`` (the Mount Doom executor).

Human benchmark game 5 (play-20261219-145249, seq 1037-1041): Sisay 5/5, Selvala tapped, Ioreth and Marvin (haste
from Samut) untapped, all mana tapped, Emiel in hand. The pilot had no code for Ioreth's or Marvin's untaps, so it
fetched Derevi and passed. The cards (catalogue text):

* Ioreth of the Healing House: "{T}: Untap another target permanent." / "{T}: Untap two other target legendary
  creatures."
* Marvin, Murderous Mimic: "{this} has all activated abilities of creatures you control that don't have the same name
  as this creature." With Ioreth out Marvin has both untaps; with Selvala out, her X ability; with Birds of Paradise
  or Avacyn's Pilgrim out, their mana abilities. No copy prompt: Marvin simply has them (the engine's ability list
  for Marvin, seq 1050: Add {W}; any colour; both untaps; Selvala's X).
* Selvala, Heart of the Wilds: "{G}, {T}: Add X mana in any combination of colors, where X is the greatest power
  among creatures you control."
* Tyvar, Jubilant Brawler (planeswalker): creatures' abilities as though they had haste; "+1: Untap up to one target
  creature." (a loyalty ability: once a turn).
* Emiel the Blessed: "{3}: Exile another target creature you control, then return it": a blinked creature returns
  untapped (Selvala + Emiel + a haste source is a mana loop without Derevi, X >= 5).
* Relic of Legends: "Tap an untapped legendary creature you control: Add one mana of any color." (no {T}: an idle
  legend such as Sisay is a mana source, and Ioreth/Marvin can untap it).

What the bridge allows (upstream bridge code, read, not changed): permanents whose only abilities make mana are not
offered at priority (Selvala, Bloom Tender, Gaea's Cradle), so Selvala is tapped only inside a payment (a mana_plan
entry, as sisay_convert's blinks do); Marvin IS offered (his untaps are not mana abilities) and, sent without a
mana_plan, the engine's "Choose spell or ability" prompt comes to us with his mana abilities in it, so Marvin's copy
of Selvala's X (or of a dork's any-colour line) can be activated at priority. That last point is unproven in the
engine until the line bench scenario runs it.

The search (``plan``) is a uniform-cost search over abstract states: floating mana (real colours plus "flex" mana
from Selvala-type splits, whose colours we choose), which tracked permanents are tapped, where Derevi, Emiel and
Mount Doom are, Sisay's extra power, and whether Tyvar's +1 is spent. Moves: an untap (Ioreth/Marvin single or
double, Tyvar +1); Marvin's priority mana (X or one); Sisay's search for Derevi, Emiel, Mount Doom or a colour-adding
legend (paid from the pool and one-mana sources, or by tapping a Selvala-type producer inside the payment); casting
Emiel from hand; Emiel blinking a tapped creature (it returns untapped). Cost = estimated bridge decisions. The goal
is a board with Derevi and Emiel out on which ``sisay_convert.simulate`` kills every opponent inside the turn's
remaining interaction budget. Bounded: at most ``NODE_CAP`` expansions, the pool capped at ``POOL_CAP`` in the
state key. Deterministic (fixed move order, a counter tie-break).

The executor takes the plan's first step and answers its prompts (untap targets by permanent id, Sisay's search
target by name, Derevi's enter trigger, colour prompts, Selvala's colour split); each priority decision re-plans from
the real board. When the board already has Derevi and Emiel, or no plan is found, it returns None and sisay_convert
(and sisay_dev) act as before.
"""

from __future__ import annotations

import copy
import heapq
import itertools
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from ..generalist.core import Context, Recommendation, choice_key
from . import coordinator
from . import searching
from . import sisay_convert as sc

MEM = "sisay_loops"
IORETH, MARVIN, TYVAR = "Ioreth of the Healing House", "Marvin, Murderous Mimic", "Tyvar, Jubilant Brawler"
RELIC = "Relic of Legends"
UNTAP1 = "untap another target permanent"
UNTAP2 = "untap two other target legendary creatures"
TYVAR_UP = "+1: untap up to one target creature"
SEARCH_PROMPT = "select a legendary permanent card with mana value less than"
# estimated bridge decisions per step (priority choice, ability choice, targets, our pass to resolve, prompts);
# the line bench scenario measures them
COST = {"untap1": 5, "untap2": 6, "tyvar": 5, "mx": 4, "many": 4, "search": 8, "etb": 3, "cast": 6, "eblink": 9}
NODE_CAP = 6000
POOL_CAP = 24
SCORE = 420.0
EMIEL_COST = ("WW", 2)          # {2}{W}{W}
SEARCH_COST = ("WUBRG", 0)
BLINK_COST = ("", 3)


# ---- the board ------------------------------------------------------------------------------------------------------

@dataclass
class Untapper:
    pid: str
    name: str
    kind: str                       # "ioreth" (both untaps) or "tyvar" (+1, a creature, once a turn)


@dataclass
class Producer:
    pid: str
    name: str
    entry: str                      # mana_plan entry for the X ability
    amount: int                     # X now


@dataclass
class Board:
    m: Any                          # sisay_convert.Model (pool, one-mana sources, lives, budget)
    power: int
    colours: set[str]
    untappers: list[Untapper]
    producers: list[Producer]
    marvin: str = ""                # Marvin's id when his copied mana abilities can be used at priority
    mx: bool = False                # Marvin has Selvala's X
    many: frozenset = frozenset()   # colours Marvin's copied one-mana lines make
    ones: list[Any] = field(default_factory=list)      # usable one-mana Sources (not Marvin), board order
    relic: str = ""                 # Relic of Legends' id
    relic_entry: str = ""
    idle_legends: list[str] = field(default_factory=list)   # legendary creatures Relic may tap (no job in a loop)
    legend_creatures: set[str] = field(default_factory=set)
    creatures: set[str] = field(default_factory=set)
    unusable: set[str] = field(default_factory=set)         # summoning sick with no haste source
    haste: bool = False
    library: dict[str, int] = field(default_factory=dict)   # fetchable legend -> mana value
    adds: dict[str, set] = field(default_factory=dict)      # fetchable legend -> its colours
    emiel_hand: str = ""            # Emiel's card id in hand
    emiel_pid: str = ""
    derevi_pid: str = ""
    doom_pid: str = ""
    sisay: bool = False
    choices: set[str] = field(default_factory=set)          # names offered at priority now
    choice_ids: set[str] = field(default_factory=set)       # their ids


def _legendary(ctx: Context, p: Any) -> bool:
    e = p.card or ctx.catalogue.get(p.name) or {}
    return "Legendary" in (e.get("supertypes") or [])


def _colours(ctx: Context, name: str) -> set[str]:
    return set(re.findall(r"[WUBRG]", (ctx.catalogue.get(name) or {}).get("mana_cost") or ""))


def _rules(p: Any) -> list[str]:
    return [str(r) for r in (p.rules or [])]


def _sisay_colours(ctx: Context, sisay: Any) -> set[str]:
    for line in _rules(sisay):
        m = re.search(r"colors among other legendary permanents you control:\s*\d+\s*\(([^)]*)\)", line, re.I)
        if m:
            return {sc.COLOUR_WORDS[w.strip().lower()] for w in m.group(1).split(",")
                    if w.strip().lower() in sc.COLOUR_WORDS}
    from ..competitive.sisay import legendary_colours
    return legendary_colours(ctx)


def marvin_mana(bf: list[Any]) -> tuple[bool, set[str]]:
    """Marvin's copied mana abilities: Selvala's X (a creature of ours has it) and the colours of our other
    creatures' plain one-mana lines (Birds of Paradise: any colour; Avacyn's Pilgrim: {W})."""
    others = [q for q in bf if q.is_creature and q.name != MARVIN]
    mx = any(sc.SELVALA_TEXT.search(r) for q in others for r in _rules(q))
    many: set[str] = set()
    for q in others:
        for ln in sc._mana_lines(_rules(q)):
            cost, eff = (s.lower() for s in ln.split(":", 1))
            if re.search(r"\{[wubrg]\}", cost) or "life" in cost or "sacrifice" in cost or "add x" in eff:
                continue
            many |= set(sc.COLOURS) if "any color" in eff else {c for c in sc.COLOURS if "{" + c.lower() + "}" in eff}
    return mx, many


def read_board(ctx: Context, budget: int) -> Board | None:
    from ..competitive.combo import HASTE_FOR_ABILITIES
    me = ctx.view.me
    bf = list(me.battlefield)
    names = {p.name for p in bf}
    sisay = next((p for p in bf if p.name == sc.SISAY), None)
    m = sc.read_model(ctx, budget)
    haste = any(p.name in HASTE_FOR_ABILITIES for p in bf)
    ioreth_out = IORETH in names
    untappers: list[Untapper] = []
    unusable: set[str] = set()
    for p in bf:
        if p.is_creature and p.summoning_sick and not (haste or p.has("haste")):
            unusable.add(str(p.id))
        low = " ".join(_rules(p)).lower()
        if p.name == IORETH or (UNTAP2 in low and p.is_creature) or (p.name == MARVIN and ioreth_out):
            untappers.append(Untapper(str(p.id), p.name, "ioreth"))
        if p.name == TYVAR:
            untappers.append(Untapper(str(p.id), p.name, "tyvar"))
    producers = [Producer(s.pid, s.name, s.entry, s.amount) for s in m.sources if s.kind == "selvala" and s.usable]
    marvin = next((p for p in bf if p.name == MARVIN), None)
    mx, many = marvin_mana(bf) if marvin is not None and ioreth_out else (False, set())
    ones = [s for s in m.sources if s.kind == "one" and s.usable and s.name != MARVIN]
    relic = next((p for p in bf if p.name == RELIC), None)
    relic_entry = ""
    if relic is not None:
        lines = [r for r in _rules(relic) if ":" in r and "add" in r.split(":", 1)[1].lower()
                 and ("{t}" in r.split(":", 1)[0].lower() or "tap an untapped legendary" in r.lower())]
        i = next((i for i, r in enumerate(lines) if "tap an untapped legendary" in r.lower()), None)
        relic_entry = str(relic.id) if i is None or (relic.tapped or len(lines) == 1) else f"{relic.id}:{i}"
    busy = {u.pid for u in untappers} | {p.pid for p in producers}
    legend_creatures = {str(p.id) for p in bf if p.is_creature and _legendary(ctx, p)}
    idle = [str(p.id) for p in bf if str(p.id) in legend_creatures and str(p.id) not in busy]
    # what Sisay can still find: the loop pieces and the legend adding the most colours (one per colour set)
    library: dict[str, int] = {}
    adds: dict[str, set] = {}
    from ..competitive.specialists import cedh
    try:
        st = cedh(ctx)
        # nothing is found where an opponent takes or forbids our searches (F-295, tr-r23 ia-fresh-05 rows 318 and 320: Opposition Agent)
        lib = set(st.zones.library_assumed) if st and not searching.stopped(ctx.view)[0] else set()
    except Exception:  # noqa: BLE001 - no deck state: no fetches planned
        lib = set()
    cols = _sisay_colours(ctx, sisay) if sisay is not None else set()
    best: dict[frozenset, tuple[int, str]] = {}
    for n in sorted(lib):
        e = ctx.catalogue.get(n) or {}
        if "Legendary" not in (e.get("supertypes") or []) or n == sc.SISAY:
            continue
        mv = int(e.get("mana_value") or 0)
        if n in (sc.DEREVI, sc.EMIEL, sc.DOOM):
            library[n], adds[n] = mv, _colours(ctx, n)
            continue
        new = frozenset(_colours(ctx, n) - cols)
        if new and "Planeswalker" not in (e.get("types") or []) or n == TYVAR and new:
            if new not in best or (mv, n) < best[new]:
                best[new] = (mv, n)
    for new, (mv, n) in sorted(best.items(), key=lambda kv: (-len(kv[0]), kv[1]))[:2]:
        library[n], adds[n] = mv, _colours(ctx, n)
    emiel_hand = next((str(h.id) for h in ctx.view.hand if h.name == sc.EMIEL), "")
    choices = {str(c.get("name") or "") for c in ctx.choices if c.get("action") in ("activate", "cast")}
    return Board(m=m, power=int(sisay.power) if sisay is not None and sisay.power is not None else 0, colours=cols,
                 untappers=untappers, producers=producers, marvin=str(marvin.id) if marvin is not None and ioreth_out
                 else "", mx=mx, many=frozenset(many), ones=ones, relic=str(relic.id) if relic is not None else "",
                 relic_entry=relic_entry, idle_legends=idle, legend_creatures=legend_creatures,
                 creatures={str(p.id) for p in bf if p.is_creature}, unusable=unusable, haste=haste,
                 library=library, adds=adds, emiel_hand=emiel_hand,
                 emiel_pid=next((str(p.id) for p in bf if p.name == sc.EMIEL), ""),
                 derevi_pid=next((str(p.id) for p in bf if p.name == sc.DEREVI), ""),
                 doom_pid=m.doom_pid, sisay=sisay is not None, choices=choices,
                 choice_ids={str(c.get("id") or "") for c in ctx.choices if c.get("action") in ("activate", "cast")})


# ---- the abstract state and its moves ------------------------------------------------------------------------------

@dataclass(frozen=True)
class St:
    conc: tuple                     # real coloured pool, sorted (colour, n) pairs
    flex: int                       # mana from producers' splits (colours chosen at the split)
    tapped: frozenset
    d: str                          # Derevi: bf / lib / none
    e: str                          # Emiel: bf / hand / lib / none
    doom: str                       # ready / tapped / lib / none
    delta: int = 0                  # Sisay's extra power from legends fetched this turn
    tyv: bool = False               # Tyvar's +1 spent
    new: tuple = ()                 # legends fetched this turn (names)

    def key(self) -> tuple:
        return (self.conc, min(self.flex, POOL_CAP), self.tapped, self.d, self.e, self.doom, self.delta, self.tyv,
                self.new)

    @property
    def total(self) -> int:
        return self.flex + sum(n for _, n in self.conc)


def _with(s: St, **k: Any) -> St:
    d = dict(s.__dict__)
    d.update(k)
    return St(**d)


def start_state(b: Board, tapped_now: set[str], tyvar_used: bool) -> St:
    """Our tapped permanents by id (Mount Doom as 'doom'), the pool, the loop pieces' zones."""
    tapped = {pid for pid in tapped_now if pid != b.doom_pid}
    if b.m.doom == "tapped":
        tapped.add("doom")
    d = "bf" if b.derevi_pid else ("lib" if sc.DEREVI in b.library else "none")
    e = "bf" if b.emiel_pid else ("hand" if b.emiel_hand else ("lib" if sc.EMIEL in b.library else "none"))
    doom = {"ready": "ready", "tapped": "tapped"}.get(b.m.doom, "lib" if sc.DOOM in b.library else "none")
    return St(tuple(sorted((c, n) for c, n in b.m.pool.items() if n > 0)), 0, frozenset(tapped), d, e, doom,
              0, tyvar_used)


def power(b: Board, s: St) -> int:
    return b.power + s.delta


def x_of(b: Board, p: Producer, s: St) -> int:
    return max(p.amount, power(b, s)) if s.delta else p.amount


def _take(s: St, pips: str, generic: int, extra: int = 0) -> St | None:
    """Pay ``pips`` and ``generic`` from the pool (real colours first, then flex) after adding ``extra`` flex."""
    conc = Counter(dict(s.conc))
    flex = s.flex + extra
    for c in pips:
        if conc[c] > 0:
            conc[c] -= 1
        elif flex > 0:
            flex -= 1
        else:
            return None
    for _ in range(generic):
        c = next((c for c in "CBURWG" if conc[c] > 0), None)
        if c is not None:
            conc[c] -= 1
        elif flex > 0:
            flex -= 1
        else:
            return None
    return _with(s, conc=tuple(sorted((c, n) for c, n in conc.items() if n > 0)), flex=flex)


def _g_options(b: Board, s: St, exclude: set[str]) -> list[tuple[str, str, St]]:
    """Ways to pay a producer's {G}: ('pool', '', state), a G one-mana source, Relic tapping an idle legend, or
    Marvin's copied any-colour line inside the payment (it taps Marvin)."""
    out: list[tuple[str, str, St]] = []
    paid = _take(s, "G", 0)
    if paid is not None:
        out.append(("pool", "", paid))
    src = next((o for o in b.ones if o.pid not in s.tapped and o.pid not in exclude and "G" in o.colours
                and not o.pain and not o.sac), None) or \
        next((o for o in b.ones if o.pid not in s.tapped and o.pid not in exclude and "G" in o.colours), None)
    if src is not None:
        out.append(("one", src.pid, _with(s, tapped=s.tapped | {src.pid})))
    if b.relic:
        leg = next((x for x in b.idle_legends if x not in s.tapped and x not in exclude), None)
        if leg is not None:
            out.append(("relic", leg, _with(s, tapped=s.tapped | {leg})))
    mv = next((o for o in b.m.sources if o.name == MARVIN and "G" in o.colours), None)
    if mv is not None and b.marvin and b.marvin not in s.tapped and b.marvin not in exclude \
            and b.marvin not in b.unusable:
        out.append(("marvin", b.marvin, _with(s, tapped=s.tapped | {b.marvin})))
    return out


def _plain(b: Board, s: St, pips: str, generic: int) -> St | None:
    """Pay from the pool, then untapped one-mana sources (never an untapper, a producer or an idle legend)."""
    conc = Counter(dict(s.conc))
    flex = s.flex
    tapped = set(s.tapped)
    free = [o for o in b.ones if o.pid not in tapped]
    for c in pips:
        if conc[c] > 0:
            conc[c] -= 1
            continue
        o = next((o for o in sorted(free, key=lambda o: (o.pain, len(o.colours))) if c in o.colours
                  and o.pid not in tapped), None)
        if o is not None:
            tapped.add(o.pid)
        elif flex > 0:
            flex -= 1
        else:
            return None
    for _ in range(generic):
        c = next((c for c in "CBURWG" if conc[c] > 0), None)
        if c is not None:
            conc[c] -= 1
            continue
        if flex > 0:
            flex -= 1
            continue
        o = next((o for o in free if o.pid not in tapped), None)
        if o is None:
            return None
        tapped.add(o.pid)
    return _with(s, conc=tuple(sorted((c, n) for c, n in conc.items() if n > 0)), flex=flex,
                 tapped=frozenset(tapped))


def engine_offers(b: Board, s: St, pips: str, generic: int) -> bool:
    """Whether the engine offers an ability or spell with this coloured cost: its playable check counts the pool and
    plain mana sources (Marvin's copied plain lines among them) but not Selvala's X for specific colours. Line bench
    run sisloop1 (seq 90-243): Sisay's {W}{U}{B}{R}{G} was not offered with B, R, G floating and Selvala untapped,
    while Emiel's {3} was offered with one G floating and Selvala untapped."""
    conc = Counter(dict(s.conc))
    flex = s.flex
    srcs = [set(o.colours) for o in b.ones if o.pid not in s.tapped]
    if b.marvin and b.marvin not in s.tapped and b.marvin not in b.unusable and b.many:
        srcs.append(set(b.many))
    for c in pips:
        if conc[c] > 0:
            conc[c] -= 1
            continue
        i = next((i for i, cs in sorted(enumerate(srcs), key=lambda t: len(t[1])) if c in cs), None)
        if i is not None:
            srcs.pop(i)
        elif flex > 0:
            flex -= 1
        else:
            return False
    return sum(conc.values()) + flex + len(srcs) >= generic


def payments(b: Board, s: St, pips: str, generic: int, blinked: str = "") -> list[tuple[tuple, St]]:
    """(how, state after paying) for a cost: plain, or a producer tapped inside the payment (its {G} by one of
    ``_g_options``; the split covers the rest, the remainder floats)."""
    out: list[tuple[tuple, St]] = []
    plain = _plain(b, s, pips, generic)
    if plain is not None:
        out.append((("plain",), plain))
    for p in b.producers:
        if p.pid in s.tapped or p.pid in b.unusable:
            continue
        for how, src, s2 in _g_options(b, s, {p.pid}):
            s3 = _take(_with(s2, tapped=s2.tapped | {p.pid}), pips, generic, x_of(b, p, s))
            if s3 is not None:
                out.append((("prod", p.pid, how, src), s3))
    return out


def untap_keys(b: Board, s: St) -> list[str]:
    """Tapped permanents worth untapping: producers, untappers, idle legends (Relic), one G source, Mount Doom."""
    keys = [p.pid for p in b.producers] + [u.pid for u in b.untappers if u.kind == "ioreth"]
    if b.relic:
        keys += b.idle_legends[:2]
    g = next((o.pid for o in b.ones if "G" in o.colours and not o.sac and not o.pain), None)
    if g:
        keys.append(g)
    if s.doom == "tapped":
        keys.append("doom")
    out = []
    for k in keys:
        if k in s.tapped and k not in out:
            out.append(k)
    return out


def _enter(b: Board, s: St, name: str) -> list[tuple[Any, St]]:
    """A fetched legend arrives: zones, Sisay's power, Derevi's enter trigger (untap one permanent, or nothing)."""
    new_cols = b.adds.get(name, set()) - b.colours - {c for n in s.new for c in b.adds.get(n, set())}
    s2 = _with(s, delta=s.delta + len(new_cols), new=tuple(sorted(s.new + (name,))))
    if name == sc.DEREVI:
        s2 = _with(s2, d="bf")
        opts: list[tuple[Any, St]] = [(None, s2)]
        for k in untap_keys(b, s2):
            opts.append((k, _with(s2, tapped=s2.tapped - {k}, doom="ready" if k == "doom" else s2.doom)))
        return opts
    if name == sc.EMIEL:
        return [(None, _with(s2, e="bf"))]
    if name == sc.DOOM:
        return [(None, _with(s2, doom="ready"))]
    return [(None, s2)]


def moves(b: Board, s: St) -> list[tuple[tuple, St, int]]:
    out: list[tuple[tuple, St, int]] = []
    keys = untap_keys(b, s)
    for u in b.untappers:
        if u.kind == "tyvar":
            if s.tyv:
                continue
            for k in keys:
                if k in b.creatures:
                    out.append((("tyvar", u.pid, k), _with(s, tapped=s.tapped - {k}, tyv=True), COST["tyvar"]))
            continue
        if u.pid in s.tapped or u.pid in b.unusable:
            continue
        for k in keys:
            if k == u.pid:
                continue
            out.append((("untap1", u.pid, k), _with(s, tapped=(s.tapped - {k}) | {u.pid},
                                                   doom="ready" if k == "doom" else s.doom), COST["untap1"]))
        legs = [k for k in keys if k in b.legend_creatures and k != u.pid]
        for a, c in itertools.combinations(legs, 2):
            out.append((("untap2", u.pid, a, c), _with(s, tapped=(s.tapped - {a, c}) | {u.pid}), COST["untap2"]))
    # Marvin's copied mana abilities at priority (no mana_plan: the ability prompt comes to us). The bridge's
    # automatic payment of {G} taps an untapped plain mana source before the pool, and would tap Mount Doom
    if b.marvin and b.marvin not in s.tapped and b.marvin not in b.unusable and s.doom != "ready":
        free = [o for o in b.ones if o.pid not in s.tapped]
        if b.mx and b.producers:
            x = max(x_of(b, p, s) for p in b.producers)
            if not free:
                paid = _take(s, "G", 0)
                if paid is not None:
                    out.append((("mx", b.marvin, "pool"), _with(paid, flex=paid.flex + x,
                                                                tapped=paid.tapped | {b.marvin}), COST["mx"]))
            elif "G" in free[0].colours:
                out.append((("mx", b.marvin, free[0].pid), _with(s, flex=s.flex + x,
                                                                 tapped=s.tapped | {b.marvin, free[0].pid}),
                            COST["mx"]))
        if b.many:
            out.append((("many", b.marvin), _with(s, flex=s.flex + 1, tapped=s.tapped | {b.marvin}), COST["many"]))
    # Sisay's search
    if b.sisay:
        for name, mv in sorted(b.library.items()):
            if mv >= power(b, s) or name in s.new:
                continue
            if name == sc.DEREVI and s.d != "lib" or name == sc.EMIEL and s.e != "lib" or \
                    name == sc.DOOM and s.doom != "lib":
                continue
            if not engine_offers(b, s, *SEARCH_COST):
                continue
            for how, s2 in payments(b, s, *SEARCH_COST):
                for etb, s3 in _enter(b, s2, name):
                    cost = COST["search"] + (COST["etb"] if name == sc.DEREVI else 0)
                    out.append((("search", name, how, etb), s3, cost))
    if s.e == "hand" and engine_offers(b, s, *EMIEL_COST):
        for how, s2 in payments(b, s, *EMIEL_COST):
            out.append((("cast", sc.EMIEL, how), _with(s2, e="bf", new=tuple(sorted(s.new + (sc.EMIEL,))),
                                                       delta=s.delta + len({"W"} - b.colours - {
                                                           c for n in s.new for c in b.adds.get(n, set())})),
                        COST["cast"]))
    if s.e == "bf" and s.d != "bf":
        # Emiel blinks a tapped creature of ours: it returns untapped (usable with a haste source)
        for k in keys:
            if k not in b.creatures or not b.haste:
                continue
            for how, s2 in payments(b, s, *BLINK_COST):
                out.append((("eblink", k, how), _with(s2, tapped=s2.tapped - {k}), COST["eblink"]))
        # Selvala pays for her own blink (tapped inside Emiel's payment) and returns untapped: X - 4 a blink
        if b.haste:
            for p in b.producers:
                if p.pid in s.tapped or p.pid in b.unusable or p.pid not in b.creatures:
                    continue
                for how, s2 in payments(b, s, *BLINK_COST):
                    if how[0] == "prod" and how[1] == p.pid:
                        out.append((("eblink", p.pid, how), _with(s2, tapped=s2.tapped - {p.pid}),
                                    COST["eblink"]))
    return out


# ---- the goal: sisay_convert's simulation on the board this state describes ----------------------------------------

def convert_model(b: Board, s: St, spent: int) -> Any:
    m = copy.copy(b.m)
    pool = Counter(dict(s.conc))
    pool.update(sc.selvala_amounts(s.flex, future_need([], s.doom == "lib"), 0, eaten=True))  # the hand-over split
    srcs = []
    for src in b.m.sources:
        src = copy.copy(src)
        src.tapped = src.pid in s.tapped
        if src.kind == "selvala":
            p = next((p for p in b.producers if p.pid == src.pid), None)
            if p is not None:
                src.amount = x_of(b, p, s)
        srcs.append(src)
    m.sources = srcs
    m.pool = +pool
    m.doom = {"ready": "ready", "tapped": "tapped"}.get(s.doom, "absent")
    m.can_fetch = s.doom == "lib" and b.sisay
    m.hidden = m.doom_hidden = False
    m.budget = b.m.budget - spent
    m.creatures = b.m.creatures + sum(1 for n in s.new if n in (sc.DEREVI, sc.EMIEL))
    return m


@dataclass
class LoopPlan:
    steps: list[tuple]
    cost: int
    reason: str
    win: bool
    convert: str = ""
    expanded: int = 0

    def summary(self) -> str:
        return (f"{'loop board this turn' if self.win else 'no loop board'}: {len(self.steps)} steps, ~{self.cost} "
                f"decisions; {self.reason}")


def _offered(b: Board, step: tuple) -> bool:
    """The engine offers this step's choice now (only the first step is checked: later ones depend on the plan)."""
    k = step[0]
    if k in ("untap1", "untap2", "tyvar"):
        return step[1] in b.choice_ids
    if k in ("mx", "many"):
        return b.marvin in b.choice_ids
    if k == "search":
        return sc.SISAY in b.choices
    if k == "cast":
        return b.emiel_hand in b.choice_ids
    if k == "eblink":
        return b.emiel_pid in b.choice_ids
    return False


def plan(b: Board, s0: St, cap: int = NODE_CAP, check_root: bool = True) -> LoopPlan:
    seen: dict[tuple, int] = {s0.key(): 0}
    parent: dict[tuple, tuple] = {}
    goal_memo: dict[tuple, Any] = {}
    heap: list[tuple[int, int, St]] = [(0, 0, s0)]
    tick = itertools.count(1)
    n = 0
    while heap and n < cap:
        cost, _, s = heapq.heappop(heap)
        if seen.get(s.key(), 1 << 30) < cost:
            continue
        n += 1
        if s.d == "bf" and s.e == "bf":
            k = s.key()
            if k not in goal_memo:
                goal_memo[k] = sc.simulate(convert_model(b, s, cost))
            res = goal_memo[k]
            if res.win:
                steps = []
                kk = k
                while kk in parent:
                    kk, step = parent[kk]
                    steps.append(step)
                return LoopPlan(steps[::-1], cost, "Derevi and Emiel out; sisay_convert: " + res.summary(), True,
                                res.summary(), n)
            continue                                    # a loop board that does not kill: no further moves
        if s.total > POOL_CAP * 3:
            continue
        for step, s2, c in moves(b, s):
            if check_root and s is s0 and not _offered(b, step):
                continue
            k2 = s2.key()
            nc = cost + c
            if nc > b.m.budget:
                continue
            if nc < seen.get(k2, 1 << 30):
                seen[k2] = nc
                parent[k2] = (s.key(), step)
                heapq.heappush(heap, (nc, next(tick), s2))
    return LoopPlan([], 0, f"no loop board within {n} states", False, expanded=n)


# ---- colours: what a producer's split makes first -------------------------------------------------------------------

def _step_pips(step: tuple) -> tuple[str, int]:
    if step[0] == "search":
        return SEARCH_COST
    if step[0] == "cast":
        return EMIEL_COST
    if step[0] == "eblink":
        return BLINK_COST
    return "", 0


def future_need(steps: list[tuple], doom_absent: bool) -> list[str]:
    """Colours the next steps pay from the pool, until the next producer: a {G} for the next producer paid from the
    pool, the pips of plain payments, the pips of a search or cast a producer pays (engine_offers); and at the
    hand-over the outlet's colours (Sisay's search for Mount Doom)."""
    need: list[str] = []
    for st in steps:
        how = st[2] if st[0] in ("search", "cast") else (st[2] if st[0] == "eblink" else None)
        if st[0] == "mx":
            if st[2] == "pool":
                need.append("G")
            break
        if isinstance(how, tuple) and how[0] == "prod":
            if st[0] in ("search", "cast"):
                need += list(_step_pips(st)[0])     # the engine offers it only if the pool covers its pips
            if how[2] == "pool":
                need.append("G")
            break
        if isinstance(how, tuple) and how[0] == "plain":
            need += list(_step_pips(st)[0])
    else:
        # the hand-over: a {G} for Selvala's next activation, then the outlet's colours
        # (Mount Doom absent: Sisay's {W}{U}{B}{R}{G} and a {G} for Selvala after it; sisloop2 seq 89-101)
        need += ["G", "W", "U", "B", "R", "G"] if doom_absent else ["G", "B", "R"]
    return need


# ---- the executor ---------------------------------------------------------------------------------------------------

def _mem(ctx: Context) -> dict[str, Any]:
    mem = ctx.memory.__dict__.setdefault(MEM, {})
    key = [ctx.view.turn, str(ctx.req.active_player or "")]
    if mem.get("key") != key:
        mem.clear()
        mem.update(key=key, steps=0, targets=[], colours=[], split=None, search="", untap_pid="", relic=[],
                   tyvar=False, active=False)
    return mem


def _ours(ctx: Context, mem: dict[str, Any]) -> bool:
    from ..competitive.combo import current_intent
    it = current_intent(ctx) or {}
    return it.get("by") == MEM and it.get("step") == mem.get("steps")


def _intent(mem: dict[str, Any], card: str, ability: str = "", targets: list[str] | None = None,
            answers: dict[str, str] | None = None) -> dict[str, Any]:
    from ..competitive.combo import intent
    return dict(intent(card, ability, targets or [], answers), by=MEM, step=mem.get("steps"))


def _by_id(ctx: Context, pid: str) -> dict[str, Any] | None:
    return next((c for c in ctx.choices if str(c.get("id") or "") == pid), None)


def _prompts(spec: Any, ctx: Context, mem: dict[str, Any]) -> list[Recommendation] | None:
    """Answers to the prompts of our own step; None when the prompt is not ours."""
    msg = (ctx.req.message or "").lower()
    if ctx.kind == "multi_amount" and sc.SPLIT_PROMPT in msg and mem.get("split") is not None and _ours(ctx, mem):
        need, eat = mem["split"]
        mem["split"] = None
        legal = ctx.req.legal
        items = list(legal.items or [])
        total = int(legal.total_min or legal.total_max or 0)
        want = sc.selvala_amounts(total, list(need), eat)
        amounts = [int(want.get(str(it.get("description") or "").strip().upper(), 0)) for it in items]
        if not items or sum(amounts) != total:
            return None
        return [spec.rec({"amounts": amounts}, 450.0, f"sisay loops: X={total} split, first {''.join(need) or '-'}"
                         f", {eat} black for the generic", csi_level=3)]
    if ctx.kind == "choose_choice" and mem.get("colours") and ("color of mana" in msg or "mana color" in msg or msg == "choose color") \
            and _ours(ctx, mem):
        want = mem["colours"].pop(0)
        word = {v: k for k, v in sc.COLOUR_WORDS.items()}[want]
        c = next((c for c in ctx.choices if str(c.get("description") or c.get("name") or "").lower() == word), None)
        if c is not None:
            return [spec.rec({"choice": choice_key(c)}, 450.0, f"sisay loops: this tap makes {want}", csi_level=3)]
        return None
    if ctx.kind == "target" and _ours(ctx, mem):
        if SEARCH_PROMPT in msg and mem.get("search"):
            c = next((c for c in ctx.choices if str(c.get("name") or "") == mem["search"]), None)
            if c is not None:
                return [spec.rec({"choice": choice_key(c)}, 450.0, f"sisay loops: Sisay finds {mem['search']}",
                                 csi_level=3)]
            return None
        if "legendary creature you control" in msg and mem.get("relic"):
            c = _by_id(ctx, mem["relic"][0])
            if c is not None:
                mem["relic"].pop(0)
                return [spec.rec({"choice": choice_key(c)}, 450.0, f"sisay loops: Relic taps {c.get('name')}",
                                 csi_level=3)]
            return None
        if msg.startswith("select a permanent") and mem.get("untap_pid"):
            c = _by_id(ctx, mem["untap_pid"])
            if c is not None:
                mem["untap_pid"] = ""
                return [spec.rec({"choice": choice_key(c)}, 450.0, f"sisay loops: Derevi untaps {c.get('name')}",
                                 csi_level=3)]
            return None
        if mem.get("targets"):
            c = _by_id(ctx, mem["targets"][0])
            if c is not None:
                mem["targets"].pop(0)
                return [spec.rec({"choice": choice_key(c)}, 450.0, f"sisay loops: target our {c.get('name')}",
                                 csi_level=3)]
            return None
    if ctx.kind == "ask" and mem.get("active"):
        for frag, ans in sc.TRIGGER_ANSWERS.items():
            if frag in msg:
                return [spec.rec({"choice": ans}, 450.0, f"sisay loops: '{frag}' -> {ans}", csi_level=3)]
    return None


def evaluate(spec: Any, ctx: Context, budget: int) -> list[Recommendation] | None:
    """Called from sisay_convert.evaluate on our turn. None: not this module's board (sisay_convert goes on)."""
    view = ctx.view
    mem = _mem(ctx)
    if ctx.kind != "priority":
        own = _prompts(spec, ctx, mem) if (mem.get("active") or mem.get("steps")) else None
        if own is None and ctx.kind == "target" and SEARCH_PROMPT in (ctx.req.message or "").lower() \
                and view.is_main_phase:
            return search_pick(spec, ctx, budget)
        return own
    names = {p.name for p in view.me.battlefield}
    if sc.SISAY not in names or not ({IORETH, TYVAR, RELIC, sc.EMIEL} & names):
        return None
    if not view.is_main_phase:
        return None
    if view.stack:
        top = view.stack[-1] if isinstance(view.stack, list) else None
        if mem.get("active") and isinstance(top, dict) and str(top.get("owner") or "") == view.me.name \
                and (ctx.req.message or "").lower().startswith("play"):
            src = str(top.get("source_card") or top.get("name") or "")
            return [spec.rec({"choice": "no"}, 450.0, f"sisay loops: let our {src} resolve", csi_level=3)]
        return None
    mem["targets"], mem["colours"], mem["split"], mem["relic"], mem["untap_pid"], mem["search"] = [], [], None, [], \
        "", ""
    if {sc.DEREVI, sc.EMIEL} <= names:
        coordinator.end_loop(ctx, "sisay_loops", mem, "Derevi and Emiel are in play: sisay_convert's loop board",
                             kind="handover")
        return prime(spec, ctx, budget, mem)        # the loop board: sisay_convert's, once Emiel's blink is offered
    b = read_board(ctx, budget)
    if b is None or not b.sisay or not (b.untappers or b.producers):
        return None
    s0 = start_state(b, {str(p.id) for p in view.me.battlefield if p.tapped}, bool(mem.get("tyvar")))
    lp = plan(b, s0)
    mem["plan"] = lp.summary()
    ctx.sisay_loops = {"plan": lp.summary(), "steps": [str(s) for s in lp.steps[:12]]}  # type: ignore[attr-defined]
    if not lp.win or not lp.steps:
        coordinator.end_loop(ctx, "sisay_loops", mem, f"no verified win with steps: {lp.summary()}")
        return None
    rec = _step_rec(spec, ctx, b, s0, lp, mem)
    if rec is None:
        coordinator.end_loop(ctx, "sisay_loops", mem, "the plan's next step is not offered")
        return None
    from . import modules
    modules.note(ctx, modules.sisay_loops_offer(lp), None, lp.summary())   # M2: the untap module's offer
    return rec


def prime(spec: Any, ctx: Context, budget: int, mem: dict[str, Any]) -> list[Recommendation] | None:
    """The loop board is out but the engine does not offer Emiel's blink: its playable check counts the pool and
    plain sources, not Selvala's X (line bench run sisloop2, seq 89-101: Derevi, Emiel, Selvala and Marvin untapped,
    the pool empty, one land untapped; Emiel was not offered and the turn passed). Marvin's copy of Selvala's X
    (or his any-colour line) floats the mana first; then sisay_convert runs the loop. None: nothing to do."""
    if any(str(c.get("name") or "") == sc.EMIEL and c.get("action") == "activate" for c in ctx.choices):
        return None
    b = read_board(ctx, budget)
    if b is None:
        return None
    s0 = start_state(b, {str(p.id) for p in ctx.view.me.battlefield if p.tapped}, bool(mem.get("tyvar")))
    best = None
    # Marvin's priority mana first (as before); else an untap (Ioreth, Marvin's copy, Tyvar's +1) of a plain source
    # that makes Emiel's {3} payable (Tyvar +1 untapping a creature that taps for mana through Enduring Vitality)
    for step, s1, cost in moves(b, s0):
        if step[0] not in ("mx", "many", "untap1", "untap2", "tyvar") or not _offered(b, step) \
                or not engine_offers(b, s1, *BLINK_COST):
            continue
        res = sc.simulate(convert_model(b, s1, cost))
        rank = (0 if step[0] == "mx" else 1 if step[0] == "many" else 2, cost)
        if res.win and (best is None or rank < best[0]):
            best = (rank, LoopPlan([step], cost, res.summary(), True, res.summary()))
    best = best[1] if best is not None else None
    if best is None:
        return None
    ctx.sisay_loops = {"plan": "prime: " + best.summary(), "steps": [str(best.steps[0])]}  # type: ignore[attr-defined]
    return _step_rec(spec, ctx, b, s0, best, mem)


def _name_of(ctx: Context, pid: str) -> str:
    if pid == "doom":
        return sc.DOOM
    return next((p.name for p in ctx.view.me.battlefield if str(p.id) == pid), pid)


def _real(b: Board, pid: str) -> str:
    return b.doom_pid if pid == "doom" else pid


def deficit(need: list[str], s: St, g_from_pool: bool) -> list[str]:
    """The part of ``need`` the pool will not already hold once the producer's {G} is paid: the split makes only
    that. Line bench run sisloop2 (seq 49-75): the split for Sisay's search ignored the W, U, B, R floating, made
    {W}{U}{B}{R}{G} again, and the {G} the next Marvin X needed was never made; the pilot cast The Queen of Dale."""
    pool = Counter(dict(s.conc))
    if g_from_pool and pool["G"] > 0:
        pool["G"] -= 1
    out = []
    for c in need:
        if pool[c] > 0:
            pool[c] -= 1
        else:
            out.append(c)
    return out


def _pay_plan(ctx: Context, b: Board, s: St, how: tuple, pips: str, generic: int, rest: list[tuple],
              mem: dict[str, Any]) -> list[str] | None:
    """The mana_plan for a payment, and the prompts it will draw (colours, Relic's legend, the split)."""
    if how[0] == "plain":
        m = copy.copy(b.m)
        m.sources = [o for o in b.m.sources if o.kind == "one" and o.name != MARVIN]
        st = sc.Sim(Counter(b.m.pool), {o.pid for o in b.m.sources if o.tapped}, b.m.doom, life=b.m.life)
        keep = set(future_need(rest, s.doom == "lib"))
        p = sc._pay(m, st, pips, generic, keep)
        if p is None:
            return None
        mem["colours"] = [t.colour for t in p[1] if getattr(t, "colour", "")]
        return list(p[0]) + list(p[1])
    _, ppid, gway, src = how
    prod = next(p for p in b.producers if p.pid == ppid)
    entries = [prod.entry]
    if gway == "pool":
        entries.append("GREEN")
    elif gway == "one":
        o = next(o for o in b.ones if o.pid == src)
        e = o.entries["G"]
        entries.append(e)
        if e in o.prompts:
            mem["colours"].append("G")
    elif gway == "relic":
        entries.append(b.relic_entry)
        mem["relic"].append(src)
        mem["colours"].append("G")
    elif gway == "marvin":
        o = next(o for o in b.m.sources if o.name == MARVIN)
        e = o.entries["G"]
        entries.append(e)
        if e in o.prompts:
            mem["colours"].append("G")
    need = deficit(list(pips) + future_need(rest, s.doom == "lib"), s, gway == "pool")
    mem["split"] = (need, generic)
    return entries


def _step_rec(spec: Any, ctx: Context, b: Board, s0: St, lp: LoopPlan, mem: dict[str, Any]) -> list | None:
    step, rest = lp.steps[0], lp.steps[1:]
    kind = step[0]
    mem["steps"] = int(mem.get("steps", 0)) + 1
    mem["active"] = True
    mem["step_kind"] = str(kind)
    feats = {"csi_level": 3, "sisay_loops": lp.summary()}
    plan_txt = "; ".join(_describe(ctx, st) for st in lp.steps[:8])
    if kind in ("untap1", "untap2", "tyvar"):
        u = step[1]
        c = _by_id(ctx, u)
        if c is None:
            return None
        targets = [_real(b, t) for t in step[2:]]
        mem["targets"] = targets
        if kind == "tyvar":
            mem["tyvar"] = True                     # a loyalty ability: once a turn
        ability ={"untap1": UNTAP1, "untap2": UNTAP2, "tyvar": TYVAR_UP}[kind]
        # auto_tap clears a mana plan the bridge still holds (an earlier payment the engine made from the pool by
        # itself): with one, the bridge answers the ability prompt with the first ability (run sisloop1 seq 91)
        return [spec.rec({"choice": choice_key(c), "auto_tap": True}, SCORE,
                         f"sisay loops: {_name_of(ctx, u)} untaps {' and '.join(_name_of(ctx, t) for t in step[2:])}"
                         f" ({lp.summary()}; plan: {plan_txt})",
                         combo_intent=_intent(mem, _name_of(ctx, u), ability), **feats)]
    if kind in ("mx", "many"):
        c = _by_id(ctx, b.marvin)
        if c is None:
            return None
        if kind == "mx":
            mem["split"] = (deficit(future_need(rest, s0.doom == "lib"), s0, step[2] == "pool"), 0)
            ability, what = "add x mana in any combination", "Selvala's X"
        else:
            want = deficit(future_need(rest, s0.doom == "lib"), s0, False)
            col = next((c2 for c2 in want if c2 in b.many), next(iter(sorted(b.many))))
            mem["colours"] = [col]
            ability = "add one mana of any color" if set(sc.COLOURS) <= set(b.many) else \
                f"add {{{col.lower()}}}"
            what = f"one {col}"
        return [spec.rec({"choice": choice_key(c), "auto_tap": True}, SCORE,
                         f"sisay loops: Marvin taps for {what} ({lp.summary()}; plan: {plan_txt})",
                         combo_intent=_intent(mem, MARVIN, ability), **feats)]
    if kind == "search":
        _, name, how, etb = step
        c = sc._choice(ctx, sc.SISAY)
        if c is None:
            return None
        mp = _pay_plan(ctx, b, s0, how, *SEARCH_COST, rest, mem)
        if mp is None:
            return None
        mem["search"] = name
        if name == sc.DEREVI:
            mem["untap_pid"] = _real(b, etb) if etb else next((str(p.id) for p in ctx.view.me.battlefield
                                                                 if p.name == sc.SISAY), "")
        return [spec.rec({"choice": choice_key(c), "mana_plan": ",".join(mp)}, SCORE,
                         f"sisay loops: Sisay finds {name} ({lp.summary()}; plan: {plan_txt})",
                         combo_intent=_intent(mem, sc.SISAY, "search your library", [name], sc.TRIGGER_ANSWERS),
                         **feats)]
    if kind == "cast":
        _, _, how = step
        c = next((c for c in ctx.choices if str(c.get("name") or "") == sc.EMIEL and c.get("action") == "cast"), None)
        if c is None:
            return None
        mp = _pay_plan(ctx, b, s0, how, *EMIEL_COST, rest, mem)
        if mp is None:
            return None
        return [spec.rec({"choice": choice_key(c), "mana_plan": ",".join(mp)}, SCORE,
                         f"sisay loops: cast Emiel ({lp.summary()}; plan: {plan_txt})",
                         combo_intent=_intent(mem, sc.EMIEL, "", [], sc.TRIGGER_ANSWERS), **feats)]
    if kind == "eblink":
        _, k, how = step
        c = sc._choice(ctx, sc.EMIEL)
        if c is None:
            return None
        mp = _pay_plan(ctx, b, s0, how, *BLINK_COST, rest, mem)
        if mp is None:
            return None
        mem["targets"] = [_real(b, k)]
        return [spec.rec({"choice": choice_key(c), "mana_plan": ",".join(mp)}, SCORE,
                         f"sisay loops: Emiel blinks {_name_of(ctx, k)} ({lp.summary()}; plan: {plan_txt})",
                         combo_intent=_intent(mem, sc.EMIEL, "exile another target creature", [],
                                              sc.TRIGGER_ANSWERS), **feats)]
    return None


def _describe(ctx: Context, st: tuple) -> str:
    k = st[0]
    if k in ("untap1", "untap2", "tyvar"):
        return f"{_name_of(ctx, st[1]).split(',')[0]} untaps {'+'.join(_name_of(ctx, t).split(',')[0] for t in st[2:])}"
    if k == "mx":
        return "Marvin X"
    if k == "many":
        return "Marvin 1"
    how = st[2]
    paid = "pool" if how[0] == "plain" else f"{_name_of(ctx, how[1]).split(',')[0]} X ({how[2]} G)"
    if k == "search":
        etb = f", untap {_name_of(ctx, st[3]).split(',')[0]}" if st[3] else ""
        return f"find {st[1].split(',')[0]} [{paid}]{etb}"
    if k == "cast":
        return f"cast Emiel [{paid}]"
    return f"Emiel blinks {_name_of(ctx, st[1]).split(',')[0]} [{paid}]"


# ---- a Sisay search that is not ours: the legend that completes a loop board THIS turn ------------------------------

HYPOTHETICAL = (sc.DEREVI, sc.EMIEL, sc.DOOM, MARVIN, IORETH, sc.SELVALA)


def board_with(ctx: Context, b: Board, s: St, name: str) -> tuple[Board, list[St]] | None:
    """The board and state once Sisay's search puts ``name`` onto the battlefield (it enters untapped; a creature
    taps this turn only with a haste source). None for a card this model does not represent."""
    nb = copy.copy(b)
    nb.untappers, nb.producers = list(b.untappers), list(b.producers)
    nb.legend_creatures, nb.creatures = set(b.legend_creatures), set(b.creatures)
    nb.unusable, nb.library = set(b.unusable), dict(b.library)
    pid = "new:" + name
    if name in (sc.DEREVI, sc.EMIEL, sc.DOOM):
        nb.library[name] = 0
        s = _with(s, d="lib" if name == sc.DEREVI else s.d, e="lib" if name == sc.EMIEL else s.e,
                  doom="lib" if name == sc.DOOM else s.doom)
        return nb, [o[1] for o in _enter(nb, s, name)]      # Derevi: each untap its trigger may make
    bf = list(ctx.view.me.battlefield)
    names = {p.name for p in bf}
    nb.legend_creatures.add(pid)
    nb.creatures.add(pid)
    if not b.haste:
        nb.unusable.add(pid)
    if name == MARVIN:
        if IORETH not in names:
            return None
        nb.untappers.append(Untapper(pid, MARVIN, "ioreth"))
        mx, many = marvin_mana(bf)
        nb.marvin, nb.mx, nb.many = pid, mx, frozenset(many)
    elif name == IORETH:
        nb.untappers.append(Untapper(pid, IORETH, "ioreth"))
        mar = next((p for p in bf if p.name == MARVIN), None)
        if mar is not None and not any(u.pid == str(mar.id) for u in nb.untappers):
            nb.untappers.append(Untapper(str(mar.id), MARVIN, "ioreth"))
            mx, many = marvin_mana(bf)
            nb.marvin, nb.mx, nb.many = str(mar.id), mx, frozenset(many)
    elif name == sc.SELVALA:
        nb.producers.append(Producer(pid, sc.SELVALA, pid, max(b.power, 2)))
    else:
        return None
    return nb, [s]


def search_pick(spec: Any, ctx: Context, budget: int) -> list[Recommendation] | None:
    """Sisay's search prompt when the search is not this module's: among the listed legends, the one after which
    the loop search finds a loop board this turn (fewest decisions first). None when no listed legend completes one
    (sisay_dev's development pick stands)."""
    if {sc.DEREVI, sc.EMIEL} <= {p.name for p in ctx.view.me.battlefield}:
        return None                                 # the loop board is out: sisay_dev and sisay_convert pick
    names = {str(c.get("name") or ""): c for c in ctx.choices}
    cands = [n for n in HYPOTHETICAL if n in names]
    if not cands:
        return None
    b = read_board(ctx, budget)
    if b is None or not b.sisay:
        return None
    s0 = start_state(b, {str(p.id) for p in ctx.view.me.battlefield if p.tapped}, False)
    best = None
    for n in cands:
        hb = board_with(ctx, b, s0, n)
        if hb is None:
            continue
        nb, states = hb
        for s in states:
            if s.d == "bf" and s.e == "bf":
                res = sc.simulate(convert_model(nb, s, COST["search"]))
                lp = LoopPlan([], 0, res.summary(), res.win, res.summary())
            else:
                lp = plan(nb, s, cap=NODE_CAP // 4, check_root=False)
            if lp.win and (best is None or lp.cost < best[1].cost):
                best = (n, lp)
    if best is None:
        return None
    n, lp = best
    ctx.sisay_loops = {"search": n, "plan": lp.summary()}  # type: ignore[attr-defined]
    return [spec.rec({"choice": choice_key(names[n])}, 450.0,
                     f"sisay loops: fetch {n}: it completes a loop board this turn ({lp.summary()})", csi_level=3)]
