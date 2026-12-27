"""What a card that answers does, by its rules text, for every part of the pilot: where it sends a permanent, what it may be aimed at, and whether
it is cast without mana. Facts only: what an answer is worth, and at what it goes, is csi/interact's (aim.py, counters.py); what of an
opponent's board stands in the way of our own win is unlock.py's.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Iterable

from . import bound
from .cardfacts import LAND_COST, is_blue

GONE, HAND, TAKEN = "gone", "hand", "taken"      # where a permanent goes; taken: we have it
KINDS = r"nonland permanents?|permanents?|artifacts?|creatures?|nonblack creatures?|enchantments?|planeswalkers?|lands?|nonbasic lands?|blue permanents?"
TARGET = re.compile(r"\b(destroy|exile|return|gain control of|exchange control of [^.]*? and) (?:up to (?:one|two) )?(?:another )?target (?:spell or )?"
                    rf"((?:{KINDS}|,|\bor\b|\s)+)")
DAMAGE = re.compile(r"deals (\d+) damage to (?:any target|up to one target creature|target creature)")
SHRINK = re.compile(r"target creature gets -\d+/-(\d+)")
ONLY_IF = re.compile(r"if it's (white|blue|black|red|green)\b")              # Pyroblast may be aimed at anything
TAGS = re.compile(r"<[^>]+>|&bull;?")


def clean(rules: Iterable[str]) -> tuple[str, ...]:
    """Rules lines in lower case without markup or reminder text."""
    return tuple(re.sub(r"\s+", " ", TAGS.sub(" ", re.sub(r"<i>\s*\(.*?\)\s*</i>", " ", str(r).replace("&mdash;", " — ")))).strip().lower()
                 for r in rules or ())


@dataclass(frozen=True)
class Effect:
    to: str                          # where the target goes (clock.without)
    kinds: str = ""                  # the words that say what it may be aimed at
    damage: int = 0
    again: bool = False              # a trigger that comes back
    max_mv: int | None = None
    only: str = ""                   # the colour without which nothing happens to it
    dies: bool = False               # it goes to the graveyard: destroyed or dealt damage, not exiled


@lru_cache(maxsize=1024)
def effect_of(text: str) -> Effect | None:
    """What a rules line does to an opposing permanent, or None."""
    t = clean((text,))[0]
    again = t.startswith("whenever") or " and whenever " in t
    m = DAMAGE.search(t)
    if m:
        return Effect(GONE, "creature", int(m.group(1)), again, dies=True)
    m = SHRINK.search(t)
    if m:
        return Effect(GONE, "creature", int(m.group(1)), dies=True)
    m = TARGET.search(t)
    if m is None:
        return None
    verb, kinds, rest = m.group(1), m.group(2).strip(), t[m.end():]
    if "you control" in rest[:14] or verb == "return" and not re.search(r"to (?:its|their) owner'?s'? hands?", rest) \
            or "until end of turn" in rest[:22] or "return it to the battlefield" in rest or "from " in rest[:6] or "card" in rest[:6]:
        return None
    mv = re.search(r"mana value (\d+) or less", rest[:40])
    kinds = " or ".join([kinds, *(x.group(2).strip() for x in TARGET.finditer(t, m.end()))])      # another mode or cost of the same card
    to = {"destroy": GONE, "exile": GONE, "return": HAND}.get(verb, TAKEN)
    only = ONLY_IF.search(rest[:60])
    return Effect(to, kinds, 0, again, int(mv.group(1)) if mv else None, {"blue": "U"}.get(only.group(1), only.group(1)[0].upper()) if only else "", verb == "destroy")


def card_effect(name: str, catalogue: Any, hand: bool = False) -> Effect | None:
    """The first line of the card that hits a permanent. ``hand``: as an instant answer from the hand (an instant or a channel)."""
    c = (catalogue.get(name) if catalogue is not None else None) or {}
    instant = "Instant" in (c.get("types") or [])
    for r in c.get("rules") or []:
        if hand and not instant and "Discard this card" not in str(r):
            continue
        e = effect_of(str(r))
        if e is not None:
            return e
    return None


def enters_and_takes(rules: Iterable[str]) -> Effect | None:
    """What a permanent does to another player's permanent as it enters. A creature whose text box is exchanged stays and does nothing more."""
    for r in rules or ():
        t = clean((r,))[0]
        if not re.match(r"(?:when|as) [^,]* enters\b", t):
            continue
        if "exchange" in t and "text box" in t:
            return Effect(TAKEN, "creature")
        e = effect_of(str(r))
        if e is not None and not e.damage:
            return e
    return None


def may_hit(e: Effect, p: Any) -> bool:
    """Whether the words allow this permanent (the engine's own list decides at the target prompt; this is for the cast)."""
    card = p.card or {}
    types = {t.lower() for t in card.get("types") or []} | ({"creature"} if p.is_creature else set())
    if e.max_mv is not None and int(card.get("mana_value") or 0) > e.max_mv:
        return False
    if e.damage:
        return p.is_creature and int(p.toughness or 0) <= e.damage
    if e.only and bound.on() and e.only not in str(card.get("mana_cost") or ""):
        return False
    if "blue" in e.kinds and "U" not in str(card.get("mana_cost") or ""):
        return False
    if "nonblack" in e.kinds and "B" in str(card.get("mana_cost") or ""):
        return False
    if "nonland" in e.kinds:
        return not p.is_land
    if "permanent" in e.kinds:
        return True
    if "land" in e.kinds and p.is_land:
        return "nonbasic" not in e.kinds or "Basic" not in (card.get("supertypes") or [])
    return any(t in e.kinds for t in types - {"land"})


SHUTS_CREATURES = re.compile(r"activated abilities of creatures(?: your opponents control)? can't be activated")


def shuts(name: str, commanders: Iterable[str], catalogue: Any) -> str:
    """The commander among these whose own activated ability this permanent forbids (Cursed Totem: Sisay, Thrasios, Kinnan; not a triggered one), or
    ''. An ability that makes mana for a tap counts as well: the text spares none."""
    from . import modules as M

    def rules(n: str) -> tuple:
        return tuple(((catalogue.get(n) if catalogue is not None else None) or {}).get("rules") or ())
    if not any(SHUTS_CREATURES.search(line) for line in clean(rules(name))):
        return ""
    return next((c for c in commanders if M.abilities(rules(c))), "")


def spare_land(view: Any, name: str) -> bool:
    """A land of ours pays for the answer (Daze returns an Island)."""
    kind = LAND_COST.get(name)
    return kind is not None and any(kind in ((p.card or {}).get("subtypes") or []) for p in view.me.battlefield)


IF_HELD = re.compile(r"if you control an? (\w+), you may (cast this spell without paying its mana cost|pay \d+ life rather than pay this spell's mana cost)")


def free_beside(ctx: Any, name: str) -> bool:
    """Free by its own words while we control something: Deadly Rollick beside our commander; Snuff Out beside a Swamp, for life."""
    rules = ((ctx.catalogue.get(name) if getattr(ctx, "catalogue", None) is not None else None) or {}).get("rules")
    m, me = IF_HELD.search(" | ".join(clean(rules))), ctx.view.me
    return m is not None and me.life > (10 if m.group(2).startswith("pay") else 0) and any(
        p.is_commander if m.group(1) == "commander" else m.group(1).title() in ((p.card or {}).get("subtypes") or ()) for p in me.battlefield)


def free_now(ctx: Any, name: str) -> bool:
    """The answer can be cast without the mana a line of ours still needs, whether or not that mana is there; also one that no list of ours knows (F-021,
    tr-r24 ia-fresh-03 s2 row 89: mana was held for Deadly Rollick with Rograkh in play)."""
    from ..competitive.roles import role_of
    how = role_of(name, getattr(ctx, "catalogue", None)).get("free", "none")
    if how == "commander":
        return any(p.is_commander for p in ctx.view.me.battlefield)
    if how == "phyrexian":
        return ctx.view.me.life > 10
    if spare_land(ctx.view, name) or free_beside(ctx, name):
        return True
    blue = sum(1 for h in ctx.view.hand if h.name != name and not h.is_land and is_blue(h.card))
    return how == "pact" or how == "pitch" and blue >= 1 or how == "pitch_off_turn" and blue >= 1 and not ctx.view.my_turn \
        or how == "pitch2" and blue >= 2
