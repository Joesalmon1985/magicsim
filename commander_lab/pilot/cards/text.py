"""Which described ability an object on the stack is. The engine shows its text only, and the text may be that of another card's
ability: a creature that borrows one shows the lender's words under its own name."""

from __future__ import annotations

import re
from functools import lru_cache

from . import vocabulary as v
from .card import Card, TABLE
from .generic import catalogue, plain
from .phrases import ability as read_ability
from .phrases import extra_cost, trigger

_THIS = "{this}"
_COST = r"(?:\{[^}]+\}|Sacrifice|Discard|Pay|Exile|Tap|Remove|Return)"
_ACTIVATED = re.compile(rf"^(?:{_COST}[^:]*|(?:[+-]?(?:\d+|X)[,:] ?)*[+-]?(?:\d+|X)): ")
_KEYWORD = re.compile(r"^(equip|cycling|transmute|crew)\b.*?((?:\{[^}]+\})+|\d+)", re.I)
_CHAPTER = re.compile(r"^(I|II|III) - ")
_UNFORESEEN = re.compile(r"^(crew|exalted)\b", re.I)              # for combat only
_SETS_OFF = re.compile(r"^(?:When|Whenever|At)\b")
_LOYALTY = re.compile(r"^(?:[+-]?(?:\d+|X)[:,] ?)+")
# what the engine's text says when a trigger of this kind is meant
_CUES = {v.ENTERS: r"\benters?\b", v.SPELL_CAST: r"\bcasts?\b", v.CARD_DRAWN: r"\bdraws?\b", v.TAPPED: r"becomes tapped|for mana",
         v.LAND_PLAYED: r"play another land|land you control enters", v.UPKEEP: r"\bupkeep\b", v.DISCARDED: r"\bdiscard",
         v.SACRIFICED: r"\bsacrifice", v.HITS_PLAYER: r"combat damage to a player", "hits us": r"combat damage to you",
         "first main phase": r"first main phase", "second main phase": r"postcombat main phase", "cumulative upkeep": r"^cumulative upkeep",
         v.DRAW_STEP: r"draw step", v.END_STEP: r"end step", v.LEAVES: r"\bleaves\b", v.DIES: r"\bdies?\b|put into (?:a|your) graveyard from the battlefield", v.ATTACKS: r"\battacks?\b", v.SEARCHED: r"searches",
         v.LIFE_GAINED: r"\bgains? life\b", v.LIFE_LOST: r"\bloses? life\b"}


def _bare(text: str, name: str) -> str:
    """The words without names, reminders and marks; an ability word in front ("Landfall -") says nothing."""
    text = re.sub(r"<i>.*?</i>|<[^>]+>|\([^()]*\)", " ", text.replace("&mdash;", "-").replace("&bull", " "))
    text = re.sub(r"\s+", " ", text.replace(name, _THIS)).strip(" :")
    text = re.sub(r"^- (?=[A-Z{])", "", text)
    if not _CHAPTER.match(text):
        text = re.sub(r"^[A-Z][^{}:.]{2,40}? - (?=[A-Z{])", "", text)
    return text


def _key(text: str) -> str:
    """Two texts of one ability have one key: loyalty and "this card" are written in different ways."""
    m = _KEYWORD.match(text)
    if m:
        return f"{m.group(1)} {m.group(2)}".lower()
    text = _LOYALTY.sub("", text)
    return re.sub(r"\W+", " ", re.sub(r"this (?:card|creature|artifact|land|permanent|enchantment)", _THIS, text)).strip().lower()


def _is_activated(text: str) -> bool:
    return bool(_ACTIVATED.match(text) or _KEYWORD.match(text)) and '"' not in text.split(":")[0]


@lru_cache(maxsize=1)
def _abilities() -> tuple[dict[tuple[str, str], v.Ability], dict[str, v.Ability]]:
    """The described abilities by the engine's text of them, in the printed order: of one card, and of any."""
    own: dict[tuple[str, str], v.Ability] = {}
    of_any: dict[str, v.Ability] = {}
    for name, card in TABLE.items():
        texts = [t for r in catalogue().get(name, {}).get("rules") or () if _is_activated(t := _bare(r, name))]
        if len(texts) == len(card.abilities):
            for text, ability in zip(texts, card.abilities):
                own[name, _key(text)] = ability
                of_any.setdefault(_key(text), ability)
    return own, of_any


def said_of(card: Card, ability: v.Ability) -> str:
    """The card's own words for this ability; "" if it has it from elsewhere. Of two with one effect, or of two with one mana cost, the whole
    price tells them apart: what is tapped, paid in life, given up."""
    lines = [t for r in catalogue().get(card.name, {}).get("rules") or () if _is_activated(_bare(t := re.sub(r"<[^>]+>", "", r), card.name))]
    if ability.key == "equip":                                                 # a keyword, beside others that attach it for another price
        lines = [t for t in lines if t.startswith("Equip") and ability.cost in t] or lines
    priced = [t for t in lines if extra_cost(re.sub(r"^- (?=\{)", "", plain(t).partition(": ")[0])) == (ability.cost, ability.extra)]
    meant = [t for t in priced or lines if effects_said(card, t) == ability.effects or (read := read_ability(plain(t), 0)) is not None and read.effects == ability.effects]
    return (meant or (priced if len(priced) == 1 else []) or [""])[0]


def effects_said(card: Card, text: str) -> tuple[v.Effect, ...] | None:
    """The effects of the ability with this text; None if no description fits it."""
    bare = _bare(text, card.name)
    if _UNFORESEEN.match(bare):
        return ()
    if _is_activated(bare):
        own, of_any = _abilities()
        ability = own.get((card.name, _key(bare))) or of_any.get(_key(bare))
        return ability.effects if ability is not None else None
    if bare.endswith("put that face down card into your hand."):
        return (v.Return(v.ANY, zone=v.EXILE),)
    if "its evoke cost was paid" in bare:
        way = card.way("evoke")
        return way.then if way is not None else None
    if bare.lower().startswith("when {this} enters") and (imprint := next((e for e in card.enters if isinstance(e, v.Imprint)), None)):
        return (imprint,)
    if bare.endswith("counter that spell.") and any(isinstance(s, v.CountersFree) for s in card.static):
        return (v.Counter(),)
    if (own := _triggers(card).get(_key(bare))) is not None:
        return own
    if chapter := _CHAPTER.match(bare):
        found = [t for t in card.triggers if t.when == f"chapter {len(chapter.group(1))}"]
    else:
        found = [t for t in card.triggers if re.search(_CUES.get(t.when, re.escape(t.when)), bare, re.I)]
        # the first words say when it happens; the others, what it does
        head = bare.split(",")[0]
        found = [t for t in found if re.search(_CUES.get(t.when, re.escape(t.when)), head, re.I)] or found
    said = [t for t in found if isinstance(t.condition, v.Was) and t.condition.word.removesuffix(" spent") in bare]
    if len(found) > 1:                                                        # "if {G}{G} was spent", "if it was kicked"
        found = said or [t for t in found if t.condition is None] or found
    effects = dict.fromkeys(t.effects for t in found)
    return next(iter(effects)) if len(effects) == 1 else _read(bare)


def _read(bare: str) -> tuple[v.Effect, ...] | None:
    """The words of a trigger that no description of the card fits, as the reader takes them: one that something else gave it."""
    effects = dict.fromkeys(t.effects for t in trigger(plain(bare)) or ())
    return next(iter(effects)) if len(effects) == 1 else None


@lru_cache(maxsize=4096)
def _triggers(card: Card) -> dict[str, tuple[v.Effect, ...]]:
    """The card's own triggers by the engine's text of them: what the reader makes of it, if the card has one that does this; else, if there
    are as many texts as triggers, the one in the same place."""
    texts = [t for r in catalogue().get(card.name, {}).get("rules") or () if _SETS_OFF.match(t := _bare(r, card.name))]
    done = {t.effects for t in card.triggers}
    out = {_key(t): said for t in texts if (said := _read(t)) in done}
    if len(texts) == len(card.triggers):
        for text, t in zip(texts, card.triggers):
            if re.search(_CUES.get(t.when, re.escape(t.when)), text, re.I):
                out.setdefault(_key(text), t.effects)
    return out                                                                 # type: ignore[return-value]


def gives_to_its_target(card: str) -> bool:
    """A spell that lets the player it names draw cards, or untaps what is theirs: for ourselves, unlike what harms."""
    text = " ".join(catalogue().get(card, {}).get("rules") or ()).lower()
    return re.search(r"^target player draws|[.>] ?target player draws|untap all tapped permanents of that type that player controls", text) is not None


@lru_cache(maxsize=None)
def exiles_itself(card: str) -> bool:
    """"Exile this spell" as a sentence of its own: it does not come to the graveyard, and nothing brings it back from there."""
    return any(re.search(r"(?:^|[.)>]\s*)Exile \{this\}\.", r) for r in catalogue().get(card, {}).get("rules") or ())


__all__ = ["effects_said", "exiles_itself", "gives_to_its_target"]
