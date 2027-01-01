"""The nouns of the engine's rules text as our words: which cards or permanents (a Filter), how many (an Amount), which token.

Whatever is not understood to its last word is None: a half-read noun would aim at the wrong things."""

from __future__ import annotations

import re
from dataclasses import replace
from functools import lru_cache

from .card import Card, make
from .vocabulary import CHOSEN, Ability, AddMana, Sacrifice
from .words import (ANY, ANYONE, ARTIFACT, BATTLE, CREATURE, ENCHANTMENT, GRAVEYARD, HAND, INSTANT, LAND, OPPONENT, PLANESWALKER, SORCERY, YOU, Amount,
                    Count, Counters, Devotion, EACH, Filter, Value, of)

NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "thirteen": 13, "twenty": 20,
           "another": 1, "that": 1, "the": 1}
NUMBER = r"(?:a|an|one|two|three|four|five|six|seven|eight|nine|ten|thirteen|twenty|x|\d+)"
_TYPES = {"creature": CREATURE, "artifact": ARTIFACT, "enchantment": ENCHANTMENT, "land": LAND, "planeswalker": PLANESWALKER, "instant": INSTANT,
          "sorcery": SORCERY, "battle": BATTLE}
_COLOURS = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G", "colorless": "C"}
_SUPERS = {"legendary": "Legendary", "basic": "Basic", "snow": "Snow"}
_BLANK = {"card", "cards", "permanent", "permanents", "spell", "spells", "token", "tokens"}
_NO_KIND = {"player", "opponent", "source", "ability", "graveyard", "library", "hand", "life", "mana", "counter", "turn", "damage", "color", "name", "it", "them", "you",
            "each", "all", "any", "with", "without", "that", "this", "its", "their", "your", "from", "among", "attacking", "blocking", "enchanted", "equipped", "exiled",
            "target", "chosen", "other", "power", "toughness", "less", "greater", "more", "for", "of", "on", "to", "in", "and", "not", "monocolored", "multicolored",
            "historic", "modified", "commander", "party", "face-down", "face", "suspected", "goaded", "type", "same", "different", "named", "top", "bottom", "modal", "outlaw"}


def number(word: str) -> int | str | None:
    word = word.lower()
    return "X" if word == "x" else int(word) if word.isdecimal() else NUMBERS.get(word)


def _whose(text: str) -> tuple[str, str]:
    for words, whose in ((" you control", YOU), (" an opponent controls", OPPONENT), (" you don't control", OPPONENT), (" your opponents control", OPPONENT), (" defending player controls", OPPONENT), (" opponents control", OPPONENT)):
        if words in text + " ":
            return text.replace(words, "", 1), whose
    return text, ANYONE


@lru_cache(maxsize=8192)
def things(text: str) -> Filter | None:
    """``things("nontoken creature you control with mana value 3 or less")``."""
    text = re.sub(r"\s+", " ", text.lower()).strip(" .,")
    text = re.sub(r"^(?:a|an|the|all|each|any|other target|target) ", lambda m: "other " if m[0].startswith("other") else "", text)
    text, whose = _whose(text)
    if text.endswith(" without flying"):
        kind = things(text.removesuffix(" without flying"))
        return None if kind is None or kind.either else replace(kind, without=(*kind.without, "flying"), whose=whose)
    if re.fullmatch(r"historic(?: (?:spell|card|permanent)s?)?", text):                  # an artifact, something legendary, or a Saga
        return Filter(either=(Filter(types=(ARTIFACT,)), Filter(supers=("Legendary",)), Filter(subtypes=("Saga",))), whose=whose)
    if m := re.fullmatch(r"(.+) that's one or more colors", text):
        kind = things(m[1])
        return None if kind is None or kind.colours or kind.either else replace(kind, colours="WUBRG", whose=whose)
    if text == "land card with a basic land type":
        return Filter(types=(LAND,), subtypes=("Plains", "Island", "Swamp", "Mountain", "Forest"), whose=whose)
    more: dict[str, object] = {"whose": whose}
    if (m := re.search(r" with (defender)$", text)) and not re.search(r",| or | and ", text):
        text = text[:m.start()]
        more["keyword"] = m[1]
    if text.endswith(" of the chosen type"):
        kind = things(text.removesuffix(" of the chosen type"))
        return None if kind is None or kind.subtypes or kind.either else replace(kind, subtypes=(CHOSEN,), whose=whose)
    if m := re.search(r" with power or toughness (\d+) or less$", text):
        kind = things(text[:m.start()])
        if kind is None or kind.either:
            return None
        return Filter(either=(replace(kind, whose=whose, max_power=int(m[1])), replace(kind, whose=whose, max_toughness=int(m[1]))), whose=whose)
    if m := re.search(r" with toughness (\d+) or less$", text):
        text = text[:m.start()]
        more["max_toughness"] = int(m[1])
    if m := re.search(r" with (?:mana value|power) (\d+|x) or (less|greater)$", text):
        text, n = text[:m.start()], number(m[1])
        power = "power" in m[0]
        if power and not isinstance(n, int):
            return None
        more[("max_power" if m[2] == "less" else "min_power") if power else "max_value" if m[2] == "less" else "min_value"] = n
    if m := re.search(r" with mana value (\d+)$", text):
        text = text[:m.start()]
        more["value"] = int(m[1])
    if m := re.search(r" with a \+1/\+1 counter on it$", text):
        text = text[:m.start()]
        more["counter"] = "+1/+1"
    if " with " in text or " that " in text or " of " in text:
        return None
    if ", " in text or " or " in text or " and/or " in text or re.search(r"\bs?\w+s and \w+s$", text):
        parts = [p for p in re.split(r",? (?:and/or|or|and) |, ", text) if p]
        read = [_plain(p) for p in parts]
        if any(r is None for r in read):
            return None
        first = dict(read[0] or {})                                                       # "nontoken artifact or creature": the first word is about both
        if first.get("supers") and set(first) == {"supers", "subtypes"} and not re.search(r" or an? ", text) and all(set(r or {}) == {"subtypes"} for r in read[1:]):
            read = [read[0], *({**(r or {}), "supers": first["supers"]} for r in read[1:])]      # "basic Forest, Plains, or Island": all of them basic
        if all(set(r or {}) <= {"types"} for r in read[1:]) and "types" in first:
            first["types"] = tuple(dict.fromkeys(t for r in read for t in (r or {})["types"]))    # type: ignore[index,union-attr]
            return Filter(**{**first, **more})                                                    # type: ignore[arg-type]
        if all(set(r or {}) == {"subtypes"} for r in read):
            return Filter(subtypes=tuple(t for r in read for t in (r or {})["subtypes"]), **more)        # type: ignore[arg-type,union-attr,attr-defined]
        return Filter(either=tuple(Filter(**r) for r in read if r is not None), **more)            # type: ignore[arg-type]
    one = _plain(text)
    return None if one is None else Filter(**{**one, **more})                               # type: ignore[arg-type]


def _plain(text: str) -> dict[str, object] | None:
    types: list[str] = []
    without: list[str] = []
    subtypes: list[str] = []
    supers: list[str] = []
    out: dict[str, object] = {}
    words = text.split()
    if not words:
        return None
    for word in words:
        one = word[:-1] if word.endswith("s") and word[:-1] in _TYPES or word == "sorceries" else word
        one = "sorcery" if word == "sorceries" else one
        if one in _TYPES:
            types.append(_TYPES[one])
        elif word.startswith("non") and (rest := word[3:].lstrip("-")):
            if rest in _TYPES:
                without.append(_TYPES[rest])
            elif rest in _COLOURS:
                without.append(_COLOURS[rest])
            elif rest in _SUPERS:
                without.append(_SUPERS[rest])
            elif rest == "token":
                out["token"] = False
            elif rest not in _NO_KIND:
                without.append(rest.capitalize())
        elif word in _COLOURS:
            out["colours"] = str(out.get("colours", "")) + _COLOURS[word]
        elif word in _SUPERS:
            supers.append(_SUPERS[word])
        elif word == "multicolored":
            out["many_coloured"] = True
        elif word in ("tapped", "untapped"):
            out["tapped"] = word == "tapped"
        elif word in ("another", "other"):
            out["other"] = True
        elif word in ("token", "tokens") and not out.get("token", True):
            return None
        elif word in ("token", "tokens"):
            out["token"] = True
        elif word in _BLANK:
            pass
        elif re.fullmatch(r"[a-z][a-z'-]+", word) and word not in _NO_KIND and (s := _kind(word)):
            subtypes.append(s)
        else:
            return None
    if len(subtypes) > 1 or len(types) > 1 and not set(types) <= {ARTIFACT, CREATURE, LAND, ENCHANTMENT}:
        return None
    if len(types) == 2:                                                                    # "artifact creature": both
        types, out["both"] = types[1:], (types[0],)
    for key, found in (("types", types), ("without", without), ("subtypes", subtypes), ("supers", supers)):
        if found:
            out[key] = tuple(found)
    return out


_ODD = {"elves": "Elf", "dwarves": "Dwarf", "wolves": "Wolf", "werewolves": "Werewolf", "faeries": "Faerie", "zombies": "Zombie", "allies": "Ally", "mercenaries": "Mercenary",
        "plains": "Plains", "pegasus": "Pegasus", "sphinxes": "Sphinx", "foxes": "Fox", "octopuses": "Octopus", "fungus": "Fungus", "cyclops": "Cyclops", "treefolk": "Treefolk",
        "merfolk": "Merfolk", "homunculus": "Homunculus", "locus": "Locus", "eldrazi": "Eldrazi", "samurai": "Samurai", "auras": "Aura"}


@lru_cache(maxsize=1)
def kinds() -> frozenset[str]:
    """Every subtype a card of the engine's catalogue has: no other word may pass for one."""
    from .generic import catalogue
    return frozenset(s for c in catalogue().values() for s in c.get("subtypes") or ()) | set(_ODD.values()) | {"Treasure", "Clue", "Food", "Blood", "Soldier", "Spirit", "Saproling"}


def _kind(word: str) -> str:
    whole = _ODD.get(word) or word.capitalize()
    return whole if whole in kinds() else whole[:-1] if whole.endswith("s") and whole[:-1] in kinds() else ""


def how_many(text: str) -> Amount | None:
    """``how_many("creatures you control")``, ``"creature card in your graveyard"``, ``"card in your hand"``."""
    text = text.lower().strip(" .")
    if text in ("its power", "{this}'s power"):
        return Value("power")
    if text in ("the sacrificed creature's power",):
        return Value("power", of="sacrificed")
    if m := re.fullmatch(r"([+/\w-]+) counters? on (?:\{this\}|it)", text):
        return Counters(m[1])
    if text == "spell you've cast this turn":
        return Count(ANY, zone="cast this turn")
    for words, zone in ((" in your graveyard", GRAVEYARD), (" in your hand", HAND)):
        if text.endswith(words):
            what = things(text[:-len(words)])
            return Count(what, zone=zone) if what is not None else None
    what = things(text)
    if what is None or what.whose not in (YOU, ANYONE) or what.either:
        return None
    if what.whose == ANYONE:
        text = text.removesuffix(" on the battlefield")
        return None
    return Count(replace(what, whose=ANYONE))


def amount_of(text: str) -> Amount | None:
    """``the number of Elves on the battlefield``, ``Goblins you control``, ``{this}'s power``, ``your devotion to green``."""
    text = text.lower().strip(" .").removeprefix("the number of ")
    if text in ("that creature's power", "that creature's toughness", "that creature's mana value"):
        return None                                                                         # who that is only the sentence before says
    if m := re.fullmatch(r"your devotion to (white|blue|black|red|green)", text):
        return Devotion({"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}[m[1]])
    if text == "the greatest power among creatures you control":
        return Value("power", of=of(CREATURE, whose=YOU))
    if m := re.fullmatch(r"([+/\w-]+) counters? on \{this\}", text):
        return Counters(m[1])
    if text.endswith(" on the battlefield"):
        what = things(text.removesuffix(" on the battlefield"))
        return None if what is None or what.whose != "anyone" or what.other else Count(what, whose=EACH)
    n = how_many(text)
    return None if n is None or isinstance(n, Count) and n.what.other else n


_TOKEN = re.compile(rf"(?:tapped )?(?:(?P<name>[A-Z][\w', -]*?), a )?(?:legendary )?(?P<pt>\d+/\d+|X/X) (?P<colours>(?:(?:white|blue|black|red|green|colorless)(?:,? and |, )?)+) (?P<kinds>[A-Z][\w -]*?) "
                    r"(?P<types>(?:artifact |enchantment )?creature) tokens?(?: with (?P<with>[a-z, ]+))?$")
PLAIN_TOKENS = {"treasure": "Treasure", "clue": "Clue", "food": "Food", "lander": "Lander", "blood": "Blood", "gold": "Gold"}
_ABLE = {"flying", "haste", "vigilance", "trample", "menace", "deathtouch", "lifelink", "reach", "defender", "indestructible", "hexproof", "first strike", "double strike", "prowess", "decayed", "changeling", "islandwalk", "swampwalk", "forestwalk", "mountainwalk", "plainswalk"}


def token(text: str) -> str | None:
    """The name under which ``token_card`` makes it: "1/1 white Soldier creature token with flying"."""
    text = re.sub(r""" with ["'][Tt]his token crews [Vv]ehicles as though its power were \d+ greater\.?["']$""", "", text)      # crewing is not modelled
    if m := re.fullmatch(r"(.+?) with [\"'](?i:sacrifice this (?:token|creature|artifact): add) \{([WUBRGC])\}\.?[\"']", text):
        plain = token(m[1])
        return None if plain is None or plain.count("|") != 6 else f"{plain}|{m[2]}"       # it gives itself up for this mana
    if m := re.fullmatch(r"(?:tapped )?(\w+) tokens?", text):
        return PLAIN_TOKENS.get(m[1].lower())
    m = _TOKEN.fullmatch(text)
    if m is None or m["pt"] == "X/X":
        return None
    able = [w for w in re.split(r", and | and |, ", m["with"] or "") if w]
    if not set(able) <= _ABLE:
        return None
    colours = "".join(_COLOURS[c] for c in re.findall(r"white|blue|black|red|green", m["colours"]))
    return "|".join(("token", m["name"] or m["kinds"], m["pt"], colours, m["kinds"], m["types"], ",".join(able)))


@lru_cache(maxsize=2048)
def token_card(name: str) -> Card:
    _, called, pt, colours, subtypes, types, able, *mana = name.split("|")
    given = [Ability(m, extra=(Sacrifice(),), effects=(AddMana(m),)) for m in mana]
    return make(called, "", f"{types.title()} - {subtypes}", pt=pt, keywords=" ".join(w.replace(" ", "_") for w in able.split(",") if w), extra_colours=colours,
                abilities=given, known=False)


__all__ = ["ANY", "NUMBER", "amount_of", "how_many", "number", "things", "token", "token_card"]
