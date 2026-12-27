"""The Underworld Breach + Grinding Station loop, played out before it is promised.

Each turn of the loop an artifact enters (untapping Station), Station sacrifices one to mill us three, and Breach brings one
back for three other cards of the graveyard. It pays for itself exactly: three milled, three exiled. So what it needs beyond
that has to be counted, and the model never did: Thassa's Oracle is one milled card that is not fuel, a card kept for its {U}{U}
is another, and an artifact that makes blue has to be kept, tapped and brought back while the loop runs. tr-r10c seen-04 milled
itself to two cards with five colourless mana and no blue, Mox Opal and Arcane Signet exiled on the way; fresh-03 stood still
at 35 cards the moment the Oracle was milled, one card short of the next escape.

``step`` is the one policy: the proof (``chance``) plays it over sampled orders of the library, whose cards we know and whose
order we do not, and the executor (specialist._station_step) plays the same steps in the game. The last three cards are known
whatever their order, so from there ``_finish`` searches every sequence.

An opponent's Rhystic Study asks {1} for every spell, and a loop of twenty-six casts deals its owner twenty-six cards. With such
a tax in play (``Pos.tax``; never in goldfish) the policy looks after two things more: the third artifact that keeps Mox Opal
making mana is not spent on a tax, so each turn of the loop pays its own, and Brain Freeze, whose storm the loop itself has
raised, ends it in half the casts."""
from __future__ import annotations

import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Iterator

from .model import FREEZE, LED, ORACLE, STATION, AState, dear, parse, pay, replace

PETAL, OPAL, CHROME, RING, VAULT, SIGNET, STONE = ("Lotus Petal", "Mox Opal", "Chrome Mox", "Sol Ring", "Mana Vault",
                                                 "Arcane Signet", "Fellwar Stone")
# cost, colourless made, blue made when tapped (the Petal and the Diamond are cracked instead)
ARTS: dict[str, tuple[int, int, int]] = {LED: (0, 0, 0), PETAL: (0, 0, 0), OPAL: (0, 0, 1), CHROME: (0, 0, 0), RING: (1, 2, 0),
                                         VAULT: (1, 3, 0), SIGNET: (2, 0, 1), STONE: (2, 0, 0)}
CRACK = {PETAL: 1, LED: 3}
SUSTAIN = (LED, PETAL, OPAL, CHROME, RING, VAULT)            # free, or making more than its escape costs
TREASURE = "Treasure Token"
SAMPLES = 40
LEAST_DUG = 0.2             # ... after a dig to Breach or Station (AState.gone), whose loss leaves a hand and a library
LEAST = 0.5                 # the loop mills us: below an even chance it is not a win to start
Step = tuple[str, str]


@dataclass
class Pos:
    """The loop's position: ``fuel`` counts the graveyard's cards that are neither the Oracle nor one of ARTS."""
    size: int
    lib: frozenset[str]
    grave: frozenset[str]
    fuel: int
    hand: frozenset[str]
    spare: int                              # other cards in hand: the Diamond's discard is fuel
    field: dict[str, bool] = field(default_factory=dict)       # artifact -> untapped
    up: bool = True                         # Grinding Station untapped
    station: bool = True
    c: int = 0
    u: int = 0
    devotion: int = 0
    others: int = 0                         # further artifacts of ours (Mox Opal's metalcraft)
    stone_blue: bool = True                 # an opponent's land makes blue (Fellwar Stone)
    gone: int = 0                           # cards a dig exiled from the library, on average: which ones is not known
    gem: bool = False                       # Chrome Mox in play makes blue: once, for it comes back without its imprint
    tax: int = 0                            # an opponent draws unless we pay this for each spell; the fields below count only then
    storm: int = 0                          # spells cast this turn
    tre: int = 0                            # Treasures: artifacts for Mox Opal, cracked for the finish alone

    def key(self) -> tuple:
        if self.tax:
            return (self.size, self.lib, self.grave, min(self.fuel, 12), self.hand, min(self.spare, 7), tuple(sorted(self.field.items())),
                    self.up, self.station, min(self.c, 9), min(self.u, 9), self.devotion, self.others, self.stone_blue, self.gone, self.gem,
                    self.tax, self.storm, self.tre)
        return (self.size, self.lib, self.grave, min(self.fuel, 12), self.hand, min(self.spare, 7), tuple(sorted(self.field.items())),
                self.up, self.station, min(self.c, 6), min(self.u, 2), self.devotion, self.others, self.stone_blue, self.gone, self.gem)

    def copy(self) -> "Pos":
        return Pos(self.size, self.lib, self.grave, self.fuel, self.hand, self.spare, dict(self.field), self.up, self.station,
                   self.c, self.u, self.devotion, self.others, self.stone_blue, self.gone, self.gem, self.tax, self.storm, self.tre)


def from_state(s: AState, running: bool = False, up: bool = True, tax: int = 0) -> Pos | None:
    """The loop's position, or None when Breach, Station, an artifact or the Oracle is out of its reach. A loop under way may
    have sacrificed Station itself, and milled the last card."""
    if not s.breach or not s.main or s.deck or not running and (STATION not in s.battlefield or s.library_size <= 0) \
            or s.noncreature_left < 40 or s.noncreature_mv_cap < 99 or dear(s) or s.artifact_lock:
        return None
    lib = s.library | set(s.top) | s.maybe
    if not (ORACLE in s.hand or ORACLE in s.graveyard or ORACLE in lib):
        return None
    if not running and not any(a in s.battlefield or a in s.hand or a in s.graveyard for a in ARTS if not (s.slow and ARTS[a][0])):
        return None
    own = replace(s, sources=tuple(x for x in s.sources if x.name not in ARTS and not (tax and x.name == TREASURE)))
    u = next((n for n in ((6, 5, 4, 3, 2, 1) if tax else (2, 1)) if pay(own, parse("{U}" * n)) is not None), 0)
    c = next((n for n in range(8, 0, -1) if pay(own, parse("{%d}" % n + "{U}" * u)) is not None), 0)
    ready = {x.name for x in s.sources}
    gem = CHROME in s.battlefield and any(x.name == CHROME and "U" in x.colours for x in s.sources)
    # where our artifacts enter tapped (Spider-Woman) the free ones still untap Station, and Thassa's Oracle is paid for by our lands and a
    # Chrome Mox that is ready (tr-r23 gf-fresh-01 s2 row 80: Tundra and the Mox were the {U}{U}, and the win waited a turn)
    if s.slow and (tax or u + gem < 2):
        return None
    arts = frozenset(a for a in ARTS if not (s.slow and ARTS[a][0]))
    known = arts | {ORACLE} | ({FREEZE} if tax else set())
    return Pos(size=s.library_size, lib=frozenset(lib & known), grave=frozenset(s.graveyard & known),
               fuel=len(s.graveyard - known), hand=frozenset(set(s.hand) & known),
               spare=sum(1 for h in s.hand if h not in known),
               station=STATION in s.battlefield, up=up and STATION in s.battlefield,
               field={a: a in CRACK or a in ready for a in arts if a in s.battlefield}, c=c, u=u, devotion=s.devotion,
               others=max(0, s.artifacts - 1 - sum(1 for a in ARTS if a in s.battlefield)),
               stone_blue="U" in s.opp_colours, gone=s.gone, gem=gem, tax=tax, storm=s.storm if tax else 0,
               tre=sum(1 for x in s.sources if x.name == TREASURE) if tax else 0)


# -- the steps ---------------------------------------------------------------------------------------------------------------
def _blue_short(p: Pos) -> bool:
    return p.u + p.tre + sum(CRACK[a] for a in CRACK if a in p.field) < 2


def _makes_blue(p: Pos, a: str) -> bool:
    return a == SIGNET or a == STONE and p.stone_blue or a == OPAL and _metal(p, a) or a == CHROME and p.gem


def _metal(p: Pos, a: str = "") -> bool:
    return p.station + p.others + len(set(p.field) | ({a} if a else set())) >= 3


WORTH_SHORT = {LED: 9, PETAL: 7, SIGNET: 6, STONE: 5, RING: 5, VAULT: 4, CHROME: 2}       # while the Oracle's blue is missing
WORTH = {PETAL: 4, CHROME: 5, OPAL: 5, LED: 3, RING: 4, VAULT: 3, SIGNET: 0, STONE: 0}


def _worth(p: Pos, a: str) -> int:
    """How much the loop still wants a card of the graveyard: the ones worth least are exiled first."""
    if a == ORACLE:
        return 99
    if a == FREEZE:
        return 50
    if p.u < 2 and _blue_short(p):
        if a == OPAL:
            return 6 if _metal(p, a) else 3
        return WORTH_SHORT[a] if a != STONE or p.stone_blue else 0
    return WORTH[a]


def exiled(p: Pos, a: str) -> tuple[int, list[str]] | None:
    """What escaping `a` exiles: ordinary cards first, then the artifacts worth least; None when three are not there."""
    if p.fuel >= 3:
        return 3, []                    # ordinary cards alone: asked in nine cases of ten, and no order is needed
    rest = sorted((x for x in p.grave if x not in (ORACLE, a)), key=lambda x: (_worth(p, x), x))
    n = p.fuel
    return (n, rest[:3 - n]) if n + len(rest) >= 3 else None


def _loops_left(p: Pos) -> int:
    """Casts still to come before the library is gone, the last one Brain Freeze's where we have it."""
    if FREEZE not in p.grave | p.hand | p.lib:
        return p.size // 3
    return next(n for n in range(p.size + 1) if p.size - 3 * n <= 3 * (p.storm + n + 1))


def casts_left(p: Pos) -> int:
    """The spells the loop still casts, Thassa's Oracle left out: one for every three cards, unless Brain Freeze ends it (`tax`)."""
    return _loops_left(p) if p.tax else p.size // 3


def pays(p: Pos) -> bool:
    """A spell is cast: its tax is paid when the floating mana covers it and the finish keeps its own, out of what the rest of the
    loop still makes. The engine pays {1} with blue before colourless."""
    if not 0 < p.tax <= p.u + p.c:
        return False
    q = _taxed(p)
    n = _loops_left(p)
    makes = n * (1 if any(_makes_blue(q, a) for a in (OPAL, SIGNET, STONE) if a in q.field or a in q.grave or a in q.hand) else 0)
    frozen = 1 if FREEZE in p.grave | p.hand | p.lib else 0
    return q.u + q.tre + makes >= 2 + frozen and q.u + q.c + q.tre + makes >= 2 + 2 * frozen


def _taxed(p: Pos) -> Pos:
    q = p.copy()
    blue = min(q.u, q.tax)
    q.u -= blue
    q.c -= q.tax - blue
    return q


def _freezes(p: Pos) -> Step | None:
    """Brain Freeze now, once or several times running, mills all that is left and leaves Thassa's Oracle its {U}{U}."""
    if FREEZE not in p.grave | p.hand or FREEZE in p.grave and p.fuel + len(p.grave - {ORACLE, FREEZE}) < 3:
        return None
    n, size, storm = 0, p.size, p.storm
    while size > p.devotion + 2 or ORACLE in p.lib and size > 0:
        n, size, storm = n + 1, size - 3 * (storm + 1), storm + 1
    if not n:
        return None
    cracks = [a for a in CRACK if a in p.field and not (a == LED and FREEZE in p.hand)]
    u, c = p.u + p.tre, p.c
    for a in (None, *cracks):
        u += CRACK[a] if a else 0
        if u >= n + 2 and u + c >= 2 * n + 2:
            return ("freeze", FREEZE) if a is None else ("crack", a)
    return None


def _froze(p: Pos, milled: frozenset[str] | set[str], n: int) -> Pos:
    """Brain Freeze and its copies resolved: ``n`` cards milled; from the graveyard it returns there."""
    q = p.copy()
    if FREEZE in q.hand:
        q.hand = q.hand - {FREEZE}
    else:
        k, rest = exiled(p, FREEZE) or (0, [])
        q.fuel -= k
        q.grave = q.grave - set(rest)
    for generic in (False, True):
        if generic and q.c:
            q.c -= 1
        elif q.u:
            q.u -= 1
        else:
            q.tre, q.others = q.tre - 1, q.others - 1
    q.storm += 1
    q.size -= n
    q.lib = q.lib - milled
    q.grave = q.grave | milled | {FREEZE}
    q.fuel += n - len(milled)
    return _taxed(q) if pays(q) else q


def _mill(p: Pos, a: str, milled: frozenset[str] | set[str], n: int) -> Pos:
    q = p.copy()
    if a == STATION:
        q.station, q.up = False, False
        q.fuel += 1
    else:
        del q.field[a]
        q.grave = q.grave | {a}
        q.up = False
        q.gem = q.gem and a != CHROME
    q.size -= n
    q.lib = q.lib - milled
    q.grave = q.grave | milled
    q.fuel += n - len(milled)
    return q


def _enter(p: Pos, a: str) -> Pos:
    q = p.copy()
    q.c -= ARTS[a][0]
    if a in q.hand:
        q.hand = q.hand - {a}
    else:
        n, rest = exiled(p, a) or (0, [])
        q.fuel -= n
        q.grave = q.grave - {a} - set(rest)
    q.field[a] = True
    q.up = q.station
    if q.tax:
        q.storm += 1
        return _taxed(q) if pays(q) else q
    return q


def _use(p: Pos, a: str) -> Pos:
    """`a` tapped for its mana, or cracked."""
    q = p.copy()
    if a in CRACK:
        del q.field[a]
        q.grave = q.grave | {a}
        q.u += CRACK[a]
        if a == LED:
            q.fuel += q.spare
            q.grave, q.hand, q.spare = q.grave | q.hand, frozenset(), 0
        return q
    q.field[a] = False
    q.c += ARTS[a][1]
    q.u += 1 if _makes_blue(p, a) else 0
    q.gem = q.gem and a != CHROME
    return q


def _mana_after(p: Pos, a: str) -> int:
    """The colourless mana once `a` is in play and everything is tapped."""
    return p.c - ARTS[a][0] + ARTS[a][1] + sum(ARTS[x][1] for x, ready in p.field.items() if ready and x != a)


def _enters(p: Pos) -> list[tuple[str, str]]:
    return [("cast", a) for a in ARTS if a in p.hand and ARTS[a][0] <= p.c] + \
        [("escape", a) for a in ARTS if a in p.grave and ARTS[a][0] <= p.c and exiled(p, a) is not None]


def _oracle_wins(p: Pos) -> bool:
    return p.u + p.tre >= 2 and p.size <= p.devotion + 2 and (
        ORACLE in p.hand or ORACLE in p.grave and p.fuel + len(p.grave - {ORACLE}) >= 3)


def _taps(p: Pos) -> list[str]:
    return [a for a, up in p.field.items() if up and a not in CRACK and (ARTS[a][1] or _makes_blue(p, a))]


def _finish(p: Pos, depth: int = 12, seen: dict | None = None) -> list[Step] | None:
    """With three cards or fewer left every mill takes them all: the shortest search for a sequence that wins from here."""
    if _oracle_wins(p):
        return [("oracle", ORACLE)]
    seen = {} if seen is None else seen
    k = p.key()
    if depth <= 0 or seen.get(k, -1) >= depth or len(seen) > 3000:
        return None
    seen[k] = depth
    for a in _taps(p):
        rest = _finish(_use(p, a), depth - 1, seen)
        return None if rest is None else [("tap", a), *rest]
    nxt: list[tuple[Step, Pos]] = [(("crack", a), _use(p, a)) for a in CRACK if a in p.field and p.u < 2]
    if p.up and p.size:
        nxt += [(("mill", a), _mill(p, a, p.lib, p.size)) for a in (STATION, *sorted(p.field, key=lambda a: (a in CRACK, a)))]
    nxt += [((how, a), _enter(p, a)) for how, a in _enters(p)]
    for st, q in nxt:
        rest = _finish(q, depth - 1, seen)
        if rest is not None:
            return [st, *rest]
    return None


def keep_worth(p: Pos) -> dict[str, int]:
    """What each card of the graveyard is worth to the loop: an escape's exile prompt takes the least first."""
    return {a: _worth(p, a) for a in p.grave}


def _goes_on(p: Pos) -> bool:
    """After the worst mill (the Oracle in it) something can still be brought back."""
    return any(a in p.hand and ARTS[a][0] <= p.c for a in ARTS) or \
        any(a in p.grave and ARTS[a][0] <= p.c and exiled(p, a) is not None for a in ARTS)


def step(p: Pos) -> Step | None:
    """The loop's next step, or None when it cannot go on."""
    return _step_at(p.key())


def _pos(key: tuple) -> Pos:
    size, lib, grave, fuel, hand, spare, fld, up, station, c, u, dev, others, blue, gone, gem, *taxed = key
    return Pos(size, lib, grave, fuel, hand, spare, dict(fld), up, station, c, u, dev, others, blue, gone, gem, *taxed)


@lru_cache(maxsize=65536)
def _step_at(key: tuple) -> Step | None:
    p = _pos(key)
    if _oracle_wins(p):
        return "oracle", ORACLE
    if p.tax and not _taps(p):
        frozen = _freezes(p)
        if frozen:
            return frozen
    if p.size <= 3:
        line = _finished(p)
        if line:
            return line[0]
        if p.size == 0:
            return None
    taps = _taps(p)
    if taps:
        return "tap", taps[0]
    short = _blue_short(p)
    if p.up and p.field:
        # Petal and Diamond stay in play for their blue while another artifact can go instead and the loop still goes on
        order = sorted(p.field, key=lambda a: CRACK[a] if a in CRACK and _blue_short(_without(p, a)) else 0)
        worst = frozenset({ORACLE}) if ORACLE in p.lib else frozenset()
        for a in order:
            if _goes_on(_mill(p, a, worst, 3)):
                return "mill", a
        return "mill", order[0]

    def value(how: str, a: str) -> tuple:
        v = 5 if how == "cast" else 0
        if p.u < 2:
            banks = a in CRACK and short and (any(x not in CRACK for x in p.field))
            v += 12 if _makes_blue(p, a) else 11 if banks else 8 if a in (RING, VAULT) and p.c < 6 else 6 if a in CRACK else 4
        else:
            v += {RING: 8 if p.c < 3 else 5, CHROME: 7, OPAL: 6, PETAL: 6, LED: 5, VAULT: 4}.get(a, 0)
        lost: list[str] = []
        if how == "escape":
            lost = (exiled(p, a) or (0, []))[1]
            v -= sum(max(0, _worth(p, x) - 3) for x in lost)
        if p.tax:                           # what this artifact pays towards the taxes to come, beyond its own cost
            v += 3 * min(1, ARTS[a][1] + (1 if _makes_blue(p, a) else 0) - ARTS[a][0])
        c = _mana_after(p, a)
        if c // 2 < p.size // 3 and not any(
                ARTS[x][0] <= c and x not in lost and (x == a or x in p.field or x in p.grave or x in p.hand) for x in SUSTAIN):
            v -= 30                         # nothing that pays for itself is left, and the mana would run out on the way
        return v, a
    can = _enters(p)
    if len(can) < 2:
        return can[0] if can else None
    return max(can, key=lambda t: value(*t))


def _without(p: Pos, a: str) -> Pos:
    q = p.copy()
    del q.field[a]
    return q


@lru_cache(maxsize=4096)
def _finished_at(key: tuple) -> tuple[Step, ...] | None:
    line = _finish(_pos(key))
    return tuple(line) if line else None


def _finished(p: Pos) -> tuple[Step, ...] | None:
    return _finished_at(p.key())


def under_tax(s: AState, up: bool, tax: int) -> Pos | None:
    """The position the executor plays from. An opponent's tax is minded only where that costs the win nothing."""
    p = from_state(s, running=True, up=up)
    if p is None or not tax:
        return p
    q = from_state(s, running=True, up=up, tax=tax)
    return q if q is not None and _chance(q.key(), ()) >= _chance(p.key(), ()) else p


def pay_tax(s: AState, card: str, n: int) -> bool:
    """Our `card` is on the stack and its tax asks {n}: whether paying it from the pool leaves the win as likely."""
    p = from_state(s, running=True, up=STATION in s.battlefield, tax=n)
    if p is None or p.u + p.c < n:
        return False
    if card == ORACLE:
        return True
    if card in ARTS:
        p.field[card] = True
        p.up = p.station
    elif card == FREEZE:
        if p.size > 3 * p.storm:
            return False
        p.size, p.fuel, p.lib, p.grave = 0, p.fuel + p.size - len(p.lib), frozenset(), p.grave | p.lib | {FREEZE}
    q = _taxed(p)
    return pays(p) and _chance(q.key(), ()) >= _chance(p.key(), ())


# -- the proof ---------------------------------------------------------------------------------------------------------------
def play(p: Pos, order: dict[str, int]) -> bool:
    """The policy played with the library's cards at the places `order` gives (0: the top)."""
    top = 0
    for _ in range(400):
        st = step(p)
        if st is None:
            return False
        how, a = st
        if how == "oracle":
            return True
        if how == "mill":
            n = min(3, p.size)
            milled = {x for x in p.lib if top <= order[x] < top + n}
            p = _mill(p, a, milled, n)
            top += n
        elif how == "freeze":
            n = min(3 * (p.storm + 1), p.size)
            p = _froze(p, {x for x in p.lib if top <= order[x] < top + n}, n)
            top += n
        elif how in ("tap", "crack"):
            p = _use(p, a)
        else:
            p = _enter(p, a)
    return False


def _order(names: list[str], lo: int, size: int, seed: int) -> tuple[int, dict[str, int]]:
    """One order of the library: a different place below ``lo`` for each name, by a counted sequence, so a position is always
    judged by the same orders."""
    used: set[int] = set()
    out = {}
    for x in names:
        while True:
            seed = (seed * 1103515245 + 12345) % 2 ** 31
            i = lo + (seed >> 8) % (size - lo)
            if i not in used:
                break
        used.add(i)
        out[x] = i
    return seed, out


@lru_cache(maxsize=2048)
def _chance_dug(key: tuple) -> float:
    """The same after a dig (Tainted Pact to Underworld Breach): the card it went to lay at any depth alike, and what lay above
    it is exiled, the Oracle and the blue mana among it as likely as not."""
    p = _pos(key)
    names, total, won, seed = sorted(p.lib), p.size + p.gone, 0, p.size * 1009 + len(p.lib)
    for i in range(SAMPLES):
        cut = int((i + 0.5) / SAMPLES * total)
        seed, order = _order(names, 0, total, seed)
        left = {x: at - cut for x, at in order.items() if at >= cut}
        q = p.copy()
        q.size, q.lib, q.gone = total - cut, frozenset(left), 0
        won += play(q, left)
    return won / SAMPLES


@lru_cache(maxsize=2048)
def _chance(key: tuple, first: tuple[str, ...], few: int = 0) -> float:
    """``few``: that many orders, all won, and the ends below with them, are enough (one hand of many dealt out)."""
    size, lib = key[0], key[1]
    names = sorted(lib - set(first))
    seed = size * 1009 + len(names)
    known = {x: i for i, x in enumerate(first)}
    lo = len(first)
    if size < len(names) + lo:
        return 0.0
    won, played = 0, SAMPLES
    for i in range(SAMPLES):
        seed, order = _order(names, lo, size, seed)
        won += play(_pos(key), {**known, **order})
        if i == 19 and won < 6:
            return won / 20
        if won == i + 1 == few:
            played = few
            break
    p = won / played
    # the orders a sample seldom shows: the Oracle on top or at the bottom, the rest at the other end
    ends = [{**known, **{x: lo + i for i, x in enumerate(o)}} for o in ([ORACLE, *names], names)] if ORACLE in names else []
    ends += [{x: size - 1 - i if x != ORACLE else lo for i, x in enumerate(names)} | known]
    return p if p < 1 or all(play(_pos(key), {x: o[x] for x in {*names, *first}}) for o in ends) else 0.99


class _Few(threading.local):
    orders = 0


FEW = _Few()


@contextmanager
def glance() -> Iterator[None]:
    """A win is only weighed here, not started: next turn's, that of a card we might find, of one hand of the many Ad Nauseam may
    deal. Ten orders and the worst ones are enough where the loop wins them all (754 of the 755 positions one choice asked for,
    twenty seconds: tr-r15 ia-fresh-05 row 148); one that loses any is played in full. The win we start is always proved in full."""
    was, FEW.orders = FEW.orders, 10
    try:
        yield
    finally:
        FEW.orders = was


def chance(s: AState) -> float:
    """The chance that the loop, started now, wins this turn."""
    p = from_state(s)
    if p is None:
        return 0.0
    if p.gone:
        return _chance_dug(p.key())            # seldom certain: ten orders read 0.7 where forty read 0.45
    ours = {*p.field, *p.hand, *p.grave}
    held = p.u + sum(CRACK[a] for a in CRACK if a in ours) + 2 * (OPAL in ours) + \
        sum(1 for x in s.sources if x.name in ARTS and x.name not in CRACK and "U" in x.colours)
    first = tuple(t if t in p.lib else f"?{i}" for i, t in enumerate(s.top))
    # without the Oracle's {U}{U} in reach already it has to be milled, and may lie at the very bottom: likely, never certain
    return min(_chance(p.key(), first, FEW.orders), 1.0 if held >= 2 else 0.995)


__all__ = ["ARTS", "LEAST", "LEAST_DUG", "Pos", "chance", "exiled", "from_state", "glance", "keep_worth", "pay_tax", "play", "step", "under_tax"]
