"""What the engine's rules text says about mana as our words: how much, of which colours, and what it may be spent on.

Read whole or not at all: mana we may not spend on what we meant it for takes the whole play back.
"""

from __future__ import annotations

import re
from dataclasses import replace

from .nouns import NUMBER, amount_of, number, things
from .vocabulary import CHOSEN, AddMana
from .words import ANYONE, COLOURS, Devotion, Filter

_PIP = r"\{[WUBRGC]\}"
_HARMLESS = re.compile(r"\.? ?(?:When you spend this mana to cast [^.]+, you gain [^.]+"
                       r"|(?:If|When) (?:that|this) mana is spent (?:on|to cast) [^.]+, (?:it|that spell|that creature|scry) [^.]+"
                       r"|(?:Until end of turn, )?you don't lose this mana as steps and phases end"
                       r"|(?:When|If) you next cast [^.]+|Roll a d20"
                       r"|If there are no \w+ counters on \{this\}, sacrifice it"
                       r"|\{this\} deals \d+ damage to you)(?=\.|$)", re.I)
_ONLY = re.compile(r"\.? ?Spend this mana only (?:to|on) ([^.]+?)\.?$", re.I)
_NOT = re.compile(r"\.? ?This mana can't be spent to cast (?:a )?non(\w+) spells?\.?$", re.I)
_CHOICE = re.compile(r"^choose a color\. add (one mana|an amount of mana) of that color (?:for each |equal to )(.+)$", re.I)


def limit(text: str) -> AddMana | None:
    """What stands after "Spend this mana only to": ``cast a creature spell of the chosen type or activate an ability of an Elf``."""
    spells, abilities = None, None
    rest = re.sub(r"\bto (?=cast|activate)", "", text.strip().lower())
    m = re.fullmatch(r"(?:cast (?P<spell>.+?))?(?:(?:^| or | and )activate (?P<what>.+))?", rest)
    if m is None or not (m["spell"] or m["what"]):
        return None
    if m["spell"] and (spells := _kind(m["spell"])) is None:
        return None
    if m["what"]:
        what = re.sub(r"\bsources?\b", "spell", re.sub(r"^(?:an ability|abilities)(?: of)?\s*", "", m["what"]))
        if (abilities := _kind(what) if what else Filter()) is None:
            return None
    if spells is not None and abilities is not None:
        # one filter for both: the ability of what may be cast with it; where they differ, what both allow
        return AddMana(only=None if spells == Filter() and abilities == Filter() else spells if spells != Filter() else abilities)
    if spells is not None:
        return AddMana(only=None if spells == Filter() else spells, only_spells=True)
    return AddMana(only=None if abilities == Filter() else abilities, only_abilities=True)


def _kind(text: str) -> Filter | None:
    chosen = " of the chosen type" in text
    text = text.replace(" of the chosen type", "")
    text = re.sub(r" spells? or an? ", " or ", text)
    if re.fullmatch(r"(?:a )?spells?", text):
        what: Filter | None = Filter()
    else:
        what = things(text)
    if what is None or what.whose != ANYONE or what.either and chosen:
        return None
    return replace(what, subtypes=(CHOSEN,)) if chosen else what


def _colours(text: str) -> str:
    """``{R} and/or {G}``, ``colors``."""
    return "".join(re.findall(r"\{([WUBRG])\}", text)) or COLOURS



def _made(text: str) -> AddMana | None:
    low = re.sub(r"\{(\w)\}", lambda m: "{" + m[1].upper() + "}", text.lower()).strip(" .")
    low = low.replace("{THIS}", "{this}")
    if m := re.fullmatch(rf"add ((?:{_PIP})+)", low):
        return AddMana("".join(re.findall(r"[WUBRGC]", m[1])))
    if m := re.fullmatch(rf"add ((?:{_PIP})+) for each (.+)", low) or re.fullmatch(rf"add an amount of ((?:{_PIP})) equal to (.+)", low):
        n = amount_of(m[2])
        return None if n is None else AddMana("".join(re.findall(r"[WUBRGC]", m[1])), times=n)
    if m := re.fullmatch(rf"add ({_PIP}) or ({_PIP})", low):
        return AddMana(any=1, among=m[1][1] + m[2][1])
    if m := re.fullmatch(rf"add ({NUMBER}) mana (?:of any (?:one )?color|in any combination of (.+))", low):
        n = number(m[1])
        if isinstance(n, int) and (m[2] is None or _sorts(m[2])):
            return AddMana(any=n, among=_colours(m[2] or ""), split=m[2] is not None)
    if m := re.fullmatch(r"add one mana of any color in your commanders?'s? color identity", low):
        return AddMana(any=1, among="identity")
    if m := re.fullmatch(r"add x mana (?:of any one color|in any combination of (.+?)), where x is (.+)", low):
        n = amount_of(m[2])
        return None if n is None or m[1] and not _sorts(m[1]) else AddMana(any=n, among=_colours(m[1] or ""), split=m[1] is not None)
    if m := _CHOICE.fullmatch(low):
        n = Devotion("") if m[2] == "your devotion to that color" else amount_of(m[2])
        return None if n is None else AddMana(any=n)
    if re.fullmatch(r"add one mana of any (?:color|type) that a land you control could produce", low):
        return AddMana(any=1, among="own lands")
    if re.fullmatch(r"add one mana of any color that a land an opponent controls could produce", low):
        return AddMana(any=1, among="opponents' lands")
    if re.fullmatch(r"add one mana of any color among legendary (?:permanents|creatures and planeswalkers) you control", low):
        return AddMana(any=1, among="legends")
    if re.fullmatch(r"add one mana of any color among (?:colors among )?permanents you control", low):
        return AddMana(any=1, among="own permanents")
    if re.fullmatch(r"for each color among permanents you control, add one mana of that color", low):
        return AddMana(any=1, among="own permanents", each=True)
    if m := re.fullmatch(rf"add ({NUMBER}) mana of the chosen color", low):
        n = number(m[1])
        return AddMana(any=n, among="imprint") if isinstance(n, int) else None
    return None


def _sorts(text: str) -> bool:
    return text == "colors" or re.fullmatch(rf"{_PIP}(?:(?:, | and/or |, and/or ){_PIP})*", text) is not None


def mana(text: str) -> AddMana | None:
    """``Add {C}{C}. Spend this mana only to cast artifact spells.``"""
    text = text.strip()
    while (short := _HARMLESS.sub("", text)) != text:
        text = short
    text = re.sub(r" or creature spells with \{X\} in their mana costs", "", text, flags=re.I)      # the narrower of the two
    bound: AddMana | None = AddMana()
    if m := _ONLY.search(text):
        bound, text = limit(m[1]), text[:m.start()]
    elif m := _NOT.search(text):
        bound, text = limit(f"cast {m[1]} spells or activate abilities"), text[:m.start()]
    made = _made(text)
    if made is None or bound is None:
        return None
    return replace(made, only=bound.only, only_spells=bound.only_spells, only_abilities=bound.only_abilities)


__all__ = ["limit", "mana"]
