"""One reading of a card (brief v9 section 3, docs/cedh/architecture/CARD-FACTS.md): its colours, the ways to cast it without mana, and what
it can do, each capability with its costs, needs, targets and outcome. ``facts(name, catalogue)`` for a name, ``of(card)`` for an entry.

Read from the rules text; ``cardfacts`` keeps the table of what stops a spell, which a test holds against the text. The only facts by name
are in ``INDICATOR``, each with its reason. Nothing here weighs a card or chooses a play, and what the mana of a payment must be is another
question (model.card_cost). The old readers ask here while the part ``card_facts`` is on (parts.py).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from functools import lru_cache
from types import MappingProxyType
from typing import Any

WUBRG = "WUBRG"
LETTER = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}
CARD_TYPES = ("Artifact", "Battle", "Creature", "Enchantment", "Instant", "Land", "Planeswalker", "Sorcery")
PERMANENTS = tuple(t for t in CARD_TYPES if t not in ("Instant", "Sorcery"))
NUMBER = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}

# Overrides: a colour the card shows as a printed indicator, which neither its cost nor its rules text says: (colours, reason)
INDICATOR = {"Rograkh, Son of Rohgahh": ("R", "cost {0}, and the catalogue gives him no identity"),
             "Dryad Arbor": ("G", "a land, and lands are colourless whatever mana they make; this one is green")}


@dataclass(frozen=True)
class Filter:
    """The cards that words like "a green creature card with mana value X or less" allow. Every field that is set must hold."""
    any_of: tuple[str, ...] = ()        # card types and subtypes, one of which it has; () any card
    must: tuple[str, ...] = ()          # supertypes: Basic, Legendary
    never: tuple[str, ...] = ()         # card types and subtypes it may not have: Human
    colour: str = ""
    most: int | None = None             # the greatest mana value
    equal: int | None = None            # this mana value and no other
    x: bool = False                     # up to the X paid
    same: bool = False                  # the mana value of the searching card itself
    costs: tuple[str, ...] = ()         # these mana costs: {0}, {1}
    mana_ability: bool = False

    def allows(self, card: CardFacts, x: int | None = None, own: int | None = None) -> bool:
        """``x`` the X paid and ``own`` the searching card's mana value; None: not asked."""
        kinds, mv = card.types | card.subtypes, card.mana_value
        return not (self.any_of and not kinds & set(self.any_of) or set(self.must) - card.supertypes or kinds & set(self.never)
                    or self.colour and self.colour not in card.colours or self.most is not None and mv > self.most
                    or self.equal is not None and mv != self.equal or self.x and x is not None and mv > x
                    or self.same and own is not None and mv != own or self.costs and card.mana_cost not in self.costs
                    or self.mana_ability and not card.can("mana", zone="battlefield", timing="ability"))


@dataclass(frozen=True)
class Cost:
    kind: str                           # mana, life, tap, sacrifice, discard, exile, return, other
    what: str = ""                      # the mana symbols, or the words for what is given up
    amount: int = 1


@dataclass(frozen=True)
class Way:
    """A way to cast the card that takes no mana."""
    costs: tuple[Cost, ...] = ()
    needs: str = ""                     # "commander", "their turn", "you control a swamp", "three spells of an opponent"
    fuel: Filter | None = None          # the cards of the hand it exiles, or the creature it sacrifices
    later: str = ""                     # mana owed at our next upkeep


@dataclass(frozen=True)
class Capability:
    kind: str                           # mana, search, stop, stop_ability, redirect, silence, remove
    zone: str = "hand"                  # where the card is when it does this: hand (cast from it counts), battlefield
    timing: str = ""                    # instant, sorcery, enters, cast, ability, loyalty, chapter, trigger, static, transmute
    needs: str = ""                     # what must be there first: "delirium", or "creature" where it is our creatures that get the ability
    costs: tuple[Cost, ...] = ()        # beyond casting the card
    targets: tuple[Filter, ...] = ()    # what it finds or stops: any one of these allows it; () says nothing about it
    amount: int = 1                     # mana, or cards found; 0 when it depends on the board
    colours: frozenset[str] = frozenset()       # of the mana, C included
    to: str = ""                        # where a found card goes: hand, top, battlefield, graveyard
    limits: tuple[str, ...] = ()        # "opponents' lands", "imprinted card", "chosen by an opponent", "random discard", "enters tapped", ...


@dataclass(frozen=True)
class CardFacts:
    name: str
    types: frozenset[str] = frozenset()
    subtypes: frozenset[str] = frozenset()
    supertypes: frozenset[str] = frozenset()
    mana_cost: str = ""
    mana_value: int = 0
    colours: frozenset[str] = frozenset()       # the card's own: Phyrexian mana counts, devoid has none
    ways: tuple[Way, ...] = ()
    capabilities: tuple[Capability, ...] = field(default=(), repr=False)

    def can(self, kind: str, **want: Any) -> tuple[Capability, ...]:
        return tuple(c for c in self.capabilities if c.kind == kind and all(getattr(c, k) == v for k, v in want.items()))

    def finds(self, card: CardFacts, x: int | None = None, met: bool = True) -> bool:
        """A search of this card may find that one. ``met``: what the search needs is there (delirium); False leaves out one that needs something."""
        return any(f.allows(card, x, self.mana_value) for c in self.can("search") if met or not c.needs for f in c.targets)

    def stops(self, spell: CardFacts) -> bool:
        return any(f.allows(spell) for c in self.can("stop") for f in c.targets)

    def answers(self) -> tuple[Capability, ...]:
        """What it does from the hand, at any time, against an opponent's play."""
        return tuple(c for c in self.capabilities if c.kind in ("stop", "stop_ability", "redirect", "silence", "remove")
                     and c.zone == "hand" and c.timing != "sorcery")

    def land_colours(self) -> frozenset[str]:
        """What it taps for by itself, C included."""
        return frozenset(x for c in self.can("mana", zone="battlefield", timing="ability") for x in c.colours)


class Same:
    """An object as part of a cache key: this very one, held so that no other takes its id."""
    __slots__ = ("of",)

    def __init__(self, of: Any) -> None:
        self.of = of

    def __hash__(self) -> int:
        return id(self.of)

    def __eq__(self, other: Any) -> bool:
        return self.of is other.of


_NONE = MappingProxyType({})


def facts(name: str, catalogue: Any) -> CardFacts:
    return _named(name, Same(catalogue)) if catalogue is not None else of(None)


@lru_cache(maxsize=1 << 13)
def _named(name: str, catalogue: Same) -> CardFacts:
    return of(catalogue.of.get(name))


def of(card: dict[str, Any] | None) -> CardFacts:
    """The facts of a catalogue entry; of a card nobody knows, none."""
    return _of(Same(card if card else _NONE))


@lru_cache(maxsize=1 << 14)
def reach(tutor: str, card: str, catalogue: Same) -> bool | None:
    """Whether the tutor can find the card at all; None when the catalogue does not know the tutor as one."""
    t = facts(tutor, catalogue.of)
    return t.finds(facts(card, catalogue.of)) if t.can("search") else None


# ---- reading ---------------------------------------------------------------------------------------------------------------------------

def _plain(rule: Any) -> str:
    """A rules line without markup and reminder text, but with a reminder that is the only place of its search (transmute)."""
    t = str(rule).replace("’", "'").replace("&mdash;", " - ").replace("&bull", " ")
    if not t.lower().startswith("transmute"):
        t = re.sub(r"<i>\s*\(.*?\)\s*</i>", " ", t)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t)).strip()


@lru_cache(maxsize=1 << 13)
def _of(card: Same) -> CardFacts:
    c = card.of
    name, cost = str(c.get("name") or ""), str(c.get("mana_cost") or "")
    kinds = [frozenset(c.get(k) or ()) for k in ("types", "subtypes", "supertypes")]
    rules = tuple(_plain(r) for r in c.get("rules") or ())
    return CardFacts(name, *kinds, cost, int(c.get("mana_value") or 0), _colours(name, cost, kinds[0], rules, c.get("color_identity") or ()),
                     tuple(_ways(cost, kinds[0], rules)), tuple(_capabilities(c, name, kinds[0], rules)))


def _colours(name: str, cost: str, types: frozenset, rules: tuple[str, ...], identity: Any) -> frozenset[str]:
    if name in INDICATOR:
        return frozenset(INDICATOR[name][0])
    if any(r.lower().startswith("devoid") for r in rules):
        return frozenset()
    if cost not in ("", "{0}"):
        return frozenset(x for x in WUBRG if x in cost)
    return frozenset() if types & {"Land", "Artifact"} else frozenset(identity)      # a spell for {0} shows its colour otherwise: Pact of Negation


def _costs(text: str) -> tuple[Cost, ...]:
    """The parts of an activation cost: '{1}, {T}, Sacrifice {this}'."""
    out = []
    for part in (p.strip() for p in text.split(",")):
        low = part.lower()
        if low == "{t}":
            out.append(Cost("tap"))
        elif re.fullmatch(r"(?:\{[^}]+\})+", part) and low != "{q}":
            out.append(Cost("mana", part))
        elif m := re.match(r"pay (\d+) life", low):
            out.append(Cost("life", amount=int(m[1])))
        elif m := re.match(r"(sacrifice|discard|exile|return) (.+)", low):
            out.append(Cost(m[1], m[2]))
        elif low:
            out.append(Cost("other", part))
    return tuple(out)


_PITCH = re.compile(r"exile (an?|two) (white|blue|black|red|green) cards? from your hand(?: rather than pay|\.?$)")
_BODY = re.compile(r"you may sacrifice a nontoken (white|blue|black|red|green) creature rather than pay")
_RETURN = re.compile(r"you may return (an? [\w ]+) you control to its owner's hand rather than pay")
_LIFE = re.compile(r"pay (\d+) life(?: and [^.]*)? rather than pay")
_CROWD = re.compile(r"if an opponent cast (\w+) or more spells this turn, you may pay \{0\} rather than pay this")
_OWED = re.compile(r"at the beginning of your next upkeep, pay ((?:\{[^}]+\})+)")


def _ways(cost: str, types: frozenset, rules: tuple[str, ...]) -> list[Way]:
    out = []
    pips = re.findall(r"\{([^}]+)\}", cost)
    if pips and "Land" not in types and all(p == "0" or p.endswith("/P") for p in pips):
        life = 2 * sum(p != "0" for p in pips)
        later = next((m[1].upper() for r in rules if (m := _OWED.search(r.lower()))), "")
        out.append(Way((Cost("life", amount=life),) if life else (), later=later))
    for low in (r.lower() for r in rules):
        needs = "commander" if low.startswith("if you control a commander, ") else "their turn" if low.startswith("if it's not your turn, ") else \
            m[1] if (m := re.match(r"if (you control [^,]+), ", low)) else ""
        life = tuple(Cost("life", amount=int(m[1])) for m in [_LIFE.search(low)] if m)
        if (m := _PITCH.search(low)) and (low.startswith("evoke") or "rather than pay this" in low):
            out.append(Way((*life, Cost("exile", f"{m[2]} card", NUMBER[m[1]])), needs, Filter(colour=LETTER[m[2]])))
        elif needs == "commander" and "cast this spell without paying its mana cost" in low:
            out.append(Way((), needs))
        elif m := _BODY.search(low):
            out.append(Way((Cost("sacrifice", f"{m[1]} creature"),), needs, Filter(("Creature",), colour=LETTER[m[1]])))
        elif m := _RETURN.search(low):
            out.append(Way((Cost("return", m[1]),), needs))
        elif m := _CROWD.search(low):
            out.append(Way((), f"{m[1]} spells of an opponent"))
        elif life and "rather than pay this" in low:
            out.append(Way(life, needs))
    return out


_SEARCH = re.compile(r"search your library(?: and/or graveyard)? for (up to \w+|an?|any|two|three|four) "
                     r"([^.]*?\bcards?\b(?: (?:with|that|or)(?:(?!, | and (?:put|reveal))[^.])*)?)", re.I)


@lru_cache(maxsize=1024)
def filters(phrase: str) -> tuple[Filter, ...]:
    """What "artifact card with a mana ability or a basic land card" allows; any one of them is enough."""
    out = []
    for part in re.split(r"\bor (?=an? )", re.sub(r"^(?:an?|any) ", "", phrase.strip())):
        what, _, limit = re.sub(r"^an? ", "", part.strip()).partition("card")
        words = re.findall(r"[\w-]+", what)
        kinds, low = [w.capitalize() for w in words], limit.lower()
        never = tuple(w[4:].capitalize() for w in words if w.lower().startswith("non-"))
        m = re.search(r"mana value (\d+)( or less)?", low)
        out.append(Filter(
            PERMANENTS if "Permanent" in kinds else tuple(k for k, w in zip(kinds, words) if k not in ("Basic", "Legendary", "Or", "And", "Up", "To", "X")
                                                          and w.lower() not in LETTER and w.lower() not in NUMBER and not w.lower().startswith("non-")),
            tuple(k for k in kinds if k in ("Basic", "Legendary")), never, next((LETTER[w.lower()] for w in words if w.lower() in LETTER), ""),
            most=int(m[1]) if m and m[2] else None, equal=int(m[1]) if m and not m[2] else None, x="mana value x or less" in low,
            same="same mana value" in low, costs=tuple(re.findall(r"\{\d+\}", low)) if "mana cost" in low else (), mana_ability="mana ability" in low))
    return tuple(out)


def _searches(line: str, timing: str, costs: tuple[Cost, ...], whole: str, loyalty: Any) -> list[Capability]:
    out = []
    for m in _SEARCH.finditer(line):
        rest = line[m.end():].lower()
        to = next((t for t, w in (("top", "on top"), ("battlefield", "onto the battlefield"), ("hand", "into your hand"), ("graveyard", "into your graveyard"))
                   if w in rest), "")
        want = filters(m[2])
        if timing == "loyalty" and str(loyalty or "").isdigit():              # X is loyalty here: no more than it enters with
            want = tuple(replace(f, x=False, most=int(loyalty)) if f.x else f for f in want)
        given = tuple(Cost(k, w) for k, w in re.findall(r"(sacrifice|discard) (an? (?:artifact|land|creature|card)|a card at random)", whole) if k == "sacrifice")
        limits = tuple(w for w, t in (("chosen by an opponent", "target opponent chooses"), ("random discard", "discard a card at random")) if t in whole)
        limits += tuple(f"{x.upper()} spent on it" for x in re.findall(r"\bif ((?:\{\w\})+) was spent", line[:m.start()], re.I))
        n = m[1].lower().split()[-1]
        needs = "delirium" if "delirium" in line[:m.start()].lower() else ""
        out.append(Capability("search", "battlefield" if timing not in ("instant", "sorcery", "cast") else "hand", timing, needs,
                              costs + (given if timing in ("instant", "sorcery") else ()), want, NUMBER.get(n, 1 if n == "any" else 0), to=to, limits=limits))
    return out


_LINE = re.compile(r"^((?:\{|sacrifice|discard|exile|tap |pay |remove|return|[-+−]?(?:\d+|X)\b)[^:\"]*): (.+)$", re.I)
_GRANT = re.compile(r"^(.*?)\b(?:have|has|gains?) \"(.+)\"", re.I)


_LIMITS = (("opponents' lands", "could produce"), ("imprinted card", "exiled card"), ("commander's identity", "commander's color"), ("chosen colour", "chosen color"),
           ("colours of our permanents", "among permanents you control"), ("colours of our legends", "among legendary creatures"), ("spent on some spells only", "spend this mana only"),
           ("only under a condition", "activate only"), ("more under a condition", "instead"))


def _mana(effect: str) -> tuple[int, frozenset[str], tuple[str, ...]] | None:
    """What an effect adds: (how much, 0 where the board says; of which colours; on what that depends)."""
    limits = tuple(w for w, t in _LIMITS if t in effect.lower())
    m = re.search(r"\badds? (.+)", re.split(r"\bif [^.]*\binstead\b", effect, flags=re.I)[0], re.I)
    if not m or not re.search(r"\{[WUBRGC]\}|\bmana\b", m[1]):
        return None
    said, low = m[1], m[1].lower()
    run = re.match(r"(?:\{[WUBRGC]\})+", said)
    amount = 0 if "for each" in effect.lower() else run[0].count("{") if run else NUMBER.get(low.split()[0], 0)
    if re.search(r"any (?:one )?color|any combination of colors|(?:exiled card's|that|the chosen) colors?|any type", low):
        return amount, frozenset(WUBRG), limits
    return amount, frozenset(re.findall(r"\{([WUBRGC])\}", said.split(". ")[0])), limits


_REMOVE = re.compile(r"\b(?:destroy|exile|return|gain control of|exchange control of [^.]*? and) (?:up to (?:one|two) )?(?:another )?target (?:spell or )?"
                     r"((?:non\w+ |blue |attacking |tapped )*(?:permanent|artifact|creature|enchantment|planeswalker|land)s?\b(?! card)[^.]*)")
_SHRINK = re.compile(r"target creature gets -\d+/-\d+|deals \d+ damage to (?:any target|(?:up to one )?target creature)")
_HUSH = re.compile(r"\b(?:opponents|target player) can't cast (?:noncreature )?spells this turn")


def _removes(line: str) -> bool:
    """A permanent of an opponent goes, if only until the end of the turn; one that comes back at once is a flicker."""
    low = line.lower()
    m = _REMOVE.search(low)
    return bool(_SHRINK.search(low)) or m is not None and "you control" not in m[1][:30] \
        and ("return it to the battlefield" not in low or "beginning of the next end step" in low) and not re.search(r"return target [^.]*from ", low)


def _stop(kinds: tuple[str, ...]) -> Filter:
    """``cardfacts.COUNTERS``' words for a spell it can stop."""
    k = kinds[0]
    return Filter() if k == "any" else Filter(never=("Creature",)) if k == "noncreature" else Filter(colour="U") if k == "blue" else \
        Filter(equal=int(k[2:])) if k.startswith("mv") else Filter(kinds)


def _capabilities(card: dict, name: str, types: frozenset, rules: tuple[str, ...]) -> list[Capability]:
    from .cardfacts import ABILITY_COUNTERS, COUNTER_BODIES, COUNTERS, REDIRECTS
    out, spell = [], "instant" if "Instant" in types else "sorcery" if "Sorcery" in types else ""
    flash = any(r.lower() == "flash" for r in rules)
    whole = " ".join(rules).lower()
    if kinds := COUNTERS.get(name) or COUNTER_BODIES.get(name):
        out.append(Capability("stop", timing=spell or "enters", targets=(_stop(kinds),)))
    if name in ABILITY_COUNTERS:
        out.append(Capability("stop_ability", timing=spell or "enters"))
    if name in REDIRECTS:
        out.append(Capability("redirect", timing=spell))
    for r in rules:
        granted = _GRANT.match(r)
        who = "" if not granted or "{this}" in granted[1] else "creature" if "creature" in granted[1].lower() else "granted"
        line = granted[2] if granted else re.sub(r"^[A-Z][\w' ,]* - (?=\{|When|At |Search)", "", r)          # a chapter's number, an ability word
        m, low = _LINE.match(line), line.lower()
        costs, effect = (_costs(m[1]), m[2]) if m else ((), line)
        timing = "loyalty" if m and re.match(r"^[-+−]", m[1]) else "ability" if m else "chapter" if re.match(r"[IV]+(?:, [IV]+)* - ", r) else spell or (
            "enters" if "when {this} enters" in low else "cast" if low.startswith("when you cast this") else "trigger" if re.match(r"when|at ", low) else "static")
        discard = "discard this card" in low
        if low.startswith("transmute"):
            t = re.match(r"transmute ((?:\{[^}]+\})+)", low)
            out += [Capability("search", timing="transmute", costs=(Cost("mana", t[1].upper()), Cost("discard", "this card")), targets=c.targets, to=c.to)
                    for c in _searches(line, "sorcery", (), "", None)]
            continue
        out += _searches(effect, timing, costs, whole, card.get("loyalty"))
        hand = any(c.kind in ("exile", "discard") and "from your hand" in c.what for c in costs)
        if (made := _mana(effect)) and (m or spell or timing == "trigger"):
            tapped = ("may enter tapped" if card.get("enters_tapped_conditional") or "you may pay 2 life" in whole else "enters tapped",) if card.get("enters_tapped") else ()
            out.append(Capability("mana", "hand" if spell or hand and "this" in costs[-1].what else "battlefield",
                                  (spell or "static") if who else timing, who, costs, amount=made[0], colours=made[1], limits=made[2] + tapped))
        if _HUSH.search(low):
            out.append(Capability("silence", "hand" if spell else "battlefield", timing, costs=costs))
        if _removes(effect):
            out.append(Capability("remove", "hand" if spell or discard else "battlefield", "instant" if discard else timing, costs=costs))
    return out if not flash else [c if c.timing != "enters" else replace(c, timing="instant", zone="hand") for c in out]


__all__ = ["Capability", "CardFacts", "Cost", "Filter", "INDICATOR", "Same", "Way", "facts", "filters", "of", "reach"]
