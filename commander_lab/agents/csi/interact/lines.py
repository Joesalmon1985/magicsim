"""The known winning lines as slots an opponent has to fill, and which card fills a slot.

The lines are the two catalogues' (data/cedh/lines.toml, data/csi/rogthras-lines.toml). A piece is recognised by its name, or by the
job it does in the line, read from its rules text: a creature that blinks others for mana, one that untaps a permanent as it enters,
a permanent that taps for three or more, one that lets creatures use their abilities at once ... So a card no catalogue names fills a
slot as well as the one it does. Rules text and catalogues only; nothing about a seat's hidden cards.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable

from ..cardfacts import identity

DATA = Path(__file__).resolve().parents[4] / "data"
SYMBOL = re.compile(r"\{([^}]+)\}")
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
TAGS = re.compile(r"<[^>]+>|&bull;?")


def clean(rules: Iterable[str]) -> tuple[str, ...]:
    """Rules lines in lower case without markup or reminder text."""
    return tuple(re.sub(r"\s+", " ", TAGS.sub(" ", re.sub(r"<i>\s*\(.*?\)\s*</i>", " ", str(r).replace("&mdash;", " — ")))).strip().lower()
                 for r in rules or ())


def mana_cost(cost: str) -> tuple[int, frozenset[str]]:
    """(total mana, colours) of a cost's symbols; {T} is not mana."""
    n, col = 0, set()
    for s in SYMBOL.findall(cost.upper()):
        if s in ("T", "Q", "X"):
            continue
        if s.isdigit():
            n += int(s)
        else:
            n += 1
            if "/" not in s and s in "WUBRG":
                col.add(s)
    return n, frozenset(col)


def activated(rules: tuple[str, ...]) -> list[tuple[str, str]]:
    """(cost, effect) of each activated ability of the permanent itself (a granted, quoted one is not its own)."""
    out = []
    for line in rules:
        m = re.match(r"^(?:[a-z' !]+ — )?((?:\{[^}]+\}|[+−-]\d+|[+-]x|tap an untapped|sacrifice|pay|discard|return|remove|exile)[^\":]*):\s*(.+)$",
                     line)
        if m and "discard this card" not in m.group(1):
            out.append((m.group(1).strip(), m.group(2).strip()))
    return out


@dataclass(frozen=True)
class Fetch:
    """A repeatable way to put a card from the library onto the battlefield."""
    mana: int
    colours: frozenset[str]
    what: str                        # the effect's own words: which cards it finds
    below_power: bool = False        # only cards with a mana value below its power
    once_a_turn: bool = False        # a planeswalker's ability

    def finds(self, card: dict[str, Any] | None) -> bool:
        if not card:
            return False
        kinds = {t.lower() for t in [*(card.get("types") or []), *(card.get("subtypes") or [])]}
        perm = not kinds & {"instant", "sorcery"}
        if "legendary" in self.what and "Legendary" not in (card.get("supertypes") or []):
            return False
        words = [w for w in ("artifact", "creature", "enchantment", "land", "dragon") if w in self.what]
        return perm and (not words or bool(kinds & set(words)))


@dataclass(frozen=True)
class Card:
    """What a permanent does, by its rules text."""
    jobs: frozenset[str]
    fetch: Fetch | None = None
    dig: tuple[int, int] | None = None     # (mana, cards seen) of a repeatable look at the library
    output: str = ""                       # mana from one tap: a number, or "creatures", "colours", "power"
    burst: bool = False                    # the mana does not come back every turn
    again: tuple[int, int, frozenset[str]] | None = None      # (mana, how many, kinds) of the others it untaps once a turn
    dig_colours: frozenset[str] = frozenset()                 # of that look's cost
    grey: bool = False                     # its mana has no colour
    draws: int = 0                         # cards it brings in a round of turns
    cheaper: int = 0                       # what the abilities of its controller's creatures cost less
    doubles: tuple[int, str] | None = None     # (mana, their kind) of a token for each creature of a kind that its controller has


KINDS = ("permanent", "land", "creature", "artifact")


def _again(rules: tuple[str, ...]) -> tuple[int, int, frozenset[str]] | None:
    """What a permanent untaps besides itself, by tapping or with a planeswalker's ability: one more use of those each turn."""
    for cost, eff in activated(rules):
        if "{t}" not in cost and not re.match(r"[+−-]?\d", cost) or "sacrifice" in cost:
            continue
        m = re.search(r"\buntap (?:up to )?(?:(one|two|three) )?(?:another |other )?target (?:legendary )?(permanent|land|creature|artifact)s?\b", eff)
        if m:
            return mana_cost(cost)[0], WORDS.get(m.group(1) or "one", 1), frozenset({m.group(2)})
        if "untap the chosen permanents" in eff:
            kinds = frozenset(k for k in KINDS if f"target {k}" in eff)
            return mana_cost(cost)[0], len(kinds), kinds
    return None


def _output(rules: tuple[str, ...]) -> tuple[str, bool]:
    best, burst = "", any("doesn't untap during your untap step" in r for r in rules)
    for cost, eff in activated(rules):
        m = re.search(r"\badd\b(.*)", eff)
        if not m or "{t}" not in cost and "sacrifice" not in cost:
            continue
        t = m.group(1).split(".")[0]
        if "for each creature" in t:
            return "creatures", burst
        if "for each color" in eff:
            return "colours", burst
        if "x mana" in t and "power" in t:
            return "power", burst
        n = len(SYMBOL.findall(t.split(" or ")[0])) or next((v for w, v in WORDS.items() if f"{w} mana" in t), 1)
        if n > int(best or 0):
            best = str(n)
            burst = burst or "sacrifice" in cost
    return best, burst


def draws(rules: tuple[str, ...]) -> int:
    from .resolve import read_spell
    return read_spell(rules, True).cards


def _grey(rules: tuple[str, ...]) -> bool:
    adds = [m.group(1) for _c, eff in activated(rules) if (m := re.search(r"\badd\b([^.]*)", eff))]
    return bool(adds) and all(set(SYMBOL.findall(a)) == {"c"} for a in adds)


DOUBLES = re.compile(r"create x \d+/\d+ (?:\w+ )*?(?P<made>\w+) creature tokens, where x is the number of (?P<had>\w+)s you control")


@lru_cache(maxsize=4096)
def read(rules: tuple[str, ...]) -> Card:
    """The card's jobs. ``rules``: the lines as the seat sees them on the battlefield (or the catalogue's)."""
    rules = clean(rules)
    jobs, fetch, dig, pips = set(), None, None, frozenset()
    doubles = None
    for cost, eff in activated(rules):
        n, col = mana_cost(cost)
        once = "sacrifice {this}" in cost
        if re.match(r"exile (another )?target creature you control, then return", eff) and not once:
            jobs.add("blink")
        m = re.match(r"search your library for (an? .+?card.*?),? (?:and )?put (?:it|that card|them) onto the battlefield", eff)
        if m and "land card" not in m.group(1) and not once and (n or not cost.startswith("{")):
            five = re.search(r"sacrifice (\w+) treasures", cost)
            fetch = Fetch(WORDS.get(five.group(1), 5) if five else n, col, m.group(1), "less than {this}'s power" in m.group(1),
                          not cost.startswith("{") and not five)
        if not once and n and not fetch:
            look = re.search(r"look at the top (\w+) cards.*onto the battlefield", eff)
            if look:
                dig, pips = (n, WORDS.get(look.group(1), 1)), col
            elif re.search(r"reveal the top card of your library|^draw a card|^each player draws", eff):
                dig, pips = (n, 1), col
        if n and "{t}" not in cost and "sacrifice" not in cost and (m := DOUBLES.match(eff)) and m["made"] == m["had"]:
            doubles = (n, m["made"])
        if re.match(r"untap \{this\}", eff) and n:
            jobs.add(f"untaps itself for {n}")
        if "{t}" in cost and re.search(r"untap two other target legendary", eff):
            jobs.add("untaps two")
        if cost == "tap an untapped creature you control" and "untap target basic land" in eff:
            jobs.add("creatures untap a land")
    text = " | ".join(rules)
    if re.search(r"whenever \{this\} enters[^|]*?\buntap (target|up to \w+) (permanent|lands?)", text):
        jobs.add("untaps on entering")
    if re.search(r"whenever you tap a (nonland )?permanent for mana, add|if you tap a permanent for mana, it produces", text):
        jobs.add("multiplies mana")
    if "it produces three times as much" in text:
        jobs.add("triples mana")
    if re.search(r"creatures you control have \"\{t\}: add", text):
        jobs.add("creatures make mana")
    if re.search(r"activate abilities of creatures you control as though those creatures had haste|creatures you control have haste", text):
        jobs.add("abilities at once")
    if re.search(r"cards? in your graveyard has escape", text):
        jobs.add("escape")
    if re.search(r"activated abilities of artifacts can't be activated", text):
        jobs.add("artifact lock")
    if re.search(r"activated abilities of creatures can't be activated", text):
        jobs.add("creature lock")
    if "control your opponents while they're searching their libraries" in text:
        jobs.add("search lock")
    less = re.search(r"activated abilities of creatures you control cost \{(\d)\} less", text)
    out, burst = _output(rules)
    if (out in ("creatures", "colours", "power") or out.isdigit() and int(out) >= 3) and "sacrifice" not in " ".join(c for c, _ in activated(rules)):
        jobs.add("taps for many")
    return Card(frozenset(jobs), fetch, dig, out, burst, _again(rules), pips, _grey(rules), draws(rules), int(less.group(1)) if less else 0, doubles)


@dataclass(frozen=True)
class Slot:
    name: str                        # the catalogue's card
    jobs: frozenset[str] = frozenset()
    free: bool = False               # not cast (discarded): its mana value is no cost
    yard: bool = False               # it has to lie in the graveyard

    def fits(self, name: str, card: Card) -> bool:
        return name == self.name or bool(self.jobs & card.jobs)


@dataclass(frozen=True)
class Line:
    id: str
    outcome: str
    slots: tuple[Slot, ...]
    colours: frozenset[str]
    deck: str = ""                   # the deck the catalogue took it from
    from_graveyard: bool = False     # its cards may lie in the graveyard (one of them lets them be cast from there)
    also: frozenset[str] = frozenset()       # other decks known for it
    mana: int = 0                    # what it takes besides its pieces
    life: int = 0                    # the life it needs at least
    only: bool = False               # it counts for its deck alone
    hand: int = 0                    # the cards its player needs in hand at least

    def of(self, deck: str) -> bool:
        return deck == self.deck or deck in self.also


# the jobs by which another card may take a piece's place; a card's other jobs (Kinnan digs as well) do not put it in a line
IN_LINE = frozenset({"blink", "untaps on entering", "multiplies mana", "creatures make mana", "creatures untap a land", "abilities at once",
                     "taps for many", "triples mana", "untaps itself for 3", "untaps itself for 4"})
# where a card has one of these the line rests on it: Grim Monolith's {4} is paid back by three times the mana, not by one more
DECISIVE = frozenset({"triples mana", "untaps itself for 3", "untaps itself for 4"})
CLASS_PIECES = ("blue land", "basic land")      # rogthras-lines.toml: any land of the kind; every deck has one


def _added() -> dict[str, Any]:
    with (DATA / "csi/six-lines.toml").open("rb") as h:
        return tomllib.load(h)


def _build(cat: Any) -> tuple[Line, ...]:
    out, seen = [], set()
    added = _added()
    for f, key, kinds in ((DATA / "cedh/lines.toml", "outcome", ("win", "engine")), (DATA / "csi/rogthras-lines.toml", "kind", ("engine",))):
        with f.open("rb") as h:
            rows = tomllib.load(h).get("lines", [])
        for row in rows:
            if row.get(key) not in kinds:
                continue
            slots, col = [], set()
            for name in row.get("pieces", []):
                if name in CLASS_PIECES:
                    continue
                c = (cat.get(name) if cat is not None else None) or {}
                col |= set(c.get("color_identity") or [])
                types = set(c.get("types") or [])
                jobs = read(tuple(c.get("rules") or ())).jobs & IN_LINE if types and not types & {"Instant", "Sorcery"} else frozenset()
                slots.append(Slot(name, jobs & DECISIVE or jobs))
            if not any("blink" in s.jobs for s in slots):
                # any big source serves a line that untaps whatever it likes; Snap and Oboro Breezecaller untap a land
                slots = [Slot(s.name, s.jobs - {"taps for many"}) for s in slots]
            sig = tuple(sorted((s.name if not s.jobs else "", tuple(sorted(s.jobs))) for s in slots))
            if len(slots) < 2 or sig in seen:
                continue                    # Bloom Tender, Gaea's Cradle and Selvala fill one slot of one line
            seen.add(sig)
            out.append(Line(str(row["id"]), "win" if row.get(key) == "win" else "engine", tuple(slots), frozenset(col), str(row.get("deck") or "rogthras"),
                            any("escape" in read(tuple(((cat.get(s.name) if cat is not None else None) or {}).get("rules") or ())).jobs
                                for s in slots), frozenset(d for d, v in added["decks"].items() if row["id"] in v["also"])))
    for row in added["lines"]:
        slots = tuple(Slot(n, frozenset(), n in row.get("free", ()), n in row.get("yard", ())) for n in row["pieces"])
        col = {x for n in row["pieces"] for x in ((cat.get(n) if cat is not None else None) or {}).get("color_identity") or []}
        out.append(Line(row["id"], row["outcome"], slots, frozenset(col), row["deck"], mana=row.get("mana", 0), life=row.get("life", 0), only=True, hand=row.get("hand", 0)))
    return tuple(out)


class Tables:
    """What is worked out once from a catalogue. It is kept on the catalogue itself and goes with it: no table of this module
    outlives a game, and none is found by an address."""

    def __init__(self, catalogue: Any):
        cards = getattr(catalogue, "cards", None) or (catalogue if isinstance(catalogue, dict) else {})
        self.lines = _build(catalogue)
        self.hand_mana = {d: float(v["hand_mana"]) for d, v in _added()["decks"].items()}
        self.permanents = tuple((str(c.get("name") or n), c, read(tuple(c.get("rules") or ()))) for n, c in sorted(cards.items())
                                if isinstance(c, dict) and not {"Instant", "Sorcery"} & set(c.get("types") or []))
        self.fillers: dict[tuple, tuple] = {}


def _tables(catalogue: Any) -> Tables:
    t = getattr(catalogue, "_line_tables", None)
    if t is None:
        t = Tables(catalogue)
        if hasattr(catalogue, "__dict__"):
            catalogue._line_tables = t
    return t


def lines(catalogue: Any) -> tuple[Line, ...]:
    return _tables(catalogue).lines


def hand_mana(catalogue: Any, deck: str) -> float:
    """What one unknown card of this deck's hand nets in mana on the turn it is played."""
    return _tables(catalogue).hand_mana.get(deck, 0.0)


def fillers(catalogue: Any, slot: Slot, colours: frozenset[str]) -> tuple[tuple[str, dict[str, Any]], ...]:
    """The known cards of these colours that fill the slot: what a deck may hold, never what this one does."""
    t = _tables(catalogue)
    key = (slot, colours)
    if key not in t.fillers:
        t.fillers[key] = tuple((n, c) for n, c, k in t.permanents if slot.fits(n, k) and identity(n, catalogue) <= colours)
    return t.fillers[key]
