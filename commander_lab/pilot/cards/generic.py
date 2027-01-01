"""Cards nobody has described: read from the engine's rules text into the same vocabulary, or said to be unread.

The catalogue (cost, types, rules of the engine's cards) is a file made from the engine; the board gives no types.
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from . import from_grave, phrases
from .card import Card, TABLE, make
from .clauses import count_of
from .clauses_standing import from_level
from .manatext import mana
from .nouns import token_card
from .statics_more import across
from .vocabulary import (ACTIVATE, ANY, ARTIFACT, Ability, CAST, CREATURE, Counter, Damage, EACH, ENCHANTMENT, EntersWith,
                         EntersOnlyIf, EntersTapped, Filter, Forbid, If, LAND, NONCREATURE, OPPONENTS, PLANESWALKER, PayLife, Protection, Sacrifice, StaysTapped, TapSelf, Tax, Unsaid, YOU, of)

_CATALOGUE = Path(__file__).resolve().parents[3] / "data" / "catalogue"
KINDS = {"artifacts": ARTIFACT, "creatures": CREATURE, "enchantments": ENCHANTMENT, "lands": LAND, "planeswalkers": PLANESWALKER}
_KEYWORDS = {"flash", "haste", "flying", "reach", "defender", "vigilance", "trample", "menace", "deathtouch", "lifelink",
             "indestructible", "hexproof", "shroud", "convoke", "delve", "storm", "first strike", "double strike", "decayed"}


@lru_cache(maxsize=1)
def catalogue() -> dict[str, dict]:
    """The engine's own data of the cards it was asked about, by name."""
    out: dict[str, dict] = {}
    for f in (*filter(None, [os.environ.get("COMMANDER_LAB_MORE_CARDS", "").replace("\\", "/")]), "battle-box-generic.json", "battle-box-162.json", "staple-v1.json", "lab-decks-v1.json"):
        path = Path(f) if "/" in f else _CATALOGUE / f
        if path.exists():
            cards = json.loads(path.read_text(encoding="utf-8"))["cards"]
            out.update({c["name"]: c for c in (cards if isinstance(cards, list) else cards.values())})
    for side in other_sides().values():
        out.setdefault(side["name"], side)
    return out


@lru_cache(maxsize=1)
def other_sides() -> dict[str, dict]:
    """By the name of a double-faced card, the side it can also be played as."""
    path = _CATALOGUE / "other-sides.json"
    return json.loads(path.read_text(encoding="utf-8"))["sides"] if path.exists() else {}


def find(name: str, rules: tuple[str, ...] = (), cost: str = "", power: str | None = None, toughness: str | None = None,
         *, land: bool = False) -> Card:
    """The card of this name: from the table, else read from its text (what the prompt shows, else the catalogue)."""
    if name.startswith("token|"):
        return token_card(name)
    name = name.removesuffix(" Token")                                        # the engine's word for it: "Goblin Token" is the Goblin we made
    return _described(name) or _read(name, tuple(rules), cost or "", power, toughness, land)


def called(name: str) -> str:
    """A card's name as we write it, whichever way the engine or a list does; any other word stays as it is."""
    name = name.removesuffix(" Token")
    card = None if name in TABLE else _described(name)
    return name if card is None else card.name


def in_plain_letters(name: str) -> str:
    """As the engine writes it: "Lim-Dul", "Eowyn"."""
    return "".join(c for c in unicodedata.normalize("NFKD", name.replace("\u2019", "'")) if not unicodedata.combining(c))


@lru_cache(maxsize=None)
def _described(name: str) -> Card | None:
    """The card in the table: by its name, or that without accents and capitals, or by the first half of "one // other"."""
    whole = _key(name)
    return TABLE.get(name) or _keys().get(whole) or _keys().get(whole.split("/")[0].strip())


@lru_cache(maxsize=1)
def _keys() -> dict[str, Card]:
    out = {_key(half): c for n, c in TABLE.items() for half in n.split("//")}
    return {**out, **{_key(n): c for n, c in TABLE.items()}}


def _key(name: str) -> str:
    return " ".join(in_plain_letters(name).casefold().split())


@lru_cache(maxsize=4096)
def _read(name: str, rules: tuple[str, ...], cost: str, power: str | None, toughness: str | None, land: bool) -> Card:
    row = catalogue().get(name) or {}
    lines = [plain(r) for r in (rules or tuple(row.get("rules") or ()))]
    types = " ".join([*row.get("supertypes", ()), *row.get("types", ())]) or _guess_types(lines, power, land)
    parts: dict[str, list] = {k: [] for k in ("abilities", "static", "enters", "cast", "triggers", "ways", "extra", "modes", "choose", "all_if", "keywords")}
    keywords: set[str] = set()
    spell = types in ("Instant", "Sorcery")
    later: list[str] = []                                  # what speaks of another line waits for it
    level, sizes = 0, {}                                   # a Class: the level its following lines come with
    for line in lines:
        if level:
            from_level(parts, sizes, level)
        sizes = {k: len(parts[k]) for k in ("static", "triggers", "abilities")}
        if bought := re.fullmatch(r"(?:\{\w\})+: Level (\d)", line):
            level, sizes["abilities"] = int(bought[1]), sizes["abilities"] + 1      # the price itself is not gated
        words = {w.strip().lower() for w in line.split(",")}
        if words and words <= _KEYWORDS:
            keywords |= {w.replace(" ", "_") for w in words}
        elif re.match(r"When (?:\{this\} leaves the battlefield, return the exiled|you cycle this card)", line):
            later.append(line)
        elif line and not _line(line, parts, spell) and not phrases.read(line, parts, spell):
            parts["static"].append(Unsaid(line[:120], helps=not spell and _only_helps(line)))
    if level:
        from_level(parts, sizes, level)
    for line in later:
        if not across(line, parts) and not phrases.read(line, parts, spell):
            parts["static"].append(Unsaid(line[:120], helps=not spell and _only_helps(line)))
    keywords |= set(parts.pop("keywords"))
    if "Planeswalker" in types and row.get("loyalty"):
        parts["enters"].append(EntersWith("loyalty", count_of(str(row["loyalty"]))))         # printed in the corner, not in the text
    chosen, all_if = parts.pop("choose"), parts.pop("all_if")
    if "Creature" not in types and power is not None and row:
        types += " Creature"                                 # an animated land or artifact
    pt = f"{_int(power or row.get('power'))}/{_int(toughness or row.get('toughness'))}" if "Creature" in types else None
    subtypes = " ".join(row.get("subtypes") or ())
    back = other_sides().get(name) or {}
    return make(name, cost or row.get("mana_cost") or (None if row else ""), f"{types} - {subtypes}", pt=pt, keywords=" ".join(keywords),
                known=False, choose=chosen[0][1] if chosen else 1, choose_least=max(chosen[0][0], 1) if chosen else 1, choose_all_if=all_if[0] if all_if else None, back=back["name"] if "Land" in back.get("types", ()) else "", **parts)


_HARM = re.compile(r"you lose|you discard|sacrifice|skip|can't|each player|all players|damage to you|unless|if you don't|(?:exile|return|tap) (?:\{this\}|it)|doesn't untap|"
                   r"opponents? (?:may|draws?|gains?|creates?|chooses?|gets?)|that player|must|any player|lose the game|loses the game|more to (?:cast|activate)|additional cost|instead", re.I)


def _only_helps(line: str) -> bool:
    """What we may leave unread on a permanent of ours: an ability nobody has to use, and a trigger or static that names no harm to its controller."""
    cost, colon, _ = line.partition(": ")
    optional = bool(colon) and not re.match(r"(?:When|Whenever|At|As|If) ", line) and bool(re.search(r"\{[^}]+\}|^[+0-]\d*$|^(?:Sacrifice|Pay|Discard|Exile|Tap|Remove|Return) ", cost))
    return optional or not _HARM.search(line)


def _guess_types(lines: list[str], power: str | None, land: bool) -> str:
    if power is not None:
        return "Creature"
    return "Land" if land or (lines and all(line.startswith("{T}") for line in lines)) else "Artifact"


def _int(v: object) -> int:
    m = re.match(r"-?\d+", str(v or 0))
    return int(m.group()) if m else 0


def plain(rule: str) -> str:
    """Without tags and remarks. In a game the engine shows a line break as ": ", after a full stop or the dash of "choose one -"; and it adds
    what it has counted ("Creatures you control: 3")."""
    line = re.sub(r"\s+", " ", re.sub(r"<i>.*?</i>|<[^>]+>|\((?:[^()]*)\)", " ", rule).replace("&mdash;", "-")).strip()
    line = re.sub(r"(?<=[.\"\u201d-])(?: ?:)+(?= |$)", "", line)
    line = re.sub(r"^(STATION \d+\+) ?: ", r"\1 ", line)
    return "" if line == ":" or re.fullmatch(r"[A-Z][^{}.]*: \d+", line) else line


def _line(line: str, parts: dict[str, list], spell: bool) -> bool:
    """Read one line of text; False if it says something the reader does not know."""
    if (used := from_grave.line(line)) is not None:
        parts["abilities"].append(used)
        return True
    cost, colon, effect = line.partition(": ")
    if colon and "Add " in effect or "add one mana of that color" in effect:
        return _source(cost, effect, parts)
    low = line.lower()
    if m := re.fullmatch(r"as \{this\} enters, you may pay (\d+) life\. if you don't, it enters tapped\.?", low):
        parts["enters"].append(EntersTapped(unless=PayLife(int(m[1]))))
        return True
    if m := re.fullmatch(r"if \{this\} would enter(?: the battlefield)?, sacrifice (a|two untapped) (lands?|swamp|plains|island|mountain|forest) instead\. if you do, put \{this\} onto the battlefield\. "
                         r"if you don't, put it into its owner's graveyard\.?", low):
        what = Filter(types=("Land",), subtypes=() if m[2].startswith("land") else (m[2].capitalize(),), tapped=None if m[1] == "a" else False)
        parts["enters"].append(EntersOnlyIf(Sacrifice(what, 1 if m[1] == "a" else 2)))
    elif re.search(r"enters tapped\.?$", low):
        parts["enters"].append(EntersTapped())
    elif "doesn't untap during your untap step" in low:
        parts["static"].append(StaysTapped())
    elif re.fullmatch(r"prevent all (?:combat )?damage that would be dealt to you\.?|creatures can't attack you\.?", low):
        parts["static"].append(Protection())
    elif "can't cast more than one" in low:
        what = NONCREATURE if "noncreature" in low else Filter(without=(ARTIFACT,)) if "nonartifact" in low else ANY
        parts["static"].append(Forbid(CAST, per_turn=1, what=what))
    elif m := re.fullmatch(r"activated abilities of ([a-z, ]+?)( your opponents control)? can't be activated( unless they're mana abilities)?\.?", low):
        kinds = [KINDS.get(w) for w in re.split(r",? and |, ", m[1])]
        if None in kinds:
            return False
        parts["static"].append(Forbid(ACTIVATE, who=OPPONENTS if m[2] else EACH, what=of(*kinds), mana_abilities_too=not m[3]))
    elif m := re.match(r"(noncreature |creature )?spells cost \{(\d)\} more to cast\.?$", low):
        what = NONCREATURE if m.group(1) == "noncreature " else of(CREATURE) if m.group(1) else ANY
        parts["static"].append(Tax(int(m.group(2)), what=what))
    elif spell and (m := re.match(r"counter target (noncreature |creature )?spell(?: unless its controller pays (\{\d\}))?\.", low)):
        what = NONCREATURE if m.group(1) == "noncreature " else of(CREATURE) if m.group(1) else ANY
        parts["cast"].append(Counter(what, unless=m.group(2) or ""))
    else:
        return False
    return True


def _source(cost: str, effect: str, parts: dict[str, list]) -> bool:
    """An ability that makes mana."""
    asked, once, cost = None, "nly once each turn" in effect, cost.removeprefix("- ")
    effect = re.sub(r"\.? ?Activate only (?:during your turn and only )?once each turn\.?$", "", effect)
    if m := re.search(r"\.? ?Activate only if ([^.]+)\.?$", effect):
        if (asked := phrases.condition(m[1])) is None:
            return False
        effect = effect[:m.start()]
    more = None
    if m := re.search(r"\. If ([^.]+), add ([^.]+) instead\.?$", effect):           # unread, it is the less of the two
        when, much = phrases.condition(m[1]), mana(f"Add {m[2]}")
        effect = effect[:m.start()] + "."
        more = (when, much) if when is not None and much is not None else None
    made, paid = mana(effect), phrases.extra_cost(cost)
    if made is None or paid is None or re.match(r"[+-]|0$", cost):                    # a planeswalker's: phrases reads its rules
        return False
    plain = all(isinstance(c, (TapSelf, PayLife)) or c == Sacrifice() for c in paid[1])
    if not plain and (made.only is not None or made.only_spells or made.only_abilities):
        return False                                                                  # a decision of its own whose mana would float: we could not use it
    key = made.mana or "any" if plain else f"ability {len(parts['abilities']) + 1}"
    if any(a.key == key for a in parts["abilities"]):
        key = f"ability {len(parts['abilities']) + 1}"
    hurt = re.search(r"deals (\d+) damage to you", effect)
    parts["abilities"].append(Ability(key, paid[0], paid[1], (If(more[0], (more[1],), (made,)) if more else made, *((Damage(int(hurt.group(1)), to=YOU),) if hurt else ())), condition=asked,
                                      per_turn=1 if once else None))
    return True
