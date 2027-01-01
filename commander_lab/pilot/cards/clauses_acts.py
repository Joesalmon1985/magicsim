"""Fights and bites, creatures here for a turn, statics that hold "as long as", tokens that an Equipment takes, and a few conditions.
``clauses`` asks for the sentences, ``phrases`` for the whole lines and the conditions."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import replace

from . import nouns
from .card import card
from .vocabulary import (ATTACKS, Ability, AddMana, CHOSEN, DiscardCost, Draw, PayLessMana, PutCounters, Sacrifice, Search, TAP, DIES, Amass, Boost, CastFromGraveyard, Effect, ENTERS, Grant, MakeToken, May, Mill,
                         Trigger, Unsaid, Way, WinGame)
from .words import (ANY, All, ARTIFACT, AtLeast, BASIC, BATTLEFIELD, Counters, LAND, Value, Condition, Count, CREATURE, Filter, GRAVEYARD, HAND, INSTANT, OPPONENT, SORCERY, TurnIs, YOU, of)
from .words_acts import AtCombatant, AttachToNew, Attacking, Bite, CameThisTurn, ForATurn, MadeToken, TheirLifeAtMost
from .words_deeds import AtMost
from .words_standing import DamageTimes, While

E = tuple[Effect, ...]
Parts = dict[str, list]

card("Zombie Army", "", "Creature - Zombie Army", pt="0/0", extra_colours="B")               # what amass makes

card("Lander", "", "Artifact - Lander", abilities=[Ability("search", "{2}", (TAP, Sacrifice()), (Search(of(LAND, supers=(BASIC,)), to=BATTLEFIELD, tapped=True),))])
card("Blood", "", "Artifact - Blood", abilities=[Ability("draw", "{1}", (TAP, DiscardCost(), Sacrifice()), (Draw(),))])
card("Gold", "", "Artifact - Gold", abilities=[Ability("any", extra=(Sacrifice(),), effects=(AddMana(any=1),))])
# by hand: its price grows with each time, which no line by itself can say
card("Everflowing Chalice", "{0}", "Artifact", abilities=[Ability("C", extra=(TAP,), effects=(AddMana("C", times=Counters("charge")),))],
     ways=[Way("kicked 1", "{2}", then=(PutCounters("charge", 1),)), Way("kicked 2", "{4}", then=(PutCounters("charge", 2),)),
           Way("kicked 3", "{6}", then=(PutCounters("charge", 3),)), Way("kicked 4", "{8}", then=(PutCounters("charge", 4),))])


def _less(text: str) -> Unsaid:
    return Unsaid(text, trifle=True)


def _say(*said: object) -> Callable[[re.Match[str]], E]:
    return lambda m: said  # type: ignore[return-value]


# ---- conditions ----------------------------------------------------------------------------------------------------
def acts_condition(text: str) -> Condition | None:
    """``an opponent has 10 or less life``, ``{this} entered this turn``: asked after ``phrases.condition`` knows no other."""
    if m := re.fullmatch(r"an opponent has (\d+) or less life", text):
        return TheirLifeAtMost(int(m[1]))                                                  # type: ignore[return-value]
    if text in ("{this} entered this turn", "{this} entered the battlefield this turn"):
        return CameThisTurn()                                                              # type: ignore[return-value]
    if text == "you created a token this turn":
        return MadeToken()                                                                 # type: ignore[return-value]
    if text == "you have no cards in hand":
        return AtMost(Count(ANY, zone=HAND), 0)                                            # type: ignore[return-value]
    if (m := re.fullmatch(r"you have exactly (\w+) cards in hand", text)) and isinstance(n := nouns.number(m[1]), int):
        return All((AtLeast(Count(ANY, zone=HAND), n), AtMost(Count(ANY, zone=HAND), n)))  # type: ignore[arg-type]
    if (m := re.fullmatch(r"(\w+) or more cards are in your graveyard", text)) and isinstance(n := nouns.number(m[1]), int):
        return AtLeast(Count(ANY, zone=GRAVEYARD), n)
    return None


# ---- sentences -----------------------------------------------------------------------------------------------------
def _theirs(text: str) -> Filter | None:
    """A creature (or planeswalker) that is not ours."""
    text = re.sub(r" (?:you don't control|an opponent controls)$", "", text)
    what = nouns.things(text)
    if what is None or not (CREATURE in what.types or any(CREATURE in f.types for f in what.either)):
        return None
    return replace(what, whose=OPPONENT) if not what.either else what


def _bite(m: re.Match[str]) -> E | None:
    what = _theirs(m["what"])
    return None if what is None else (Bite(what, fight=m["how"].startswith("fight"), up_to=bool(m.groupdict().get("up"))),)


def _own(m: re.Match[str]) -> E | None:
    what = _theirs(m["what"])
    return None if what is None else (Bite(what, fight=m["how"].startswith("fight"), by_self=True, up_to=bool(m["up"])),)


def _attach_token(m: re.Match[str]) -> E | None:
    name = nouns.token(m[1])
    return None if name is None or "creature" not in m[1].lower() else (MakeToken(name), AttachToNew())


def _capital(text: str) -> str:
    return re.sub(r"\b(white|blue|black|red|green|colorless) (\w+)", lambda m: f"{m[1]} {m[2].title()}", text)


def _flashback(m: re.Match[str]) -> E:
    kinds = tuple(t for w, t in (("instant", INSTANT), ("sorcery", SORCERY)) if w in m[1])
    return (Grant(CastFromGraveyard(of(*kinds), exiled_after=True, per_turn=1), "target"),)


_CHOSEN = r"(?:the colou?r of your choice|each colou?r)"

ACTS: tuple[tuple[str, Callable[[re.Match[str]], E | None]], ...] = (
    (r"target creature you control (?P<how>deals damage equal to its power) to (?:(?P<up>up to one) )?(?:another )?target (?P<what>.+)", _bite),
    (r"target creature you control (?P<how>fights) (?:(?P<up>up to one) )?(?:another )?target (?P<what>.+)", _bite),
    (r"(?:\{this\}|it) (?P<how>fights) (?:(?P<up>up to one) )?(?:another )?target (?P<what>.+)", _own),
    (r"(?:\{this\}|it) (?P<how>deals damage equal to its power) to (?:(?P<up>up to one) )?(?:another )?target (?P<what>creature.*)", _own),
    (r"(?:\{this\}|it) deals (\d+) damage to target attacking or blocking creature",
     lambda m: (AtCombatant(int(m[1]), to=of(CREATURE)),)),
    (r"you may put a creature card from your hand onto the battlefield\. that creature gains haste\. "
     r"(?:sacrifice (?:the|that) creature at the beginning of the next end step|at the beginning of the next end step, sacrifice (?:the|that) creature)",
     _say(May((ForATurn(of(CREATURE)),)))),
    (r"create (an? .+? creature token(?: with [a-z, ]+?)?), then attach \{this\} to it", lambda m: _attach_token(m)),
    (r"amass (zombies )?(\d+)", lambda m: (Amass("Zombie Army" if m[1] else "Army", int(m[2])),) if m[1] else None),
    (r"target (instant or sorcery|instant|sorcery) card in your graveyard gains flashback until end of turn", _flashback),
    (r"the flashback cost is equal to (?:its|that card's) mana cost", _say(_less("at its own price"))),
    (rf"target creature you control gains protection from {_CHOSEN} until end of turn",
     _say(Boost(0, 0, what=of(CREATURE, whose=YOU), keywords=("hexproof",), target=True), _less("and in combat"))),
    (rf"\{{this\}} gains protection from {_CHOSEN} until end of turn", _say(Boost(0, 0, keywords=("hexproof",)), _less("and in combat"))),
    (rf"put a \+1/\+1 counter on target creature you control\. it gains protection from {_CHOSEN} until end of turn",
     _say(Boost(0, 0, what=of(CREATURE, whose=YOU), keywords=("hexproof",), target=True), _less("a +1/+1 counter, and in combat"))),
    (r"(?:it|that creature|that permanent) (?:is|becomes) an? [\w ]+? in addition to its other (?:colors and )?(?:creature )?types", _say(_less("one more creature type"))),
    (r"target (?:player|opponent) exiles half (?:of )?their library, rounded (up|down)", lambda m: (Mill(0, half=m[1], exile=True),)),
    (r"you win the game", _say(WinGame())),
)


# ---- whole lines ---------------------------------------------------------------------------------------------------
_KEYWORD = r"(flying|first strike|double strike|deathtouch|haste|hexproof|indestructible|lifelink|menace|reach|trample|vigilance)"
_HAS = rf"(?:gets ([+-]\d+)/([+-]\d+)(?: and (?:has|gains) (.+?))?|has ((?:{_KEYWORD}(?:, | and |, and )?)+))"


def _while(gets: str, when: str) -> While | None:
    """``{this} gets +2/+2 as long as ...`` and the other way round."""
    from .clauses import abilities_in
    from .phrases import condition
    asked_text = when.strip()
    if asked_text in ("during your turn", "it's your turn"):
        asked: Condition | None = TurnIs(YOU)
    else:
        # "other Merfolk" beside one that is a Merfolk itself: one more is asked for, so that it is not counted for its own sake
        more = re.fullmatch(r"you control (?:(?:at least (\w+) other)|another) (.+)", asked_text)
        if more and isinstance(n := nouns.number(more[1] or "one"), int) and (what := nouns.things(more[2])) is not None:
            asked = AtLeast(Count(what), n + 1)
        else:
            asked = condition(asked_text)
    said = re.fullmatch(_HAS, gets)
    if asked is None or said is None:
        return None
    words = abilities_in(said[3] or said[4]) if said[3] or said[4] else ()
    if words is None:
        return None
    return While(asked, Boost(int(said[1] or 0), int(said[2] or 0), keywords=words))


def _worn(m: re.Match[str]) -> Boost:
    what = Filter(subtypes=("Aura", "Equipment") if m[3] == "aura and equipment" else (m[3].title(),))
    n = Count(what, zone="worn")
    return Boost(replace(n, times=int(m[1])), replace(n, times=int(m[2])))


def acts_line(line: str, text: str, parts: Parts) -> bool:
    """A whole line, ``text`` in small letters. True: put where it belongs."""
    text = re.sub(r"^(?:- )", "", text)
    if m := re.fullmatch(r"\{this\} (?P<gets>(?:gets|has) .+?) (?:as long as (?P<when>.+)|(?P<turn>during your turn))", text):
        found = _while(m["gets"], m["when"] or m["turn"])
    elif m := re.fullmatch(r"(?:as long as (?P<when>.+?)|(?P<turn>during your turn)), \{this\} (?P<gets>(?:gets|has) .+)", text):
        found = _while(m["gets"], m["when"] or m["turn"])
    elif m := re.fullmatch(r"\{this\} gets \+(\d+)/\+(\d+) for each (aura and equipment|aura|equipment) attached to (?:it|\{this\})", text):
        parts["static"].append(_worn(m))
        return True
    elif text in ("living weapon", "job select"):
        kind = "0/0 black Phyrexian Germ creature token" if text == "living weapon" else "1/1 colorless Hero creature token"
        parts["triggers"].append(Trigger(ENTERS, (MakeToken(nouns.token(kind) or ""), AttachToNew())))
        return True
    elif re.fullmatch(r"warp (?:\{\w\})+|compleated", text):
        parts["static"].append(_less("another way to pay for it"))
        return True
    elif m := re.fullmatch(r"whenever you attack with (two|three) or more creatures, (.+)", text):
        from .clauses import effects
        if (said := effects(m[2])) is None:
            return False
        parts["triggers"].append(Trigger(ATTACKS, said, what=of(CREATURE, whose=YOU), condition=Attacking(2 if m[1] == "two" else 3), once=True))  # type: ignore[arg-type]
        return True
    elif text == "nonbasic lands are mountains":
        parts["static"].append(PayLessMana("R", Filter(types=(LAND,), without=(BASIC,))))
        return True
    elif text == "double all damage that sources you control of the chosen type would deal":
        parts["static"].append(DamageTimes(times=2, what=Filter(subtypes=(CHOSEN,))))
        return True
    elif m := re.fullmatch(r"\{this\}'s power and toughness are each equal to (?:the number of cards in your opponents' graveyards|"
                          r"(the greatest mana value among artifacts you control))", text):
        n = Value("mana value", of=of(ARTIFACT, whose=YOU)) if m[1] else Count(ANY, zone=GRAVEYARD, whose=OPPONENT)
        parts["static"].append(Boost(n, n))
        return True
    elif m := re.fullmatch(r"whenever a (?:nontoken )?creature an opponent controls dies, (.+)", text):
        from .clauses import effects
        # what died is theirs: only sentences that do not speak of it
        if "nontoken" in text or re.search(r"\b(?:it|its|that|them|their)\b", m[1]) or (said := effects(m[1])) is None:
            return False
        parts["triggers"].append(Trigger(DIES, said, what=of(CREATURE, whose=OPPONENT), who=OPPONENT))
        return True
    elif m := re.fullmatch(r"whenever you attack a player, (.+)", text):
        from .clauses import effects
        if re.search(r"\b(?:that player|that|them)\b", m[1]) or (said := effects(m[1])) is None:
            return False
        parts["triggers"].append(Trigger(ATTACKS, said, what=of(CREATURE, whose=YOU), once=True))
        return True
    else:
        return False
    if found is None:
        return False
    parts["static"].append(found)
    return True


__all__ = ["ACTS", "acts_condition", "acts_line"]
