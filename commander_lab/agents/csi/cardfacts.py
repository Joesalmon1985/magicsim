"""Facts about cards that more than one part reads: what each answer can hit, the shields, the known combinations.

Data and look-ups only. The winning and developing modules read them (to leave an answer in hand uncast in a goldfish game, or to
know their own finisher), and so does csi/interact/; nothing here weighs an opponent or chooses a play.
"""

from __future__ import annotations

import re
import tomllib
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import capability as K, parts

_LINES = Path(__file__).resolve().parents[3] / "data" / "cedh" / "lines.toml"

INDICATOR = {"Rograkh, Son of Rohgahh": "R"}        # (capability.INDICATOR has them all) a colour printed as an indicator: neither the catalogue nor the {0} cost shows it


def identity(name: str, catalogue: Any) -> frozenset[str]:
    """The colours of a card's identity, whoever owns it."""
    c = (catalogue.get(name) if catalogue is not None else None) or {}
    return frozenset(c.get("color_identity") or ()) | frozenset(INDICATOR.get(name, ""))

def is_blue(card: Any) -> bool:
    """A blue card, for what exiles one: by its mana cost, as the colour of its abilities does not count (Sisay, Weatherlight Captain is
    white; tr-r20 ia-seen-02 row 219). One whose cost holds no mana by its identity, unless it is an artifact: Pact of Negation for {0} is blue,
    and the last card that paid for Force of Negation went as if it were not (tr-r22 ia-seen-16 row 259)."""
    if parts.on("card_facts"):
        return "U" in K.of(card).colours
    c = card or {}
    if (cost := str(c.get("mana_cost") or "")) not in ("", "{0}"):
        return "U" in cost
    return "U" in (c.get("color_identity") or ()) and "Artifact" not in (c.get("types") or ())


ORACLE = "Thassa's Oracle"
LIBRARY_EXILERS = ("Demonic Consultation", "Tainted Pact")
# bounce and removal that stop an assembled engine (Kinnan + Basalt Monolith, a Breach loop's artifact)
ENGINE_ANSWERS = ("Chain of Vapor", "Snapback", "Otawara, Soaring City", "Cyclonic Rift", "Boseiju, Who Endures",
                  "Abrupt Decay", "Assassin's Trophy", "Nature's Claim")
# answers castable without mana in the right conditions: conserving mana does not help them
FREE_ANSWERS = ("Pact of Negation", "Force of Negation", "Mental Misstep", "Mindbreak Trap")
COMMANDER_FREE = ("Fierce Guardianship", "Deflecting Swat")
# "opponents can't cast spells during your turn" permanents: with one in play our counters are dead on its owner's
# turn (Joe's human pod game 17 Dec 21:20: Voice of Victory, then Thassa's Oracle and Consultation through Blue Farm's
# Force of Negation). It is answered before its owner's turn, when it can still be answered
SHIELDS = frozenset({"Voice of Victory", "Grand Abolisher", "Myrel, Shield of Argive", "Dosan the Falling Leaf"})
# answers to a creature (pod round 1: most losses were combat: an 18-creature Kinnan swing, RogThras's squirrels)
COMBAT_ANSWERS = ("Chain of Vapor", "Snapback", "Otawara, Soaring City", "Cyclonic Rift", "Pongify", "Dismember",
                  "Abrupt Decay", "Assassin's Trophy", "Swords to Plowshares", "Path to Exile", "Rapid Hybridization",
                  "Snuff Out", "Deadly Rollick")
# one-turn protection SPELLS (a shield for the turn it is cast, not a permanent like SHIELDS): cast before an all-in win
# so no response comes (bf9e BlueFarm2 T6, 19 Dec: Underworld Breach cast with Silence in hand, Pact of Negation on it).
# Silence: opponents can't cast spells this turn. Veil of Summer: our spells can't be countered by blue or black
# spells (the colours of every free counter in the pod lists). Deafening Silence only limits spells: not a shield
# Orim's Chant stops the one player it names (hush_one.py says whom): less than Silence, more than nothing (F-264)
PROTECT_SPELLS = frozenset({"Silence", "Orim's Chant", "Veil of Summer"})
ALL_IN_LINES = ("oracle", "consultation", "pact", "tainted")      # a failed attempt exiles the library: no retry
# What stops a spell on the stack: the one table for our answers and for what an opponent answers us with
# (tests/test_counter_table.py reads every card's own words against it). Which spells it can target, by card type; "any" = every
# spell; "mv1", "mv2" = that mana value; "blue" = blue spell. A counter, an exile, a theft (Commandeer) and a return to the hand alike
COUNTERS: dict[str, tuple[str, ...]] = {
    "Force of Will": ("any",), "Pact of Negation": ("any",), "Mindbreak Trap": ("any",),
    "Force of Negation": ("noncreature",), "Fierce Guardianship": ("noncreature",),
    "Swan Song": ("Instant", "Sorcery", "Enchantment"), "Flusterstorm": ("Instant", "Sorcery"),
    "Dispel": ("Instant",), "Mental Misstep": ("mv1",), "Red Elemental Blast": ("blue",),
    "An Offer You Can't Refuse": ("noncreature",), "Mana Drain": ("any",), "Counterspell": ("any",),
    "Flare of Denial": ("any",), "Commandeer": ("noncreature",), "Louisoix's Sacrifice": ("noncreature",), "Sink into Stupor": ("any",),
    "Daze": ("any",), "Pyroblast": ("blue",), "Spell Snare": ("mv2",), "Strix Serenade": ("Artifact", "Creature", "Planeswalker"),
}
# what stops an activated or triggered ability on the stack: no spell for a card that is not in COUNTERS as well
ABILITY_COUNTERS = frozenset({"Trickbind", "Louisoix's Sacrifice", "Ertai Resurrected"})
# cast for a land of ours instead of its mana cost: (the type it returns)
LAND_COST = {"Daze": "Island"}
# creatures that do it as they enter: cast as a body too, so never read as interaction in a goldfish game
COUNTER_BODIES: dict[str, tuple[str, ...]] = {"Ertai Resurrected": ("any",), "Subtlety": ("Creature", "Planeswalker")}
# a new target for a spell that has one
REDIRECTS = ("Misdirection", "Deflecting Swat", "Redirect Lightning")


# a copy of an instant or sorcery on the stack: of the counterspell aimed at a spell of ours, it stops that counterspell
COPIES = frozenset({"Flare of Duplication", "Twincast"})


def hushes(rules: Any) -> bool:
    """A cast or a sacrifice after which our opponents, or the player it is aimed at, cast no (noncreature) spells this turn: Silence, Orim's
    Chant, Ranger-Captain of Eos. A permanent that says it of its own turns is no answer."""
    return any(re.search(r"\b(?:opponents|target player) can't cast (?:noncreature )?spells this turn", str(r).lower()) for r in rules or ())


def stops_spells(name: str) -> bool:
    """The card stops, takes or turns away a spell on the stack, whoever casts it."""
    return name in COUNTERS or name in COUNTER_BODIES or name in REDIRECTS


@lru_cache(maxsize=1)
def combo_lines() -> tuple[tuple[str, tuple[str, ...], str], ...]:
    with _LINES.open("rb") as f:
        data = tomllib.load(f)
    out = []
    for line in data.get("lines", []):
        if line.get("outcome") in ("win", "engine"):
            out.append((str(line["id"]), tuple(line.get("pieces", [])), str(line.get("outcome"))))
    return tuple(out)


def _text(card: Any) -> str:
    return " ".join(str(r) for r in (card or {}).get("rules") or []).lower().replace("\u2019", "'")


_HARMS = re.compile(r"\b(?:destroy|exile) (?:up to \w+ )?(?:another |other )?target (?!card|\w+ card)|\breturn (?:up to \w+ )?target [^.]*\bto (?:its|their) owner|"
                    r"\btarget [^.]*\bgets? -|\bdamage to (?:any|up to|target|another)|\b(?:gain|exchange) control of|(?<!or )\btap (?:up to \w+ )?(?:other )?target")
_HELPS = re.compile(r"\buntap (?:up to )?(?:\w+ )?(?:other )?(?:target\b|lands\b)|\btarget (?!opponent|player|[^.]*\bcard in)[^.]*\b(?:gains |gets? \+)|\bcounters? on (?:\w+ )?target\b")
_EITHER = re.compile(r"\btap or untap\b")


def helps_target(text: str, asked: str = "") -> bool:
    """Whether what the text does to the permanent it is aimed at is good for that permanent's controller: untapping it, a keyword, a
    counter, more power. ``asked``: the prompt, for a text that does two things (Snap: "Select land(s) to untap")."""
    said = [s for s in re.split(r"(?<=[.|])\s+", re.sub(r"<[^>]+>|\([^)]*\)|\"[^\"]*\"", "", str(text)).lower()) if not _EITHER.search(s)]
    helps = [s for s in said if _HELPS.search(s) and not _HARMS.search(s)]
    if "untap" in asked.lower() and any("untap" in s for s in helps):
        return True
    return bool(helps) and not any(_HARMS.search(s) for s in said) and not _EITHER.search(str(text).lower())


_RETURNS_ITSELF = re.compile(r"\bwhen (?:\{this\}|this \w+) (?:dies|is put into a graveyard)[^|]*?\breturn (?:it|\{this\}|this card) to the battlefield|(?:^|\| )(?:undying|persist)\b")


def comes_back(p: Any) -> bool:
    """This permanent is on the battlefield again as soon as it dies, as long as it is a creature (Enduring Vitality): as the enchantment it comes back
    as, it stays away."""
    text = " | ".join(re.sub(r"<[^>]+>", " ", str(r)).strip().lower() for r in getattr(p, "rules", None) or ())
    return bool(getattr(p, "is_creature", False) and _RETURNS_ITSELF.search(text))


def can_counter(counter: str, spell: str, catalogue: Any) -> bool:
    kinds = COUNTERS.get(counter) or COUNTER_BODIES.get(counter)
    if not kinds:
        return False
    card = catalogue.get(spell) if catalogue is not None else None
    if "spell can't be countered" in _text(card) and "counter target" in (_text(catalogue.get(counter)) or "counter target"):
        return False                  # exile, bounce or a new target still stops it
    types = set((card or {}).get("types") or [])
    for k in kinds:
        if k == "any":
            return True
        if k == "noncreature" and "Creature" not in types:
            return True
        if k.startswith("mv") and card and int(card.get("mana_value") or 0) == int(k[2:]):
            return True
        if k == "blue" and ("U" in K.of(card).colours if parts.on("card_facts") else "U" in str((card or {}).get("mana_cost") or "")):      # its colour, not its identity: Sisay is white
            return True
        if k in types:
            return True
    return False
