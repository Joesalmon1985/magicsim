"""Further lines that stay true while the permanent does; ``phrases`` asks here when its own patterns have none."""

from __future__ import annotations

import re
from dataclasses import replace

from .nouns import NUMBER, how_many, number, things
from .vocabulary import (ACTIVATE, Ability, AsFlash, Attach, Boost, CAST, ChoosesType, Damage, ENTERS, EntersWith, ExileObject, ExiledInstead, Forbid, Free, KeptTapped, MoreMilled,
                         NoCounter, Tax, Unsaid)
from .words import ARTIFACT, BATTLEFIELD, CREATURE, Count, DRAW_CARDS, EACH, ENCHANTMENT, Filter, INSTANT, LEGENDARY, OPPONENTS, PLANESWALKER, SELF, SORCERY, YOU, of


def more(text: str, parts: dict[str, list]) -> bool:
    """``text``: a whole line in small letters. True: put where it belongs."""
    static = parts["static"]
    if text == "your opponents can't cast spells during your turn":
        static.append(Forbid(CAST, who=OPPONENTS, during=YOU))
    elif text == "during your turn, your opponents can't cast spells or activate abilities of artifacts, creatures, or enchantments":
        static.extend((Forbid(CAST, who=OPPONENTS, during=YOU),
                       Forbid(ACTIVATE, who=OPPONENTS, what=of(ARTIFACT, CREATURE, ENCHANTMENT), during=YOU, mana_abilities_too=True)))
    elif text == "each opponent can't draw more than one card each turn":
        static.append(Forbid(DRAW_CARDS, who=OPPONENTS, per_turn=1))
    elif m := re.fullmatch(r"if a card would be put into an opponent's graveyard from anywhere, (?:instead exile it|exile it instead)( with a void counter on it)?", text):
        static.append(ExiledInstead(OPPONENTS))
        if m[1]:
            static.append(Unsaid("the void counter on it", trifle=True))
    elif m := re.fullmatch(r"(.+ spells) you control can't be countered", text):
        if (what := things(m[1].replace(" spells and ", " or ").replace(" and ", " or "))) is None:
            return False
        static.append(NoCounter(what))
    elif re.fullmatch(r"\{this\} can't be blocked (?:by|except by) [^.]+|creatures with power less than \{this\}'s power can't block creatures you control|enchanted creature can't be blocked", text):
        static.append(Unsaid("for combat", trifle=True))
    elif m := re.fullmatch(r"equipped creature can't be blocked and has shroud", text):
        static.extend((Boost(0, 0, what="attached", keywords=("shroud",)), Unsaid("for combat", trifle=True)))
    elif m := re.fullmatch(r"equip (legendary creature|commander) (\{[^}]+\}(?:\{[^}]+\})*)", text):
        what = of(CREATURE, supers=(LEGENDARY,), whose=YOU) if m[1].startswith("legendary") else of(CREATURE, name="our commander", whose=YOU)
        nth = len(parts["abilities"]) + 1
        parts["abilities"].append(Ability(f"ability {nth}", m[2].upper(), sorcery_speed=True, effects=(Attach(what),)))
    elif m := re.fullmatch(rf"\{{this\}} enters with (?:a|an) ([+\d/]+|\w+) counter on it for each (.+)", text):
        if not isinstance(n := how_many(m[2]), Count):
            return False
        parts["enters"].append(EntersWith(m[1], n))
    elif m := re.fullmatch(r"abilities you activate that aren't mana abilities cost \{(\d)\} less to activate\. this effect can't reduce the mana in that cost to less than one mana", text):
        static.append(Tax(-int(m[1]), who=YOU, minimum=1, abilities=True, not_mana=True))
    elif m := re.fullmatch(r"enchanted (?:artifact|creature|land|permanent)'s activated abilities cost \{(\d)\} less to activate\. this effect can't reduce the mana in that cost to less than one mana", text):
        static.append(Tax(-int(m[1]), what=Filter(name="attached"), minimum=1, abilities=True))
    elif m := re.fullmatch(r"you may pay \{0\} rather than pay the mana cost for (.+ spells) you cast", text):
        if (what := things(m[1])) is None:
            return False
        static.append(Free(what))
    elif m := re.fullmatch(r"any player may cast (creature cards with mana value \d+ or less) without paying their mana costs? and as though they had flash", text):
        if (what := things(m[1])) is None:
            return False
        static.extend((Free(what, who=EACH), AsFlash(what)))
    elif text == "as {this} enters, choose artifact, creature, enchantment, instant, or sorcery":
        parts["enters"].append(ChoosesType((ARTIFACT, CREATURE, ENCHANTMENT, INSTANT, SORCERY)))
    elif text == "as {this} enters, choose a card type":
        parts["enters"].append(ChoosesType((ARTIFACT, CREATURE, ENCHANTMENT, INSTANT, PLANESWALKER, SORCERY)))
    elif text == "creatures don't untap during their controllers' untap steps":
        static.append(KeptTapped(of(CREATURE)))
    elif text == "if an opponent would mill one or more cards, they mill twice that many cards instead":
        static.append(MoreMilled())
    elif text == "whenever a creature an opponent controls dies, put a +1/+1 counter on {this}":
        static.append(Unsaid("a counter when theirs die", trifle=True))
    else:
        return False
    return True


def across(line: str, parts: dict[str, list]) -> bool:
    """A line that says more about what another line of the same card has said; asked when all lines are read. True: taken in."""
    text = line.lower().strip(" .")
    if text == "when {this} leaves the battlefield, return the exiled card to the battlefield under its owner's control":
        for k, t in enumerate(parts["triggers"]):                  # with what it does on entering: exiled until this leaves
            held = [e for e in t.effects if isinstance(e, ExileObject) and e.zone == BATTLEFIELD and not e.returns]
            if t.when == ENTERS and t.what == SELF and len(held) == 1:
                parts["triggers"][k] = replace(t, effects=tuple(replace(e, returns="when this leaves") if e is held[0] else e for e in t.effects))
                return True
    elif m := re.fullmatch(r"when you cycle this card, it deals (\d+) damage to each opponent", text):
        for k, a in enumerate(parts["abilities"]):
            if a.key == "cycling":
                parts["abilities"][k] = replace(a, effects=(*a.effects, Damage(int(m[1]), to="each opponent")))
                return True
    return False


__all__ = ["across", "more"]
