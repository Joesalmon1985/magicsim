"""The threat clock: how many turns each opponent is from winning, and which of their permanents makes it so.

Public information only: battlefields, graveyards, the command zone, hand sizes and the mana they can make. For every known line
(lines.py) of an opponent's colours the clock asks what is missing and how it can come: cast from the command zone, fetched by a
permanent that searches the library again and again, or found with a hand of that size, helped by one that keeps looking at cards.
So a commander that fetches the missing pieces is a threat before any piece shows.

``turns`` counts from the opponent's next turn (or the one they are in): 0 is a win in it, below 0 the line is in play.
``pressure`` adds up all the lines, a line one turn further off weighing half; ``rank`` is that sum for comparing opponents, ``turns``
says when. A permanent's ``danger`` is the pressure that goes
when it does: the same sum without it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Any

from ...competitive.plans import deck_of
from ..answer_facts import GONE, HAND, TAKEN
from ..cardfacts import identity
from ..decks import new_deck_of
from .lines import Card, Line, activated, clean, fillers, hand_mana, lines, read

NONE: frozenset[str] = frozenset()

HAND_MISS = 0.85            # the chance one unknown card neither is a given piece nor finds it
WAIT = 3.0                  # turns to find a piece with an empty hand
FIND_COST = 2               # mana of the tutor or the draw that finds a piece in the hand
LOCKED = 2.0                # turns to be rid of a lock that stops a piece of the line
OUTLET = 0.3                # an endless engine still needs something to win with
OTHER_DECK = 1.5            # a line these commanders are not known for, while a piece of it is still to be found
RECAST = 2                  # what a commander costs more the next time
HELD = 0.5                  # of the wait for an unknown card: one the seat has searched for, which may be another piece or an answer
DRAWN = 0.5                 # of the cards an engine in play brings in a round: the hand already holds what it has brought
JUST_MANA = 0.5             # the weight of a permanent that only makes mana: another source takes its place
ARMY = 100                  # the tokens that kill three players in one attack
NEAR = 1.0                  # turns: below it the opponent is about to win


def chance(turns: float) -> float:
    """That an opponent with this clock wins on its next turn (rounds 12 and 13: 22 of 50 below one turn, none of 37 from 1 to 1.5)."""
    return 0.5 * 2.0 ** -max(0.0, turns)


@dataclass
class Piece:
    """An opponent's permanent as the clock sees it."""
    id: str
    name: str
    card: Card
    power: int = 0
    mana_value: int = 0
    commander: bool = False
    artifact: bool = False
    creature: bool = False
    land: bool = False
    counters: frozenset[str] | None = None       # the kinds of counter on it; None: it has just entered, with those it enters with
    spent: bool = False              # it wins as it enters, and it entered before this turn
    lent: tuple[tuple[str, Card], ...] = ()      # (another creature's id, what this one is without the abilities it has from that one)
    colours: frozenset[str] = frozenset()        # its own
    legend: bool = False


class Fetched(str):
    """The name of a missing piece that an ability in play puts onto the battlefield: it is never a spell, and no counter stops it."""


@dataclass
class Clock:
    opponent: str
    turns: float
    line: str
    missing: tuple[str, ...]
    why: str
    pressure: float
    rank: float = 0.0                # the same sum with an endless engine in play counted as one that still has to find its outlet

    def record(self) -> dict[str, Any]:
        return {"seat": self.opponent, "turns": round(self.turns, 1), "line": self.line, "missing": list(self.missing),
                "pressure": round(self.pressure, 3), "rank": round(self.rank, 3), "why": self.why}


@dataclass
class Seat:
    """What everyone sees of one opponent."""
    name: str
    pieces: list[Piece]
    command: list[Piece]             # commanders not in play
    graveyard: frozenset[str]
    hand: int
    library: int
    colours: frozenset[str]
    deck: str = ""                   # the known deck of these commanders, "" for others
    known: frozenset[str] = frozenset()      # cards we know to be in the hand (we have just returned them)
    debt: int = 0                    # mana they need first, to play a source again
    life: int = 40
    done: frozenset[str] = frozenset()       # a spell of theirs that has just resolved and is no permanent
    full: int | None = None          # the hand a line at the discard to hand size counts, where a spell on the stack is weighed: a draw is no step of it
    cast: int = 0                    # noncreature spells cast on the turn under way, as far as the reader says so
    found: tuple[tuple[Any, bool], ...] = ()      # cards of their choice a search brings: (which, whether straight into play)


def _mv(card: Any) -> int:
    try:
        return int((card or {}).get("mana_value") or 0)
    except (TypeError, ValueError):
        return 0


def _card(name: str, catalogue: Any) -> Card:
    return read(tuple(((catalogue.get(name) if catalogue is not None else None) or {}).get("rules") or ()))


def own_colours(card: Any) -> frozenset[str]:
    return frozenset(re.findall(r"[WUBRG]", str((card or {}).get("mana_cost") or "")))


BORROWS = re.compile(r"\{this\} has all activated abilities of creatures you control")
WINS_ENTERING = re.compile(r"when [^,]{1,40} enters\b.*you win the game")


def _piece(p: Any, commanders: set[str], catalogue: Any) -> Piece:
    c = getattr(p, "card", None) or (catalogue.get(p.name) if catalogue is not None else None) or {}
    rules = tuple(str(r) for r in (p.rules or c.get("rules") or ()))
    return Piece(str(p.id), p.name, read(rules), int(getattr(p, "power", 0) or 0), _mv(c), bool(getattr(p, "is_commander", False)) or p.name in commanders,
                 "Artifact" in (c.get("types") or []), bool(getattr(p, "is_creature", False)), bool(getattr(p, "is_land", False)),
                 frozenset(k for k, n in (getattr(p, "counters", None) or {}).items() if n),
                 bool(getattr(p, "is_creature", False)) and not getattr(p, "summoning_sick", True) and any(WINS_ENTERING.match(r.lower()) for r in rules),
                 colours=own_colours(c), legend="Legendary" in (c.get("supertypes") or []))


def _lent(p: Any, battlefield: list[Any], catalogue: Any) -> tuple[tuple[str, Card], ...]:
    """Marvin, Murderous Mimic has the abilities of the creatures beside it only while they are there: with Emiel gone it blinks nothing
    (tr-r20 ia-seen-04 row 112: no answer to a piece of Sisay's engine looked like one, Marvin stood in for each)."""
    rules = tuple(str(r) for r in p.rules or ())
    if not any(BORROWS.search(r) for r in rules):
        return ()
    others = [(str(o.id), {str(r) for r in o.rules or (getattr(o, "card", None) or {}).get("rules") or ()}) for o in battlefield
              if o is not p and getattr(o, "is_creature", False) and o.name != p.name]
    out = []
    for i, texts in others:
        gone = (texts - set().union(*(t for j, t in others if j != i))) & set(rules)
        if gone:
            out.append((i, read(tuple(r for r in rules if r not in gone))))
    return tuple(out)


def _deck(commanders: set[str], catalogue: Any) -> str:
    """The deck these commanders are known for; "" while no line of that deck is known, so that none counts as foreign to it."""
    name = new_deck_of(commanders) or next((d for d in map(deck_of, sorted(commanders)) if d), "")
    return name if any(ln.of(name) for ln in lines(catalogue)) else ""


def away(view: Any, player: Any) -> frozenset[str]:
    """The commanders on another player's battlefield that are not that player's own: the engine says how often a commander was cast,
    which a copy of the card or the same card from a deck does not have."""
    return frozenset(p.name for o in [view.me, *view.opponents] if o.name != player.name for p in o.battlefield
                     if any(str(r).startswith("Commander ") and "time" in str(r) and "played" in str(r) for r in p.rules or ()))


def seat_of(opp: Any, catalogue: Any, commanders: tuple[str, ...] = (), shown: Any = None, taken: frozenset[str] = frozenset()) -> Seat:
    """``commanders``: the seat's commanders as announced before the game (the board lists only those in the command zone);
    ``shown``: what its spells so far have told us (seen.Shown);
    ``taken``: the names of commanders another player holds (``away``)."""
    from .resolve import from_board, from_graveyard, from_hand
    names = {*commanders, *(opp.commanders or [])}
    pieces = [replace(x, lent=lent) if (lent := _lent(p, opp.battlefield, catalogue)) else x for p in opp.battlefield for x in [_piece(p, names, catalogue)]]
    if commanders:                                      # one it holds of another player's is a card of its board like any other
        pieces = [replace(p, commander=p.name in names) for p in pieces]
    here = {p.name for p in pieces}
    colours: set[str] = set()
    zone = []
    for n in sorted(names | {p.name for p in pieces if p.commander}):
        c = (catalogue.get(n) if catalogue is not None else None) or {}
        colours |= identity(n, catalogue)
        if n not in here and (n not in taken or n in (opp.commanders or [])):
            power = int(c.get("power") or 0) if str(c.get("power") or "0").isdigit() else 0
            zone.append(Piece("", n, read(tuple(c.get("rules") or ())), power, _mv(c) + RECAST * (shown.casts.get(n, 0) if shown else 0), True, False, True, colours=own_colours(c), legend=True))
    seat = Seat(opp.name, pieces, zone, frozenset(str(g.get("name")) for g in opp.graveyard or [] if isinstance(g, dict)),
                int(opp.hand_size or 0), int(opp.library_size or 0), frozenset(colours),
                _deck(names | {p.name for p in pieces if p.commander}, catalogue), life=int(opp.life or 0), known=getattr(shown, "known", None) or frozenset())
    return replace(seat, found=from_hand(seat, catalogue) + tuple((replace(w, sure=False), False) for w in (shown.held if shown else ())) + from_graveyard(seat, catalogue)
                   + from_board(seat.pieces, catalogue))


def without(seat: Seat, pid: str, to: str = GONE) -> Seat:
    """The seat after the permanent leaves: a commander goes back to the command zone, a bounced card to the hand."""
    p = next((x for x in seat.pieces if x.id == pid), None)
    if p is None:
        return seat
    rest = [replace(x, card=card) if (card := dict(x.lent).get(pid)) is not None else x for x in seat.pieces if x is not p]
    seat = replace(seat, found=tuple(f for f in seat.found if f[0].by != pid))
    if to == TAKEN:
        return replace(seat, pieces=rest)
    if p.commander:
        power = 2 if p.card.fetch and p.card.fetch.below_power else p.power      # its size came from the board
        back = Piece("", p.name, p.card, min(p.power, power), p.mana_value + (RECAST if to == GONE else 0), True, p.artifact, p.creature, colours=p.colours, legend=p.legend)
        return replace(seat, pieces=rest, command=seat.command + [back])
    known = seat.known | {p.name} if to == HAND else seat.known
    yard = seat.graveyard if to == HAND else seat.graveyard | {p.name}
    debt = 0
    if to == HAND and p.card.output and not p.land and not p.creature:
        # an artifact that makes mana is played again and tapped at once: all it costs them is its price, and one that does not
        # untap by itself (Mana Vault) comes back untapped
        rest.append(Piece("", "", Card(frozenset(), output=p.card.output)))
        debt = p.mana_value
    return replace(seat, pieces=rest, graveyard=yard, hand=seat.hand + (to == HAND), known=known, debt=debt)


SEARCH = "search: "
ONE = "one spell: "              # with the name of the player it does not hold, if any
ONE_A_TURN = re.compile(r"(?:each player|players|your opponents) can't cast more than one noncreature spell each turn")
TAKES_BACK = re.compile(r"return target (?:instant or sorcery card from your graveyard|card from your graveyard|spell you don't control) to|whenever you cast a spell[^|]*return")
STATIC = frozenset({"multiplies mana", "triples mana", "creatures make mana", "abilities at once", "escape", "untaps on entering"})


def stilled(seat: Seat, locks: Any) -> Seat:
    """The seat while the activated abilities of ``locks`` ("artifact", "creature") cannot be used: such a permanent makes no mana,
    searches, looks and untaps nothing. What it does without being activated stays. Where another player takes what is searched for, a
    permanent finds nothing."""
    def still(p: Piece) -> Piece:
        if not ("artifact" in locks and p.artifact or "creature" in locks and p.creature):
            return p
        return replace(p, card=replace(p.card, output="", fetch=None, dig=None, again=None))
    if any(str(k).startswith(SEARCH) and k != f"{SEARCH}{seat.name}" for k in locks or ()):
        seat = replace(seat, pieces=[replace(p, card=replace(p.card, fetch=None)) for p in seat.pieces], found=tuple(f for f in seat.found if not f[0].by),
                       command=[replace(p, card=replace(p.card, fetch=None)) for p in seat.command])
    locks = frozenset(k for k in locks or () if not str(k).startswith((SEARCH, ONE)))
    if not locks:
        return seat
    ways = {p.id for p in seat.pieces if still(p) is not p}
    return replace(seat, pieces=[still(p) for p in seat.pieces], command=[still(p) for p in seat.command],
                   found=tuple(f for f in seat.found if not f[0].by or f[0].by not in ways))


def _stops(locks: Any, s: Any, name: str, catalogue: Any) -> bool:
    """A lock stops this piece of a line: an artifact, or a creature whose part in the line is an ability it activates."""
    c = (catalogue.get(name) if catalogue is not None else None) or {}
    types = c.get("types") or []
    return "artifact" in locks and "Artifact" in types or "creature" in locks and "Creature" in types and not s.jobs & STATIC \
        and bool(activated(clean(tuple(str(r) for r in c.get("rules") or ()))))


def one_spell(locks: Any, who: str) -> bool:
    """A permanent in play allows this player one noncreature spell a turn."""
    return any(str(k).startswith(ONE) and k != f"{ONE}{who}" for k in locks or ())


def _creature_or_land(name: str, catalogue: Any) -> bool:
    return bool({"Creature", "Land"} & set(((catalogue.get(name) if catalogue is not None else None) or {}).get("types") or ()))


BURIES = re.compile(r"search your library for an? (?:[\w-]+ )*card,? (?:and )?put (?:it|that card) into your graveyard")


def buries(card: dict[str, Any]) -> bool:
    """The spell only puts a card of its caster's choice into the graveyard: it does nothing without the card that takes it from there."""
    return any(BURIES.search(r) for r in clean(tuple(str(r) for r in card.get("rules") or ())))


def casts_again(ln: Line, catalogue: Any) -> bool:
    """The line casts its noncreature pieces over and over in one turn: from the graveyard, or because a creature takes them back."""
    return ln.from_graveyard or ln.outcome != "win" and any("Creature" in (c.get("types") or ()) and TAKES_BACK.search(" ".join(clean(tuple(str(r) for r in c.get("rules") or ()))))
                                                             for s in ln.slots for c in [(catalogue.get(s.name) if catalogue is not None else None) or {}])


@lru_cache(maxsize=None)
def _one_a_turn(rules: tuple[str, ...]) -> str:
    """Whom a permanent with these rules holds to one noncreature spell a turn: "all", "opponents" or ""."""
    m = ONE_A_TURN.search(" | ".join(clean(rules)))
    return "" if m is None else "opponents" if m.group(0).startswith("your") else "all"


def mana(seat: Seat) -> float:
    """Mana on their next turn: every source once, one that does not come back for half, and the land drop."""
    each = produced(seat)
    total = sum(n / 2 if p.card.burst else n for n, p in each)
    for u in seat.pieces:                               # one that untaps others: their mana once more, less its own price
        if u.card.again is not None:
            total += max(0.0, uses_again(u, each))
    return max(1.0, total + 1 - seat.debt)


def uses_again(u: Piece, each: list[tuple[float, Piece]]) -> float:
    price, many, kinds = u.card.again
    best = sorted(((n, p) for n, p in each if p is not u), key=lambda x: -x[0])
    if len(kinds) == many > 1:                          # one of each kind (Teferi, Who Slows the Sunset): two creatures are not among them
        used: list[Piece] = []
        for k in sorted(kinds):
            used += [p for _n, p in best if getattr(p, k, False) and p not in used][:1]
        return sum(n for n, p in best if p in used) - price
    return sum([n for n, p in best if "permanent" in kinds or any(getattr(p, k, False) for k in kinds)][:many]) - price


def produced(seat: Seat, here: bool = False) -> list[tuple[float, Piece]]:
    """The mana of each source from one tap. ``here``: one that counts the colours in play is read from this board, not as it mostly is."""
    colours = len(frozenset().union(*(p.colours for p in seat.pieces))) if here else min(len(seat.colours), 3)
    creatures = sum(p.creature for p in seat.pieces)
    power = max([p.power for p in seat.pieces if p.creature] or [0])
    more = any("multiplies mana" in p.card.jobs for p in seat.pieces)
    triple = any("triples mana" in p.card.jobs for p in seat.pieces)
    dorks = any(j in p.card.jobs for p in seat.pieces for j in ("creatures make mana", "creatures untap a land"))
    each = []
    for p in seat.pieces:
        out = p.card.output
        n = {"creatures": creatures, "colours": colours, "power": power}.get(out, int(out) if out.isdigit() else 0)
        if not n and dorks and p.creature:
            n = 1
        if not n:
            continue
        n = n * 3 if triple else n + 1 if more and not p.land else n
        each.append((n, p))
    return each


def usable(searched: list) -> list:
    """The searches still to be made; the copy of a spell only once that spell is paid for (Sevinne's Reclamation from the graveyard)."""
    waits = {w.of for w, _free in searched if w.of}
    return [x for x in searched if not x[0].copy or x[0].copy not in waits] if waits else searched


def _line(seat: Seat, ln: Line, m: float, catalogue: Any, locked: Any, goes_on: bool = False) -> tuple[float, tuple[str, ...], str] | None:
    """(turns, missing pieces, how) of one line, or None when these colours cannot play it."""
    if ln.only and (seat.deck != ln.deck or seat.life < ln.life or (seat.hand if seat.full is None else seat.full) < ln.hand) or any(s.yard and s.name not in seat.graveyard for s in ln.slots):
        return None
    m += hand_mana(catalogue, seat.deck) * seat.hand
    if not ln.colours <= seat.colours and not any(
            s.fits(p.name, p.card) for s in ln.slots for p in seat.pieces if not s.jobs or p.creature or p.artifact):
        return None
    left, used = [], set()
    for s in ln.slots:                                  # each permanent fills one slot
        if ln.only and s.name in seat.done and all(x.free or x.yard for x in left):      # in their order: Reanimate before Entomb is spent
            continue
        p = next((p for p in seat.pieces if p.id not in used and not p.spent and s.fits(p.name, p.card)), None)
        if p is not None:
            used.add(p.id)
        else:
            left.append(s)
    if not ln.colours <= seat.colours and any(not fillers(catalogue, s, seat.colours) for s in left):
        return None
    one = bool(locked) and one_spell(locked, seat.name)
    stopped = bool(locked) and any(_stops(locked, s, s.name, catalogue) for s in ln.slots) or one and casts_again(ln, catalogue)
    if all(s.yard for s in left):                       # (those lie where they have to: the spell has resolved)
        return (LOCKED - 1.0 if stopped else -1.0), (), "in play"
    fetchers = [p for p in seat.pieces + seat.command if p.card.fetch]
    if len(fetchers) > 1 and len(left) > 1:             # one of them searches for all of it: the one that finds the most of what is missing (Sisay, not Magda who finds
        #                                                 one of the two: tr-r24 ia-fresh-22 BlueFarm row 138)
        fetchers.sort(key=lambda f: -sum(any(f.card.fetch.finds(c) for _n, c in fillers(catalogue, s, seat.colours)) for s in left if not s.yard))
    diggers = [p for p in seat.pieces + seat.command if p.card.dig]
    less = sum(p.card.cheaper for p in seat.pieces)
    cost, wait, how, unknown, fetched, uncast = 0.0, 0.0, [], 0, [], set()
    put = set()                                         # the pieces that are not cast: a search puts them into play
    fetcher = None
    searched = list(seat.found)
    cost += ln.mana
    for s in left:
        if s.yard:
            continue
        cmd = next((p for p in seat.command if s.fits(p.name, p.card)), None)
        if cmd is not None:
            cost += cmd.mana_value
            how.append(f"{s.name} from the command zone")
            continue
        held = next((n for n in sorted(seat.known) if s.fits(n, _card(n, catalogue))), None)
        if held is not None or ln.from_graveyard and s.name in seat.graveyard and "escape" not in _card(s.name, catalogue).jobs:
            if held is None or not seat.debt:           # (the debt is its price, already taken from the mana)
                cost += 0 if s.free else _mv(catalogue.get(held or s.name) if catalogue is not None else None)
            continue
        now = next((h for h in usable(searched) if h[1] and h[0].sure and not h[0].cost and any(h[0].finds(c) for _n, c in [
            (s.name, catalogue.get(s.name) if catalogue is not None else None), *fillers(catalogue, s, seat.colours)])), None)
        if now is not None:                             # it comes into play as this resolves: no use of the fetcher
            searched.remove(now)
            put.add(s.name)
            how.append(f"{s.name} searched for")
            continue
        best = None
        for f in fetchers:
            for n, c in fillers(catalogue, s, seat.colours):
                if f.card.fetch.finds(c) and (best is None or _mv(c) < best[1]):
                    best = (f, _mv(c), n)
        if best is not None and (fetcher is None or fetcher is best[0]):
            fetcher = best[0]
            fetched.append(best[1])
            how.append(f"{fetcher.name} fetches {best[2]}")
            if fetcher not in seat.command:
                uncast.add(s.name)
            continue
        hit = next(((w, free, c) for w, free in usable(searched) for _n, c in [(s.name, catalogue.get(s.name) if catalogue is not None else None),
                                                                      *fillers(catalogue, s, seat.colours)] if w.finds(c)), None)
        if hit is not None:
            searched.remove(hit[:2])
            if hit[1]:
                put.add(s.name)
            if seat.deck and not ln.of(seat.deck):
                wait += OTHER_DECK
            cost += hit[0].cost + (0 if hit[1] or s.free else _mv(hit[2]))
            if not hit[0].sure:
                wait += HELD * WAIT * HAND_MISS ** seat.hand
            how.append(f"{s.name} searched for")
            continue
        unknown += 1
        cost += (0 if s.free else _mv(catalogue.get(s.name) if catalogue is not None else None)) + FIND_COST
    if fetcher is not None:
        f = fetcher.card.fetch
        times = len(fetched)
        if seat.deck and not ln.of(seat.deck) and not fetcher.commander and (deck_of(fetcher.name) or seat.deck) != seat.deck:      # who holds another player's commander searches its own library, not that player's
            wait += OTHER_DECK
        if f.below_power:                               # it grows with what it fetches
            times += max(0, max(fetched) + 1 - fetcher.power - (len(fetched) - 1))
        cost += times * (max(1, f.mana - less) if fetcher.creature else f.mana)
        if f.once_a_turn:
            wait += times - 1
        if fetcher in seat.command:
            cost += fetcher.mana_value
    if unknown and ln.hand and seat.full is not None:
        return None                     # nor is a card they may draw: Swan Song went at a Brainstorm of turn 2 (tr-r20 ia-fresh-02 Blue Farm row 30)
    # who has paid a card to put a piece into the graveyard holds what brings it back more often than any one unknown card says (F-336, tr-r23 ia-fresh-07
    # Blue Farm row 286: Entomb in its caster's upkeep, Shallow Grave behind it, and Mental Misstep waited). On the turn
    # it is cast and with mana left (``goes_on``): without any, three opponents have a turn or more to answer (tr-r17 ia-fresh-01 row 22)
    held = goes_on and ln.only and any(s.name in seat.done and buries((catalogue.get(s.name) if catalogue is not None else None) or {}) for s in ln.slots)
    if unknown:
        seen = float(seat.hand)
        for d in diggers:
            n, k = d.card.dig
            n = max(1, n - less) if d.creature else n
            spare = m - (d.mana_value if d in seat.command else 0)
            seen += k * int(max(0.0, spare) // n) * 0.5
        w = WAIT * HAND_MISS ** seen * (HELD if held else 1.0)
        wait += w + (unknown - 1) * (w + 0.5)
        if seat.deck and not ln.of(seat.deck):
            wait += OTHER_DECK
        how.append(f"{unknown} to find")
    if ln.outcome != "win" and not fetchers and not diggers:
        wait += OUTLET
    if stopped:
        wait += LOCKED
    elif one:                       # (F-337, tr-r23 ia-fresh-09 Sisay row 45: Force of Will under our own Deafening Silence, at the turn's one spell of RogSi)
        spells = [s for s in left if not s.free and not s.yard and s.name not in uncast | put and not _creature_or_land(s.name, catalogue)]
        wait += max(0, len(spells) + bool(ln.life) + seat.cast - 1)
    return wait + max(0.0, cost / max(1.0, m) - 1.0), tuple(Fetched(s.name) if s.name in uncast else s.name for s in left if not s.free and not s.yard), ", ".join(how)


def _army(seat: Seat, m: float, catalogue: Any) -> tuple[float, str] | None:
    """(turns, how) of the attack by an army that an ability in play doubles with each use, while its mana is there: the tokens of one turn attack
    on the next (F-259, tr-r22 ia-seen-05 Hashaton row 133: The Unbeatable Squirrel Girl beside Gaea's Cradle made 118 squirrels of eight)."""
    best = None
    for p in seat.pieces:
        if p.card.doubles is None or m < p.card.doubles[0]:
            continue
        price, kind = p.card.doubles
        have = sum(q.creature and (kind in q.name.lower() or kind in (str(t).lower() for t in ((catalogue.get(q.name) if catalogue is not None else None) or {}).get("subtypes") or ()))
                   for q in seat.pieces)
        per = sum(n for n, q in produced(seat) if q.card.output == "creatures")
        others, turns = sum(q.creature for q in seat.pieces) - have, 0
        while have < ARMY and turns < 4:
            grown = have * 2 ** int(m // price)
            m += (grown - have) if per else 0.0
            have, turns = grown, turns + 1
        if have + others >= ARMY and (best is None or turns < best[0]):
            best = (float(turns), f"{p.name} makes an army of {kind}s")
    return best


def read_seat(seat: Seat, catalogue: Any, locked: Any = NONE) -> Clock:
    """The seat's clock: its closest line and the pressure of them all. ``locked``: the locks in play (``_locked``)."""
    seat = stilled(replace(seat, cast=0) if seat.cast else seat, locked)
    m = mana(seat)
    best, total, rank = None, 0.0, 0.0
    for ln in lines(catalogue):
        r = _line(seat, ln, m, catalogue, locked)
        if r is None:
            continue
        total += 2.0 ** -r[0]
        rank += 2.0 ** -(max(0.0, r[0]) if ln.outcome != "win" else r[0])
        if best is None or (r[0], ln.id) < (best[0], best[3]):
            best = (r[0], r[1], r[2], ln.id)
    if (army := _army(seat, m, catalogue)) is not None:
        total, rank = total + 2.0 ** -army[0], rank + 2.0 ** -army[0]
        if best is None or army[0] < best[0]:
            best = (army[0], (), army[1], "army")
    if best is None:
        return Clock(seat.name, 9.0, "", (), "no known line in these colours", 0.0)
    return Clock(seat.name, best[0], best[3], best[1], f"{best[2]}; {m:g} mana", total, rank)


def locks_of(player: Any, but: str = "") -> frozenset[str]:
    """The kinds of permanent whose abilities this player's permanents stop; "search: <player>": every other player's searches (Opposition
    Agent). ``but``: without this permanent."""
    held = [read(tuple(str(r) for r in p.rules or ())).jobs for p in player.battlefield if str(p.id) != but]
    return frozenset(k for jobs in held for k in ("artifact", "creature") if f"{k} lock" in jobs) \
        | frozenset(f"{SEARCH}{player.name}" for jobs in held if "search lock" in jobs) \
        | frozenset(f"{ONE}{player.name if whom == 'opponents' else ''}" for p in player.battlefield if str(p.id) != but
                    and (whom := _one_a_turn(tuple(str(r) for r in p.rules or ()))))


def _locked(view: Any, but: str = "", leaves: str = "") -> frozenset[str]:
    """The locks in play. ``but``: without this permanent; ``leaves``: without this player."""
    return frozenset().union(*(locks_of(pl, but) for pl in [view.me, *view.opponents] if pl.name != leaves))


def clocks(view: Any, catalogue: Any, commanders: dict[str, tuple[str, ...]] | None = None, shown: dict[str, Any] | None = None) -> list[Clock]:
    """Every living opponent's clock, the most dangerous first."""
    locked = _locked(view)
    out = [read_seat(seat_of(o, catalogue, (commanders or {}).get(o.name, ()), (shown or {}).get(o.name), away(view, o)), catalogue, locked)
           for o in view.opponents if getattr(o, "alive", True)]
    return sorted(out, key=lambda c: (-c.rank, c.turns, c.opponent))


def dangers(view: Any, catalogue: Any, to: str = GONE, commanders: dict[str, tuple[str, ...]] | None = None,
            shown: dict[str, Any] | None = None) -> dict[str, float]:
    """Permanent id -> the pressure that goes from its controller's lines when it leaves. ``to``: where it goes. A commander held by another
    player goes back to its owner, whose lines come nearer by it (F-219, tr-r21 ia-seen-05 Hashaton row 108: Sisay, taken with Gilded Drake)."""
    from .resolve import for_life
    locked = _locked(view)
    out: dict[str, float] = {}

    def back(p: Piece, holder: str) -> float:
        """What the owner's lines gain."""
        o = next((x for x in view.opponents if x.name != holder and getattr(x, "alive", True) and p.name in (commanders or {}).get(x.name, ())), None)
        if o is None or p.name not in (gone := away(view, o)):
            return 0.0
        a, b = (read_seat(seat_of(o, catalogue, commanders[o.name], (shown or {}).get(o.name), t), catalogue, locked).pressure for t in (gone - {p.name}, gone))
        return max(0.0, a - b)
    for o in view.opponents:
        if not getattr(o, "alive", True):
            continue
        seat = seat_of(o, catalogue, (commanders or {}).get(o.name, ()), (shown or {}).get(o.name), away(view, o))
        base = read_seat(seat, catalogue, locked).pressure
        for p in seat.pieces:
            loss = base - read_seat(without(seat, p.id, to), catalogue, locked).pressure
            if p.card.draws:                            # the cards it still brings; not in ``turns``: there they made the warnings worse
                loss += read_seat(replace(seat, hand=seat.hand + DRAWN * for_life(p.name, p.card.draws, seat.life, catalogue)), catalogue, locked).pressure - base
            # mana it makes with another creature's ability is not what it is there for (F-265, tr-r22 ia-seen-10 RogThras row 63: Marvin beside
            # Avacyn's Pilgrim, and Gilded Drake took the Pilgrim)
            piece = p.commander or p.card.jobs or p.card.fetch or p.card.dig or not p.card.output or not _card(p.name, catalogue).output
            out[p.id] = round((loss if piece else JUST_MANA * loss) - back(p, o.name), 4)
    return out
