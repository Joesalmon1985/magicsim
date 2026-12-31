"""Cards nobody has described: read from the engine's rules text into the same vocabulary, or said to be unread.

The catalogue (cost, types, rules of the engine's cards) is a file made from the engine; the board gives no types.
"""

from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from . import phrases
from .card import Card, TABLE, make
from .nouns import token_card
from .vocabulary import (ACTIVATE, ANY, ARTIFACT, Ability, AddMana, CAST, COLOURS, CREATURE, CostPart, Counter, Damage,
                         EntersTapped, Filter, Forbid, NONCREATURE, PayLife, Sacrifice, StaysTapped, TAP, Tax, Unsaid, YOU, of)

_CATALOGUE = Path(__file__).resolve().parents[3] / "data" / "catalogue"
_KEYWORDS = {"flash", "haste", "flying", "reach", "defender", "vigilance", "trample", "menace", "deathtouch", "lifelink",
             "indestructible", "hexproof", "shroud", "convoke", "delve", "storm", "first strike", "double strike"}
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}


@lru_cache(maxsize=1)
def catalogue() -> dict[str, dict]:
    """The engine's own data of the cards it was asked about, by name."""
    out: dict[str, dict] = {}
    for f in ("battle-box-generic.json", "battle-box-162.json", "staple-v1.json", "lab-decks-v1.json"):
        path = _CATALOGUE / f
        if path.exists():
            cards = json.loads(path.read_text(encoding="utf-8"))["cards"]
            out.update({c["name"]: c for c in (cards if isinstance(cards, list) else cards.values())})
    return out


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
    lines = [_plain(r) for r in (rules or tuple(row.get("rules") or ()))]
    types = " ".join([*row.get("supertypes", ()), *row.get("types", ())]) or _guess_types(lines, power, land)
    parts: dict[str, list] = {k: [] for k in ("abilities", "static", "enters", "cast", "triggers", "ways", "extra", "modes", "choose", "keywords")}
    keywords: set[str] = set()
    spell = types in ("Instant", "Sorcery")
    for line in lines:
        words = {w.strip().lower() for w in line.split(",")}
        if words and words <= _KEYWORDS:
            keywords |= {w.replace(" ", "_") for w in words}
        elif line and not _line(line, parts, spell) and not phrases.read(line, parts, spell):
            parts["static"].append(Unsaid(line[:120], helps=not spell and _only_helps(line)))
    keywords |= set(parts.pop("keywords"))
    chosen = parts.pop("choose")
    if "Creature" not in types and power is not None and row:
        types += " Creature"                                 # an animated land or artifact
    pt = f"{_int(power or row.get('power'))}/{_int(toughness or row.get('toughness'))}" if "Creature" in types else None
    subtypes = " ".join(row.get("subtypes") or ())
    return make(name, cost or row.get("mana_cost") or "", f"{types} - {subtypes}", pt=pt, keywords=" ".join(keywords),
                known=False, choose=chosen[0] if chosen else 1, **parts)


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


def _plain(rule: str) -> str:
    """Without tags and remarks. In a game the engine shows a line break as ": ", after a full stop or the dash of "choose one -"; and it adds
    what it has counted ("Creatures you control: 3")."""
    line = re.sub(r"\s+", " ", re.sub(r"<i>.*?</i>|<[^>]+>|\((?:[^()]*)\)", " ", rule).replace("&mdash;", "-")).strip()
    line = re.sub(r"(?<=[.\"\u201d-]) ?:(?= |$)", "", line)
    return "" if line == ":" or re.fullmatch(r"[A-Z][^{}.]*: \d+", line) else line


def _line(line: str, parts: dict[str, list], spell: bool) -> bool:
    """Read one line of text; False if it says something the reader does not know."""
    cost, colon, effect = line.partition(": ")
    if colon and "Add " in effect:
        asked = None
        if m := re.search(r"Activate only if ([^.]+)\.?$", effect):
            if (asked := phrases.condition(m[1])) is None:
                return False
        mana = _mana(effect)
        extra = _extra(cost)
        if mana and extra is not None:
            hurt = re.search(r"deals (\d+) damage to you", effect)
            effects = (mana, *((Damage(int(hurt.group(1)), to=YOU),) if hurt else ()))
            pips = "".join(re.findall(r"\{[0-9WUBRGC/]+\}", cost))
            parts["abilities"].append(Ability(mana.mana or "any", pips, extra, effects, condition=asked))
            return True
        return False
    low = line.lower()
    if re.search(r"enters tapped\.?$", low):
        parts["enters"].append(EntersTapped())
    elif "doesn't untap during your untap step" in low:
        parts["static"].append(StaysTapped())
    elif "can't cast more than one" in low:
        what = NONCREATURE if "noncreature" in low else Filter(without=(ARTIFACT,)) if "nonartifact" in low else ANY
        parts["static"].append(Forbid(CAST, per_turn=1, what=what))
    elif "abilities of artifacts can't be activated" in low:
        parts["static"].append(Forbid(ACTIVATE, what=of(ARTIFACT), mana_abilities_too="unless" not in low))
    elif m := re.match(r"(noncreature |creature )?spells cost \{(\d)\} more to cast\.?$", low):
        what = NONCREATURE if m.group(1) == "noncreature " else of(CREATURE) if m.group(1) else ANY
        parts["static"].append(Tax(int(m.group(2)), what=what))
    elif spell and (m := re.match(r"counter target (noncreature |creature )?spell(?: unless its controller pays (\{\d\}))?\.", low)):
        what = NONCREATURE if m.group(1) == "noncreature " else of(CREATURE) if m.group(1) else ANY
        parts["cast"].append(Counter(what, unless=m.group(2) or ""))
    else:
        return False
    return True


def _mana(effect: str) -> AddMana | None:
    if m := re.search(r"Add ((?:\{[WUBRGC]\})+)(?:\.|$)", effect):
        return AddMana("".join(re.findall(r"[WUBRGC]", m.group(1))))
    if m := re.search(r"Add (one|two|three) mana (?:of|in) any (?:one )?(?:color|combination)", effect):
        among = "identity" if "color identity" in effect else COLOURS
        return AddMana(any=_WORDS[m.group(1)], among=among, split="combination" in effect) if "among" not in effect else None
    return None


def _extra(cost: str) -> tuple[CostPart, ...] | None:
    """The part of a cost that is not mana, or None if it holds something unread."""
    out: list[CostPart] = []
    for part in (p.strip() for p in cost.split(",")):
        if part == "{T}":
            out.append(TAP)
        elif m := re.fullmatch(r"Pay (\d+) life", part):
            out.append(PayLife(int(m.group(1))))
        elif part.lower() in ("sacrifice {this}", "sacrifice this artifact", "sacrifice this land"):
            out.append(Sacrifice())
        elif not re.fullmatch(r"(\{[0-9WUBRGC/]+\})+", part):
            return None
    return tuple(out)
