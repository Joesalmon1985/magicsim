"""Untap and haste chains that put a blink engine together (``win_loops`` turns the engine and pays for the kill).

``find(pos)`` looks for the plays of one main phase after which an engine of ``win_loops`` is in play and paid for: cards cast
(the commander among them), the legend search, tutors, a land and its fetch, and above all what untaps a source that has
already been used: an entering untapper (Derevi), a {T} ability (Ioreth, or Marvin with hers), a planeswalker's loyalty
ability (Tyvar, Teferi), an instant. All of it is read from rules text (``untaps``).

The search is best first over small states: the permanents (``Info``, one for each set met), what is tapped and sick, the
pool, the hand. A unit of mana in the pool is the set of colours it may still be, so Selvala's X or a dual land's one is given
its colour only by what it pays later. A source that is about to be untapped is tapped first and its mana floats. Mana is
never lost inside the main phase. The bound is a count of states, so replays repeat exactly.

Nothing here claims a win: the plays found are played out again on ``win_loops.Sim``, action by action, and only the kill
proved from there (``win_loops._run``) makes a plan. Draws, triggers that give Treasures and mana that may only be spent on
abilities are not counted.
"""

from __future__ import annotations

import heapq
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from functools import lru_cache
from itertools import combinations
from types import SimpleNamespace
from typing import Any, Iterable

from ..generalist.view import Perm
from . import modules as M
from . import resources as R
from . import work

MAX_STATES = 420                # states expanded in our main phase
MAX_STATES_AWAY = 60            # in another step, where only abilities can be used
MAX_PROOFS = 14                 # boards with an engine handed to win_loops for the proof
AHEAD_PROOFS = 40               # the same over several turns: a kill of the last turn is tried on more boards
RAID_STATES, RAID_PICKS = 250, 6        # the search for a win after this turn's attack (raid); the used sources it chooses its untaps from
MAX_STEPS = 13
TURN = 2.0                      # what a turn later weighs against parts still missing (ahead)
BIT = {"W": 1, "U": 2, "B": 4, "R": 8, "G": 16, "C": 32}
ANY = 31
ECHO = 64                       # Kinnan's extra mana: only a type the same tap made, so never a colour of its own
RES = 128                       # mana that pays for abilities of creatures alone (Shang-Chi)
_COLS = [tuple(c for c in "GWUBRC" if BIT[c] & m) for m in range(256)]
_SIZE = [bin(m & 63).count("1") for m in range(256)]


# ---- rules text ------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Untap:
    """One way a card of ours untaps permanents. ``how``: 'enter', 'tap', 'loyalty' or 'spell'. ``what``: a filter for each
    target ('permanent', 'creature', 'artifact', 'land', 'legend'). ``haste``: the target may use {T} at once."""
    how: str
    what: tuple
    text: str
    haste: bool = False


@lru_cache(maxsize=4096)
def _untaps(rules: tuple, spell: bool) -> tuple:
    out = []
    if M.enter_untapper(rules):
        out.append(Untap("enter", ("permanent",), "untap target permanent"))
    for r in rules:
        low = re.sub(r"<[^>]+>", "", str(r)).strip().lower()
        if re.match(r"when \{this\} enters, gain control of target creature until end of turn\. untap that creature\..*gains haste", low):
            out.append(Untap("enter", ("creature",), "gain control of target creature", haste=True))
        if spell and re.match(r"untap target creature\.", low):
            out.append(Untap("spell", ("creature",), "untap target creature"))
    for a in M.abilities(rules):
        low = a.effect.lower()
        if a.mana or a.sac:
            continue
        if a.tap and not a.extra:
            if low.startswith("untap another target permanent"):
                out.append(Untap("tap", ("permanent",), "untap another target permanent"))
            elif low.startswith("untap two other target legendary creatures"):
                out.append(Untap("tap", ("legend", "legend"), "untap two other target legendary"))
        elif not a.tap and re.fullmatch(r"\+\d+|0", a.extra):
            if low.startswith("untap up to one target creature"):
                out.append(Untap("loyalty", ("creature",), "untap up to one target creature"))
            elif re.match(r"choose up to one target artifact, up to one target creature, and up to one target land\. untap the chosen", low):
                out.append(Untap("loyalty", ("artifact", "creature", "land"), "choose up to one target artifact"))
    return tuple(out)


def untaps(card: dict | None) -> tuple:
    c = card or {}
    return _untaps(tuple(str(r) for r in c.get("rules") or ()), bool({"Instant", "Sorcery"} & set(c.get("types") or [])))


_TOP = re.compile(r"search your library for (?:a|an) ((?:\w+ or )?\w+ )?card,(?: reveal (?:it|that card),)? then shuffle and put that card on top", re.I)


@lru_cache(maxsize=4096)
def _top(rules: tuple) -> tuple | None:
    m = next((m for m in (_TOP.search(re.sub(r"<[^>]+>", "", r)) for r in rules) if m), None)
    return tuple(w.capitalize() for w in (m.group(1) or "").split() if w != "or") if m else None


def top_tutor(card: dict | None) -> tuple | None:
    """The types of card an instant or sorcery puts on top of our library (() any), or None: our next draw."""
    return _top(tuple(str(r) for r in (card or {}).get("rules") or ()))


_HIT = re.compile(r"a creature you control deals combat damage to a player, you may tap or untap target permanent", re.I)
# what makes Treasures and Food: on our own second spell (Lotho), when our Dwarf is tapped (Magda), when it connects (Ragavan)
_SECOND = re.compile(r"whenever a player casts their second spell each turn, you lose 1 life and create a treasure token", re.I)
_DWARF = re.compile(r"whenever a dwarf you control becomes tapped, create a treasure token", re.I)
_RAID = re.compile(r"^whenever \{this\} deals combat damage to a player, create a treasure token", re.I)
_FOODS = re.compile(r"tap two untapped foods you control: add one mana of any color", re.I)
_GUIDE = re.compile(r"^exile \{this\} from your hand: add \{([wubrgc])\}\.?$", re.I)
# ... and what the opponents' usual plays bring, one each time round the table: hoped for, never counted in a proof
_HOPED = ((_SECOND, "Treasure Token"), (re.compile(r"whenever an opponent draws a card, that player may pay \{\d\}\. if the player doesn't, you create a treasure", re.I),
          "Treasure Token"), (re.compile(r"whenever an opponent casts a noncreature spell, create a food token", re.I), "Food Token"))
_GIFT = re.compile(r"when \{this\} enters, you draw a card and target opponent may draw a card", re.I)        # with _OFFTURN: a Treasure, tapped
_OFFTURN = re.compile(r"whenever an opponent draws a card, if it isn't that player's turn, create a tapped treasure token", re.I)
TOKENS = {"Treasure Token": ["{T}, Sacrifice {this}: Add one mana of any color."], "Food Token": []}
LATER = ("turn", "attack")      # moves of a line that end what can be done now


# ---- a board ---------------------------------------------------------------------------------------------------------

@dataclass
class Src:
    """One permanent as a source: its best tap."""
    gid: str
    units: tuple                    # masks
    pips: tuple = ()                # masks its own cost needs
    generic: int = 0
    life: int = 0
    sac: bool = False
    creature: bool = False          # a sick creature cannot
    big: Any = None                 # win_loops.Tapper
    ones: tuple = ()                # win_loops' one-mana sources behind it
    net: int = 1
    first: int = 0                  # the order among equals
    grave: bool = False             # each tap exiles a land card from a graveyard


@lru_cache(maxsize=8192)
def _marks(rules: tuple) -> SimpleNamespace:
    """What this search asks of a permanent's text, asked once for each text."""
    text = " ".join(rules).lower()
    lines = [re.sub(r"<[^>]+>", "", x).strip() for x in rules]

    def has(rx: Any) -> bool:
        return any(rx.search(x) for x in lines)
    return SimpleNamespace(
        stays="{this} doesn't untap during your untap step" in text or "sacrifice {this}: search your library for a" in text or "{t}, sacrifice {this}: add" in text,
        second=has(_SECOND), dwarf=has(_DWARF), raid=has(_RAID), foods=has(_FOODS), hoped=tuple(has(rx) for rx, _kind in _HOPED), hit=bool(_HIT.search(" ".join(rules))),
        haste=any(re.match(r"creatures you control have haste", x.lower()) for x in lines), uses=[u for u in _untaps(rules, False) if u.how in ("tap", "loyalty")])


class Info:
    """What a set of permanents can do; made once for each set."""

    def __init__(self, pos: Any, met: dict | None = None) -> None:
        from . import win_loops as L
        self.pos = pos
        self.met = met if met is not None else {}       # every set of permanents met in this search, whatever the order they came in
        b = self.b = L.Board(pos)
        self.next: dict = {}
        self.kind: dict = {}
        self.uses: list = []                    # (permanent, Untap) of the {T} and loyalty kind
        self.stays: set = set()                 # tapped permanents that our untap step does not bring back
        marks = self.marks = {i: _marks(tuple(r)) for i, r in b.rules.items()}
        seen = pos._seen
        for p in pos.bf:
            i = str(p.id)
            k = ("kind", id(p))
            if k not in seen:
                types = pos.types(p)
                seen[k] = (frozenset({"permanent"} | ({"creature"} if p.is_creature else set()) | ({"artifact"} if "Artifact" in types else set())
                                     | ({"land"} if p.is_land or "Land" in types else set()) | ({"legend"} if i in b.legends else set())), p)
            self.kind[i] = seen[k][0]
            if marks[i].stays or p.name.startswith("Treasure"):
                self.stays.add(i)
            if marks[i].uses and not pos.off(p):
                self.uses += [(i, u) for u in marks[i].uses]
        self.src: dict = {}
        by: dict = {}
        for s in b.ones:
            by.setdefault(s.group, []).append(s)
        for g, ss in by.items():
            k = ("src", *map(id, ss))
            if k not in seen:
                m = 0
                for s in ss:
                    for u in s.units:
                        m |= _mask(u)
                units = (m,) if len(ss[0].units) == 1 else tuple(_mask(u) for u in ss[0].units)
                seen[k] = Src(g, units + ((_echo(units),) if ss[0].extra else ()), life=max(s.life for s in ss), sac=ss[0].sac,
                              creature=any(s.creature for s in ss), ones=tuple(ss), net=ss[0].amount, grave=ss[0].entry == "grave",
                              first=(4 if ss[0].entry == "crew" else 3 if ss[0].rank == (5,) else 2 if ss[0].sac else 1 if ss[0].creature else 0))
            self.src[g] = seen[k]
        for t in b.tappers:
            u = tuple(_mask(x) for x in t.src.units)
            if t.ways:                          # not {G}{G} alone (tr-r23 gf-fresh-04 row 44: Kinnan "would cost the line" that needs {W}{U}{B}{R}{G})
                u = (_or(BIT[c] for c, _line in t.ways),)
            if t.src.extra:
                u += (_echo(u),)
            self.src[t.id] = Src(t.id, u, tuple(_mask(p) for p in t.src.cost.pips), t.src.cost.generic, t.src.life, t.src.sac,
                                 t.creature, big=t, net=t.net)
        for t in b.limited:                     # two of one colour: the second is what the first was
            self.src[t.id] = Src(t.id, (ANY | RES,) + (ANY | ECHO | RES,) * (len(t.src.units) - 1) + ((ANY | ECHO,) if t.src.extra else ()),
                                 creature=t.creature, big=t, net=t.net)
        self.limited = [self.src[t.id] for t in b.limited]
        own = str(b.search[0]) if b.search else ""          # it pays its own search last: the bridge taps the others for it
        self.order = sorted(self.src.values(), key=lambda s: (s.first + (1.5 if s.life else 0) + (0.5 if s.gid == own else 0), s.life, _SIZE[s.units[0]], s.gid))   # life after a creature's tap
        if getattr(pos, "raid", False):         # what is left over has to cast the untapper: fewer colours first, at the cost of a life
            self.order.sort(key=lambda s: (s.sac, s.gid == own, _SIZE[_or(s.units)], s.first, s.life, s.gid))
        # of two that make as much, the one of fewer colours pays first: what is left over is worth more
        self.bigs = sorted((s for s in self.order if s.big is not None and not s.units[0] & RES), key=lambda s: (-s.net, _SIZE[_or(s.units)], s.gid))
        self.singles = [s for s in self.order if s.big is None]

        self.second = sum(m.second for m in marks.values())
        h = pos.hate                            # what we cast this turn closes the rest of it, or makes it dearer
        self.counted = h.spells_left < 90 or h.noncreature_left < 90 or getattr(h, "per_spell", 0) > 0
        self.dwarves = frozenset(str(p.id) for p in pos.bf if p.is_creature and "dwarf" in {str(x).lower() for x in (p.subtypes or (p.card or {}).get("subtypes") or ())}) \
            if any(m.dwarf for m in marks.values()) else frozenset()
        self.raiders = frozenset(i for i, m in marks.items() if m.raid)
        self.cook = next((i for i, m in marks.items() if m.foods), "")
        self.foods = tuple(sorted(str(p.id) for p in pos.bf if p.name.startswith("Food"))) if self.cook else ()
        self.hoped = [kind for j, (_rx, kind) in enumerate(_HOPED) for m in marks.values() if m.hoped[j]]
        self.hits = any(m.hit for m in marks.values())
        self.all_haste = any(m.haste for m in marks.values())       # our creatures have haste itself, not only for their abilities

    def coin(self, kind: str) -> tuple["Info", str]:
        """(the board with one more such token of ours, its id)."""
        key = ("token", kind)
        if key not in self.next:
            q = self.pos.copy()
            new = "~" + kind
            while any(str(x.id) == new for x in q.bf):
                new += "'"
            card = {"name": kind, "types": ["Artifact"], "supertypes": [], "rules": TOKENS[kind]}
            q.bf = list(q.bf) + [Perm(id=new, name=kind, controller=q.name, rules=list(TOKENS[kind]), is_token=True, card=card)]
            q._src = None
            same = (frozenset(str(x.id) for x in q.bf), "")
            if same not in self.met:
                self.met[same] = Info(q, self.met)
            self.next[key] = (self.met[same], new)
        return self.next[key]

    def enter(self, name: str, imprint: str = "") -> tuple["Info", str, bool] | None:
        """(the board with this card of ours in play, the permanent's id, whether it entered tapped)."""
        key = (name, imprint)
        if key not in self.next:
            from . import win_loops as L
            base = self.pos.copy()
            base.hand = (imprint,) if imprint else ()
            q = L.enter(base, name, imprint) if L.by_spent(base.card(name)) else L.enter(base, name)
            if q is None:
                self.next[key] = None
            else:
                p = q.bf[-1]
                new = "~" + p.name                      # a clone is what it copied
                while any(str(x.id) == new for x in q.bf):
                    new += "'"
                q.bf = q.bf[:-1] + [replace(p, id=new)]
                q._src = None
                same = (frozenset(str(x.id) for x in q.bf), imprint)
                if same not in self.met:
                    self.met[same] = Info(q, self.met)
                self.next[key] = (self.met[same], new, bool(p.tapped))
        return self.next[key]


def _mask(u: Iterable[str]) -> int:
    m = 0
    for c in u:
        m |= BIT.get(c, 0)
    return m


def _or(us: Iterable[int]) -> int:
    m = 0
    for u in us:
        m |= u
    return m


def _echo(us: tuple) -> int:
    """The unit Kinnan adds to a tap that makes ``us``: any of their colours; marked when which ones they are is still open."""
    return _or(us) | (ECHO if any(_SIZE[u] > 1 for u in us) else 0)


# ---- states ----------------------------------------------------------------------------------------------------------

class State:
    __slots__ = ("info", "tapped", "sick", "used", "pool", "hand", "gone", "command", "drop", "life", "casts", "main", "steps", "turn", "top", "hit", "new", "yard", "green", "up", "log")

    def copy(self) -> "State":
        s = State.__new__(State)
        for k in State.__slots__:
            setattr(s, k, getattr(self, k))
        s.up, s.log = self, None
        return s

    def key(self) -> tuple:
        return (id(self.info), self.tapped, self.sick, self.used, tuple(self.pool), self.hand, self.drop, len(self.command), self.turn, self.top, self.hit, self.new, self.yard,
                self.casts if self.info.counted else self.casts[0] if self.info.second else 0)

    def ready(self, s: Src) -> bool:
        return s.gid not in self.tapped and not (s.creature and s.gid in self.sick) and self.life - s.life > 3 and not (s.grave and self.yard < 1)

    def have(self, creature: bool = False) -> int:
        """The mana there may be: the pool and every source still to be tapped. ``creature``: for a creature's ability."""
        n = len(self.pool) + sum(s.net for s in self.info.order if s.net > 0 and self.ready(s))
        if not creature and (self.info.limited or any(u & RES for u in self.pool)):
            n -= sum(1 for u in self.pool if u & RES) + sum(sum(1 for u in s.units if u & RES) for s in self.info.limited if self.ready(s))
        return n


@dataclass(frozen=True)
class Move:
    """One play. ``untap``: the permanents it untaps (tapped for their mana first). ``big``: the big sources pay first."""
    kind: str                       # land crack cast search use loyal; attack and turn (ahead)
    name: str
    pick: str = ""                  # a tutor's or a fetch land's card; Chrome Mox's imprint
    untap: tuple = ()
    big: bool = False
    x: int = 0
    pid: str = ""
    text: str = ""

    def key(self) -> tuple:
        """The key of the ``win_loops.LoopAct`` it becomes."""
        k = {"use": "twiddle", "loyal": "loyalty", "guide": "tap"}.get(self.kind, self.kind)
        return ("loop", k, self.name, "", (self.name,) if self.kind == "search" else (self.pick,) if self.pick and self.kind in ("cast", "crack") else ())


class U(int):
    """A unit of mana that remembers its colour (only while a found line is written down)."""
    made: Any = None                # [colour or ''], shared with the tap that made it
    kin: Any = ()                   # an echo's: the other units of its tap
    gone: Any = False               # it has paid


def _open(u: int) -> int:
    """The colours a unit may still pay."""
    made = getattr(u, "made", None)
    if made is None:
        return int(u)
    if made[0]:
        return BIT[made[0]] | int(u) & (ECHO | RES)
    if u.kin and int(u) & RES:
        k = u.kin[0]
        return BIT[k.made[0]] | RES if k.made[0] else ANY | RES | (0 if k.gone else ECHO)
    spent = [k for k in u.kin if k.gone]
    if spent:                       # they paid already: their colours are settled, or free to be what the echo needs
        return _or(_open(k) & ~ECHO for k in spent)
    return _or(_open(k) for k in u.kin) | ECHO if u.kin else int(u)


def _settle(u: U, c: str) -> bool:
    """The unit is mana of this colour; of an echo's tap another unit has to be it too."""
    if u.made[0]:
        return u.made[0] == c
    if u.kin and not any(k.made[0] == c for k in u.kin):
        k = next((k for k in u.kin if not k.made[0] and int(k) & BIT[c]), None)
        if k is None:
            return False
        k.made[0] = c
    u.made[0] = c
    return True


@dataclass
class Tap:
    src: Src
    units: list
    paid: list = field(default_factory=list)


def _match(units: list, pips: tuple) -> list | None:
    """The unit that pays each pip (indices), earlier units first; None when they cannot."""
    owner: dict = {}
    mine = [-1] * len(pips)

    def seat(k: int, seen: set) -> bool:
        for i, u in enumerate(units):
            if u & pips[k] and i not in seen:
                seen.add(i)
                if i not in owner or seat(owner[i], seen):
                    owner[i] = k
                    mine[k] = i
                    return True
        return False
    for k in range(len(pips)):
        if not seat(k, set()):
            return None
    return mine


def _seats(units: list, pips: tuple) -> list | None:
    """``_match``, with an echo paying a colour only when nothing else can, and another unit is there to be that colour."""
    if not any(u & ECHO for u in units):
        return _match(units, pips)
    got = _match([0 if u & ECHO else u for u in units], pips)
    if got is not None:
        return got
    got = _match(units, pips)
    if got is None:
        return None
    free = [i for i, u in enumerate(units) if not u & ECHO and i not in got]
    for k, i in enumerate(got):
        if units[i] & ECHO and not any(pips[j] == pips[k] and not units[x] & ECHO for j, x in enumerate(got)):
            y = next((x for x in free if units[x] & pips[k]), None)
            if y is None:
                return None
            free.remove(y)
    return got


def _sort(pool: Iterable) -> list:
    return sorted(pool, key=lambda u: (u != 32, _SIZE[u], not u & ECHO, u))     # an echo pays what asks for no colour first


class Payer:
    """Pays one cost in a state (changed). ``log`` (when a line is written down) takes the taps, then what paid."""

    def __init__(self, st: State, busy: Iterable[str], log: list | None) -> None:
        self.st, self.busy, self.log = st, set(busy), log
        st.pool = list(st.pool)

    def put(self, s: Src, paid: list) -> list:
        """Tap a source: its units, now in the pool."""
        st = self.st
        st.tapped = st.tapped | {s.gid}
        st.life -= s.life
        if s.grave:
            st.yard -= 1
        us: list = list(s.units)
        if self.log is not None:
            us = []
            for u in s.units:
                x = U(u)
                x.made = [""]
                x.kin = tuple(us) if u & ECHO else ()
                us.append(x)
            self.log.append(Tap(s, us, paid))
        st.pool = _sort(st.pool + us)
        return us

    def limited(self, hold: tuple = ()) -> None:
        """A creature's ability is to be paid: the mana that pays for nothing else is made first."""
        st = self.st
        for s in st.info.limited:
            if st.ready(s) and s.gid not in self.busy and s.gid not in hold and not any(u & RES for u in st.pool):
                self.put(s, [])

    def tap(self, s: Src, hold: tuple = ()) -> bool:
        paid: list = []
        if s.creature and (s.pips or s.generic):
            self.limited(hold)
        if s.pips or s.generic:
            singles = [x for x in self.st.info.singles if self.st.ready(x) and x.gid not in self.busy and x.gid != s.gid and x.gid not in hold]
            if not self.pay(s.pips, s.generic, singles, paid, s.creature):
                return False
        self.put(s, paid)
        return True

    def pay(self, pips: tuple, generic: int, singles: list, paid: list, creature: bool = False) -> bool:
        """From the pool, then from ``singles`` for what the pool lacks. ``creature``: the cost is of a creature's ability."""
        pool = list(self.st.pool)
        if any(u & RES for u in pool):
            pool = sorted(pool, key=lambda u: not u & RES) if creature else [u for u in pool if not u & RES]    # the engine's order
            if creature:
                pips = tuple(sorted(pips, key=lambda p: not p & BIT["G"]))      # its other half pays Selvala
        n = len(pool)
        if n + len(singles) < len(pips) + generic:
            return False
        units = pool + [s.units[0] for s in singles]
        if self.log is not None:
            units = [_open(u) for u in units]
        got = _seats(units, pips) if pips else []
        if got is None:
            return False
        own = next((i for i in range(n) if units[i] & RES and not units[i] & ECHO and units[i] & BIT["G"]), None) if creature and BIT["G"] in pips[:1] else None
        if own is not None and (self.log is None or getattr(self.st, "green", True)) and got[0] != own:
            # what pays for creatures' abilities alone pays the {G} where the lands can pay the rest: matched pip by pip, it was moved on to
            # {B} and its other half could not start Selvala (tr-r20 ia-fresh-04)
            rest = _seats(units[:own] + [0] + units[own + 1:], pips[1:])
            if rest is not None and sum(i < n for i in rest) + 1 >= sum(i < n for i in got):
                got = [own] + rest
        used = set(got)
        rest = [i for i in range(len(units)) if i not in used]
        if len(rest) < generic:
            return False
        order = sorted(range(len(got)), key=lambda k: units[got[k]] & ECHO)       # an echo's colour after the others'
        done = set()
        for i, p in [(got[k], pips[k]) for k in order] + [(i, 0) for i in rest[:generic]]:
            done.add(i)
            x = pool[i] if i < n else self.put(singles[i - n], [])[0]
            k = next(j for j, y in enumerate(self.st.pool) if (y is x if self.log is not None else y == x))
            self.st.pool.pop(k)
            if x & RES and self.log is None and not x & ECHO:
                j = next((j for j, y in enumerate(self.st.pool) if y & RES and y & ECHO), None)
                if j is not None:               # the other half is of the same colour
                    y, self.st.pool[j] = self.st.pool[j], (_low(x & p) if p else x & 63) | RES
                    j = next((j for j in range(n) if pool[j] == y and j not in done), None)
                    if j is not None:
                        pool[j] = (_low(x & p) if p else x & 63) | RES
            elif self.log is None and not x & (ECHO | RES) and _SIZE[x] > 1 and (i < n or len(singles[i - n].units) > 1):
                # what Kinnan added to that tap stays, of the colour just paid (tr-r13 gf-fresh-01: Sisay's second activation was
                # one colour short beside two of these): the echoes of such taps that no unit in the pool can still be twin to.
                # A legend tapped for Relic of Legends has none, and what is added to Shang-Chi's mana is no twin of this unit
                echoes = [j for j, y in enumerate(self.st.pool) if y == x | ECHO]
                other = sum(1 for s in self.st.info.limited if s.gid in self.st.tapped and s.units[-1] == x | ECHO)
                if len(echoes) > other + sum(1 for y in self.st.pool if y == x):
                    old, new = self.st.pool[echoes[0]], _low(x & p) if p else x
                    self.st.pool[echoes[0]] = new
                    j = next((j for j in range(n) if pool[j] == old and j not in done), None)
                    if j is not None:
                        pool[j] = new
            elif self.log is not None:
                x.gone = True
            if self.log is not None and p and not any(_settle(x, c) for c in _COLS[_open(x) & p]):
                return False
            paid.append(x)
        return True


def _low(m: int) -> int:
    return BIT[_COLS[m & 63][0]]


def fund(st: State, pips: tuple, generic: int, big: bool, must: tuple = (), busy: Iterable[str] = (), log: list | None = None,
         creature: bool = False) -> bool:
    """Pay a cost in ``st``: ``must`` is tapped whatever is needed, then the pool pays, then what it lacks is tapped: single
    sources before the big ones, or the big ones first."""
    info = st.info
    if st.have(creature) < len(pips) + generic:
        return False
    if not pips and not generic and not must:
        if log is not None:
            log.append([])
        return True
    pay = Payer(st, busy, log)
    for g in must:
        s = info.src.get(g)
        if s is not None and st.ready(s) and g not in pay.busy:
            pay.tap(s, must)                    # one that cannot be started is untapped for nothing
    if creature:
        pay.limited()
    bigs = [s for s in info.bigs if s.gid not in pay.busy]
    paid: list = []
    while True:
        more = [s for s in bigs if st.ready(s)]
        if pay.pay(pips, generic, [] if big and more else [s for s in info.singles if st.ready(s) and s.gid not in pay.busy], paid, creature):
            break
        s = next((s for s in more if pay.tap(s)), None)
        if s is None:
            if not (big and more):
                return False
            big = False
    if st.yard < 0:
        return False                            # two of them for the last land card
    if log is not None:
        log.append(paid)
    return True


# ---- the search ------------------------------------------------------------------------------------------------------

class Chain:
    def __init__(self, pos: Any, banned: Iterable[tuple] = (), info: "Info | None" = None) -> None:
        """``info``: the board as another search from the same permanents has read it; hand and library may differ."""
        from . import win_loops as L
        self.L = L
        self.pos = pos
        self.banned = set(banned)
        self.lib = frozenset(pos.lib)
        self.memo: dict = {}
        self.fresh: Any = None                  # the limits on our spells in a later turn
        self.paid: set = set()                  # (card, X) already paid for: a tutor on the stack (sis_ahead)
        s = self.start = State.__new__(State)
        s.info = info if info is not None else Info(pos)
        s.tapped = frozenset(str(p.id) for p in pos.bf if p.tapped)
        s.sick = frozenset(str(p.id) for p in pos.bf if p.is_creature and p.summoning_sick and not _hasty(p)) if not s.info.b.haste else frozenset()
        # creatures that cannot attack: haste for abilities only (Tyvar) is no help there
        s.new = frozenset() if s.info.all_haste else frozenset(str(p.id) for p in pos.bf if p.is_creature and p.summoning_sick and not _hasty(p))
        s.new |= frozenset(str(p.id) for p in pos.bf if p.tapped and p.name.startswith("Treasure"))      # they untap: Tataru Taru's
        s.used = getattr(pos, "used", frozenset())      # planeswalkers activated this turn
        held = getattr(pos.items, "held", None) or Counter()
        s.pool = _sort([BIT[c] for c, n in (pos.pool - held).items() for _ in range(n) if c in BIT]
                       + [BIT[c] | RES for c, n in held.items() for _ in range(n)])
        s.hand = tuple(sorted(pos.hand))
        s.gone = frozenset()
        s.command = tuple(sorted(pos.command))
        s.drop = bool(pos.land_drop and pos.main)
        s.life, s.casts, s.main, s.steps, s.turn, s.top, s.up, s.log = pos.life, (0, 0), bool(pos.main), 0, 0, "", None, None
        s.yard = s.info.b.yard
        s.green = False                         # a line written down: which half of such mana pays the {G} (Payer.pay)
        s.hit = True                            # no attack to plan (ahead looks at this turn's)
        self.nodes = self.proofs = 0
        self.draws: tuple = ()                  # what our next turns draw, in a search that tries a deal (sis_ahead.sampled)
        self.hope = False                       # what the opponents' plays usually bring is counted (ahead, never in a proof)
        self.cast0 = getattr(pos, "casts_now", None)        # our spells cast this turn before now, when the seat knows
        self.turns = 0                          # how many turns ahead this search may look

    # -- cards
    def card(self, n: str) -> dict:
        return self.pos.card(n)

    def fact(self, n: str) -> tuple:
        """(roles, untaps, types, mana value, legendary, makes mana, colours, tutors) of a card."""
        got = self.memo.get(n)
        if got is None:
            c = self.card(n)
            mana = any(a.tap and a.effect.lower().startswith(("add ", "for each color")) for a in M.abilities(c.get("rules")))
            got = self.memo[n] = (self.L.roles(c), untaps(c), set(c.get("types") or []), int(c.get("mana_value") or 0),
                                  "Legendary" in (c.get("supertypes") or []), mana, M.card_colours(c), M.tutors(c))
        return got

    def later(self, st: State | None) -> int:
        """Our casts between the position's count and this point of the line, where each makes the next dearer (Damping Sphere); below 0 in
        a later turn, which owes nothing for the casts of this one."""
        if st is None or not getattr(self.pos.hate, "per_spell", 0):
            return 0
        return st.casts[0] - ((self.cast0 or 0) if st.turn else 0)

    def cost(self, n: str, x: int = 0, st: State | None = None) -> tuple:
        from . import win_search as W
        if (n, x) in self.paid:
            return (), 0
        later = self.later(st)
        k = ("cost", n, x, later)
        if k not in self.memo:
            c = R.parse(W.cost_of(self.pos, n, later) if later else W.cost_of(self.pos, n), x)
            self.memo[k] = (tuple(sorted((_mask(p) for p in c.pips), key=lambda m: _SIZE[m])), c.generic)
        return self.memo[k]

    def price_of(self, n: str, st: State | None = None) -> int:
        c = self.cost(n, 0, st)
        return len(c[0]) + c[1]

    def castable(self, st: State, n: str, x: int = 0) -> bool:
        types, h = self.fact(n)[2], self.pos.hate
        if not st.main and "Instant" not in types:
            return False
        spells, noncreature = self.left(st)
        if spells < 1 or (n in st.command and h.hand_only):
            return False
        return "Creature" in types or not (noncreature < 1 or self.fact(n)[3] + x > h.mv_cap)

    def left(self, st: State) -> tuple[int, int]:
        """The spells, and the noncreature ones, a lock still lets us cast in this turn of the line. The position holds what was left
        of the turn the search began in; a later turn has its own whole allowance (Deafening Silence: one)."""
        h = self.next_hate() if st.turn else self.pos.hate
        return h.spells_left - st.casts[0], h.noncreature_left - st.casts[1]

    def next_hate(self) -> Any:
        """The limits as a later turn begins: what was for this turn alone (Orim's Chant) is over, a lock allows its one spell again."""
        if self.fresh is None:
            from . import win_search as W
            h, ask = self.pos.hate, getattr(W, "next_hate", None)
            self.fresh = ask(self.pos) if ask else replace(h, spells_left=1 if h.spells_left < 90 else 99, noncreature_left=1 if h.noncreature_left < 90 else 99)
        return self.fresh

    # -- moves
    def moves(self, st: State) -> list:
        info, b = st.info, st.info.b
        out: list = []
        hate = self.pos.hate
        wants = self.wants(st)
        have = st.have()
        if st.drop:
            out += [Move("land", n) for n in sorted(set(st.hand)) if "Land" in self.fact(n)[2]]
        if not hate.no_search and st.life > 4:
            for i, name in b.names.items():
                if i not in st.tapped and i not in info.src and "land" in info.kind[i]:
                    out += [Move("crack", name, pick=t, pid=i) for t in self.fetches(st, name)]
        for n in sorted(set(st.hand) | set(st.command)):
            roles, ups, types, _mv, legend, mana, _cols, tut = self.fact(n)
            if "Land" in types:
                continue
            if self.guide(n) and n in st.hand and getattr(self.pos, "ids", {}).get(n):
                out.append(Move("guide", n))
            if tut and not hate.no_search:
                out += self.tutors(st, n, tut, wants, have)
            if self.price_of(n, st) > have or not self.castable(st, n):
                continue
            if self.turns and st.turn < self.turns and not st.top and not hate.no_search and types & {"Instant", "Sorcery"}:
                kinds = top_tutor(self.card(n))         # our next draw is chosen
                if kinds is not None:
                    out += [Move("cast", n, pick=x) for x in wants if not kinds or set(kinds) & self.fact(x)[2]]
            if types & {"Instant", "Sorcery"}:
                out += [Move("cast", n, untap=t) for u in ups for t in self.targets(st, u, "")]
            elif roles - {"outlet", "tribute"} or ups or mana or legend or "Creature" in types or self.hope and self.hoped(n):
                out += self.entering(st, "cast", n, ups)
        if b.search is not None and not hate.no_search and st.have(True) >= b.search[1].total:
            p = b.power()
            for n in wants:
                if self.fact(n)[4] and self.fact(n)[3] < p:
                    out += self.entering(st, "search", n, self.fact(n)[1])
        for i, u in info.uses:
            if u.how == "tap" and (i in st.tapped or i in st.sick) or u.how == "loyalty" and (i in st.used or not st.main):
                continue
            out += [Move("use" if u.how == "tap" else "loyal", b.names[i], untap=t, pid=i, text=u.text) for t in self.targets(st, u, i)]
        if info.cook and len([i for i in info.foods if i not in st.tapped]) > 1:
            out.append(Move("food", b.names[info.cook], pid=info.cook))
        if not st.hit and st.main:
            out += self.attack(st)
        return [m for m in out if m.key() not in self.banned] if self.banned else out

    def hitters(self, st: State) -> list:
        """Our creatures that are sure to deal combat damage to a player this turn: untapped, able to attack, not one of our
        mana creatures, and with a defender who has no untapped creature that could block them."""
        if getattr(self.pos, "raid", False):
            return self.struck(st)[1]
        return self._hitting(st, self.pos.opps)

    def struck(self, st: State) -> tuple[str, list]:
        """(the opponent most of our creatures connect with, these creatures): a planned attack goes at one of them, best at who has no creature at all."""
        got = [(len(who), -sum(q.is_creature for q in o.battlefield), o.name, who) for o in self.pos.opps for who in [self._hitting(st, [o])]]
        return max(got)[2:] if got else ("", [])

    def _hitting(self, st: State, opps: Iterable[Any]) -> list:
        out = []
        for p in st.info.pos.bf:
            i = str(p.id)
            if not p.is_creature or i in st.tapped or i in st.sick or i in st.new or i in st.info.src or int(p.power or 0) < 1 or p.has("defender"):
                continue
            for o in opps:
                if o.life > 0 and o.name not in self.pos.shield and not any(
                        q.is_creature and not q.tapped and (not p.has("flying") or q.has("flying") or q.has("reach")) for q in o.battlefield):
                    out.append(i)
                    break
        return out

    def attack(self, st: State) -> list:
        """The attack whose sure connections each untap a permanent (Derevi), once the mana before combat is spent."""
        coins = (st.info.dwarves | st.info.raiders) & set(self.hitters(st))
        if coins and not st.info.hits:
            return [Move("attack", "")]
        if not st.info.hits:
            return []
        n = len(self.hitters(st))
        spent = sorted((s for s in st.info.order if s.gid in st.tapped and not s.sac and not (s.creature and s.gid in st.sick)), key=lambda s: (-s.net, s.gid))
        if n and getattr(self.pos, "raid", False):      # which colours come back matters as much as how much
            kinds: dict = {}
            for s in spent:
                if not s.grave or st.yard:
                    kinds.setdefault((s.net, s.units), []).append(s.gid)
            few = [i for ids in sorted(kinds.values(), key=lambda ids: spent.index(st.info.src[ids[0]])) for i in ids[:n]][:RAID_PICKS]
            return [Move("attack", "", untap=c) for c in combinations(few, min(n, len(few)))] if few else []
        return [Move("attack", "", untap=tuple(s.gid for s in spent[:n]))] if n and spent else []

    def entering(self, st: State, kind: str, n: str, ups: tuple) -> list:
        u = next((u for u in ups if u.how == "enter"), None)
        picks = [""]
        if kind == "cast" and self.L.by_spent(self.card(n)):
            return [m for t, x in [("", 0)] + self.copies(st, n) for m in self.paid_ways(st, Move(kind, n, pick=t, x=x))]
        if kind == "cast" and "exile a nonartifact, nonland card from your hand" in self.text(n):
            picks = [x for x in set(st.hand) if x != n and self.fact(x)[6] and not self.fact(x)[2] & {"Land", "Artifact"}]
            picks = sorted(picks, key=lambda x: (bool(self.fact(x)[0] or self.fact(x)[1] or self.fact(x)[7]), "G" not in self.fact(x)[6], x))[:2]
        elif kind == "cast" and "discard a land card instead" in self.text(n):
            picks = [x for x in sorted(set(st.hand)) if "Land" in self.fact(x)[2]][:1]
        return [m for p in picks for t in (self.targets(st, u, "") or [()]) for m in self.paid_ways(st, Move(kind, n, pick=p, untap=t))]

    def copies(self, st: State, n: str) -> list:
        """What a clone is worth copying at the least it costs, and at the most we can spend, each with its X: the mana spent
        must reach the mana value of what it copies."""
        from . import win_search as W
        pos, rules = st.info.pos, self.card(n).get("rules")
        cl = M.clone(rules)
        worth = {t.name: self.L.value_of(pos, t) for t in W.copy_targets(pos, cl)}
        base, out = self.price_of(n, st), []
        for most in dict.fromkeys((base, st.have())):
            t = W.best_copy(pos, cl, rules, {k for k, v in worth.items() if v <= most})
            if t is not None:
                out.append((t.name, max(0, worth[t.name] - base)))
        return list(dict.fromkeys(out))

    def paid_ways(self, st: State, m: Move) -> list:
        """The big sources last, or first."""
        return [m, replace(m, big=True)] if any(st.ready(s) for s in st.info.bigs) else [m]

    def text(self, n: str) -> str:
        k = ("text", n)
        if k not in self.memo:
            self.memo[k] = " ".join(str(r) for r in self.card(n).get("rules") or []).lower()
        return self.memo[k]

    def fetches(self, st: State, name: str) -> list:
        """The lands a fetch land finds, one for each set of colours."""
        k = ("fetch", name)
        if k not in self.memo:
            m = R.FETCH_RE.search(self.text(name))
            got: dict = {}
            if m and "sacrifice" in self.text(name):
                want = {m.group(1).capitalize(), m.group(2).capitalize()}
                for n in sorted(self.lib):
                    c = self.card(n)
                    if "Land" in (c.get("types") or []) and want & set(c.get("subtypes") or []):
                        got.setdefault(frozenset(re.findall(r"\{([WUBRG])\}", " ".join(str(r) for r in c.get("rules") or []))), n)
            self.memo[k] = sorted(got.values())
        return [n for n in self.memo[k] if n not in st.gone]

    def tutors(self, st: State, n: str, tut: tuple, wants: dict, have: int) -> list:
        out = []
        for t in tut:
            if t.mode != "spell" or t.give or t.difference or t.dest not in ("hand", "battlefield"):
                continue
            for x in wants:
                if not t.finds(self.card(x)):
                    continue
                k = self.fact(x)[3] if t.mv == "X" else 0
                c = self.cost(n, k, st)
                if len(c[0]) + c[1] > have or not self.castable(st, n, k):
                    continue
                u = next((u for u in self.fact(x)[1] if u.how == "enter"), None) if t.dest == "battlefield" else None
                for tg in self.targets(st, u, "") or [()]:
                    out += self.paid_ways(st, Move("cast", n, pick=x, untap=tg, x=k))
        return out

    def targets(self, st: State, u: Untap | None, me: str) -> list:
        """What an untap is worth using on: the sources that make the most, and an untapper already used."""
        if u is None:
            return []
        info = st.info
        worth: dict = {}
        for s in info.order:
            if s.gid != me and not s.sac and not (s.creature and s.gid in st.sick and not u.haste):
                worth[s.gid] = s.net
        for i, v in info.uses:
            if v.how == "tap" and i != me and i in st.tapped and i not in st.sick:
                worth[i] = max(worth.get(i, 0), 1.5)
        by = sorted(worth, key=lambda i: (-worth[i], i))
        if len(u.what) == 1:
            ok = [i for i in by if u.what[0] in info.kind.get(i, ())]
            return [(i,) for i in ok[:3] if worth[i] > 1 or i == ok[0]]
        if u.what == ("legend", "legend"):
            ok = [i for i in by if "legend" in info.kind.get(i, ())][:3]
            if not ok:
                return []
            ok += [i for i in info.b.legends if i != me and i not in ok][:max(0, 2 - len(ok))]
            return [(a, c) for k, a in enumerate(ok) for c in ok[k + 1:]]
        got: list = []
        for w in u.what:
            i = next((i for i in by if w in info.kind.get(i, ()) and i not in got), None)
            if i is not None:
                got.append(i)
        return [tuple(got)] if got else []

    def wants(self, st: State) -> dict:
        """The library's cards worth finding from here: name -> why."""
        k = ("wants", id(st.info), st.gone)
        if k in self.memo:
            return self.memo[k]
        info, b = st.info, st.info.b
        out: dict = {}
        cage = self.pos.hate.cage
        have = self.L.other_colours(info.pos, b.search[0] if b.search else "")
        grow: dict = {}
        for n in sorted(self.lib - st.gone):
            roles, ups, types, mv, legend, _mana, cols, _t = self.fact(n)
            if cage and "Creature" in types:
                continue
            if any(u.how != "spell" for u in ups) or "blinker" in roles and not b.blinkers or "several" in roles or "haste" in roles and not b.haste \
                    or roles & {"borrower", "wild"} or "bonus" in roles and not b.bonus:
                out[n] = "part"
            elif legend and cols - have and "Creature" in types:
                key = frozenset(cols - have)
                if key not in grow or mv < self.fact(grow[key])[3]:
                    grow[key] = n
        best = sorted(grow, key=lambda k: (-len(k), sorted(k)))
        near = [k for k in best if self.fact(grow[k])[3] < b.power()]
        for key in best[:3] + (near[:2] if not set(near) & set(best[:3]) else []):      # a small Sisay grows on what she can find
            out[grow[key]] = "power"
        self.memo[k] = out
        return out

    def kills(self, st: State) -> bool:
        """Whether a kill is still in reach: its outlet in play, in hand (a land while one may still be played), or a legend the search may
        find. A line that spends the turn's land on another when Mount Doom is the only one ends in mana without a use (tr-r22 ia-fresh-16
        s2 row 191: Verdant Catacombs, and Selvala, Ioreth and Marvin made mana without end that turn for nothing)."""
        if st.info.b.outlets:
            return True
        drop = st.drop or st.turn < self.turns
        k = ("kills", st.hand, st.command, st.gone, drop, st.top, st.turn if self.draws else 0)
        if k not in self.memo:
            near = {*st.hand, *st.command, *self.draws[st.turn:], *([st.top] if st.top else [])}
            self.memo[k] = any("outlet" in f[0] and ("Land" not in f[2] or drop) for f in map(self.fact, near)) or \
                any("outlet" in f[0] and f[4] for f in map(self.fact, self.lib - st.gone))
        return self.memo[k]

    # -- what a move does
    def guide(self, n: str) -> str:
        """The mana this card makes when exiled from hand (Elvish Spirit Guide), or ''."""
        k = ("guide", n)
        if k not in self.memo:
            self.memo[k] = next((g.group(1).upper() for g in (_GUIDE.match(re.sub(r"<[^>]+>", "", str(r)).strip()) for r in self.card(n).get("rules") or []) if g), "")
        return self.memo[k]

    def hoped(self, n: str) -> bool:
        """The opponents' own plays make this card of ours a Treasure or a Food."""
        t = self.text(n)
        return any(rx.search(t) for rx, _kind in _HOPED) or bool(_OFFTURN.search(t))

    def play(self, st: State, m: Move, log: list | None = None) -> State | None:
        """The state after a move, the tokens it makes for sure among it (and those hoped for, when this search counts them)."""
        q = self._play(st, m, log)
        if q is None:
            return None
        info, n, kinds = st.info, 0, []
        if m.kind == "turn" and self.hope:
            kinds = list(info.hoped)
            q.life -= info.second
        if m.kind == "cast" and info.second and (st.turn or self.cast0 is not None) and q.casts[0] + (0 if st.turn else self.cast0) == 2:
            n += info.second
            q.life -= info.second
        if info.dwarves and m.kind != "turn":
            n += len((q.tapped - st.tapped) & info.dwarves)
        if info.raiders and m.kind == "attack":
            n += len(info.raiders & set(self.hitters(st)))
        for kind in kinds + ["Treasure Token"] * n:
            q.info, _new = q.info.coin(kind)
        if self.hope and m.kind in ("cast", "search") and _OFFTURN.search(self.text(m.name)) and _GIFT.search(self.text(m.name)):
            q.info, new = q.info.coin("Treasure Token")
            q.tapped, q.new = q.tapped | {new}, q.new | {new}
        return q

    def _play(self, st: State, m: Move, log: list | None = None) -> State | None:
        q = st.copy()
        q.steps += 1
        info = st.info
        if any(i not in info.kind for i in m.untap):
            return None                         # a line begun earlier: what it planned to untap is gone
        if m.kind == "turn":
            # our next turn: everything of ours untaps, nothing is sick; no draw is counted
            # (a Treasure that came tapped untaps too; one tapped since has been sacrificed)
            q.pool, q.tapped, q.sick, q.new, q.used = [], q.tapped & (info.stays - q.new), frozenset(), frozenset(), frozenset()
            q.hit = True                        # who may block then is not known
            if q.top:
                q.hand, q.top = tuple(sorted(q.hand + (q.top,))), ""
            elif q.turn < len(self.draws):
                q.hand = tuple(sorted(q.hand + (self.draws[q.turn],)))
            q.drop, q.casts, q.main, q.turn, q.steps = True, (0, 0), True, q.turn + 1, 0
            return q
        if m.kind == "attack":
            q.pool, q.hit, q.steps = [], True, st.steps
            q.tapped = (q.tapped | set(self.hitters(st))) - set(m.untap)
            return q
        if m.kind in ("guide", "food"):
            if m.kind == "guide":
                if m.name not in q.hand or not self.guide(m.name):
                    return None
                q.hand, u = _less(q.hand, m.name), BIT[self.guide(m.name)]
            else:
                two = [i for i in info.foods if i not in q.tapped][:2]
                if len(two) < 2 or m.pid not in info.kind:
                    return None
                q.tapped, u = q.tapped | set(two), ANY
            if log is not None:
                x = U(u)
                x.made = [_COLS[u][0] if _SIZE[u] == 1 else ""]
                log.append([x])
                u = x
            q.pool = _sort(list(q.pool) + [u])
            return q
        if m.kind in ("land", "crack"):
            if log is not None:
                log.append([])
            if m.kind == "crack":
                if m.pid in q.tapped or m.pick not in self.lib - q.gone:
                    return None
                q.tapped, q.gone, q.life = q.tapped | {m.pid}, q.gone | {m.pick}, q.life - 1
                q.yard += 1
                return self._enter(q, m, m.pick, "")
            if m.name not in q.hand or not q.drop:
                return None
            q.hand, q.drop = _less(q.hand, m.name), False
            return self._enter(q, m, m.name, "")
        if m.kind in ("use", "loyal"):
            if m.pid not in info.kind or m.kind == "use" and (m.pid in q.tapped or m.pid in q.sick) or m.kind == "loyal" and m.pid in q.used:
                return None
            if not fund(q, (), 0, m.big, must=m.untap, busy=(m.pid,), log=log):
                return None
            if m.kind == "use":
                q.tapped = q.tapped | {m.pid}
            else:
                q.used = q.used | {m.pid}
            q.tapped = q.tapped - set(m.untap)
            return q
        if m.kind == "search":
            if info.b.search is None or m.name not in self.lib - q.gone or self.fact(m.name)[3] >= info.b.power():
                return None
            cost = info.b.search[1]
            pips, g = tuple(_mask(p) for p in cost.pips), cost.generic
            if info.b.wild:
                pips, g = (), g + len(pips)
        else:
            if m.name in q.hand:
                q.hand = _less(q.hand, m.name)
            elif m.name in q.command:
                q.command = tuple(c for c in q.command if c != m.name)
            else:
                return None
            pips, g = self.cost(m.name, m.x, st)
            q.casts = (q.casts[0] + 1, q.casts[1] + ("Creature" not in self.fact(m.name)[2]))
        if not fund(q, pips, g, m.big, must=m.untap, log=log, creature=m.kind == "search"):
            return None
        if m.kind == "search":
            q.gone = q.gone | {m.name}
            return self._enter(q, m, m.name, "")
        if self.fact(m.name)[7] and m.pick:
            t = next((t for t in self.fact(m.name)[7] if t.mode == "spell" and t.finds(self.card(m.pick))), None)
            if t is None or m.pick not in self.lib - q.gone:
                return None
            q.gone = q.gone | {m.pick}
            if t.dest == "battlefield":
                return self._enter(q, m, m.pick, "")
            q.hand = tuple(sorted(q.hand + (m.pick,)))
            return q
        if m.pick and top_tutor(self.card(m.name)) is not None:
            if m.pick not in self.lib - q.gone:
                return None
            q.gone, q.top = q.gone | {m.pick}, m.pick
            return q
        if self.fact(m.name)[2] & {"Instant", "Sorcery"}:
            q.tapped = q.tapped - set(m.untap)
            return q
        if m.pick and not self.L.by_spent(self.card(m.name)):
            if m.pick not in q.hand:
                return None
            q.hand = _less(q.hand, m.pick)
        return self._enter(q, m, m.name, m.pick)

    def _enter(self, q: State, m: Move, name: str, imprint: str) -> State | None:
        got = q.info.enter(name, imprint)
        if got is None:
            return None
        q.info, new, tapped = got
        if tapped:
            q.tapped = q.tapped | {new}
        if q.info.b.haste:
            q.sick = frozenset()
        elif "creature" in q.info.kind[new]:
            q.sick = q.sick | {new}
        if q.info.all_haste:
            q.new = frozenset()
        elif "creature" in q.info.kind[new] and not _hasty(next(p for p in q.info.pos.bf if str(p.id) == new)):
            q.new = q.new | {new}
        if m.untap:
            q.tapped = q.tapped - set(m.untap)
            if any(u.haste for u in self.fact(name)[1]):
                q.sick, q.new = q.sick - set(m.untap), q.new - set(m.untap)
        return q

    # -- how far a state is from an engine
    def price(self, st: State, role: str) -> float:
        """Mana a card of this role costs us from here (9 when nothing finds it)."""
        p = st.info.b.power()
        k = ("price", role, st.hand, st.gone, p, st.command, st.top, self.later(st))
        if k not in self.memo:
            best, tutor = 9.0, False
            for n in set(st.hand) | set(st.command) | ({st.top} if st.top else set()):
                f = self.fact(n)
                if role in f[0]:
                    best = min(best, self.price_of(n, st))
                tutor = tutor or any(t.mode == "spell" for t in f[7])
            if ("having", role) not in self.memo:
                self.memo[("having", role)] = [(n, f[3], f[4]) for n in self.lib for f in (self.fact(n),) if role in f[0]]
            for n, mv, legend in self.memo[("having", role)]:
                if n not in st.gone:
                    if legend and p:
                        best = min(best, 5.0 if p > mv else 7.0)
                    if tutor:
                        best = min(best, mv + 2.0)
            self.memo[k] = best
        return self.memo[k]

    def far(self, st: State) -> float:
        info, b = st.info, st.info.b
        have = st.have(True)
        more = 0.0 if b.search is not None else \
            min([self.price_of(n, st) for n in st.command + st.hand if "search" in self.fact(n)[0]] or [9])
        usable = [s for s in info.bigs if not (s.creature and s.gid in st.sick)]
        parts, mana = 0, 3.0
        if not b.blinkers:
            parts, mana = parts + 1, mana + self.price(st, "blinker")
        if not b.untappers and not (b.haste and any(s.creature and s.net > 3 for s in info.bigs)):
            parts, mana = parts + 1, mana + min(self.price(st, "untapper"), self.price(st, "haste") if any(s.creature for s in info.bigs) else 9)
        if not any(s.net > 3 for s in usable):
            parts, mana = parts + 1, mana + self.price(st, "several")
        blink = 2.0 * parts + 0.4 * max(0.0, mana + more - have)
        parts, mana = 0, 0.0
        for _ in range(max(0, 2 - len([i for i in b.twiddlers if i not in st.sick]))):
            parts, mana = parts + 1, mana + self.price(st, "borrower" if b.twiddlers else "twiddler")
        if not b.crew and not any(s.creature and s.net > 0 and "legend" in info.kind[s.gid] for s in usable):
            parts, mana = parts + 1, mana + self.price(st, "several")
        pair = 2.0 * parts + 0.4 * max(0.0, mana + more - have)
        return min(blink, pair) + (0.8 if more else 0.0) - 0.04 * min(have, 20)

    def engine_ready(self, st: State) -> bool:
        """An engine is in play and the mana to start it may be there."""
        for _n, kind, t, who, _x in st.info.b.engines:
            if t is not None and t.id in st.sick:
                continue
            if kind == "twiddle":
                if not any(i in st.sick for i in who):
                    return True
            elif st.have() >= who[1].total:
                return True
        return False

    def run(self, max_states: int) -> tuple[Any, list] | None:
        heap: list = [(self.far(self.start), 0, self.start)]
        seen: set = set()
        halves: list = []
        dead: set = set()                   # states whose payments cannot be written down: nothing after them is possible either
        pushed = 0
        while heap and self.nodes < max_states:
            _f, _i, st = heapq.heappop(heap)
            k = st.key()
            if k in seen or dead and any(x in dead for x in _back(st)):
                continue
            seen.add(k)
            self.nodes += 1
            if self.proofs < MAX_PROOFS and self.engine_ready(st):
                line = _line(st)
                paid, wrote = self.write(line), self.wrote
                if paid is None and len(halves) < MAX_PROOFS and self.other(self.write, line) is not None:
                    halves.append(line)         # payable the other way: asked when nothing else wins
                elif paid is None:              # no board to prove: the kill's proofs are kept for lines that can be paid
                    self.wrote = wrote
                    after = _back(st)[:len(line) - self.wrote]
                    dead.add(after[-1])
                    seen.difference_update(x.key() for x in after)      # another way there may be payable
                    continue
                else:
                    self.proofs += 1
                    got = self.prove(line)
                    if got is not None:
                        return got, line
            if st.steps >= MAX_STEPS:
                continue
            for m in self.moves(st):
                q = self.play(st, m)
                if q is None or q.life < 4 or q.key() in seen or not self.kills(q):
                    continue
                q.log = m
                pushed += 1
                heapq.heappush(heap, (self.far(q) + 0.3 * q.steps, pushed, q))
        return next(((got, line) for line in halves if (got := self.other(self.prove, line)) is not None), None)

    # -- the turns ahead
    def ahead(self, turns: int, max_states: int, until: float = float("inf")) -> list | None:
        """The plays, a ``turn`` between two turns, that bring an engine soonest, with the kill proved in the last turn from
        the cards in hand and in reach now; None when the bound finds none. ``until``: the count of work (work.py) that ends it too."""
        heap: list = [(self.far(self.start), 0, self.start)]
        seen: set = set()
        pushed = 0
        best: tuple | None = None
        end = Move("turn", "")
        self.turns = turns
        self.start.hit = not getattr(self.pos, "precombat", False)
        while heap and self.nodes < max_states and work.NOW.spent < until:
            _f, _i, st = heapq.heappop(heap)
            k = st.key()
            if k in seen or best is not None and st.turn >= best[0]:
                continue
            seen.add(k)
            self.nodes += 1
            if (st.turn and st.steps or st.log is not None and any(m.kind == "attack" for m in _line(st))) and self.proofs < AHEAD_PROOFS and self.engine_ready(st):
                self.proofs += 1
                line = _line(st)
                if self.holds(line):
                    best = (st.turn, line)
                    continue
            moves = self.moves(st) if st.steps < MAX_STEPS else []
            for m in moves + ([end] if st.turn < turns else []):
                q = self.play(st, m)
                if q is None or q.life < 4 or q.key() in seen or best is not None and q.turn >= best[0] or not self.kills(q):
                    continue
                q.log = m
                pushed += 1
                heapq.heappush(heap, (self.far(q) + 0.3 * q.steps + TURN * q.turn, pushed, q))
        return best[1] if best is not None else None

    def raids(self) -> bool:
        """This turn's attack can untap what we have used: the permanent that does it is in play or may be cast, and a creature connects."""
        ours = [*self.start.hand, *self.start.command]
        return bool(getattr(self.pos, "precombat", False) and self.start.main and self.hitters(self.start)
                    and (self.start.info.hits or any(_HIT.search(self.text(n)) for n in ours)))

    def raid(self) -> list | None:
        """The plays that win after this turn's attack (Derevi, cast before combat, untaps a permanent for each creature that connects: game
        220026, turn 5), where ``ahead`` found no win this turn; None when there are none. The sources pay so that the most colours are left."""
        ch = Chain(raiding(self.pos), self.banned)
        line = ch.ahead(0, RAID_STATES)
        self.nodes += ch.nodes
        return line if line is not None and self.holds(line) else None

    def holds(self, line: list) -> bool:
        """These plays, over the turns they name, are possible from here and end in a proved kill."""
        k = max((i for i, m in enumerate(line) if m.kind in LATER), default=-1)
        ch = self.at(line[:k + 1]) if k >= 0 else self
        return ch is not None and ch.proved(line[k + 1:]) is not None

    def acts(self, line: list) -> list:
        """This turn's plays of a line as ``win_loops.LoopAct``s, each tap for mana its own; [] when they are not possible."""
        k = next((i for i, m in enumerate(line) if m.kind in LATER), len(line))
        got = self.write(line[:k]) or self.other(self.write, line[:k])
        if not k or got is None:
            return []
        logs, states = got
        self._colours(logs, states, Counter())
        sim = self.L.Sim(self.pos)
        sim.b = self.start.info.b
        return sim.acts if all(self._act(sim, m, log, a, z) for m, log, a, z in zip(line, logs, states, states[1:])) else []

    def at(self, line: list) -> "Chain | None":
        """The search as it stands at the start of a later turn, after these plays."""
        st = self.start
        for m in line:
            st = self.play(st, m)
            if st is None:
                return None
        p = st.info.pos.copy()
        p.bf = [replace(x, tapped=str(x.id) in st.tapped, summoning_sick=str(x.id) in st.sick | st.new) for x in p.bf]
        p._src = None
        lands = [n for n in p.graves if "Land" in self.fact(n)[2]] + [m.name for m in line if m.kind == "crack"]
        p.graves = tuple(lands[:st.yard])           # those a mana ability has not exiled on the way
        p.pool, p.items, p.hand, p.lib, p.used = Counter(), [], st.hand, self.lib - st.gone, st.used
        spells, noncreature = self.left(st)
        p.hate = replace(self.next_hate() if st.turn else p.hate, spells_left=spells if spells < 90 else 99, noncreature_left=noncreature if noncreature < 90 else 99)
        p.casts_now = st.casts[0] if st.turn else None if self.cast0 is None else self.cast0 + st.casts[0]
        p.lib_size, p.life, p.land_drop, p.main = self.pos.lib_size - len(st.gone), st.life, st.drop, True
        p.command = {n: c for n, c in self.pos.command.items() if n in st.command}
        ch = Chain(p)
        ch.draws = self.draws[st.turn:]
        return ch

    # -- the proof
    def other(self, do: Any, line: list) -> Any:
        """``write`` or ``prove`` with a creature's own mana on the {G} of its search. Which half pays it shows only later in the line, so a
        line not payable one way is tried the other (Selvala started by the other half, tr-r20 ia-fresh-04; a {B} it still owed,
        tests/test_relic_crew.py)."""
        self.start.green = True
        try:
            return do(line)
        finally:
            self.start.green = False

    def proved(self, line: list) -> Any:
        return self.prove(line) or self.other(self.prove, line)

    def write(self, line: list) -> tuple[list, list] | None:
        """The line's payments with every unit's colour settled by what it pays, or None when a play is not possible (``wrote``:
        how many plays before it are)."""
        st = self.start.copy()
        st.steps, st.pool = 0, [_old(u) for u in st.pool]
        logs, states = [], [st]
        self.wrote = 0
        for m in line:
            log: list = []
            st = self.play(st, m, log)
            if st is None:
                return None
            logs.append(log)
            states.append(st)
            self.wrote += 1
        return logs, states

    def prove(self, line: list) -> Any:
        L = self.L
        for damage in (True, False):
            got = self.write(line)
            if got is None:
                return None
            logs, states = got
            sim = L.Sim(self.pos, damage)
            sim.b = self.start.info.b
            end = sim.copy()
            end.b, end.hand, end.lib = states[-1].info.b, states[-1].hand, self.lib - states[-1].gone
            self._colours(logs, states, end.reserve(end.outlet()[1]))
            if not all(self._act(sim, m, log, a, z) for m, log, a, z in zip(line, logs, states, states[1:])):
                continue
            plan = L._run(sim)
            if plan is not None and not any(a.key in self.banned for a in plan.acts):
                return plan
        return None

    @staticmethod
    def _colours(logs: list, states: list, res: Counter) -> None:
        """What no payment asked a colour of: the mana left over takes what the kill wants first."""
        have = Counter(u.made[0] for u in states[-1].pool if u.made[0])
        for u in sorted(states[-1].pool, key=lambda u: int(u) & ECHO):
            if not u.made[0]:
                for c in sorted(_COLS[_open(u) & 63], key=lambda c: (have[c] - res[c], c != "G")):
                    if _settle(u, c):
                        break
                have[u.made[0]] += 1
        for log in logs:
            units = [u for t in log for u in (t.units if isinstance(t, Tap) else t)]
            for u in sorted(units, key=lambda u: int(u) & ECHO):
                if not u.made[0]:
                    _settle(u, _COLS[_open(u) & 63][0])

    def _act(self, sim: Any, m: Move, log: list, a: State, z: State) -> bool:
        """One move on the Sim: each tap an action of its own, then the play paid from the pool."""
        L = self.L
        if m.kind in ("guide", "food"):
            sig, c = sim.sig(), log[0][0].made[0]
            two = tuple(sorted(z.tapped - a.tapped)) if m.kind == "food" else ()
            sim.add(Counter({c: 1}))
            sim.hand, sim.tapped = z.hand, set(z.tapped)
            sim.record(L.LoopAct("food", m.pid, m.name, text="tap two untapped foods", colour=c, targets=two) if two else
                       # the card can be cast too: the engine asks which of the two is meant
                       L.LoopAct("tap", self.pos.ids[m.name], m.name, text="from your hand: add", colour=c, split={c: 1}), sig)
            return True
        if not all(_tap(L, sim, t) for t in log[:-1]):
            return False
        words = _spend(sim, [u.made[0] for u in log[-1]], m.kind == "search")
        if words is None:
            return False
        sig = sim.sig(words)
        names = a.info.b.names
        up = m.untap[0] if len(m.untap) == 1 else ""
        if m.kind in ("use", "loyal"):
            act = L.LoopAct("twiddle" if m.kind == "use" else "loyalty", m.pid, m.name, text=m.text, targets=m.untap,
                            untap_name=" and ".join(names[i] for i in m.untap))
        elif m.kind == "search":
            act = L.LoopAct("search", a.info.b.search[0], names[a.info.b.search[0]], words=words, text="search your library for a legendary",
                            picks=(m.name,), untap=up, untap_name=names.get(up, ""))
        elif m.kind == "crack":
            act = L.LoopAct("crack", m.pid, m.name, picks=(m.pick,))
        else:
            act = L.LoopAct(m.kind, "", m.name, words=words, picks=(m.pick,) if m.pick else (), x=m.x, untap=up, untap_name=names.get(up, ""))
        sim.b, sim.hand, sim.lib = z.info.b, z.hand, self.lib - z.gone
        sim.lib_size = self.pos.lib_size - len(z.gone)
        sim.command = {n: c for n, c in sim.command.items() if n in z.command}
        sim.tapped, sim.sick, sim.land_drop, sim.life = set(z.tapped), set(z.sick), z.drop, z.life
        sim.yard = z.yard
        if len(sim.items) > 1 and not sim.b.wild:
            sim.items = [sim.tot]
        sim.record(act, sig)
        return True


def raiding(pos: Any) -> Any:
    """The position for a line that goes through this turn's attack: which source pays is chosen for the colours it leaves (Info)."""
    q = pos.copy()
    q.raid = q.precombat = True
    return q


def _hasty(p: Any) -> bool:
    """It has haste; the word in its dash cost (Ragavan) gives none to one cast for its mana cost."""
    return p.has("haste") and not any(re.match(r"dash ", str(r).strip().lower()) for r in p.rules or [])


def _less(hand: tuple, name: str) -> tuple:
    k = hand.index(name)
    return hand[:k] + hand[k + 1:]


def _old(u: int) -> U:
    x = U(u)
    x.made = [_COLS[int(u)][0]]
    return x


def _line(st: State) -> list:
    out = []
    while st.up is not None:
        out.append(st.log)
        st = st.up
    return out[::-1]


def _back(st: State) -> list:
    """A state and those it came from, the start last."""
    out = []
    while st is not None:
        out.append(st)
        st = st.up
    return out


def _tap(L: Any, sim: Any, t: Tap) -> bool:
    s = t.src
    if s.big is None:
        c = t.units[0].made[0]
        one = next((o for o in sorted(s.ones, key=lambda o: (o.life, len(o.colours))) if c in o.colours), None)
        if one is None or s.grave and sim.yard < 1:
            return False
        sim.one(one, c)
        return True
    made = Counter(u.made[0] for u in t.units)
    line = dict(s.big.ways).get(next(iter(made), ""), "") if s.big.ways else s.big.line
    if not line or s.big.ways and len(made) > 1:
        return False
    if s.big.src.prompt and len(made) > 1 or s.big.free and s.big.src.extra and len(made) >= len(t.units):
        return False                            # one colour for all of it; Kinnan's mana is of a type the tap made
    words = _spend(sim, [u.made[0] for u in t.paid], s.creature)
    if words is None:
        return False
    sig = sim.sig(words)
    sim.tapped.add(s.gid)
    sim.life -= s.life
    held = Counter(u.made[0] for u in t.units if u & RES)
    sim.held = sim.held + held
    sim.add(made - held)
    sim.record(L.LoopAct("tap", s.big.id, s.big.name, words=words, text=L._wanted(line), split=dict(made),
                         colour=max(sorted(made), key=lambda c: made[c]) if made else ""), sig)
    return True


def _spend(sim: Any, words: list, creature: bool) -> list | None:
    """These colours leave the pool; under Agatha's Soul Cauldron a creature's ability takes the oldest mana instead."""
    if not words:
        return []
    if sim.b.wild and creature:
        return sim.pay(R.Cost((), len(words)), True)
    if Counter(words) - (sim.tot + sim.held if creature else sim.tot):
        return None
    for c in words:
        sim._drop(c, creature)
    return list(words)


# ---- the plan ----------------------------------------------------------------------------------------------------------

def find(pos: Any, banned: Iterable[tuple] = (), max_states: int | None = None, last: dict | None = None) -> Any:
    """A ``win_loops.LoopPlan`` through an untap chain, or None. ``last``: where the seat's last line is kept; what is left
    of it is tried first, so a line begun is not lost to the search's bound."""
    if not pos.main and not any(M.legend_search(pos.rules(p)) for p in pos.bf):
        return None
    ch = Chain(pos, banned)
    key = ("chain", pos.name)
    line = (last or {}).get(key)
    for k in range(len(line) + 1 if line else 0):
        rest = [_there(ch, m) for m in line[k:]]
        if any(m.key() in ch.banned for m in rest):
            continue
        got = ch.proved(rest)
        if got is not None:
            last[key] = rest
            return got
    if line:
        last.pop(key, None)
    got = ch.run(max_states if max_states is not None else MAX_STATES if pos.main else MAX_STATES_AWAY)
    if got is None:
        return None
    plan, line = got
    plan.nodes = ch.nodes
    if last is not None:
        last[key] = line
    return plan


def _there(ch: Chain, m: Move) -> Move:
    """A move of a line begun earlier, the permanents it planned (~name) now the real ones."""
    ids: dict = {}
    for i, n in ch.start.info.b.names.items():
        ids.setdefault("~" + n, i)
    return replace(m, untap=tuple(ids.get(i, i) for i in m.untap), pid=ids.get(m.pid, m.pid))


__all__ = ["find", "untaps", "top_tutor", "Untap", "Chain", "Move"]
