"""What a spell on the stack is worth when it resolves: the clock (clock.py) with it against the clock without it.

The same question for an opponent's spell (is it worth an answer) and for one of ours that an opponent answers (is it worth
defending), in the same unit: the pressure of the lines it brings nearer. The spell is read by its words: a permanent joins the
board, a search brings a card of its caster's choice, cards drawn make the pieces likelier. Mana for this turn only counts nothing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Any

from .. import capability as K, parts
from . import clock, tonight
from .lines import WORDS, Card, activated, clean, mana_cost, read

ANY = "a card"
KINDS = ("artifact", "creature", "enchantment", "land", "instant", "sorcery", "planeswalker")
COLOURS = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}
WHOLE = 10                       # cards from an engine that turns life into cards (Necropotence, Ad Nauseam)
TAXED = 4                        # from one that draws whenever an opponent casts (Rhystic Study, Mystic Remora)
SET_BACK = 0.5                   # turns: from here on the pressure counts in full
SOURCE = 2                       # mana from the best source a search can find instead of a piece
OTHERS = 3                       # draw steps of the others in a round, for one that draws whenever an opponent does (Consecrated Sphinx)
TRICKLE = 2                      # from any other repeated draw
NUMBERS = WORDS | {"a": 1, "six": 6, "seven": 7}


@dataclass(frozen=True)
class Search:
    """A search, once. ``what``: its words for the card; ``most``: the greatest mana value it can find; ``cost``: mana it still
    takes; ``among``: the cards it chooses from, where that is not the library; ``sure``: False where the card is already chosen and
    may be another one."""
    what: str
    most: int = 99
    cost: int = 0
    among: frozenset[str] | None = None
    sure: bool = True
    by: str = ""                 # the permanent whose ability it is
    of: str = ""                 # the spell whose search it is, where that brings a copy
    copy: str = ""               # it is the copy of this spell: there is none before the spell itself is used
    least: int = 0               # the smallest mana value it can find

    def finds(self, card: dict[str, Any] | None) -> bool:
        if not card:
            return False
        kinds = {t.lower() for t in card.get("types") or []}
        if self.among is not None and (card.get("name") not in self.among or kinds & {"instant", "sorcery"}):
            return False
        if "legendary" in self.what and "Legendary" not in (card.get("supertypes") or []):
            return False
        if not self.least <= int(card.get("mana_value") or 0) <= self.most:
            return False
        if parts.on("card_facts"):
            return any(f.allows(K.of(card)) for f in K.filters(self.what))
        colours = [s for w, s in COLOURS.items() if re.search(rf"\b{w}\b", self.what)]
        if colours and not any(s in str(card.get("mana_cost") or "") for s in colours):
            return False
        one = re.match(r"an? (\w+) card\b", self.what)
        if one and one.group(1) not in (*KINDS, *COLOURS, "legendary", "permanent"):
            return one.group(1).title() in (card.get("subtypes") or [])                  # a Demon card
        words = [w for w in KINDS if w in self.what]
        return not words or bool(kinds & set(words))


    def brings_mana(self) -> bool:
        return self.most >= 1 and not any(w in self.what for w in ("enchantment", "instant", "sorcery", "legendary")) or "artifact" in self.what


@dataclass(frozen=True)
class Spell:
    found: tuple[tuple[Search, bool], ...] = ()
    cards: int = 0
    refill: bool = False         # a new hand of seven


@lru_cache(maxsize=2048)
def read_spell(rules: tuple[str, ...], permanent: bool) -> Spell:
    rules = clean(rules)
    text = " | ".join(rules)
    found, cards, refill = [], 0, False
    m = re.search(r"search your library(?: and/or graveyard)? for (.+?)(?:,|\.| and put| and reveal|$)", text)
    if m and not re.search(r"\b(?:land|basic|plains|island|swamp|mountain|forest)", m.group(1)) and not (
            "into your graveyard" in text[m.end():] and "into your hand" not in text[m.end():]) and not (permanent and not re.search(r"when \{this\} enters[^|]*search your library", text)):
        found.append((Search(m.group(1)), "onto the battlefield" in text[m.start():m.start() + 220]))
    elif re.search(r"(choose|name) a card(?: name)?\b|exile the top card of your library\. you may put that card into your hand", text) and "into your hand" in text:
        found.append((Search(ANY), False))
    if re.search(r"each player (discards their hand|shuffles their hand)[^|]*draws seven", text):
        refill = True
    elif re.search(r"pay \d+ life: exile the top card|you may repeat this process any number of times", text):
        cards = WHOLE
    elif re.search(r"whenever an? (?:opponent|player) casts[^|]*draw a card", text):
        cards = TAXED
    elif permanent and (m := re.search(r"whenever an opponent draws a card, (?:you may )?draw (a|two|three) cards?", text)):
        cards = OTHERS * WORDS.get(m.group(1), 1)
    elif permanent and re.search(r"whenever [^|]*draw (a card|two cards|that many cards)", text):
        cards = TRICKLE
    else:
        m = re.search(r"\bdraw (\w+) cards?\b", text)
        if m and not permanent:
            cards = NUMBERS.get(m.group(1), 0)
    return Spell(tuple(found), cards, refill)


def ability_found(text: str, source: str, catalogue: Any) -> tuple[tuple[Search, bool], ...]:
    """The searches of an ability on the stack. A transmute finds what costs as much as the card itself (tr-r23 ia-fresh-11 Blue Farm row 238: Tolaria West,
    a land, was read as finding Dack Fayden, a card of three)."""
    found = read_spell((text,), False).found
    if "same mana value as this card" not in text.lower():
        return found
    n = int(((catalogue.get(source) if catalogue is not None else None) or {}).get("mana_value") or 0)
    return tuple((replace(w, what=ANY, least=n, most=n), free) for w, free in found)


def delirious(rules: tuple[str, ...], yard: Any, catalogue: Any) -> bool:
    """The card finds any card instead, as four card types are in its caster's graveyard (Demonic Counsel)."""
    if not re.search(r"delirium[^|]*instead search your library for any card", " | ".join(clean(rules))):
        return False
    return len({t for n in yard for t in ((catalogue.get(n) if catalogue is not None else None) or {}).get("types") or []}) >= 4


BACK = re.compile(r"return target (?:permanent|artifact|enchantment|creature) card with mana value (\d+) or less from your graveyard to the battlefield")


def takes_back(text: str, price: int, yard: Any) -> tuple[tuple[Search, bool], ...]:
    """A spell that returns a permanent card from its caster's graveyard to the battlefield, as a search among the cards there."""
    b = BACK.search(text)
    if not b:
        return ()
    return ((Search(re.sub(r"^return target | from your.*", "", b.group(0)).replace("permanent ", ""), int(b.group(1)), price, frozenset(yard)), True),)


def from_hand(seat: clock.Seat, catalogue: Any) -> tuple[tuple[Search, bool], ...]:
    """What the cards known to be in the hand search for or take back."""
    out: list[tuple[Search, bool]] = []
    m = int(clock.mana(seat))
    for name in sorted(seat.known):
        card = (catalogue.get(name) if catalogue is not None else None) or {}
        if not {"Instant", "Sorcery"} & set(card.get("types") or []):
            continue
        rules, price = tuple(str(r) for r in card.get("rules") or ()), int(card.get("mana_value") or 0)
        x = "{X}" in str(card.get("mana_cost") or "")
        out += [(replace(w, cost=price, most=min(w.most, m - price) if x else w.most), free) for w, free in read_spell(rules, False).found]
        out += takes_back(" | ".join(clean(rules)), price, seat.graveyard)
    return tuple(out)


def from_graveyard(seat: clock.Seat, catalogue: Any) -> tuple[tuple[Search, bool], ...]:
    """The searches and returns among the spells the seat can cast again from its graveyard with the mana it has."""
    out: list[tuple[Search, bool]] = []
    m = int(clock.mana(seat))
    for name in sorted(seat.graveyard):
        rules = tuple(str(r) for r in ((catalogue.get(name) if catalogue is not None else None) or {}).get("rules") or ())
        text = " | ".join(clean(rules))
        k = re.search(r"\b(?:flashback|harmonize) ((?:\{[^}]+\})+)", text)
        if not k:
            continue
        price, x = mana_cost(k.group(1))[0], "{x}" in k.group(1)
        if price > m:
            continue
        out += [(replace(w, cost=price, most=m - price if x else w.most), free) for w, free in read_spell(rules, False).found]
        back = takes_back(text, price, seat.graveyard)
        if back and "cast from a graveyard, you may copy" in text:
            back = ((replace(back[0][0], of=name), True), (replace(back[0][0], cost=0, copy=name), True))
        out += back
    return tuple(out)


def from_board(pieces: list[Any], catalogue: Any) -> tuple[tuple[Search, bool], ...]:
    """The searches that permanents in play bring as an ability, one for each (Wishclaw Talisman: it changes hands after one)."""
    out = []
    for p in pieces:
        for cost, effect in activated(clean(tuple(str(r) for r in ((catalogue.get(p.name) if catalogue is not None and p.name else None) or {}).get("rules") or ()))):
            spends = re.search(r"remove (?:an?|\w+) (\S+) counters?", cost)
            if spends and p.counters is not None and spends.group(1) not in p.counters:
                continue                    # its last counter is gone: whoever holds it can use it no more
            if "search your library" in effect and "into your hand" in effect:
                out += [(replace(w, cost=mana_cost(cost)[0], by=p.id), False) for w, _free in read_spell((effect,), False).found]
    return tuple(out)


LOYAL = re.compile(r"^[-\u2212](x|\d+): (search your library[^|]*)")


def loyal(card: dict[str, Any]) -> tuple[tuple[Search, bool], ...]:
    """The searches of a planeswalker that has just come: it uses one at once, for as much as it enters with (Tezzeret the Seeker found
    Treasure Vault for Kinnan's endless mana with two Forces in our hand: F-071, tr-r22 ia-fresh-18 row 69)."""
    has = int(card["loyalty"]) if str(card.get("loyalty") or "").isdigit() else 0
    uses = [(m.group(1), m.group(2)) for r in card.get("rules") or () if (m := LOYAL.match(clean((str(r),))[0]))] if "Planeswalker" in (card.get("types") or ()) else []
    return tuple((replace(w, most=min(w.most, has)) if n == "x" else w, free) for n, text in uses if n == "x" or int(n) <= has for w, free in read_spell((text,), False).found)


GROWS = re.compile(r"\{this\} gets \+(\d+)/\+\d+ for each color among other legendary permanents you control")


def size(card: dict[str, Any], pieces: list[Any]) -> int:
    """The power this creature has beside these permanents: the card says 2/2 of a Sisay who is 7/7 on the board she comes to."""
    power = int(card.get("power") or 0) if str(card.get("power") or "0").isdigit() else 0
    more = next((int(m.group(1)) for r in clean(tuple(str(r) for r in card.get("rules") or ())) if (m := GROWS.search(r))), 0)
    return power + more * len(frozenset().union(*(p.colours for p in pieces if p.legend and p.name != card.get("name")))) if more else power


LENDS = re.compile(r"creatures you control[^|]*have all activated abilities of all creature cards exiled with \{this\}.*\{t\}: exile target card from a graveyard")


def lends(seat: clock.Seat, catalogue: Any) -> list[clock.Piece]:
    """What a permanent that gives our creatures the abilities of a creature card from a graveyard (Agatha's Soul Cauldron) adds to the lines: the card in its
    owner's graveyard that brings the seat nearest to a win, with its activated abilities alone, on a creature that is there to tap for them. It read as
    nothing before it was used, and Pact of Negation passed it (F-071, tr-r24 ia-fresh-22 BlueFarm row 138: Bloom Tender in the graveyard, Sisay in play, and she
    won on that turn)."""
    if not any(p.creature for p in seat.pieces):
        return []
    best: tuple[float, float, str, clock.Piece] | None = None
    for name in sorted(seat.graveyard):
        card = (catalogue.get(name) if catalogue is not None else None) or {}
        uses = tuple(r for r in (str(x) for x in card.get("rules") or ()) if activated(clean((r,)))) if "Creature" in (card.get("types") or ()) else ()
        if not uses:
            continue
        p = clock.Piece(tonight.LENT, name, read(uses), 0, int(card.get("mana_value") or 0), False, False, True, False)
        c = clock.read_seat(replace(seat, pieces=[*seat.pieces, p]), catalogue)
        if best is None or (c.turns, -c.pressure, name) < best[:3]:
            best = (c.turns, -c.pressure, name, p)
    return [best[3]] if best is not None else []


FOR_LIFE = re.compile(r"pay (\d+) life: exile the top card|(you may repeat this process any number of times)")


def for_life(name: str, cards: int, life: int, catalogue: Any) -> int:
    """So many of the cards that this one brings as its owner's life pays for: at 4 life Necropotence brings three (tr-r24 ia-fresh-04 RogSi row 221:
    Otawara, the only answer, went at it with another player one card from a win)."""
    m = FOR_LIFE.search(" | ".join(clean(tuple(str(r) for r in ((catalogue.get(name) if catalogue is not None else None) or {}).get("rules") or ())))) if cards and life > 0 else None
    return min(cards, (life - 1) // int(m.group(1) or 1)) if m else cards


def arrive(seat: clock.Seat, name: str, catalogue: Any) -> clock.Seat:
    """The seat with the spell resolved."""
    card = (catalogue.get(name) if catalogue is not None else None) or {}
    rules = tuple(str(r) for r in card.get("rules") or ())
    types = set(card.get("types") or [])
    permanent = bool(types) and not types & {"Instant", "Sorcery"}
    s = read_spell(rules, permanent)
    if s.found and delirious(rules, seat.graveyard, catalogue):
        s = replace(s, found=((Search(ANY), False),))
    if not permanent:
        s = replace(s, found=s.found + takes_back(" | ".join(clean(rules)), 0, seat.graveyard))
    pieces, zone = list(seat.pieces), list(seat.command)
    most = int(clock.mana(seat)) if "{X}" in str(card.get("mana_cost") or "") else 99
    found = tuple((replace(w, most=min(most, int(m.group(1)) if (m := re.search(r"mana value (\d+)", w.what)) else 99)), free) for w, free in s.found)
    if permanent:
        power = size(card, pieces)
        mine = next((p for p in zone if p.name == name), None)
        pieces.append(clock.Piece(f"stack:{name}", name, read(rules), power, int(card.get("mana_value") or 0), mine is not None,
                                  "Artifact" in types, "Creature" in types, "Land" in types, colours=clock.own_colours(card), legend="Legendary" in (card.get("supertypes") or [])))
        zone = [p for p in zone if p is not mine]
        found += from_board(pieces[-1:], catalogue)
        found += loyal(card)
        if LENDS.search(" | ".join(clean(rules))):
            pieces += lends(replace(seat, pieces=pieces, command=zone), catalogue)
    return replace(seat, pieces=pieces, command=zone, hand=max(seat.hand, 7) if s.refill else seat.hand + for_life(name, s.cards, seat.life, catalogue), found=seat.found + found,
                   done=seat.done if permanent else seat.done | {name}, cast=seat.cast + ("Creature" not in types))


FINISH = 2.0                     # the pressure of a win on the turn under way
DOUBT = 1 / 3                    # that a line read as won without the spell is not (a judgement, not measured: engines in play often stood for turns)


def one_turn(rules: tuple[str, ...]) -> bool:
    """A permanent that is gone at the end of the turn (Underworld Breach): it is cast to win on this one."""
    return any(re.search(r"at the beginning of the (?:next )?end step, sacrifice \{this\}", str(r).lower()) for r in rules)


def turns_hand(name: str, seat: clock.Seat, catalogue: Any) -> bool:
    """A permanent that gives up its caster's own hand for mana (Lion's Eye Diamond), while all else of a line of its caster's deck that wants
    just that is in play: it is cast to win on this turn too (F-232, tr-r21 ia-seen-15 row 165: beside Hashaton, Scarab's Fist). So is the
    last other piece of that line while the first one waits in play (tr-r22 ia-seen-01 Kinnan row 52: Hashaton cast beside the Diamond)."""
    def card(n: str) -> clock.Card:
        return clock._card(n, catalogue)

    def gives_up(n: str) -> bool:
        return "discard your hand, sacrifice {this}: add" in " | ".join(clean(tuple(str(r) for r in ((catalogue.get(n) if catalogue is not None else None) or {}).get("rules") or ())))
    outlets = {p.name for p in seat.pieces if gives_up(p.name)} | ({name} if gives_up(name) else set())
    if not outlets or seat.hand <= 0:
        return False
    here = [(p.name, p.card) for p in seat.pieces]

    def lacks(ln: Any, cards: list[tuple[str, clock.Card]]) -> bool:
        return any(not s.free and not any(s.name == n or s.fits(n, c) for n, c in cards) for s in ln.slots)
    return any(ln.outcome == "win" and ln.only and ln.deck == seat.deck and any(s.name in outlets for s in ln.slots)
               and lacks(ln, here) and not lacks(ln, [*here, (name, card(name))]) for ln in clock.lines(catalogue))


def draws_later(name: str, catalogue: Any) -> bool:
    """A permanent whose cards come with later events (Rhystic Study, Necropotence), not as it enters."""
    card = (catalogue.get(name) if catalogue is not None else None) or {}
    return not set(card.get("types") or []) & {"Instant", "Sorcery"} and not any("enters" in str(r) and "draw" in str(r) for r in card.get("rules") or [])


def stopped(seat: clock.Seat, name: str) -> clock.Seat:
    """The seat with the spell countered: a commander goes back to the command zone and costs more."""
    return replace(seat, command=[replace(p, mana_value=p.mana_value + clock.RECAST) if p.name == name else p for p in seat.command])


@dataclass(frozen=True)
class Worth:
    gain: float                  # the pressure it brings
    turns: float                 # the seat's clock once it resolves
    before: float                # and if it does not
    line: str = ""
    missing: tuple[str, ...] = ()        # the pieces that line still needs once it resolves
    finish: bool = False                 # it is what its caster means to win with this turn, whatever the clock says of the rest


def worth(player: Any, name: str, catalogue: Any, commanders: tuple[str, ...] = (), known: frozenset[str] = frozenset(), locked: Any = frozenset(), shown: Any = None,
          raw: dict[str, Any] | None = None, taken: frozenset[str] = frozenset(), back: str = "") -> Worth:
    """``player``: the caster as the view shows it; ``known``: the hand, where it is ours. ``raw``: the caster's row on the board while
    its own turn runs: a spell it wins with now is worth the turn it takes to try again, near as the next turn's win may be. ``back``: the
    card in the caster's graveyard that this spell is aimed at and puts into play: that permanent comes, as if it had been cast (F-256,
    tr-r22 ia-seen-02 row 278: Sevinne's Reclamation for Underworld Breach passed two hands with a free counterspell)."""
    seat = clock.seat_of(player, catalogue, commanders, shown, taken)
    seat = replace(seat, full=seat.hand)            # Brainstorm is not Hashaton's outlet at cleanup, and stopping it stops nothing there
    if known:
        seat = replace(seat, known=known)
    if back and back in seat.graveyard and BACK.search(" | ".join(clean(tuple(str(r) for r in ((catalogue.get(name) if catalogue is not None else None) or {}).get("rules") or ())))):
        name = back
    w = _worth(seat, player, name, catalogue, locked, raw)
    if any(s.by for s, _free in seat.found):
        # a search in play (Wishclaw Talisman) makes a win likelier, it is none yet: it may be answered, or bring another card. So a
        # spell is worth no less than it would be without that search
        bare = _worth(replace(seat, found=tuple(f for f in seat.found if not f[0].by)), player, name, catalogue, locked, raw)
        w = max(bare, w, key=lambda x: x.gain)
    return w


def pays_out(name: str, catalogue: Any) -> bool:
    """Endless mana goes into this spell and wins. A copy of a creature brings nothing the table does not have already."""
    card = (catalogue.get(name) if catalogue is not None else None) or {}
    return "{X}" in str(card.get("mana_cost") or "") and "enter as a copy" not in " | ".join(clean(tuple(str(r) for r in card.get("rules") or ())))


def _worth(seat: clock.Seat, player: Any, name: str, catalogue: Any, locked: Any, raw: dict[str, Any] | None) -> Worth:
    without, there = stopped(seat, name), arrive(seat, name, catalogue)
    now = tonight.tonight_of(player, seat, raw)
    slow = there.hand - seat.hand if draws_later(name, catalogue) else 0
    if raw is None:
        def read_as(s: clock.Seat, out: bool) -> clock.Clock:
            return clock.read_seat(s, catalogue, locked)
    else:
        def read_as(s: clock.Seat, out: bool) -> clock.Clock:
            return tonight.read_tonight(s, catalogue, now, locked, out, slow if s is not without else 0)
    # an engine that ran before this spell wins through its outlet: the spell, when it takes the mana or finds a card, or an ability in play
    ran = raw is not None and tonight.endless(without, catalogue, locked)
    fires = pays_out(name, catalogue) or len(there.found) > len(seat.found) or there.hand - slow > seat.hand
    no = read_as(without, not ran or tonight.outlet(without, catalogue, now, locked))
    yes = read_as(there, not ran or fires or tonight.outlet(there, catalogue, now, locked))
    if any(w.brings_mana() for w, _free in there.found[len(seat.found):]):         # a mana source instead of a piece, when that is nearer
        bodies = all("creature" in w.what and not re.search(r"artifact|permanent", w.what) for w, _free in there.found[len(seat.found):] if w.brings_mana())      # it taps on the next turn
        source = clock.Piece("stack:source", "a mana source", Card(frozenset(), output=str(SOURCE)), 0, 1, False, False, bodies, False)
        yes = min(yes, read_as(replace(there, found=seat.found, pieces=there.pieces + [source]), True), key=lambda c: (c.turns, -c.pressure))
    gain = yes.pressure - no.pressure
    c = read(tuple(str(r) for r in ((catalogue.get(name) if catalogue is not None else None) or {}).get("rules") or ()))
    piece = any(s.name == name for ln in clock.lines(catalogue) if ln.id == yes.line for s in ln.slots)
    wins = yes.turns < 0 <= no.turns
    if c.output and not c.jobs and not c.fetch and not c.dig and not piece and not (wins and all(isinstance(m, clock.Fetched) for m in yes.missing)):
        # mana towards a piece that is still to be cast: that piece is what the answer is for (F-067, tr-r23 ia-fresh-15 RogSi row 319: Pact of Negation at
        # Birds of Paradise, Hullbreaker Horror still to find; F-065, ia-fresh-16 RogSi row 66: Force of Will at Lotus Petal, Basalt Monolith to come)
        gain *= clock.JUST_MANA
    # stopping it is worth what it sets them back: more lines at the same distance leave them as near as they were
    back = no.turns - yes.turns
    if not wins:
        gain *= min(1.0, max(0.0, back) / SET_BACK)
    card = (catalogue.get(name) if catalogue is not None else None) or {}
    if raw is not None and yes.turns < 0 and no.turns < 0 and (fires or turns_hand(name, seat, catalogue)):
        # the clock says they win without it, and still they cast the spell that finds or pays for the win
        return Worth(round(max(gain, DOUBT * FINISH), 3), yes.turns, no.turns, yes.line, yes.missing, True)
    if raw is not None and no.turns >= 0 and (one_turn(tuple(card.get("rules") or ())) or turns_hand(name, seat, catalogue)):
        return Worth(round(max(gain, (1 - DOUBT) * FINISH - no.pressure), 3), min(yes.turns, -DOUBT), no.turns, yes.line, yes.missing, True)
    return Worth(round(gain, 3), yes.turns, no.turns, yes.line, yes.missing)
