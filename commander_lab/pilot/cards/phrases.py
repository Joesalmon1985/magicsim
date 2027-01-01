"""The sentences of the engine's rules text as our words: effects, triggers, statics and activated abilities, put together from few patterns.

A line is read whole or not at all (``None``): what is half understood would be planned with as if it were true. What does not matter for our
plays is said as a trifle."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import replace
from .nouns import amount_of, NUMBER, how_many, things, token
from .vocabulary import (ATTACKS, Ability, ActsAsHasty, AddMana, ChoosesType, HasAbility, AddCounters, AsFlash, Attach, Boost, CARD_DRAWN, Choose, CostPart, DIES, DISCARDED, DRAW_STEP, DiscardCost, Draw,
                         DAMAGES, END_STEP, ENTERS, EnterTapped, EntersAsCopy, EntersTapped, EntersWith, ExileCost, ExtraTrigger, Filter, GainLife, HITS_PLAYER, If, LAND_PLAYED, LEAVES, LIFE_GAINED,
                         LIFE_LOST, LandsFromGraveyard, LoseLife, MakeSacrifice, MakeToken, NewTargets, May, MoreLandDrops, MoreMana, MoreTokens, NoCounter, PayLife, RemoveCounters, Return, ReturnCost,
                         CHOSEN, LEFT_GRAVEYARD, NONCOMBAT_DAMAGE, OWN_LIFE_LOST, SACRIFICED, SEARCHED, SPELL_CAST, Sacrifice, Search, TAP, TAPPED, THAT_MUCH, TapOther, Tax, Trigger, UPKEEP, Unsaid, Value, Way, WinsOnEmptyDraw)
from .words import (ANY, ARTIFACT, All, AtLeast, BASIC, BATTLEFIELD, CREATURE, Colours, Condition, Count, Counters, EACH, GRAVEYARD, HAND, IT, LAND, OPPONENT, OPPONENTS, SELF, TurnIs, Was, YOU,
                    of)
from .clauses_acts import acts_condition, acts_line
from .clauses_chiefs import TRIGGERS as _CHIEF_TRIGGERS, ability_text, asked_if, station, tail_of
from .clauses import COUNT, abilities_in, count_of, effects, lower
from .statics_more import more as more_statics
from .clauses_deeds import deeds_line
from .clauses_standing import standing_line
from .commander_lines import commander_line
from .words_more import AreLands, FirstOf


def condition(text: str) -> Condition | None:
    """``you control a commander``, ``you control three or more artifacts``: what a trigger or ability asks before."""
    text = text.lower().strip(" .,")
    if text == "you cast it":
        return Was("cast")
    if text == "it was enchanted or equipped":
        return Was(text)
    if (m := re.fullmatch(rf"\{{this\}} has fewer than ({NUMBER}) ([+/\w]+) counters on it", text)) and isinstance(n := count_of(m[1]), int):
        return AtLeast(n - 1, Counters(m[2]))
    if text == "you have two or more opponents":
        return AtLeast(Count(zone="players", whose=OPPONENT), 2)
    if m := re.fullmatch(r"you control an (urza's [\w-]+) and an (urza's [\w-]+)", text):
        return All(tuple(AtLeast(Count(Filter(name=m[k].title().replace("'S", "'s").replace("-", " "))), 1) for k in (1, 2)))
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
    elif m := re.fullmatch(r"\{this\} has an? ([+/\w]+) counter on it", text):
        return AtLeast(Counters(m[1]), 1)
    elif m := re.fullmatch(rf"\{{this\}} has ({NUMBER}) or more ([+/\w]+) counters on it", text):
        return AtLeast(Counters(m[2]), count_of(m[1]))
    elif text == "you control your commander":
        return AtLeast(Count(Filter(name="our commander")), 1)
    elif m := re.fullmatch(rf"you control at least ({NUMBER}) (other )?(.+)", text):
        return condition(f"you control {m[1]} or more {m[2] or ''}{m[3]}")
    else:
        return acts_condition(text)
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
    (r"whenever (?:a|an) (.+?) you control enters(?: the battlefield)? tapped", lambda m: _entering_tapped(m[1])),
    (r"whenever (\{this\} or another|a|an|another|one or more|one or more other) (.+?) (enters?|dies|die|attacks?|(?:is|are) put into (?:a|your) graveyard from the battlefield)(?: the battlefield)?(?: under your control)?", lambda m: _others(m)),
    (r"whenever another creature dies, or a creature card is put into a graveyard from anywhere other than the battlefield, or a creature card leaves your graveyard",
     lambda m: [(DIES, of(CREATURE, whose=YOU, other=True), YOU)]),                      # the other two occasions are not watched for: it does more than we foresee
    (r"whenever (?:a|an) (.+?) enters or attacks", lambda m: _of(ENTERS, m) and [*(_of(ENTERS, m) or []), *(_of(ATTACKS, m) or [])]),
    (r"whenever you create or sacrifice a token", lambda m: [(ENTERS, Filter(token=True, whose=YOU), YOU), (SACRIFICED, Filter(token=True), YOU)]),
    (r"whenever \{this\} becomes tapped", lambda m: [(TAPPED, SELF, YOU)]),
    (r"whenever you gain life", lambda m: [(LIFE_GAINED, ANY, YOU)]),
    (r"whenever you lose life", lambda m: [(OWN_LIFE_LOST, ANY, YOU)]),
    (r"whenever a source you control deals noncombat damage to an opponent", lambda m: [(NONCOMBAT_DAMAGE, ANY, YOU)]),
    (r"whenever one or more (?:(.+?) )?cards leave your graveyard(?: during your turn)?", lambda m: _leaving(m[1])),
    (r"whenever you discard one or more cards", lambda m: [(DISCARDED, ANY, YOU)]),
    (r"whenever an opponent loses life", lambda m: [(LIFE_LOST, ANY, OPPONENT)]),
    (r"whenever (?:equipped|enchanted) creature (dies|attacks)", lambda m: [(DIES if m[1] == "dies" else ATTACKS, "attached", YOU)]),
    (r"whenever (?:equipped|enchanted) creature deals combat damage to (?:a player|an opponent)", lambda m: [(HITS_PLAYER, "attached", YOU)]),
    (r"whenever (?:equipped|enchanted) creature deals damage to (?:a player|an opponent)", lambda m: [(w, "attached", YOU) for w in (HITS_PLAYER, DAMAGES)]),
    (r"whenever \{this\} deals damage to (?:a player|an opponent)", lambda m: [(w, SELF, YOU) for w in (HITS_PLAYER, DAMAGES)]),
    (r"at the beginning of combat on your turn", lambda m: [("first main phase", SELF, YOU)]),
    (r"at the beginning of each of your main phases", lambda m: [("first main phase", SELF, YOU)]),
    (r"when(?:ever)? you cast (?:this spell|\{this\})", lambda m: [(SPELL_CAST, SELF, YOU)]),
    (r"whenever you cast (?:a|an) (.+?) spell with mana value (\d+) or (greater|less)", lambda m: _sized(m)),
    (r"whenever you cast your first (?:(.+?) )?spell(?: with \{x\} in its mana cost)?(?: each turn| during each opponent's turn)", lambda m: _cast(m[1], YOU) if m[1] else [(SPELL_CAST, ANY, YOU)]),
    (r"whenever an opponent searches (?:their|a) library", lambda m: [(SEARCHED, ANY, OPPONENT)]),
    (r"at the beginning of your upkeep", lambda m: [(UPKEEP, SELF, YOU)]),
    (r"at the beginning of each (?:player's )?upkeep", lambda m: [(UPKEEP, SELF, EACH)]),
    (r"at the beginning of (?:your|each player's) draw step", lambda m: [(DRAW_STEP, SELF, YOU)]),
    (r"at the beginning of your end step", lambda m: [(END_STEP, SELF, YOU)]),
    (r"at the beginning of (?:each|the) end step", lambda m: [(END_STEP, SELF, EACH)]),
    (r"at the beginning of your (?:precombat|first) main phase", lambda m: [("first main phase", SELF, YOU)]),
    (r"whenever you cast (?:a|an) (.+?) spell( of the chosen type)?", lambda m: _cast(m[1] + (m[2] or ""), YOU)),
    (r"whenever you cast or copy (?:a|an) (.+?) spell", lambda m: _cast(m[1], YOU)),
    (r"whenever you cast a spell(?: during your turn)?", lambda m: [(SPELL_CAST, ANY, YOU)]),
    (r"whenever an opponent casts a spell", lambda m: [(SPELL_CAST, ANY, OPPONENT)]),
    (r"whenever an opponent casts (?:a|an) (.+?) spell", lambda m: _cast(m[1], OPPONENT)),
    (r"whenever a player casts (?:a|an) (.+?) spell", lambda m: _cast(m[1], EACH)),
    (r"whenever you draw a card", lambda m: [(CARD_DRAWN, ANY, YOU)]),
    (r"whenever an opponent draws a card", lambda m: [(CARD_DRAWN, ANY, OPPONENT)]),
    (r"whenever you sacrifice (?:a|an|another) (.+)", lambda m: _of(SACRIFICED, m)),
    (r"whenever you discard a card", lambda m: [(DISCARDED, ANY, YOU)]),
    (r"when \{this\} enters(?: the battlefield)? or is put into a graveyard from the battlefield", lambda m: [(ENTERS, SELF, YOU), (DIES, SELF, YOU)]),
    (r"when \{this\} enters or leaves the battlefield", lambda m: [(ENTERS, SELF, YOU), (LEAVES, SELF, YOU)]),
    (r"whenever \{this\} attacks for the first time each turn", lambda m: [(ATTACKS, SELF, YOU)]),
    (r"whenever your commander enters or attacks", lambda m: [(ENTERS, Filter(name="our commander"), YOU), (ATTACKS, Filter(name="our commander"), YOU)]),
    (r"whenever an opponent plays a land", lambda m: [(LAND_PLAYED, of(LAND), OPPONENT)]),
    (r"whenever an opponent discards a card", lambda m: [(DISCARDED, ANY, OPPONENT)]),
    (r"whenever an opponent discards (?:a|an) (.+? card)", lambda m: _by_them(DISCARDED, m)),
    (r"whenever a player casts a spell", lambda m: [(SPELL_CAST, ANY, EACH)]),
    (r"whenever you cast your second spell each turn", lambda m: [(SPELL_CAST, ANY, YOU)]),
    (r"whenever an opponent casts their second spell each turn", lambda m: [(SPELL_CAST, ANY, OPPONENT)]),
    (r"at the beginning of each opponent's upkeep", lambda m: [(UPKEEP, SELF, OPPONENT)]),
    (r"at the beginning of each combat", lambda m: [("first main phase", SELF, EACH)]),
    *_CHIEF_TRIGGERS,
))


def _leaving(kind: str | None) -> list[tuple[str, Filter | str, str]] | None:
    what = things(kind) if kind else ANY
    return None if what is None else [(LEFT_GRAVEYARD, what, YOU)]


def _by_them(when: str, m: re.Match[str]) -> list[tuple[str, Filter | str, str]] | None:
    what = things(m[1])
    return None if what is None else [(when, what, OPPONENT)]


def _of(when: str, m: re.Match[str]) -> list[tuple[str, Filter | str, str]] | None:
    what = things(m[1])
    return None if what is None else [(when, replace(what, whose="anyone") if when == SACRIFICED else what, YOU)]


def _cast(kind: str, who: str) -> list[tuple[str, Filter | str, str]] | None:
    what = things(kind.replace(" and/or ", " or ") + ("" if kind.split()[-1] in ("instant", "sorcery", "type") else " spell"))
    return None if what is None else [(SPELL_CAST, what, who)]


def _sized(m: re.Match[str]) -> list[tuple[str, Filter | str, str]] | None:
    found = _cast(m[1], YOU)
    return None if found is None else [(w, replace(what, **{"min_value" if m[3] == "greater" else "max_value": int(m[2])}), who) for w, what, who in found]      # type: ignore[arg-type]


def _others(m: re.Match[str]) -> list[tuple[str, Filter | str, str]] | None:
    what = things(m[2])
    if what is None or what.whose == OPPONENT:
        return None                                       # what is theirs has another occasion than ours
    what = replace(what, whose=YOU, other=m[1].lower() in ("another", "one or more other"))
    when = DIES if m[3].endswith("from the battlefield") else {"e": ENTERS, "d": DIES, "a": ATTACKS}[m[3][0].lower()]
    return [(when, what, YOU)]


def _entering_tapped(kind: str) -> list[tuple[str, Filter | str, str]] | None:
    what = things(kind)
    return None if what is None else [(ENTERS, replace(what, whose=YOU, tapped=True), YOU)]


def _within(effects_: tuple) -> Iterator:
    """Every effect, also those inside another."""
    for e in effects_:
        yield e
        if isinstance(e, (May, If)):
            yield from _within(e.effects if isinstance(e, May) else (*e.then, *e.otherwise))
        elif isinstance(e, Choose):
            yield from _within(tuple(x for mode in e.modes for x in mode))


def _fits(found: tuple, when: str = "", what: Filter | str = "") -> bool:
    """Only an occasion can say what "that much" and "that card" are; this card comes back by itself only when it has just died."""
    attaches = any(isinstance(e, Attach) for e in _within(found))
    for e in _within(found):
        if attaches and isinstance(e, Boost) and e.what == IT:
            return False                                        # "that creature" is the one attached to, not what set it off
        if isinstance(e, Attach) and e.what.name == IT:                   # what came back, or what entered: never a token made meanwhile
            inner = tuple(_within(found))
            if any(isinstance(x, MakeToken) for x in inner) or not (any(isinstance(x, Return) and x.what.name == IT for x in inner) if when == DIES
                                                                    else when == ENTERS and isinstance(what, Filter)):
                return False
        if isinstance(e, (Draw, GainLife, LoseLife)) and isinstance(e.n, Value) and e.n.what == THAT_MUCH and when not in (LIFE_GAINED, LIFE_LOST, OWN_LIFE_LOST, NONCOMBAT_DAMAGE):
            return False
        if isinstance(e, Return) and e.what.name == IT and when != DIES:
            return False
        if isinstance(e, Return) and e.what.name == SELF and when and not (when == DIES and what == SELF):
            return False                                        # a trigger in the graveyard is not watched for
    return True


_ONCE = r"\. (?:This ability triggers|Do this) only once each turn\.?$"


def trigger(line: str) -> list[Trigger] | None:
    line = re.sub(r"^(?:[A-Z][\w' ]+ )?- (?=When|At )", "", line)                               # an ability word in front
    for cut in re.finditer(", ", line):
        head, tail = line[:cut.start()], line[cut.end():]
        if re.match(r"or (?:a|an|another|when(?:ever)?) ", tail):
            continue                                                                         # the occasion goes on
        for pattern, build in _TRIGGERS:
            if (m := pattern.fullmatch(head)) and (when := build(m)) is not None:
                once = bool(re.search(_ONCE, tail))
                tail = re.sub(_ONCE, "", tail)
                if head.lower() == "whenever you discard one or more cards":                     # once for each is the same damage, and only that
                    if not re.fullmatch(r"\{this\} deals that much damage to each opponent\.?", tail):
                        return None
                    tail = tail.replace("that much", "1")
                if all(w == ENTERS and what == SELF for w, what, _ in when):
                    tail = re.sub(r"\battach it to target\b", "attach {this} to target", tail)
                    tail = re.sub(r"^sacrifice it(?=\. When you do)", "sacrifice {this}", tail)            # only here is "it" surely this permanent
                if all(w in (DAMAGES, HITS_PLAYER) and who == YOU for w, _, who in when):
                    tail = tail.replace(" that player controls", " an opponent controls")
                tail = re.sub(r"^if it doesn't have the same name as .+?, (?=\w+ )", "", tail)                 # in a deck of single cards it never has
                tail = re.sub(r"^if \{this\} is untapped, that player draws an additional card", "draw a card", tail) if "draw step" in head else tail
                if all(who == OPPONENT for _, _, who in when):
                    tail = re.sub(r"^they lose", "that player loses", tail)
                    tail = re.sub(r"damage to them\b", "damage to that player", tail)
                asked = None
                if first := re.fullmatch(r"(?i)whenever you cast your first .*?spell(?: with \{x\} in its mana cost)?( each turn| during each opponent's turn)", head):
                    kind = when[0][1]
                    asked = FirstOf(kind if isinstance(kind, Filter) else ANY, has_x="{x}" in head.lower())
                    asked = All((TurnIs(OPPONENT), asked)) if "opponent" in first[1] else asked
                if all(w == SPELL_CAST and who == YOU and isinstance(what, Filter) and what.types and set(what.types) <= {"Instant", "Sorcery"} for w, what, who in when) \
                        and re.fullmatch(r"(?:you may )?copy (?:it|that spell)(?:\. [Yy]ou may choose new targets for the copy)?\.?", tail):
                    return [Trigger(w, (NewTargets(replace(what, whose=YOU), copy=True),), what=what, who=who, may=tail.startswith("you may"), once=once, condition=asked) for w, what, who in when]  # type: ignore[arg-type]
                if any(who == EACH for _, _, who in when) and head.lower() == "whenever a player casts a spell" and re.search(r"that player|its controller", tail):
                    return None                                                          # "that player" may be us
                tail = tail_of(head, when, tail)
                asked = Was("their second this turn") if "second spell each turn" in head else asked
                once = once or "for the first time each turn" in head or head.lower().startswith(("whenever one or more", "whenever you attack")) \
                    and all(w in (ATTACKS, HITS_PLAYER) for w, _, _ in when)
                asked = TurnIs(YOU) if head.lower().endswith("your graveyard during your turn") else asked
                if (cut_if := re.match(r"if (.+?), (?=\w)", tail)) is not None:
                    if asked is not None or (asked := condition(cut_if[1]) or asked_if(cut_if[1])) is None:
                        return None
                    tail = tail[cut_if.end():]
                if said := _modes(tail):
                    if not all(_fits((said,), w, what) for w, what, _ in when):
                        return None
                    return [Trigger(w, (said,), what=what, who=who, condition=asked, once=once) for w, what, who in when]
                found = effects(tail)
                if found is None or not all(_fits(found, w, what) for w, what, _ in when):
                    return None
                may = len(found) == 1 and isinstance(found[0], May) and not found[0].cost and not found[0].giving and not found[0].otherwise
                return [Trigger(w, found[0].effects if may else found, what=what, who=who, may=may, condition=asked, once=once) for w, what, who in when]    # type: ignore[union-attr]
    return None


def _modes(text: str) -> Choose | None:
    """A mode we cannot read is said to be so, and the others can still be chosen."""
    m = re.match(r"[Cc]hoose (one|two|one or both|one or more|up to one) - (?:&bull|\u2022)", text)
    if m is None:
        return None
    parts = [p.strip(" ;-") for p in re.split(r"&bull;?|\u2022", text)[1:]]
    found = [effects(p) for p in parts if p]
    least, most = {"one": (1, 1), "two": (2, 2), "up to one": (0, 1)}.get(m[1], (1, len(found)))
    if sum(f is not None for f in found) < max(least, 1):
        return None
    return Choose(tuple((Unsaid(p[:120]),) if f is None else f for p, f in zip(filter(None, parts), found)), least, most)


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
        elif low in ("discard {this}", "discard this card"):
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
        elif m := re.fullmatch(rf"exile ({NUMBER}) (?:(.+) )?cards? from your graveyard", low):
            what = things(m[2]) if m[2] else ANY
            if what is None:
                return None
            out.append(ExileCost(what, GRAVEYARD, count_of(m[1])))
        elif m := re.fullmatch(rf"tap ({NUMBER}|another) untapped (.+)", low):
            if (what := things(m[2])) is None:
                return None
            out.append(TapOther(replace(what, other=m[1] == "another"), count_of(m[1])))
        elif m := re.fullmatch(rf"return ({NUMBER}) (.+ you control) to its owner's hand", low):
            if (what := things(m[2])) is None:
                return None
            out.append(ReturnCost(what, int(count_of(m[1]))))                                         # type: ignore[arg-type]
        elif m := re.fullmatch(r"put an? (verse|-1/-1|-0/-1) counter on \{this\}", low):
            out.append(AddCounters(m[1]))
        elif m := re.fullmatch(rf"remove ({NUMBER}) ([-+\d/]+|\w+) counters? from \{{this\}}", low):
            out.append(RemoveCounters(m[2], count_of(m[1])))
        elif m := re.fullmatch(rf"([+-])({NUMBER})", low):
            out.append(AddCounters("loyalty", count_of(m[2])) if m[1] == "+" else RemoveCounters("loyalty", count_of(m[2])))
        else:
            return None
    return pips, tuple(out)


def ability(line: str, nth: int) -> Ability | None:
    cost, colon, text = line.partition(": ")
    cost, needs = station(cost)
    cost = re.sub(r"^- (?=\{)", "", cost)                                                  # an ability word stood in front: channel
    text = re.sub(r"\. This ability costs \{\d\} less to activate for each .+$", "", text) if colon else text
    if not colon or (paid := extra_cost(cost)) is None:
        return None
    slow = bool(re.search(r"(?:Activate|Equip) only as a sorcery\.?", text)) or bool(re.match(r"[+-]", cost))
    once = "Activate only once each turn" in text
    text = re.sub(r"\.? ?Activate (?:this ability )?only (?:as a sorcery|once each turn)(?: and only once each turn)?\.?", "", text)
    asked = needs
    if m := re.search(r"\.? ?Activate only if ([^.]+)\.?$", text):
        if needs is not None or (asked := condition(m[1]) or asked_if(m[1], ability=True)) is None:
            return None
        text = text[:m.start()]
    text = ability_text(text)
    said = _modes(text.strip())
    if "Activate only" in text or (found := (said,) if said else effects(text)) is None or not _fits(found):
        return None
    back = any(isinstance(e, Return) and e.what.name == SELF and e.zone == GRAVEYARD for e in _within(found))
    zone = GRAVEYARD if back or any(isinstance(p, ExileCost) and p.what == SELF for p in paid[1]) else HAND if any(isinstance(p, DiscardCost) and p.what == SELF for p in paid[1]) else BATTLEFIELD
    return Ability(f"ability {nth}", paid[0], paid[1], found, zone=zone, sorcery_speed=slow, condition=asked, per_turn=1 if once or re.match(r"[+-]", cost) else None)


_WORDLESS = re.compile(r"(?:partner(?: with .+)?|.* can be your commander|exalted|changeling|islandwalk|swampwalk|forestwalk|mountainwalk|plainswalk|devoid|ascend|"
                       r"you have no maximum hand size|cascade|improvise|affinity for artifacts|affinity for creatures|dredge \d+|soulbond|megamorph.*|morph.*|station|storied|ninjutsu.*|unleash|riot|mentor|dash.*|unearth.*|embalm.*|"
                       r"eternalize.*|madness.*|level up.*|suspend.*|foretell.*|plot.*|escape.*|disturb.*|encore.*|blitz.*|kicker.*|multikicker.*|overload.*|buyback.*|entwine.*|replicate.*|"
                       r"spectacle.*|surge.*|prowl.*|emerge.*|bestow.*|miracle.*|retrace|jump-start|aftermath|rebound|offspring.*|squad.*|casualty \d+|companion.*|"
                       r"daybound|nightbound|start your engines!|myriad|dethrone|battle cry|cipher|partner(?:-| - |&mdash;).+|hexproof from .+|protection from multicolored|training|melee|evolve|enlist|prowess|infect|wither|persist|undying|shadow|fear|intimidate|skulk|horsemanship|"
                       r"toxic \d+|annihilator \d+|bushido \d+|rampage \d+|afflict \d+|ward.*|crew \d+|reconfigure.*|afterlife \d+|fabricate \d+|modular \d+|"
                       r"you may look at the top card of your library any time|\{this\} (?:attacks each combat if able|can't block|can't be blocked)|split second|"
                       r"play with the top card of your library revealed|choose a background|doctor's companion|friends forever|gift an? .+|umbra armor|flanking)", re.I)


def _rule(line: str, text: str, parts: dict[str, list]) -> bool:
    """Lines that change a rule for as long as the permanent stays, or for this card wherever it is."""
    if m := re.fullmatch(r"you may cast (?:\{this\}|this card) from your graveyard(?: as long as (.+))?", text):
        asked = condition(m[1]) if m[1] else None
        if m[1] and asked is None:
            return False
        parts["ways"].append(Way("graveyard", cost=None, condition=asked, zone=GRAVEYARD))
    elif m := re.fullmatch(r"you may have \{this\} enter(?: the battlefield)? as a copy of (?:any|a|an) (.+?)(?: on the battlefield)?", text):
        if (what := things(m[1])) is None:
            return False
        parts["enters"].append(EntersAsCopy(what))
    elif text == "you may activate abilities of creatures you control as though those creatures had haste":
        parts["static"].append(ActsAsHasty(of(CREATURE, whose=YOU)))
    elif m := re.fullmatch(r"(?i)(?:(.+? you control) have|(?:enchanted|equipped) (?:creature|artifact|land) has) \"(.+)\"", line.strip(" .")):
        inner = re.sub(r"\b[Tt]his (?:creature|artifact|land|token|permanent)\b", "{this}", m[2]).rstrip(".")
        gift = ability(inner, 1)
        who = things(m[1]) if m[1] else "attached"
        if gift is None or who is None:
            return False
        parts["static"].append(HasAbility(who, gift))
    elif m := re.fullmatch(r"(.+?) spells you cast have affinity for (artifacts|creatures)", text) or re.fullmatch(r"()spells you cast have affinity for (artifacts|creatures)", text):
        what = things(m[1].replace(" and ", " or ")) if m[1] else ANY
        if what is None:
            return False
        parts["static"].append(Tax(Count(of(ARTIFACT if m[2] == "artifacts" else CREATURE), times=-1), who=YOU, what=what))
    elif re.fullmatch(r"protection from (?:humans|goblins|zombies|elves|dragons)", text):
        parts["static"].append(Unsaid("protection from a creature type", trifle=True))
    elif re.fullmatch(r"if (?:one or more tokens would be created under your control, twice that many of those tokens are created instead|"
                      r"an effect would create one or more tokens under your control, it creates twice that many of those tokens instead)", text):
        parts["static"].append(MoreTokens())
    elif m := re.fullmatch(r"[Ii]f one or more tokens would be created under your control, those tokens plus (that many|an additional) (.+? tokens?) are created instead", line.strip(" .")):
        if (name := token(m[2])) is None:
            return False
        parts["static"].append(MoreTokens(1, also=(name,), each=m[1] == "that many"))
    elif m := re.fullmatch(r"[Ii]f one or more creature tokens would be created under your control, that many (.+? tokens?(?: with [a-z, ]+?)?) are created instead", line.strip(" .")):
        if (name := token(m[1])) is None:
            return False
        parts["static"].append(MoreTokens(1, instead=name))
    elif text == "if you would create a clue, food, or treasure token, instead create one of each":
        parts["static"].append(MoreTokens(1, also=("Clue", "Food", "Treasure"), only=("Clue", "Food", "Treasure")))
    elif m := re.fullmatch(r"if (?:(?:a|an) (.+?) (dying|entering)|you casting or copying an (instant or sorcery) spell) causes a triggered ability of a permanent you control to trigger, "
                           r"that ability triggers an additional time", text):
        if (what := things(m[1] or m[3])) is None:
            return False
        parts["static"].append(ExtraTrigger(when=SPELL_CAST if m[3] else DIES if m[2] == "dying" else ENTERS, cause=what))
    elif m := re.fullmatch(r"if (?:a triggered|an) ability of (?:a |an )?(.+) triggers, (?:it|that ability) triggers an additional time", text):
        if (what := things(m[1].removeprefix("another ").replace(" or another ", " or "))) is None:
            return False
        parts["static"].append(ExtraTrigger(what))
    elif text == "nontoken creatures you control are forest lands in addition to their other types":
        parts["static"].append(AreLands(of(CREATURE, whose=YOU, token=False), Ability("G", extra=(TAP,), effects=(AddMana("G"),))))
    elif text == "lands you control enter untapped":
        parts["static"].append(Unsaid("lands enter untapped", trifle=True))
    elif m := re.fullmatch(r"(?:equipped|enchanted) creature gets ([+-]\d+)/([+-]\d+), has \w+, and is an? .+", text):
        parts["static"].extend((Boost(int(m[1]), int(m[2]), what="attached"), Unsaid("what else it becomes", trifle=True)))
    elif re.fullmatch(r"(?:\{\w\}, )*sacrifice x [a-z ]+: target creature gets \+x/-x until end of turn", text):
        parts["static"].append(Unsaid("as many as we give up", trifle=True))
    elif m := re.fullmatch(rf"\{{this\}} enters tapped with {COUNT} ([-+\d/]+|\w+) counters? on it", text):
        parts["enters"].extend((EntersTapped(), EntersWith(m[2], count_of(m[1]))))
    elif text == "{this} is the chosen type in addition to its other types":
        parts["static"].append(Unsaid("its own type", trifle=True))
    elif re.fullmatch(r"spells your opponents cast that target \{this\} cost an additional \d+ life to cast", text):
        parts["static"].append(Unsaid("dearer for opponents to aim at", trifle=True))
    elif text == "all creatures have haste":
        parts["static"].append(Boost(0, 0, what=of(CREATURE), keywords=("haste",)))
    elif text == "you may play lands from your graveyard":
        parts["static"].append(LandsFromGraveyard())
    elif text == "if you would draw a card while your library has no cards in it, you win the game instead":
        parts["static"].append(WinsOnEmptyDraw())
    elif m := re.fullmatch(r"activated abilities of (.+? you control) cost \{(\d)\} less to activate\. this effect can't reduce the mana in that cost to less than one mana", text):
        if (what := things(m[1])) is None:
            return False
        parts["static"].append(Tax(-int(m[2]), who=YOU, what=what, minimum=1, abilities=True))
    elif m := re.fullmatch(r"whenever enchanted (?:land|forest) is tapped for mana, its controller adds an additional (?:(one mana of any color)|(one mana of the chosen color)|((?:\{[WUBRGC]\})+))", text):
        parts["static"].append(MoreMana("attached", "any" if m[1] else "imprint" if m[2] else "".join(re.findall(r"[WUBRGC]", m[3]))))
    elif re.fullmatch(r"whenever (?:a player taps|you tap) a land for mana, (?:that player adds|add) one mana of any type that land produced", text):
        parts["static"].append(MoreMana(of(LAND)))
    elif m := re.fullmatch(r"whenever you tap a (creature|land) for mana, add (?:an additional )?\{([WUBRGC])\}", text):
        parts["static"].append(MoreMana(of(m[1].capitalize(), whose=YOU), m[2]))
    elif m := re.fullmatch(r"if you tap a permanent for mana, it produces (twice|three times) as much of that mana instead", text):
        parts["static"].append(MoreMana(Filter(whose=YOU), times=2 if m[1] == "twice" else 3))
    elif re.fullmatch(r"protection from (?:white|blue|black|red|green)(?: and from (?:white|blue|black|red|green))?", text):
        parts["static"].append(Unsaid("protection from a colour", trifle=True))
    elif m := re.fullmatch(r"whenever you tap an? (plains|island|swamp|mountain|forest) for mana, add an additional \{([WUBRGC])\}", text):
        parts["static"].append(MoreMana(Filter(subtypes=(m[1].capitalize(),), whose=YOU), m[2]))
    elif text == "extort":
        parts["triggers"].append(Trigger(SPELL_CAST, (May((LoseLife(1, "opponents", ours=True),), "{W/B}"),), what=Filter()))
    elif re.fullmatch(r"echo (?:\{\w\})+", text):
        parts["static"].append(Unsaid("echo, due at a later upkeep", trifle=True))
    else:
        return False
    return True


_GUARD = re.compile(r",? (?:and )?(?:have |has )?(?:ward(?: \{[^}]+\})+|protection from (?:white|blue|black|red|green)(?: and from (?:white|blue|black|red|green))?)$")


def static(line: str, parts: dict[str, list]) -> bool:
    """A line that is neither triggered nor activated. True: put where it belongs."""
    text = lower(line).strip(" .")
    if re.match(r".*you control|equipped creature", text) and not re.match(r"(?:when|whenever|at) |[^\"]*: ", text) and (m := _GUARD.search(text)):        # what guards them besides
        head = text[:m.start()]
        if not re.fullmatch(r".+ you control", head) and not static(head, parts):
            return False
        parts["static"].append(Unsaid("ward or protection from colours", trifle=True))
        return True
    if standing_line(line, text, parts) or deeds_line(line, text, parts) or acts_line(line, text, parts) or commander_line(line, text, parts) or more_statics(text, parts) \
            or _rule(line, text, parts):
        return True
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
    elif m := re.fullmatch(r"[Ee]ach creature you control with a (?:\+1/\+1 )?counter on it has \"(\{T\}: Add \{([WUBRGC])\})\.?\"", line.strip(" .")):
        parts["static"].append(HasAbility(of(CREATURE, whose=YOU, counter="+1/+1"), Ability(m[2], extra=(TAP,), effects=(AddMana(m[2]),))))
    elif text == "whenever an attacking creature dies, each opponent loses 1 life and you gain 1 life":
        parts["static"].append(Unsaid("one life for each attacker that dies", trifle=True))
    elif text == "as {this} enters, choose a creature type":
        parts["enters"].append(ChoosesType())
    elif text == "nontoken creatures you control have riot":                              # a counter or haste
        parts["static"].append(Boost(0, 0, what=of(CREATURE, whose=YOU, token=False), keywords=("haste",)))
    elif text == "lands you control are every basic land type in addition to their other types":
        parts["static"].append(HasAbility(of(LAND, whose=YOU), Ability("any", extra=(TAP,), effects=(AddMana(any=1),))))
    elif text == "attacking creatures you control have deathtouch":
        parts["static"].append(Unsaid("for combat", trifle=True))
    elif m := re.fullmatch(r"flashback (\{.+\})", text):
        parts["ways"].append(Way("flashback", m[1], zone=GRAVEYARD))
    elif m := re.fullmatch(r"evoke (\{.+\})", text):
        parts["ways"].append(Way("evoke", m[1], then=(MakeSacrifice(Filter(name=SELF), who=YOU),)))
    elif m := re.fullmatch(r"commander creatures you (?:own|control) get ([+-]\d+)/([+-]\d+)(?: and have (.+))?", text):
        if (words := abilities_in(m[3]) if m[3] else ()) is None or "you control" not in text:
            return False
        parts["static"].append(Boost(int(m[1]), int(m[2]), what=of(CREATURE, name="our commander", whose=YOU), keywords=words))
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
    elif m := re.fullmatch(r"(?:(.+) )?spells you cast( of the chosen type)? cost \{(\d)\} less to cast", text):
        what = things(m[1].replace(" and ", " or ") + (m[2] or "")) if m[1] else Filter(types=(CHOSEN,)) if m[2] else ANY      # a card type named for it
        if what is None:
            return False
        parts["static"].append(Tax(-int(m[3]), who=YOU, what=what))
    elif m := re.fullmatch(r"spells cost \{(\d)\} (less|more) to cast", text):
        parts["static"].append(Tax(int(m[1]) * (-1 if m[2] == "less" else 1), who=EACH, what=Filter()))
    elif m := re.fullmatch(r"(.+? spells)( you cast)?( with (?:power|toughness|mana value) \d+ or (?:greater|less)| of the chosen type)? cost \{(\d)\} less to cast", text):
        kinds_, more = m[1].removesuffix(" spells"), m[3] or ""
        what = things(kinds_.replace(" spells and ", " or ").replace(" and ", " or ") + " spell" + more)
        if what is None or not (m[2] or more == " of the chosen type"):
            return False
        parts["static"].append(Tax(-int(m[4]), who=YOU if m[2] else EACH, what=what))
    elif m := re.fullmatch(r"each spell you cast that's (white|blue|black|red|green) or (white|blue|black|red|green) costs \{(\d)\} less to cast", text):
        colours = "".join({"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}[c] for c in (m[1], m[2]))
        parts["static"].append(Tax(-int(m[3]), who=YOU, what=Filter(colours=colours)))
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
        if (what := things(m[1].replace(" spells and ", " or ").replace(" and ", " or ")) if m[1] else ANY) is None:
            return False
        parts["static"].append(AsFlash(what))
    elif m := re.fullmatch(rf"\{{this\}} enters with {COUNT} ([-+\d/]+|\w+) counters? on it", text):
        parts["enters"].append(EntersWith(m[2], count_of(m[1])))
    elif (m := re.fullmatch(r"\{this\}'s power is equal to the number of (.+)", text)) and (n := amount_of(f"the number of {m[1]}")) is not None:
        parts["static"].append(Boost(n, 0))
    elif text == "{this} gets +1/+1 for each color among permanents you control":
        parts["static"].append(Boost(Colours(), Colours()))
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
    elif m := re.fullmatch(r"(.+?) (?:your opponents control|an opponent controls) enter(?: the battlefield)? tapped", text):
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
    elif re.fullmatch(r"this spell costs \{[\dx]\} less to cast.*|each land is an? \w+ in addition to its other land types|splice onto arcane.*|transmute.*|fuse|hideaway.*", text):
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
        both = re.sub(r"(Choose one)\. If you control a commander as you cast this spell, you may choose both(?: instead)?\.", r"\1 -", line)
        if (modes := _modes(both)) is not None:
            if both != line:
                parts["all_if"].append(COMMANDER)
            if parts["cast"] or parts["modes"]:
                return False
            parts["modes"].extend(modes.modes)
            parts["choose"].append((modes.least, modes.most))
            return True
        if (found := effects(line)) is None or not _fits(found, "spell"):
            return False
        parts["cast"].extend(found)
        return True
    return False


__all__ = ["effects", "read", "static", "trigger"]
