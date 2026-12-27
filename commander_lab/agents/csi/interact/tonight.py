"""The clock on the turn that is under way: what its player can still win with now, from the mana that is left.

The clock (clock.py) counts to a seat's next turn, with every source untapped. While the seat's own turn runs that says too little of
a spell on the stack: one that wins now and one that changes nothing read the same when the next turn would win as well. Here the
mana is what is still untapped or floating, a turn is one less (a win now is -1, one that waits for the next turn 0), and an endless
engine wins only through an outlet: an ability that uses its mana, or a spell that takes it or finds a card.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Any

from .clock import Clock, Fetched, Piece, Seat, _card, _line, mana, produced, read_seat, stilled, uses_again
from .lines import lines
from ..resources import _produced

PIP = re.compile(r"\{[WUBRG][^}]*\}")
LENT = "lent"                   # a card whose abilities a creature that is there gets as this resolves (resolve.lends)
SICK = 1.0                      # a creature that arrives now taps on the next turn


@dataclass(frozen=True)
class Tonight:
    """What the seat can still use this turn: the ids of the permanents that can tap, and the mana in its pool."""
    up: frozenset[str]
    pool: int = 0
    coloured: int = 0               # of that pool
    tints: frozenset[str] = frozenset()      # its colours
    still: bool = False             # no ability of the seat waits on the stack: nothing untaps, and no mana comes but from what is up


def tonight_of(opp: Any, seat: Seat, raw: dict[str, Any] | None = None) -> Tonight:
    """``raw``: the player's row on the board as the request shows it (the view leaves the pool out)."""
    haste = _haste(seat)
    up = frozenset(str(p.id) for p in opp.battlefield if not p.tapped and (haste or not (p.is_creature and p.summoning_sick)))
    pool = {k: int(n or 0) for k, n in ((raw or {}).get("mana_pool") or {}).items()}
    return Tonight(up, sum(pool.values()), sum(n for k, n in pool.items() if k in "WUBRG"), frozenset(k for k, n in pool.items() if n and k in "WUBRG"),
                   bool((raw or {}).get("still")))


def still(raw: dict[str, Any], view: Any) -> dict[str, Any]:
    """The player's row on the board, with whether an ability of theirs waits on the stack."""
    return {**raw, "still": not any(it.get("ability_text") and (it.get("controller") or it.get("owner")) == raw.get("name") for it in view.stack or [])}


def _haste(seat: Seat) -> bool:
    return any("abilities at once" in p.card.jobs for p in seat.pieces)


def _ready(p: Any, seat: Seat, now: Tonight) -> bool:
    return p.id in now.up or p.id == LENT or p.id.startswith("stack:") and (not p.creature or _haste(seat))


def mana_left(seat: Seat, now: Tonight) -> float:
    """What the seat can still make: each source that is untapped, and what a permanent that can still be used untaps."""
    each = produced(seat, True)
    total = float(now.pool) + sum(n for n, p in each if _ready(p, seat, now))
    return total + sum(max(0.0, uses_again(u, each)) for u in seat.pieces if u.card.again is not None and _ready(u, seat, now))


WUBRG = frozenset("WUBRG")


def colours_left(seat: Seat, catalogue: Any, now: Tonight) -> frozenset[str]:
    """The colours that what is left can make this turn; all five where a source does not say (creatures that tap for mana). While one that untaps
    others can be used, a tapped source counts too."""
    def card(p: Any) -> dict:
        return (catalogue.get(p.name) if catalogue is not None else None) or {}
    out = set(now.tints)
    ready = [p for p in seat.pieces if _ready(p, seat, now)]
    kinds = {k for p in ready if p.card.again is not None for k in p.card.again[2]}
    turned = [p for p in seat.pieces if p not in ready and any(getattr(p, k, True) for k in kinds)]
    for p in ready + turned:
        if {"creatures make mana", "creatures untap a land"} & set(p.card.jobs):
            return WUBRG
        if not p.card.output or p.card.grey:
            continue
        rules = [str(r) for r in card(p).get("rules") or ()]
        if any("each color among permanents you control" in r for r in rules):
            out |= {c for q in seat.pieces for c in re.findall(r"[WUBRG]", str(card(q).get("mana_cost") or ""))}
        else:
            out |= _produced(rules) or WUBRG
    return frozenset(out)


INTO_PLAY = re.compile(r"creature card[^.]*onto the battlefield")
ITSELF = re.compile(r"untaps itself for (\d+)")


def turning(seat: Seat, catalogue: Any, now: Tonight, steps: frozenset[str] = frozenset()) -> bool:
    """An endless engine that runs on abilities alone and can take its next step: its piece is untapped, the mana that is left pays to untap it, or
    that is paid already and on the stack (``steps``: whose abilities are; F-058, tr-r23 ia-seen-14 Sisay rows 54 to 61: Nyxbloom Ancient came beside
    the tapped Grim Monolith with two lands open, and Silence waited until Thrasios was there to dig for an answer to it)."""
    for ln in lines(catalogue):
        if ln.outcome != "win" and _in_play(seat, ln):
            for p in seat.pieces:
                cost = next((int(m.group(1)) for j in p.card.jobs if (m := ITSELF.match(j))), None)
                if cost is not None and any(s.fits(p.name, p.card) for s in ln.slots) and (p.id in now.up or p.name in steps or mana_left(seat, now) >= cost):
                    return True
    return False


RUNS_ON = ("blink", "untaps on entering", "untaps itself")      # the jobs by which an endless engine goes on although its pieces are tapped


def stands_still(seat: Seat, catalogue: Any, now: Tonight, step: frozenset[str]) -> bool:
    """An endless engine in play that runs on tapping alone has all its pieces tapped, and what the ability on the stack untaps (``step``) is one of
    them: without it nothing goes on (Ioreth of the Healing House and Marvin, Murderous Mimic untap each other)."""
    for ln in lines(catalogue):
        if ln.outcome != "win" and _in_play(seat, ln):
            its = [p for p in seat.pieces if any(s.fits(p.name, p.card) for s in ln.slots)]
            if step & {p.id for p in its} and not any(_ready(p, seat, now) or j.startswith(RUNS_ON) for p in its for j in p.card.jobs or ("",)):
                return True
    return False


def quiet_outlet(seat: Seat, catalogue: Any, now: Tonight) -> bool:
    """An outlet that wins although its player casts nothing more (Silence): a search that puts what it finds into play, or a look that
    puts creatures into play which may attack at once. Cards that are only drawn have to be cast."""
    def quiet(p: Any) -> bool:
        rules = ((catalogue.get(p.name) if catalogue is not None else None) or {}).get("rules") or ()
        return p.card.fetch is not None or _haste(seat) and any(INTO_PLAY.search(str(r)) for r in rules)
    return outlet(replace(seat, pieces=[p if quiet(p) else replace(p, card=replace(p.card, dig=None)) for p in seat.pieces], command=[]), catalogue, now)


def outlet(seat: Seat, catalogue: Any, now: Tonight, locked: Any = frozenset()) -> bool:
    """An ability that turns endless mana into the win, on the table or on a commander that can still be cast this turn. Mana without
    colour does not pay for the colours in its cost."""
    seat = stilled(seat, locked)
    grey = all(_grey(seat, ln) for ln in lines(catalogue) if ln.outcome != "win" and _in_play(seat, ln))
    own = now.coloured + sum(1 for _n, p in produced(seat) if not p.card.grey and _ready(p, seat, now))
    for p in [*seat.pieces, *seat.command]:
        uses = [p.card.fetch.colours] if p.card.fetch and not p.card.fetch.once_a_turn else []
        uses += [p.card.dig_colours] if p.card.dig else []
        cast = 0 if p in seat.pieces else len(PIP.findall(str(((catalogue.get(p.name) if catalogue is not None else None) or {}).get("mana_cost") or "")))
        if any(not grey or not c and cast <= own for c in uses):
            return True
    return False


def _in_play(seat: Seat, ln: Any) -> bool:
    used: set[str] = set()
    for s in ln.slots:
        p = next((p for p in seat.pieces if p.id not in used and s.fits(p.name, p.card)), None)
        if p is None:
            return False
        used.add(p.id)
    return True


def _grey(seat: Seat, ln: Any) -> bool:
    """Its endless mana has no colour: a slot of it has only sources without one (Bloom Tender beside Gaea's Cradle makes all five)."""
    return any(got and all(got) for got in ([p.card.grey for p in seat.pieces if s.fits(p.name, p.card)] for s in ln.slots))


def endless(seat: Seat, catalogue: Any, locked: Any = frozenset()) -> bool:
    return any(ln.outcome != "win" and _in_play(seat, ln) and (r := _line(seat, ln, 1.0, catalogue, locked)) is not None and r[0] < 0
               for ln in lines(catalogue))


def feeds(seat: Seat, miss: tuple[str, ...], left: float, catalogue: Any) -> float:
    """The mana that a piece brings which a search in play finds first, where abilities can be used at once: it untaps the sources for the next search
    (Ioreth of the Healing House beside Shang-Chi: tr-r24 ia-fresh-22 BlueFarm row 138)."""
    price = min((p.card.fetch.mana for p in seat.pieces if p.card.fetch is not None and not p.card.fetch.once_a_turn), default=None)
    if price is None or left < price:
        return 0.0
    each, more = produced(seat, True), 0.0
    for name in miss:
        c = _card(name, catalogue)
        if isinstance(name, Fetched) and c.again is not None:
            more = max(more, uses_again(Piece("found", str(name), c, 0, 0, False, False, False, False), each))
    return more


def read_tonight(seat: Seat, catalogue: Any, now: Tonight, locked: Any = frozenset(), out: bool = True, slow: int = 0) -> Clock:
    """The seat's clock while its own turn runs. ``out``: an endless engine has its outlet. ``slow``: the cards of the hand that
    come after this turn."""
    seat = stilled(seat, locked)
    m, left, haste, cast = mana(seat), mana_left(seat, now), _haste(seat), seat.cast
    seat = replace(seat, cast=0)                            # what is cast tonight counts tonight
    tints = colours_left(seat, catalogue, now)
    # a search whose cost asks for a colour that nothing left makes does not start this turn: Bloom Tender made four, Sisay asks for five, and Force of
    # Will took Thassa's Oracle to stop a win that was not there (tr-r21 ia-seen-16 BlueFarm, played on: branch-v13-f147b row 192)
    short = [p.name for p in seat.pieces if p.card.fetch is not None and not p.card.fetch.colours <= tints]
    today, best, total = replace(seat, hand=seat.hand - slow, cast=cast, found=tuple(f for f in seat.found if not f[0].by or f[0].by in now.up or f[0].by.startswith("stack:"))), None, 0.0
    for ln in lines(catalogue):
        r = _line(seat, ln, m, catalogue, locked)
        if r is None:
            continue
        t, miss, how = r
        # an engine whose pieces are tapped, with no mana left to untap one, does not start this turn, nor with a creature that has just come (F-068, tr-r24
        # ia-seen-09 BlueFarm row 237: Derevi and Emiel tapped, Selvala new, and Green Sun's Zenith was read as the end of a win of this turn)
        # One that plays free artifacts out of the graveyard needs none of that (Underworld Breach and Grinding Station: test_rescue)
        dry = now.still and left <= 0 and not haste and ln.outcome != "win" and not ln.from_graveyard
        if t < 0:
            t = t if ln.outcome == "win" or out and not dry else 0.0
        elif not dry:
            q = _line(today, ln, max(1.0, left), catalogue, locked, left >= 1)
            if haste and q is not None and q[1] and (more := feeds(seat, q[1], left, catalogue)) > 0:
                q = _line(today, ln, left + more, catalogue, locked, True)
            late = 0.0 if haste else SICK * any("taps for many" in s.jobs and s.name in miss for s in ln.slots)
            if q is not None and not any(f"{n} fetches " in q[2] for n in short) and q[0] + late - 1.0 < t:
                t, miss, how = max(-1.0, q[0] + late - 1.0), q[1], q[2] + ", this turn"
        total += 2.0 ** -t
        if best is None or (t, ln.id) < (best[0], best[3]):
            best = (t, miss, how, ln.id)
    if best is None:
        return read_seat(seat, catalogue, locked)
    return Clock(seat.name, best[0], best[3], best[1], f"{best[2]}; {left:g} mana left", total, total)

