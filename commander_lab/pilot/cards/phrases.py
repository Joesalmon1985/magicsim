"""The sentences of the engine's rules text as our words: effects, triggers, statics and activated abilities, put together from few patterns.

A line is read whole or not at all (``None``): what is half understood would be planned with as if it were true. What does not matter for our
plays is said as a trifle."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import replace
from .nouns import NUMBER, how_many, things
from .vocabulary import (ATTACKS, Ability, AddCounters, AsFlash, Attach, Boost, CARD_DRAWN, Choose, CostPart, DIES, DISCARDED, DRAW_STEP, DiscardCost, Draw,
                         END_STEP, ENTERS, EnterTapped, EntersTapped, EntersWith, ExileCost, Filter, HITS_PLAYER, LEAVES, MakeSacrifice, May, MoreLandDrops, NoCounter,
                         PayLife, RemoveCounters, ReturnCost, SACRIFICED, SEARCHED, SPELL_CAST, Sacrifice, Search, TAP, TapOther, Tax, Trigger, UPKEEP, Unsaid, Way)
from .words import (ANY, AtLeast, BASIC, BATTLEFIELD, CREATURE, Condition, Count, EACH, GRAVEYARD, HAND, LAND, OPPONENT, OPPONENTS, SELF, TurnIs, YOU,
                    of)
from .clauses import COUNT, abilities_in, count_of, effects, lower


def condition(text: str) -> Condition | None:
    """``you control a commander``, ``you control three or more artifacts``: what a trigger or ability asks before."""
    text = text.lower().strip(" .,")
    if text == "you have two or more opponents":
        return AtLeast(Count(zone="players", whose=OPPONENT), 2)
    if m := re.fullmatch(rf"you control ({NUMBER}) or more (other )?(.+)", text):
        what, n = things(m[3]), count_of(m[1])
    elif m := re.fullmatch(r"you control (?:an?|another) (.+)", text):
        kind = "|".join(m[1].split(" or an ")) if " or an " in m[1] else "|".join(m[1].split(" or a "))
        parts = [things(k) for k in kind.split("|")]
        if any(k is None for k in parts):
            return None
        kinds = [k for k in parts if k is not None]
        what = kinds[0] if len(kinds) == 1 else Filter(subtypes=tuple(x for k in kinds for x in k.subtypes)) if all(k == Filter(subtypes=k.subtypes) for k in kinds) else Filter(either=tuple(kinds))
        n = 1
    elif m := re.fullmatch(rf"you have ({NUMBER}) or more cards in (hand|your graveyard)", text):
        return AtLeast(Count(ANY, zone=HAND if m[2] == "hand" else GRAVEYARD), count_of(m[1]))
    elif m := re.fullmatch(rf"there are ({NUMBER}) or more (.+) in your graveyard", text):
        what = things(m[2])
        return None if what is None else AtLeast(Count(what, zone=GRAVEYARD), count_of(m[1]))
    else:
        return None
    return None if what is None else AtLeast(Count(what), n)


COMMANDER = AtLeast(Count(Filter(name="our commander")), 1)
_TRIGGERS: tuple[tuple[re.Pattern[str], Callable[[re.Match[str]], list[tuple[str, Filter | str, str]] | None]], ...] = tuple((re.compile(p, re.I), f) for p, f in (
    (r"when(?:ever)? \{this\} enters(?: the battlefield)?", lambda m: [(ENTERS, SELF, YOU)]),
    (r"when(?:ever)? \{this\} enters(?: the battlefield)? or attacks", lambda m: [(ENTERS, SELF, YOU), (ATTACKS, SELF, YOU)]),
    (r"when(?:ever)? \{this\} enters(?: the battlefield)? or dies", lambda m: [(ENTERS, SELF, YOU), (DIES, SELF, YOU)]),
    (r"when(?:ever)? \{this\} (?:enters|enters the battlefield) and (?:when|whenever) (?:it|\{this\}) dies", lambda m: [(ENTERS, SELF, YOU), (DIES, SELF, YOU)]),
    (r"whenever \{this\} attacks", lambda m: [(ATTACKS, SELF, YOU)]),
    (r"when(?:ever)? \{this\} dies", lambda m: [(DIES, SELF, YOU)]),
    (r"when \{this\} (?:is put into a graveyard from the battlefield)", lambda m: [(DIES, SELF, YOU)]),
    (r"when \{this\} leaves the battlefield", lambda m: [(LEAVES, SELF, YOU)]),
    (r"whenever \{this\} deals combat damage to (?:a player|an opponent|a player or planeswalker)", lambda m: [(HITS_PLAYER, SELF, YOU)]),
    (r"whenever equipped creature deals combat damage to a player", lambda m: [(HITS_PLAYER, "attached", YOU)]),
    (r"whenever (?:a|an|another) (.+?) deals combat damage to a player", lambda m: _of(HITS_PLAYER, m)),
    (r"whenever (\{this\} or another|a|an|another|one or more|one or more other) (.+?) (enters?|dies|die|attacks?)(?: the battlefield)?(?: under your control)?", lambda m: _others(m)),
    (r"whenever (?:equipped|enchanted) creature (dies|attacks)", lambda m: [(DIES if m[1] == "dies" else ATTACKS, "attached", YOU)]),
    (r"whenever (?:equipped|enchanted) creature deals (?:combat )?damage to (?:a player|an opponent)", lambda m: [(HITS_PLAYER, "attached", YOU)]),
    (r"whenever \{this\} deals damage to (?:a player|an opponent)", lambda m: [(HITS_PLAYER, SELF, YOU)]),
    (r"at the beginning of combat on your turn", lambda m: [("first main phase", SELF, YOU)]),
    (r"at the beginning of each of your main phases", lambda m: [("first main phase", SELF, YOU)]),
    (r"when(?:ever)? you cast (?:this spell|\{this\})", lambda m: [("cast", SELF, YOU)]),
    (r"whenever an opponent searches (?:their|a) library", lambda m: [(SEARCHED, ANY, OPPONENT)]),
    (r"at the beginning of your upkeep", lambda m: [(UPKEEP, SELF, YOU)]),
    (r"at the beginning of each (?:player's )?upkeep", lambda m: [(UPKEEP, SELF, EACH)]),
    (r"at the beginning of your draw step", lambda m: [(DRAW_STEP, SELF, YOU)]),
    (r"at the beginning of your end step", lambda m: [(END_STEP, SELF, YOU)]),
    (r"at the beginning of (?:each|the) end step", lambda m: [(END_STEP, SELF, EACH)]),
    (r"at the beginning of your (?:precombat|first) main phase", lambda m: [("first main phase", SELF, YOU)]),
    (r"whenever you cast (?:a|an) (.+?) spell", lambda m: _cast(m[1], YOU)),
    (r"whenever you cast or copy (?:a|an) (.+?) spell", lambda m: _cast(m[1], YOU)),
    (r"whenever you cast a spell", lambda m: [(SPELL_CAST, ANY, YOU)]),
    (r"whenever an opponent casts a spell", lambda m: [(SPELL_CAST, ANY, OPPONENT)]),
    (r"whenever an opponent casts (?:a|an) (.+?) spell", lambda m: _cast(m[1], OPPONENT)),
    (r"whenever a player casts (?:a|an) (.+?) spell", lambda m: _cast(m[1], EACH)),
    (r"whenever you draw a card", lambda m: [(CARD_DRAWN, ANY, YOU)]),
    (r"whenever an opponent draws a card", lambda m: [(CARD_DRAWN, ANY, OPPONENT)]),
    (r"whenever you sacrifice (?:a|an|another) (.+)", lambda m: _of(SACRIFICED, m)),
    (r"whenever you discard a card", lambda m: [(DISCARDED, ANY, YOU)]),
))


def _of(when: str, m: re.Match[str]) -> list[tuple[str, Filter | str, str]] | None:
    what = things(m[1])
    return None if what is None else [(when, replace(what, whose="anyone") if when == SACRIFICED else what, YOU)]


def _cast(kind: str, who: str) -> list[tuple[str, Filter | str, str]] | None:
    what = things(kind.replace(" and/or ", " or ") + ("" if kind.split()[-1] in ("instant", "sorcery") else " spell"))
    return None if what is None else [(SPELL_CAST, what, who)]


def _others(m: re.Match[str]) -> list[tuple[str, Filter | str, str]] | None:
    what = things(m[2])
    if what is None or what.whose == OPPONENT:
        return None                                       # what is theirs has another occasion than ours
    what = replace(what, whose=YOU, other=m[1].lower() in ("another", "one or more other"))
    when = {"e": ENTERS, "d": DIES, "a": ATTACKS}[m[3][0].lower()]
    return [(when, what, YOU)]


def trigger(line: str) -> list[Trigger] | None:
    line = re.sub(r"^(?:[A-Z][\w' ]+ )?- (?=When|At )", "", line)                               # an ability word in front
    for cut in re.finditer(", ", line):
        head, tail = line[:cut.start()], line[cut.end():]
        for pattern, build in _TRIGGERS:
            if (m := pattern.fullmatch(head)) and (when := build(m)) is not None:
                once = bool(re.search(r"\. This ability triggers only once each turn\.?$", tail))
                tail = re.sub(r"\. This ability triggers only once each turn\.?$", "", tail)
                asked = None
                if (cut_if := re.match(r"if (.+?), (?=\w)", tail)) is not None:
                    if (asked := condition(cut_if[1])) is None:
                        return None
                    tail = tail[cut_if.end():]
                if said := _modes(tail):
                    return [Trigger(w, (said,), what=what, who=who, condition=asked) for w, what, who in when]
                found = effects(tail)
                if found is None:
                    return None
                may = len(found) == 1 and isinstance(found[0], May) and not found[0].cost and not found[0].giving
                extra = (Unsaid("once each turn", trifle=True),) if once else ()
                return [Trigger(w, (*(found[0].effects if may else found), *extra), what=what, who=who, may=may, condition=asked) for w, what, who in when]    # type: ignore[union-attr]
    return None


def _modes(text: str) -> Choose | None:
    m = re.match(r"[Cc]hoose (one|two|one or both|one or more|up to one) - (?:&bull|\u2022)", text)
    if m is None:
        return None
    parts = [p.strip(" ;-") for p in re.split(r"&bull;?|\u2022", text)[1:]]
    found = [effects(p) for p in parts if p]
    if any(f is None for f in found):
        return None
    least, most = {"one": (1, 1), "two": (2, 2), "up to one": (0, 1)}.get(m[1], (1, len(found)))
    return Choose(tuple(f for f in found if f is not None), least, most)


_COST = r"(?:\{[0-9WUBRGCXP/]+\})+"


def extra_cost(cost: str) -> tuple[str, tuple[CostPart, ...]] | None:
    """A cost before the colon: its mana, and the rest."""
    pips, out = "", []
    for part in (p.strip() for p in re.split(r", (?!or )", cost)):
        low = lower(part)
        if part == "{T}":
            out.append(TAP)
        elif re.fullmatch(_COST, part):
            pips += part
        elif m := re.fullmatch(r"pay (\d+) life", low):
            out.append(PayLife(int(m[1])))
        elif low in ("sacrifice {this}", "sacrifice this artifact", "sacrifice this land", "sacrifice this creature", "sacrifice this enchantment"):
            out.append(Sacrifice())
        elif low == "exile {this} from your graveyard":
            out.append(ExileCost(SELF, zone=GRAVEYARD))
        elif low == "discard {this}":
            out.append(DiscardCost(SELF))
        elif low == "discard your hand":
            out.append(DiscardCost("hand"))
        elif m := re.fullmatch(rf"sacrifice ({NUMBER}|another) (.+)", low):
            if (what := things(m[2])) is None:
                return None
            out.append(Sacrifice(replace(what, other=m[1] == "another"), count_of(m[1])))
        elif m := re.fullmatch(rf"discard ({NUMBER}) (?:(.+) )?cards?", low):
            what = things(m[2]) if m[2] else ANY
            if what is None:
                return None
            out.append(DiscardCost(what, count_of(m[1])))
        elif m := re.fullmatch(rf"tap ({NUMBER}|another) untapped (.+)", low):
            if (what := things(m[2])) is None:
                return None
            out.append(TapOther(replace(what, other=m[1] == "another"), count_of(m[1])))
        elif m := re.fullmatch(rf"return ({NUMBER}) (.+ you control) to its owner's hand", low):
            if (what := things(m[2])) is None:
                return None
            out.append(ReturnCost(what, int(count_of(m[1]))))                                         # type: ignore[arg-type]
        elif m := re.fullmatch(rf"remove ({NUMBER}) ([+\d/]+|\w+) counters? from \{{this\}}", low):
            out.append(RemoveCounters(m[2], count_of(m[1])))
        elif m := re.fullmatch(rf"([+-])({NUMBER})", low):
            out.append(AddCounters("loyalty", count_of(m[2])) if m[1] == "+" else RemoveCounters("loyalty", count_of(m[2])))
        else:
            return None
    return pips, tuple(out)


def ability(line: str, nth: int) -> Ability | None:
    cost, colon, text = line.partition(": ")
    if not colon or (paid := extra_cost(cost)) is None:
        return None
    slow = bool(re.search(r"(?:Activate|Equip) only as a sorcery\.?", text)) or bool(re.match(r"[+-]", cost))
    once = "Activate only once each turn" in text
    text = re.sub(r"\.? ?Activate (?:this ability )?only (?:as a sorcery|once each turn)(?: and only once each turn)?\.?", "", text)
    asked = None
    if m := re.search(r"\.? ?Activate only if ([^.]+)\.?$", text):
        if (asked := condition(m[1])) is None:
            return None
        text = text[:m.start()]
    if "Activate only" in text or (found := effects(text)) is None:
        return None
    zone = GRAVEYARD if any(isinstance(p, ExileCost) and p.what == SELF for p in paid[1]) else HAND if any(isinstance(p, DiscardCost) and p.what == SELF for p in paid[1]) else BATTLEFIELD
    return Ability(f"ability {nth}", paid[0], paid[1], found, zone=zone, sorcery_speed=slow, condition=asked, per_turn=1 if once or re.match(r"[+-]", cost) else None)


_WORDLESS = re.compile(r"(?:partner(?: with .+)?|.* can be your commander|exalted|changeling|islandwalk|swampwalk|forestwalk|mountainwalk|plainswalk|devoid|ascend|"
                       r"you have no maximum hand size|cascade|improvise|affinity for artifacts|dredge \d+|soulbond|megamorph.*|morph.*|station|storied|ninjutsu.*|unleash|riot|mentor|dash.*|unearth.*|embalm.*|"
                       r"eternalize.*|madness.*|level up.*|suspend.*|foretell.*|plot.*|escape.*|disturb.*|encore.*|blitz.*|kicker.*|multikicker.*|overload.*|buyback.*|entwine.*|replicate.*|"
                       r"spectacle.*|surge.*|prowl.*|emerge.*|bestow.*|miracle.*|retrace|jump-start|aftermath|rebound|offspring.*|squad.*|casualty \d+|companion.*|"
                       r"daybound|nightbound|training|melee|evolve|enlist|prowess|infect|wither|persist|undying|shadow|fear|intimidate|skulk|horsemanship|"
                       r"toxic \d+|annihilator \d+|bushido \d+|rampage \d+|afflict \d+|ward.*|crew \d+|reconfigure.*|afterlife \d+|fabricate \d+|modular \d+|"
                       r"you may look at the top card of your library any time|\{this\} (?:attacks each combat if able|can't block|can't be blocked)|split second|"
                       r"play with the top card of your library revealed|choose a background|doctor's companion|friends forever|gift an? .+|umbra armor|flanking)", re.I)


def static(line: str, parts: dict[str, list]) -> bool:
    """A line that is neither triggered nor activated. True: put where it belongs."""
    text = lower(line).strip(" .")
    if _WORDLESS.fullmatch(text):
        word = text.split()[0].strip("{}")
        parts["static"].append(Unsaid(word, trifle=True))
    elif m := re.fullmatch(r"(equipped creature|enchanted creature) gets ([+-]\d+)/([+-]\d+)(?: and has (.+))?", text):
        words = abilities_in(m[4]) if m[4] else ()
        if words is None:
            return False
        parts["static"].append(Boost(int(m[2]), int(m[3]), what="attached", keywords=words))
    elif m := re.fullmatch(r"equipped creature has (.+)", text):
        if (words := abilities_in(m[1])) is None:
            return False
        parts["static"].append(Boost(0, 0, what="attached", keywords=words))
    elif m := re.fullmatch(r"equip (\{.+\})", text):
        parts["abilities"].append(Ability("equip", m[1], sorcery_speed=True, effects=(Attach(of(CREATURE, whose=YOU)),)))
    elif m := re.fullmatch(r"cycling (\{.+\})", text):
        parts["abilities"].append(Ability("cycling", m[1], extra=(DiscardCost(SELF),), zone=HAND, effects=(Draw(),)))
    elif m := re.fullmatch(r"(basic land|plains|island|swamp|mountain|forest)(?: )?cycling (\{.+\})", text):
        what = of(LAND, supers=(BASIC,)) if m[1] == "basic land" else of(LAND, subtypes=(m[1].capitalize(),))
        parts["abilities"].append(Ability("cycling", m[2], extra=(DiscardCost(SELF),), zone=HAND, effects=(Search(what),)))
    elif m := re.fullmatch(r"flashback (\{.+\})", text):
        parts["ways"].append(Way("flashback", m[1], zone=GRAVEYARD))
    elif m := re.fullmatch(r"evoke (\{.+\})", text):
        parts["ways"].append(Way("evoke", m[1], then=(MakeSacrifice(Filter(name=SELF), who=YOU),)))
    elif m := re.fullmatch(r"(.+?) (?:you control )?get ([+-]\d+)/([+-]\d+)(?: and have (.+))?", text):
        what, words = things(m[1] + ("" if "you control" in m[1] else " you control")), abilities_in(m[4]) if m[4] else ()
        if what is None or words is None or "you control" not in text:
            return False
        parts["static"].append(Boost(int(m[2]), int(m[3]), what=what, keywords=words))
    elif m := re.fullmatch(r"(.+?) you control have (.+)", text):
        what, words = things(m[1] + " you control"), abilities_in(m[2])
        if what is None or words is None:
            return False
        parts["static"].append(Boost(0, 0, what=what, keywords=words))
    elif m := re.fullmatch(r"(?:(.+) )?spells you cast cost \{(\d)\} less to cast", text):
        what = things(m[1].replace(" and ", " or ")) if m[1] else ANY
        if what is None:
            return False
        parts["static"].append(Tax(-int(m[2]), who=YOU, what=what))
    elif m := re.fullmatch(r"(?:(.+) )?spells your opponents cast cost \{(\d)\} more to cast", text):
        what = things(m[1].replace(" and ", " or ")) if m[1] else ANY
        if what is None:
            return False
        parts["static"].append(Tax(int(m[2]), who=OPPONENTS, what=what))
    elif m := re.fullmatch(rf"you may play {COUNT} additional lands? on each of your turns", text):
        parts["static"].append(MoreLandDrops(int(count_of(m[1]))))                                      # type: ignore[arg-type]
    elif text in ("this spell can't be countered", "{this} can't be countered"):
        parts["keywords"].append("uncounterable")
    elif m := re.fullmatch(r"(?:(.+) )?spells you control can't be countered", text):
        if (what := things(m[1]) if m[1] else ANY) is None:
            return False
        parts["static"].append(NoCounter(what))
    elif m := re.fullmatch(r"you may cast (?:(.+) )?spells as though they had flash", text):
        if (what := things(m[1]) if m[1] else ANY) is None:
            return False
        parts["static"].append(AsFlash(what))
    elif m := re.fullmatch(rf"\{{this\}} enters with {COUNT} ([+\d/]+|\w+) counters? on it", text):
        parts["enters"].append(EntersWith(m[2], count_of(m[1])))
    elif m := re.fullmatch(r"\{this\}'s power and toughness are each equal to the number of (.+)", text):
        if (n := how_many(m[1])) is None:
            return False
        parts["static"].append(Boost(n, n))
    elif m := re.fullmatch(r"enchant (.+)", text):
        what = {"creature or land": of(CREATURE, LAND), "player": None, "opponent": None}.get(m[1], things(m[1]))
        if what is None:
            return False
        parts["cast"].append(Attach(what))
    elif m := re.fullmatch(rf"as an additional cost to cast this spell, (.+)", text):
        paid = extra_cost(m[1])
        if paid is None or paid[0]:
            return False
        parts["extra"].extend(paid[1])
    elif m := re.fullmatch(r"\{this\} enters tapped unless (.+)", text):
        if (asked := condition(m[1])) is None:
            return False
        parts["enters"].append(EntersTapped(unless=asked))
    elif m := re.fullmatch(r"if (.+), you may cast this spell without paying its mana cost", text):
        asked = COMMANDER if m[1] == "you control a commander" else TurnIs(OPPONENT) if m[1] == "it's not your turn" else condition(m[1])
        if asked is None:
            return False
        parts["ways"].append(Way("free", condition=asked))
    elif m := re.fullmatch(r"(if it's not your turn, )?you may exile (an?|two) (\w+) cards? from your hand rather than pay this spell's mana cost", text):
        what = things(m[3] + " card")
        if what is None:
            return False
        parts["ways"].append(Way("pitch", extra=(ExileCost(replace(what, other=True), count=count_of(m[2])),), condition=TurnIs(OPPONENT) if m[1] else None))
    elif m := re.fullmatch(r"(.+?) (?:your opponents control|an opponent controls) enter tapped", text):
        if (what := things(m[1].replace(" and ", " or "))) is None:
            return False
        parts["static"].append(EnterTapped(what))
    elif m := re.fullmatch(r"\{this\} gets \+(\d)/\+(\d) for each (.+)", text):
        if (n := how_many(m[3])) is None or not isinstance(n, Count):
            return False
        parts["static"].append(Boost(replace(n, times=int(m[1])), replace(n, times=int(m[2]))))
    elif m := re.fullmatch(r"(?:equipped|enchanted) creature gets \+(\d)/\+(\d) for each (.+)", text):
        if (n := how_many(m[3])) is None or not isinstance(n, Count):
            return False
        parts["static"].append(Boost(replace(n, times=int(m[1])), replace(n, times=int(m[2])), what="attached"))
    elif re.fullmatch(r"creatures can't attack you(?: or planeswalkers you control)? unless their controller pays .+", text):
        parts["static"].append(Unsaid("creatures can't attack its controller for nothing", helps=True))
    elif re.fullmatch(r"this spell costs \{\d\} less to cast.*|each land is an? \w+ in addition to its other land types|splice onto arcane.*|transmute.*|fuse|hideaway.*", text):
        parts["static"].append(Unsaid("what makes it cheaper or better, left out", trifle=True))
    else:
        return False
    return True


def read(line: str, parts: dict[str, list], spell: bool) -> bool:
    """One line of a card into its parts; False if it says something that is not understood."""
    if static(line, parts):
        return True
    if re.match(r"(?:[A-Z][\w' ]+ )?(?:- )?(?:When|Whenever|At) ", line):
        if (found := trigger(line)) is None:
            return False
        parts["triggers"].extend(found)
        return True
    if ": " in line and '"' not in line.split(": ")[0]:
        if (a := ability(line, len(parts["abilities"]) + 1)) is None:
            return False
        parts["abilities"].append(a)
        return True
    if spell:
        if (modes := _modes(line)) is not None:
            if parts["cast"] or parts["modes"]:
                return False
            parts["modes"].extend(modes.modes)
            parts["choose"].append(modes.most)
            return True
        if (found := effects(line)) is None:
            return False
        parts["cast"].extend(found)
        return True
    return False


__all__ = ["effects", "read", "static", "trigger"]
