"""Whole lines that no pattern of the reader says, most of them of commanders. Each is taken only as it is written; what a line does that the
model leaves out is said. ``phrases`` asks here first."""

from __future__ import annotations

import re

from .nouns import how_many, things, token
from .vocabulary import (Ability, AddMana, ATTACKS, Boost, Damage, Dig, DIES, DISCARDED, Discard, Draw, ENTERS, ExtraTrigger, GainLife, HITS_PLAYER,
                         HasAbility, If, LAND_PLAYED, LEAVES, LoseLife, MakeToken, May, NewTargets, PutCounters, SPELL_CAST, Sacrifice,
                         Tax, TAP, Trigger, Unsaid, Value)
from .words import ANY, ARTIFACT, AtLeast, BATTLEFIELD, CREATURE, Count, EACH, Filter, HAND, INSTANT, IT, LAND, OPPONENTS, SELF, SORCERY, Was, YOU, of
from .words_more import (CheaperByCounters, ComesWith, COUNTERED, DamageOne, DefendersAttack, DoubleOwnPower, EminenceTrigger, FirstOf,
                         FromCommandToo, GivesStorm, NthThisTurn, OnceEachTurn, OneMoreCounter, SearchToSelf, SomeLandsFromGraveyard, ToughnessInCombat)

_COLOUR_KINDS = ("Assassin", "Mercenary", "Pirate", "Rogue", "Warlock")               # the outlaws
_TOUGH = r"assigns combat damage equal to its toughness rather than its power"
_NOT_SAID = (                     # lines that change nothing we plan with, or only in our favour
    (r"(?:juggernauts you control attack each combat if able|juggernauts you control can't be blocked by walls|creatures you control have prowess|"
     r"other creatures you control have dethrone|each creature that's enchanted by an aura you control can't attack you or planeswalkers you control)", "for combat"),
    (r"your maximum hand size is \w+", "hand size"),
    (r"as \{this\} enters, choose a player", "a player is named"),
    (r"(?:prevent all damage that would be dealt to \{this\}|if damage would be dealt to \{this\}, prevent that damage and put that many \+1/\+1 counters on (?:him|her|it))",
     "damage does not hurt it"),
    (r"desertwalk|commander ninjutsu (?:\{\w\})+", "for combat"),
)


def _mine(*types: str, **more: object) -> Filter:
    return of(*types, whose=YOU, **more)


def _leave(what: Filter, **more: object) -> OnceEachTurn:
    return OnceEachTurn(what, per_turn=1, **more)  # type: ignore[arg-type]


def _counted(text: str) -> Count | None:
    n = how_many(text)
    return n if isinstance(n, Count) else None


def commander_line(line: str, text: str, parts: dict[str, list]) -> bool:
    """``line`` as printed, ``text`` in small letters without the full stop. True: put where it belongs."""
    text = re.sub(r"^- ", "", text)
    static, triggers = parts["static"], parts["triggers"]

    def on(when: str, *effects: object, what: object = SELF, **more: object) -> None:
        triggers.append(Trigger(when, effects, what=what, **more))  # type: ignore[arg-type]

    for pattern, why in _NOT_SAID:
        if re.fullmatch(pattern, text):
            static.append(Unsaid(why, trifle=True))
            return True

    # ---- what stays true ----------------------------------------------------------------------------------------
    if m := re.fullmatch(rf"each creature( you control)?( with defender)? {_TOUGH}( and can attack as though it didn't have defender)?", text):
        what = _mine(CREATURE, keyword="defender" if m[2] else "")
        static.append(ToughnessInCombat(what))
        if m[3]:
            static.append(DefendersAttack(what))
    elif text == "creatures you control can attack as though they didn't have defender":
        static.append(DefendersAttack(_mine(CREATURE)))
    elif m := re.fullmatch(r"each creature spell you cast with toughness greater than its power costs \{(\d)\} less to cast", text):
        static.append(Tax(-int(m[1]), who=YOU, what=Filter(types=(CREATURE,), hardy=True)))
    elif re.fullmatch(r"creature spells you cast cost \{1\} less to cast for each \+1/\+1 counter on (?:\{this\}|\w+)", text):
        static.append(CheaperByCounters(Filter(types=(CREATURE,))))
    elif re.fullmatch(r"the first spell you cast with \{X\} in its mana cost each turn costs \{1\} less to cast for each \+1/\+1 counter on \{this\}", text):
        static.append(CheaperByCounters(ANY, first_x=True))
    elif m := re.fullmatch(r"as long as \{this\} is in the command zone or on the battlefield, other (\w+) spells you cast cost \{(\d)\} less to cast", text):
        if (what := things(f"{m[1]} spell")) is None or not what.subtypes:
            return False
        static.append(FromCommandToo(-int(m[2]), who=YOU, what=Filter(subtypes=what.subtypes, other=True)))
    elif m := re.fullmatch(r"each other (\w+) you control enters with an additional (\+1/\+1|vigilance) counter on it(?: for each (.+?) you already control)?", text):
        what, n = things(m[1]), _counted(f"{m[3]}s you control") if m[3] else 1
        if what is None or n is None:
            return False
        static.append(ComesWith(Filter(types=what.types, subtypes=what.subtypes, other=True), m[2], n))
    elif text == "if one or more counters would be put on a permanent your team controls, that many plus one of each of those kinds of counters are put on it instead":
        static.append(OneMoreCounter())
    elif text == "instant and sorcery spells you cast have storm":
        static.append(GivesStorm(of(INSTANT, SORCERY)))
    elif text == "if a creature attacking causes a triggered ability of a permanent you control to trigger, that ability triggers an additional time":
        static.append(ExtraTrigger(when=ATTACKS))
    elif m := re.fullmatch(r"all (\w+) get \+(\d)/\+(\d)", text):
        if (what := things(m[1])) is None or not what.subtypes:
            return False
        static.extend((Boost(int(m[2]), int(m[3]), what=Filter(subtypes=what.subtypes, whose=YOU)), Unsaid("those of the opponents too", trifle=True)))
    elif m := re.fullmatch(r"(.+? you control) get \+x/\+x, where x is the number of (.+)", text):
        what, n = things(m[1]), _counted(m[2])
        if what is None or n is None:
            return False
        static.append(Boost(n, n, what=what))
    elif m := re.fullmatch(r"other outlaws you control have vigilance and haste", text):
        static.append(Boost(0, 0, what=Filter(subtypes=_COLOUR_KINDS, whose=YOU, other=True), keywords=("vigilance", "haste")))
    elif text == "activated abilities of foods you control cost {1} less to activate":
        static.append(Tax(-1, who=YOU, what=Filter(subtypes=("Food",), whose=YOU), abilities=True))
    elif m := re.fullmatch(r'artifacts you control are foods in addition to their other types and have "\{2\}, \{T\}, sacrifice this artifact: you gain (\d+) life\."?', text):
        static.extend((HasAbility(_mine(ARTIFACT), Ability("food", "{2}", (TAP, Sacrifice()), (GainLife(int(m[1])),))), Unsaid("they are Foods", trifle=True)))

    # ---- out of the graveyard -----------------------------------------------------------------------------------
    elif m := re.fullmatch(r"once during each of your turns, you may cast a (?:(\w+) )?creature spell from your graveyard", text):
        what = things(f"{m[1]} creature spell") if m[1] else Filter(types=(CREATURE,))
        if what is None:
            return False
        static.append(_leave(what))
    elif text == ("during each of your turns, you may cast an instant or sorcery card from your graveyard. "
                  "if a card cast this way would be put into your graveyard, exile it instead"):
        static.append(_leave(of(INSTANT, SORCERY), exiled_after=True))
    elif text == "during each of your turns, you may play a land and cast a permanent spell of each permanent type from your graveyard":
        static.extend((_leave(Filter(without=(LAND, INSTANT, SORCERY)), each_type=True), SomeLandsFromGraveyard(of(LAND), once=True)))
    elif m := re.fullmatch(r"you may play (\w+) lands from your graveyard", text):
        if (what := things(f"{m[1]} land")) is None:
            return False
        static.append(SomeLandsFromGraveyard(what))

    # ---- when we cast -------------------------------------------------------------------------------------------
    elif m := re.fullmatch(r"whenever you cast another (\w+) spell, if \{this\} is in the command zone or on the battlefield, create a (.+ token)", text):
        what, name = things(f"{m[1]} spell"), token(re.sub(r"\b(black|white|red|blue|green) (\w+)", lambda k: f"{k[1]} {k[2].title()}", m[2]))
        if what is None or name is None:
            return False
        triggers.append(EminenceTrigger(SPELL_CAST, (MakeToken(name),), what=Filter(subtypes=what.subtypes, other=True)))
    elif text == "when you cast this spell, if you have six or fewer cards in hand, draw cards equal to the difference":
        short = Count(ANY, zone=HAND, times=-1, plus=7)
        on(SPELL_CAST, Draw(short), condition=AtLeast(short, 1))
    elif text == ("whenever you cast your first spell each turn, choose an opponent at random. {this} deals damage equal to that spell's mana value "
                  "to that player or a planeswalker that player controls"):
        on(SPELL_CAST, DamageOne(Value("mana value", of=IT)), what=ANY, condition=FirstOf())
    elif m := re.fullmatch(r"whenever you cast an instant or sorcery spell, you may pay ((?:\{\w\})+)\. if you do, copy that spell\. you may choose new targets for the copy", text):
        on(SPELL_CAST, May((NewTargets(of(INSTANT, SORCERY, whose=YOU), copy=True),), cost=m[1].upper()), what=of(INSTANT, SORCERY))
    elif m := re.fullmatch(r"whenever a player casts a spell, they lose (\d+) life", text):
        on(SPELL_CAST, LoseLife(int(m[1])), what=ANY, who=EACH)
        static.append(Unsaid("the opponents lose it for theirs too", trifle=True))
    elif text == "whenever you play a land or cast a spell, draw a card if you have no cards in hand. otherwise, discard a card":
        loot = If(AtLeast(Count(ANY, zone=HAND), 1), (Discard(),), (Draw(),))
        on(LAND_PLAYED, loot, what=ANY)
        on(SPELL_CAST, loot, what=ANY)
    elif text == "whenever a spell or ability you control counters a spell, you may draw a card. if you do, discard a card":
        on(COUNTERED, May((Draw(), Discard())), what=ANY)

    # ---- when something enters ----------------------------------------------------------------------------------
    elif re.fullmatch(r"when \{this\} enters, reveal the top ten cards of your library\. for each card type, you may put a card of that type from among the revealed cards "
                      r"into your hand\. put the rest on the bottom of your library in a random order", text):
        on(ENTERS, Dig(10, ANY, take=3), Unsaid("one of each card type, mostly more than three", trifle=True))
    elif text == "when {this} enters, discard any number of cards, then draw that many cards plus one":
        on(ENTERS, Draw(), Unsaid("more for each card we give up", trifle=True))
    elif text == "when {this} enters, you become the monarch":
        on(ENTERS, Unsaid("the monarch draws at each end step", trifle=True))
    elif text == "when {this} enters or leaves the battlefield, each opponent may investigate. each opponent who doesn't loses 1 life. you investigate x times, " \
                 "where x is one plus the number of opponents who investigated this way":
        for when in (ENTERS, LEAVES):
            on(when, MakeToken("Clue"), Unsaid("more Clues, or they lose life", trifle=True))
    elif m := re.fullmatch(r"whenever this creature enters or transforms into \{this\}, create a (.+ token)", line.strip(" .").replace("Whenever", "whenever")):
        if (name := token(m[1])) is None:
            return False
        on(ENTERS, MakeToken(name))
    elif text == ("whenever {this} enters or deals combat damage to a player, starting with you, each player votes for evidence or bribery. "
                  "for each evidence vote, investigate. for each bribery vote, create a treasure token"):
        for when in (ENTERS, HITS_PLAYER):
            on(when, MakeToken("Treasure", 2), Unsaid("and one for each vote of the others", trifle=True))
    elif text == "while voting, you may vote an additional time":
        static.append(Unsaid("counted with the votes", trifle=True))
    elif m := re.fullmatch(r"whenever \{this\} or another elf you control enters, each opponent blights (\d)", text):
        on(ENTERS, Unsaid("the opponents shrink a creature", trifle=True), what=_mine(subtypes=("Elf",)))
    elif text == ("whenever an aura you control enters, if you cast it, you may search your library for an aura card with mana value less than or equal to that aura "
                  "and with a different name than each aura you control, put that card onto the battlefield attached to {this}, then shuffle"):
        aura = Filter(subtypes=("Aura",), max_value=Value("mana value", of=IT))
        on(ENTERS, May((SearchToSelf(aura, to=BATTLEFIELD),)), what=_mine(subtypes=("Aura",)), condition=Was("cast"))

    # ---- lands --------------------------------------------------------------------------------------------------
    elif text.startswith("whenever a land you control enters, create a 0/1 green plant creature token. if you control seven or more lands with different names"):
        on(ENTERS, MakeToken(str(token("0/1 green Plant creature token"))), Unsaid("a Zombie instead with seven lands of different names", trifle=True), what=_mine(LAND))
    elif text == ("whenever a land you control enters, you gain 4 life if this is the first time this ability has resolved this turn. if it's the second time, add "
                  "{R}{G}{W}{U}. if it's the third time, {this} deals 4 damage to each opponent and each planeswalker you don't control"):
        on(ENTERS, NthThisTurn(((GainLife(4),), (AddMana("RGWU"),), (Damage(4, to="each opponent"), Unsaid("and their planeswalkers", trifle=True)))), what=_mine(LAND))
    elif text == "whenever a land you control enters, double {this}'s power until end of turn":
        on(ENTERS, DoubleOwnPower(), what=_mine(LAND))
    elif m := re.fullmatch(r"whenever you discard one or more land cards, each opponent loses (\d+) life", text):
        on(DISCARDED, LoseLife(int(m[1]), who=OPPONENTS), what=of(LAND), once=True)
        static.append(Unsaid("again at a later discard", trifle=True))
    elif text == "whenever one or more land cards are put into your graveyard from anywhere, draw a card":
        on(DISCARDED, Draw(), what=of(LAND), once=True)
        on(DIES, Draw(), what=_mine(LAND), once=True)
        static.append(Unsaid("also when milled, and again later in the turn", trifle=True))

    # ---- when something dies ------------------------------------------------------------------------------------
    elif m := re.fullmatch(r"whenever another (\w+) you control dies, if it didn't have decayed, create a 2/2 black zombie creature token with decayed", text):
        if (what := things(m[1])) is None:
            return False
        on(DIES, MakeToken(str(token("2/2 black Zombie creature token with decayed"))), what=_mine(subtypes=what.subtypes, other=True, token=False))
        static.append(Unsaid("for a token without decayed too", trifle=True))
    elif text == "whenever another creature you control dies, you get an experience counter":
        on(DIES, PutCounters("experience", 1), what=_mine(CREATURE, other=True))             # kept on the permanent: gone when it leaves
    elif text == ("whenever a creature you control dies or is put into the command zone, if it had one or more +1/+1 counters on it, you may put that many +1/+1 counters "
                  "on target creature"):
        on(DIES, May((PutCounters("+1/+1", Value("+1/+1 counters", of=IT), on=of(CREATURE)),)), what=_mine(CREATURE, counter="+1/+1"))
    else:
        return False
    return True


__all__ = ["commander_line"]
