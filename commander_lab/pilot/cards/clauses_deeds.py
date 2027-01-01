"""Whole lines of triggered and activated abilities that many decks play: each read whole or not at all, and where less is done than the
card does, that is said. ``phrases.static`` asks here first."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import replace
from functools import lru_cache

from .nouns import number, things, token
from .vocabulary import (ATTACKS, Ability, AddMana, Boost, But, CARD_DRAWN, Choose, Counter, CountersFree, Damage, Destroy, DIES, Dig, Discard, DISCARDED, Draw, DRAW_STEP, END_STEP, ENTERS,
                         EntersTapped, ExileObject, ExileTopToPlay, ExtraTrigger, GainLife, GiveItself, Grant, HITS_PLAYER, If, LEAVES, LIFE_GAINED, LIFE_LOST, LoseLife,
                         MakeSacrifice, MakeToken, May, Mill, NewHands, PutCounters, PutFromHand, Return, Search, SPELL_CAST, TAPPED, THAT_MUCH, Trigger, Unsaid,
                         Untap, UPKEEP, CastFromGraveyard)
from .words import (ANY, ARTIFACT, AtLeast, BASIC, BATTLEFIELD, COMMAND, CREATURE, Count, Counters, EACH, ENCHANTMENT, Filter, FOREVER, GRAVEYARD, HAND, IsA, IT, LAND,
                    OPPONENT, OPPONENTS, SELF, Value, Was, YOU, either, of)
from .words_deeds import (Adapt, Animate, AtMost, AttachIt, BehindOnLands, CommanderToHand, CopyEachToken, CounterOnHost, CountersOnNew, DoubleCounters, DrawForMana,
                          HasteIt, IfNone, IfSpentOverPower, IfTapped, LoseTheDifference, MillThem, MoreForColorless, RevealForBasic, ShrinkThem, ThatPlayerLoses,
                          ThatPlayerMills, TheirBest, THEIR_GRAVE, TokenSized, WinIf, counters_on)
from .words_more import DamageOne, NthThisTurn

Parts = dict[str, list]
Said = list[object] | None


def _less(text: str) -> Unsaid:
    return Unsaid(text, trifle=True)


def _on(when: str | tuple[str, ...], *effects: object, what: Filter | str = SELF, who: str = YOU, **more: object) -> list[object]:
    return [Trigger(w, tuple(effects), what=what, who=who, **more) for w in ((when,) if isinstance(when, str) else when)]  # type: ignore[arg-type]


def _use(cost: str, *effects: object, **more: object) -> Said:
    """An activated ability. Its cost is read by the ordinary rules."""
    from .phrases import extra_cost
    if (paid := extra_cost("+0" if cost == "0" else cost)) is None:
        return None
    return [Ability("", paid[0], paid[1], tuple(effects), **more)]                                 # type: ignore[arg-type]


def _tok(text: str, count: object = 1, **but: object) -> MakeToken:
    name = token(text)
    assert name is not None, text
    return MakeToken(name, count, but=But(**but))                                               # type: ignore[arg-type]


def _say(*said: object) -> Callable[[re.Match[str]], Said]:
    return lambda m: list(said)


_MINE = of(CREATURE, whose=YOU)
_THEIRS = of(CREATURE, whose=OPPONENT)
_ALL_MINE = Filter(whose=YOU)
_MUCH = Value(THAT_MUCH, of=IT)
_BASIC_LAND = of(LAND, supers=(BASIC,))
_EQUIPMENT = Filter(subtypes=("Equipment",), whose=YOU)


def _hexproof(m: re.Match[str]) -> Said:
    """Protection from a colour or a card type, chosen when it is needed: of it we keep that they cannot aim at the creature."""
    what = replace(_MINE, other=bool(m[2]))
    return _use(m[1], Boost(0, 0, what=what, keywords=("hexproof",), target=True), _less("protection from what is chosen, and no more of it"))


def _equal_counters(m: re.Match[str]) -> Said:
    return _on(counters_on("-1/-1"), MakeToken(token(_cap(m[1])) or "", _MUCH), what=of(CREATURE)) if token(_cap(m[1])) else None


def _cap(text: str) -> str:
    """A token's kind is written with a capital, which the lowered line has lost."""
    return re.sub(r"\b(white|blue|black|red|green|colorless) (\w+)", lambda m: f"{m[1]} {m[2].title()}", text)


def _emblem(m: re.Match[str]) -> Said:
    return _use(m[1], Grant(Boost(int(m[2]), int(m[3]), what=_MINE, keywords=("flying",)), lasts=FOREVER), sorcery_speed=True, per_turn=1)


def _chapters(m: re.Match[str]) -> Said:
    n = number(m[2])
    return None if n is None else _use(m[1], Adapt(int(n)), sorcery_speed=False)


def _animate(m: re.Match[str]) -> Said:
    words = tuple(w for w in ("flying",) if w in (m[4] or ""))
    types = tuple(w.capitalize() for w in ("creature", *m[3].split()) if w not in ("white", "blue", "black", "red", "green", "colorless", "and"))
    return _use(m[1], Animate(But(types=types, pt=m[2], keywords=words)), _less("what else the creature has"))


def _wheel_search(m: re.Match[str]) -> Said:
    what = things(m[2])
    return None if what is None else _use(m[1], Search(what))


def _wurms(m: re.Match[str]) -> Said:
    kind = "3/3 colorless Phyrexian Wurm artifact creature token with "
    return _on(DIES, _tok(kind + "deathtouch"), _tok(kind + "lifelink"))


def _lines() -> tuple[tuple[str, Callable[[re.Match[str]], Said]], ...]:
    return (
        # ---- what enters, dies and is put there ----------------------------------------------------------------------------
        (r"whenever (?:an|\{this\} or another) equipment you control enters, you may attach it to target creature you control",
         _say(*_on(ENTERS, AttachIt(_MINE), what=_EQUIPMENT))),
        (r"whenever \{this\} or another equipment you control enters, you may attach that equipment to target creature you control",
         _say(*_on(ENTERS, AttachIt(_MINE)), *_on(ENTERS, AttachIt(_MINE), what=replace(_EQUIPMENT, other=True)))),
        (r"whenever an enchantment you control enters and whenever you fully unlock a room, draw a card",
         _say(*_on(ENTERS, Draw(), what=of(ENCHANTMENT, whose=YOU)), _less("unlocking a Room"))),
        (r"whenever an enchantment you control enters, create a 2/2 white cat creature token\. if that enchantment is an aura, you may attach it to the token",
         _say(*_on(ENTERS, _tok("2/2 white Cat creature token"), _less("an Aura may move to it"), what=of(ENCHANTMENT, whose=YOU)))),
        (r"whenever a creature an opponent controls enters, you gain (\d+) life", lambda m: _on(ENTERS, GainLife(int(m[1])), what=_THEIRS, who=OPPONENT)),
        (r"whenever a creature an opponent controls enters, you may have that player lose 1 life", _say(*_on(ENTERS, LoseLife(1, who=OPPONENT), what=_THEIRS, who=OPPONENT))),
        (r"whenever a creature an opponent controls dies, that player loses (\d+) life", lambda m: _on(DIES, ThatPlayerLoses(int(m[1])), what=_THEIRS, who=OPPONENT)),
        (r"whenever a creature an opponent controls dies, you gain (\d+) life", lambda m: _on(DIES, GainLife(int(m[1])), what=_THEIRS, who=OPPONENT)),
        (r"whenever a creature dies, put a \+1/\+1 counter on equipped creature\. if equipped creature is a vampire, put two \+1/\+1 counters on it instead",
         _say(*_on(DIES, CounterOnHost(1), what=of(CREATURE)), _less("two for a Vampire"))),
        (r"whenever another artifact or creature is put into a graveyard from the battlefield, put a \+1/\+1 counter on equipped creature",
         _say(*_on(DIES, CounterOnHost(1), what=either(Filter(types=(ARTIFACT,), other=True), Filter(types=(CREATURE,), other=True))))),
        (r"whenever an opponent loses life, that player mills that many cards", _say(*_on(LIFE_LOST, ThatPlayerMills(_MUCH), what=ANY, who=OPPONENT))),
        (r"whenever a card is put into an opponent's graveyard from anywhere, if \{this\} has three or more quest counters on it, you may have that player lose 2 life\. "
         r"if you do, you gain 2 life", _say(*_on(THEIR_GRAVE, ThatPlayerLoses(0, times=2), GainLife(Value(THAT_MUCH, of=IT, times=2)), what=ANY,
                                                  condition=AtLeast(Counters("quest"), 3)))),
        (r"at the beginning of each end step, if an opponent lost 2 or more life this turn, you may put a quest counter on \{this\}",
         _say(*_on(END_STEP, PutCounters("quest", 1), who=EACH, condition=Was("opponent lost two")))),
        (r"when \{this\} dies, if it was a creature, return it to the battlefield under its owner's control\. it's an enchantment",
         _say(*_on(DIES, Return(Filter(name=SELF), to=BATTLEFIELD, but=But(no_creature=True)), condition=IsA(of(CREATURE))))),
        (r"when \{this\} dies, create a 3/3 colorless phyrexian wurm artifact creature token with deathtouch and a 3/3 colorless phyrexian wurm artifact creature token with lifelink", _wurms),
        (r"when \{this\} dies, search your library for any number of creature cards with total mana value 6 or less, put them onto the battlefield, then shuffle",
         _say(*_on(DIES, Search(of(CREATURE, max_value=6), to=BATTLEFIELD), _less("more than one of them")))),
        (r"when \{this\} dies, you may exile it\. when you do, return target creature card from your graveyard to your hand",
         _say(*_on(DIES, May((Return(of(CREATURE, other=True)), _less("it is exiled")))))),
        (r"when \{this\} leaves the battlefield, the exiled card's owner creates an x/x blue illusion creature token, where x is the mana value of the exiled card",
         _say(*_on(LEAVES, _less("its owner gets a token for it")))),
        (r"whenever a creature you control with flying enters, it gains haste until end of turn", _say(*_on(ENTERS, HasteIt(), what=of(CREATURE, whose=YOU, keyword="flying")))),
        (r"whenever \{this\} or another creature you control with toughness greater than its power enters, look at the top card of your library\. if it's a land card, "
         r"you may put it onto the battlefield tapped\. otherwise, put it into your hand",
         _say(*_on(ENTERS, Draw(), _less("a land goes into play"), what=of(CREATURE, whose=YOU, hardy=True)))),
        (r"whenever \{this\} or another elemental you control enters, look at the top card of your library\. if it's a land card, you may put it onto the battlefield tapped\. "
         r"if you don't put the card onto the battlefield, put it into your hand",
         _say(*_on(ENTERS, Draw(), _less("a land goes into play"), what=Filter(subtypes=("Elemental",), whose=YOU)))),
        (r"whenever \{this\} or another artifact you control enters, put a \+1/\+1 counter on \{this\}\. it can't be blocked this turn",
         _say(*_on(ENTERS, PutCounters("+1/+1", 1), _less("for combat"), what=of(ARTIFACT, whose=YOU)))),
        (r"when \{this\} enters untapped, (create .+)", lambda m: _entered_untapped(m)),
        (r"when \{this\} enters, if an opponent controls more lands than you, you may search your library for a plains card, put it onto the battlefield, then shuffle",
         _say(*_on(ENTERS, Search(of(LAND, subtypes=("Plains",)), to=BATTLEFIELD), condition=BehindOnLands()))),
        (r"whenever a land an opponent controls enters, if that player controls more lands than you, you may put a land card from your hand onto the battlefield",
         _say(*_on(ENTERS, May((PutFromHand(of(LAND)),)), what=of(LAND, whose=OPPONENT), who=OPPONENT, condition=BehindOnLands()))),
        (r"whenever a land you control enters, you may return target nonland permanent card from your graveyard to your hand\. "
         r"if that land is a plains, you may return that nonland permanent card to the battlefield instead",
         _say(*_on(ENTERS, Return(Filter(types=(ARTIFACT, CREATURE, ENCHANTMENT, "Planeswalker")), up_to=True), _less("with a Plains it comes into play"), what=of(LAND, whose=YOU)))),
        (r"whenever a land you control enters, double the number of \+1/\+1 counters on \{this\}", _say(*_on(ENTERS, DoubleCounters("+1/+1"), what=of(LAND, whose=YOU)))),
        (r"whenever a land you control enters, exile the top card of your library\. you may play that card for as long as it remains exiled",
         _say(*_on(ENTERS, ExileTopToPlay(1), _less("and in later turns"), what=of(LAND, whose=YOU)))),
        (r"whenever a mountain you control enters, if you control at least five other mountains, you may have \{this\} deal 3 damage to any target",
         _say(*_on(ENTERS, Damage(3), what=Filter(subtypes=("Mountain",), whose=YOU), may=True, condition=AtLeast(Count(Filter(subtypes=("Mountain",))), 6)))),
        (r"when \{this\} enters, destroy all artifacts and enchantments\. put a \+1/\+1 counter on \{this\} for each permanent destroyed this way",
         _say(*_on(ENTERS, Destroy(either(of(ARTIFACT), of(ENCHANTMENT)), each=True), _less("counters for what was destroyed")))),
        (r"when \{this\} enters, exile target spell\. it becomes plotted", _say(*_on(ENTERS, ExileObject(ANY, zone="stack"), _less("its owner may cast it later")))),
        (r"when \{this\} enters, search your library for a card, exile it face down, then shuffle\. for as long as that card remains exiled, you may play it",
         _say(*_on(ENTERS, Search(ANY)))),
        (r"when \{this\} enters, you may destroy another target creature\. if a creature is destroyed this way, you gain life equal to its toughness",
         _say(*_on(ENTERS, Destroy(of(CREATURE, other=True)), _less("the life for it")))),
        (r"when \{this\} enters, exile another target permanent you control\. return it to the battlefield under its owner's control at the beginning of the next end step",
         _say(*_on(ENTERS, ExileObject(Filter(whose=YOU, other=True), returns="at once")))),
        (r"whenever \{this\} attacks, exile up to one other target nonland permanent\. at the beginning of the next end step, return that card to the battlefield "
         r"under its owner's control\. if it entered under your control, put a \+1/\+1 counter on \{this\}",
         _say(*_on(ATTACKS, ExileObject(Filter(without=(LAND,), other=True), returns="at once", up_to=True), _less("a counter if it was ours")))),
        (r"when \{this\} enters, for each opponent, you may put up to one target creature card from that player's graveyard onto the battlefield under your control",
         _say(*_on(ENTERS, TheirBest()))),
        (r"when \{this\} enters, you may put a land card from your hand onto the battlefield tapped\. if you do, draw a card and repeat this process",
         _say(*_on(ENTERS, May((PutFromHand(of(LAND), tapped=True),)), _less("a card and another land for each")))),
        (r"when \{this\} enters, put any number of creature cards from your hand onto the battlefield",
         _say(*_on(ENTERS, May((PutFromHand(of(CREATURE)),)), _less("more creatures than one")))),
        (r"when \{this\} enters, it deals 4 damage divided as you choose among any number of target creatures and/or planeswalkers",
         _say(*_on(ENTERS, Damage(4, to=of(CREATURE)), _less("divided")))),
        (r"when \{this\} enters, until end of turn, each noncreature artifact you control becomes an artifact creature with base power and toughness 4/4",
         _say(*_on(ENTERS, Animate(But(types=("Creature",), pt="4/4"), what=Filter(types=(ARTIFACT,), without=(CREATURE,)))))),
        (r"when \{this\} enters, double the number of each kind of counter on any number of target permanents",
         _say(*_on(ENTERS, DoubleCounters("", on=_ALL_MINE, every=True)))),
        (r"when \{this\} enters, put a -1/-1 counter on each creature target player controls", _say(*_on(ENTERS, ShrinkThem(1, one=True, counters=True)))),
        (r"when \{this\} enters, mill a card\. you may play that card this turn", _say(*_on(ENTERS, ExileTopToPlay(1)))),
        (r"when \{this\} enters, search your library for a basic plains card or a creature card with mana value 1 or less, reveal it, put it into your hand, then shuffle",
         _say(*_on(ENTERS, Search(either(of(LAND, supers=(BASIC,), subtypes=("Plains",)), of(CREATURE, max_value=1)))))),
        (r"when \{this\} enters, counter up to one target activated or triggered ability\. if an ability of an artifact, creature, or planeswalker is countered this way, .+",
         _say(*_on(ENTERS, Counter(Filter(ability=True)), _less("what else it loses")))),
        (r"when \{this\} enters, create a 1/1 black and green pest creature token with \"whenever this token attacks, you gain 1 life\.?\"",
         _say(*_on(ENTERS, _tok("1/1 black and green Pest creature token"), _less("the token's life")))),
        # ---- attacking and hitting ------------------------------------------------------------------------------------------
        (r"whenever \{this\} attacks, mill three cards\. you may put a land card from among them into your hand",
         _say(*_on(ATTACKS, Dig(3, of(LAND), to=HAND, take=1, rest=GRAVEYARD)))),
        (r"whenever \{this\} attacks or becomes the target of a spell, create a treasure token",
         _say(*_on(ATTACKS, MakeToken("Treasure")), _less("also when it is aimed at"))),
        (r"whenever \{this\} attacks, double the number of \+1/\+1 counters on each creature you control", _say(*_on(ATTACKS, DoubleCounters("+1/+1", on=_MINE, every=True)))),
        (r"whenever \{this\} attacks, put a \+1/\+1 counter on it, then create a number of 1/1 red goblin creature tokens equal to \{this\}'s power",
         _say(*_on(ATTACKS, PutCounters("+1/+1", 1), _tok("1/1 red Goblin creature token", Value("power"))))),
        (r"whenever \{this\} enters or attacks, create a number of 1/1 colorless gnome artifact creature tokens equal to its power",
         _say(*_on((ENTERS, ATTACKS), _tok("1/1 colorless Gnome artifact creature token", Value("power"))))),
        (r"whenever \{this\} attacks, defending player exiles the top twenty cards of their library", _say(*_on(ATTACKS, MillThem(20, one=True)))),
        (r"whenever you attack with one or more non-gnome creatures, put a \+1/\+1 counter on \{this\}, then create x 1/1 colorless gnome artifact creature tokens that are "
         r"tapped and attacking, where x is the number of \+1/\+1 counters on \{this\}",
         _say(*_on(ATTACKS, PutCounters("+1/+1", 1), _tok("1/1 colorless Gnome artifact creature token", Counters("+1/+1"), tapped=True),
                   what=Filter(types=(CREATURE,), without=("Gnome",), whose=YOU), once=True))),
        (r"whenever you attack with this creature and/or your commander, for each opponent, create a 1/1 red goblin creature token that's tapped and attacking that player",
         _say(*_on(ATTACKS, _tok("1/1 red Goblin creature token", Count(zone="players", whose=OPPONENT), tapped=True), once=True), _less("also with the commander alone"))),
        (r"whenever \{this\} deals combat damage to a player, you may draw that many cards", _say(*_on(HITS_PLAYER, Draw(Value("power")), may=True))),
        (r"whenever \{this\} deals combat damage to a player, roll a d20\. you create a number of treasure tokens equal to the result",
         _say(*_on(HITS_PLAYER, MakeToken("Treasure", 10), _less("ten on average")))),
        (r"whenever \{this\} deals combat damage to a player, it deals that much damage to each creature that player controls",
         _say(*_on(HITS_PLAYER, ShrinkThem(Value("power"), one=True)))),
        (r"whenever \{this\} deals combat damage to a player, put a \+1/\+1 counter on each attacking creature you control",
         _say(*_on(HITS_PLAYER, PutCounters("+1/+1", 1), _less("and on the other attackers")))),
        (r"whenever \{this\} deals combat damage to a player, choose any number - (?:&bull;?|\u2022) each player discards a card\. (?:&bull;?|\u2022) each player loses 1 life and draws a card\. "
         r"(?:&bull;?|\u2022) each player sacrifices a creature of their choice",
         _say(*_on(HITS_PLAYER, Choose(((Discard(1, who=EACH),), (LoseLife(1, who=OPPONENTS), LoseLife(1), Draw()), (MakeSacrifice(of(CREATURE), who=EACH),)), 0, 3)))),
        (r"whenever \{this\} deals combat damage to a player, you and that player each draw that many cards", _say(*_on(HITS_PLAYER, Draw(Value("power")), _less("they draw too")))),
        (r"whenever a creature you control deals combat damage to a player, create that many treasure tokens",
         _say(*_on(HITS_PLAYER, MakeToken("Treasure", Value("power", of=IT)), what=_MINE))),
        (r"whenever equipped creature deals combat damage to a player, that player discards a card and you untap all lands you control",
         _say(*_on(HITS_PLAYER, Discard(1, who=OPPONENT), Untap(of(LAND, whose=YOU), each=True), what="attached"))),
        (r"whenever equipped creature deals combat damage to a player, draw a card, then you may cast a spell from your hand with mana value less than or equal to that damage .+",
         _say(*_on(HITS_PLAYER, Draw(), _less("a spell for free"), what="attached"))),
        (r"whenever equipped creature deals combat damage to a player, you may draw two cards\. if you do, discard a card",
         _say(*_on(HITS_PLAYER, May((Draw(2), Discard(1))), what="attached"))),
        (r"whenever one or more creatures you control each with power greater than its base power deals combat damage to a player, draw a card",
         _say(*_on(HITS_PLAYER, Draw(), what=of(CREATURE, whose=YOU, counter="+1/+1"), once=True), _less("others that are larger than printed"))),
        (r"whenever \{this\} attacks or blocks, you may draw a card\. if you do, discard a card", _say(*_on(ATTACKS, May((Draw(), Discard(1)))), _less("also when blocking"))),
        (r"whenever an opponent attacks with creatures, if two or more of those creatures are attacking you and/or planeswalkers you control, draw a card",
         _say(*_on(ATTACKS, Draw(), what=_THEIRS, who=OPPONENT, once=True))),
        (r"whenever an opponent attacks you with two or more creatures, draws their second card each turn, or casts their second spell each turn, you draw a card",
         _say(*_on(SPELL_CAST, Draw(), what=ANY, who=OPPONENT, condition=Was("their second this turn")), _less("the other occasions"))),
        # ---- spells cast, counters, discards, life --------------------------------------------------------------------------
        (r"whenever you cast a spell, if the amount of mana spent to cast that spell is greater than \{this\}'s power, put a \+1/\+1 counter on \{this\}",
         _say(*_on(SPELL_CAST, IfSpentOverPower((PutCounters("+1/+1", 1),)), what=ANY))),
        (r"whenever you cast a spell, if the amount of mana spent to cast it was less than its mana value, target opponent loses life equal to the difference",
         _say(*_on(SPELL_CAST, LoseTheDifference(), what=ANY))),
        (r"when you cast this spell, you gain half x life and draw half x cards\. round down each time",
         _say(*_on(SPELL_CAST, GainLife(Value("X", half=True)), Draw(Value("X", half=True))))),
        (r"when you cast this spell and whenever \{this\} attacks, destroy up to one target nonland permanent\. its controller creates a tapped powerstone token",
         _say(*_on((SPELL_CAST, ATTACKS), Destroy(Filter(without=(LAND,))), _less("its controller's Powerstone")))),
        (r"whenever you cast a spell from anywhere other than your hand, draw a card", _say(*_on(SPELL_CAST, Draw(), what=ANY, condition=Was("cast from elsewhere")))),
        (r"whenever you cast a spell from your graveyard, draw a card", _say(*_on(SPELL_CAST, Draw(), what=ANY, condition=Was("cast from a graveyard")))),
        (r"whenever you cast a noncreature spell, create an x/x blue shark creature token with flying, where x is that spell's mana value",
         _say(*_on(SPELL_CAST, TokenSized("token|Shark|{n}/{n}|U|Shark|creature|flying"), what=Filter(without=(CREATURE,))))),
        (r"whenever you cast a colorless spell with mana value 7 or greater, you may sacrifice \{this\}\. if you do, search your library for a colorless creature card, "
         r"reveal it, put it into your hand, then shuffle",
         _say(*_on(SPELL_CAST, May((MakeSacrifice(Filter(name=SELF), who=YOU), Search(of(CREATURE, colours="C")))), what=Filter(colours="C", min_value=7)))),
        (r"whenever you cast a creature spell this turn, draw a card", _say(Grant(Trigger(SPELL_CAST, (Draw(),), what=of(CREATURE)), "ours"))),
        (r"whenever an opponent casts a spell, if no mana was spent to cast it, counter that spell", _say(CountersFree(who=OPPONENTS))),
        (r"whenever an opponent casts their second spell each turn, you create a treasure token",
         _say(*_on(SPELL_CAST, MakeToken("Treasure"), what=ANY, who=OPPONENT, condition=Was("their second this turn")))),
        (r"whenever a spell or ability you control counters a spell, you may create a 1/1 blue merfolk creature token",
         _say(*_on("countered", _tok("1/1 blue Merfolk creature token"), what=ANY))),
        (r"whenever one or more nontoken merfolk you control become tapped, create a 1/1 blue merfolk creature token with hexproof",
         _say(*_on(TAPPED, _tok("1/1 blue Merfolk creature token with hexproof"), what=Filter(subtypes=("Merfolk",), token=False, whose=YOU), once=True))),
        (r"whenever you put one or more -1/-1 counters on a creature, create that many (.+? tokens?)", _equal_counters),
        (r"whenever one or more \+1/\+1 counters are put on a creature you control, put that many growth counters on \{this\}",
         _say(*_on(counters_on("+1/+1"), PutCounters("growth", _MUCH), what=_MINE))),
        (r"whenever you put one or more \+1/\+1 counters on (?:this creature|\{this\}), draw a card\. this ability triggers only once each turn",
         _say(*_on(counters_on("+1/+1"), Draw(), once=True))),
        (r"whenever a \+1/\+1 counter is put on \{this\}, you may draw a card", _say(*_on(counters_on("+1/+1"), Draw(), may=True), _less("one card for several at once"))),
        (r"whenever one or more \+1/\+1 counters are put on \{this\}, return target permanent card from your graveyard to your hand",
         _say(*_on(counters_on("+1/+1"), Return(Filter(types=(ARTIFACT, CREATURE, ENCHANTMENT, LAND, "Planeswalker")))))),
        (r"whenever you put one or more counters on a creature you don't control, draw a card", _say(*_on(counters_on("-1/-1"), Draw(), what=_THEIRS))),
        (r"when \{this\} has twenty or more charge counters on it, you win the game",
         _say(*_on(counters_on("charge"), WinIf(AtLeast(Counters("charge"), 20))))),
        (r"when the twelfth hour counter is put on \{this\}, shuffle your hand and graveyard into your library, then draw seven cards\. exile \{this\}",
         _say(*_on(counters_on("hour"), NewHands(7, who=YOU, shuffle=True), ExileObject(Filter(name=SELF)), condition=AtLeast(Counters("hour"), 12)))),
        (r"whenever you cycle or discard another card, put a -1/-1 counter on each creature your opponents control",
         _say(*_on(DISCARDED, ShrinkThem(1, counters=True), what=ANY))),
        (r"whenever you discard a card, choose one that hasn't been chosen this turn - (?:&bull;?|\u2022) draw a card\. (?:&bull;?|\u2022) create a treasure token\. "
         r"(?:&bull;?|\u2022) each opponent loses 3 life", lambda m: _monument()),
        (r"whenever you gain life, you may pay \{x\}, where x is less than or equal to the amount of life you gained\. if you do, draw x cards",
         _say(*_on(LIFE_GAINED, May((DrawForMana(),)), what=ANY))),
        (r"whenever you gain life, put that many \+1/\+1 counters on target halfling or treefolk",
         _say(*_on(LIFE_GAINED, PutCounters("+1/+1", _MUCH, on=Filter(subtypes=("Halfling", "Treefolk"), whose=YOU)), what=ANY))),
        (r"whenever you draw a card, target opponent mills two cards\. if two nonland cards that share a color were milled this way, repeat this process",
         _say(*_on(CARD_DRAWN, MillThem(2, one=True), _less("and again for a shared colour"), what=ANY))),
        (r"whenever an opponent draws a card, if you control a red permanent, you may have \{this\} deal 1 damage to that player",
         _say(*_on(CARD_DRAWN, DamageOne(1), what=ANY, who=OPPONENT, condition=AtLeast(Count(Filter(colours="R")), 1)))),
        (r"whenever an opponent draws a card except the first one they draw in each of their draw steps, create a 1/1 green snake creature token",
         _say(*_on(CARD_DRAWN, _tok("1/1 green Snake creature token"), what=ANY, who=OPPONENT))),
        (r"if a triggered ability of a colorless spell you control or another colorless permanent you control triggers, that ability triggers an additional time",
         _say(ExtraTrigger(Filter(colours="C", other=True)))),
        (r"whenever you tap a permanent for \{C\}, add an additional \{C\}", _say(MoreForColorless(_ALL_MINE, "C"))),
        (r"whenever you tap a land for \{C\}, add an additional \{C\}", _say(MoreForColorless(of(LAND, whose=YOU), "C"))),
        # ---- at a step ------------------------------------------------------------------------------------------------------
        (r"at the beginning of your first main phase, mill three cards\. then you may pay \{1\} and 3 life\. if you do, put a card from among those cards into your hand",
         _say(*_on("first main phase", Mill(3, who=YOU), _less("one of them may be bought back")))),
        (r"at the beginning of your first main phase, you may discard a card\. if you do, exile the top two cards of your library\. choose one of them\. you may play that card this turn",
         _say(*_on("first main phase", May((ExileTopToPlay(1),), giving=(_discard_one(),)), _less("the choice of two")))),
        (r"at the beginning of your upkeep, look at the top card of your library\. if it's a creature card of the chosen type, you may reveal it and put it into your hand",
         _say(*_on(UPKEEP, Dig(1, Filter(types=(CREATURE,), subtypes=("the chosen type",)), to=HAND, rest="top")))),
        (r"at the beginning of each upkeep, if you control no snakes, create a 1/1 black snake creature token with deathtouch",
         _say(*_on(UPKEEP, IfNone(Filter(subtypes=("Snake",)), (_tok("1/1 black Snake creature token with deathtouch"),)), who=EACH))),
        (r"at the beginning of each upkeep, create a 1/1 black and green pest creature token with \"when this token dies, you gain 1 life\.?\"",
         _say(*_on(UPKEEP, _tok("1/1 black and green Pest creature token"), _less("the token's life"), who=EACH))),
        (r"at the beginning of your upkeep, if you have 40 or more life, you win the game", _say(*_on(UPKEEP, WinIf(life=40)))),
        (r"at the beginning of your upkeep, reveal the top card of your library and put that card into your hand\. you lose life equal to its mana value",
         _say(*_on(UPKEEP, Draw(), LoseLife(2), _less("life by the card's cost: two on average")))),
        (r"at the beginning of your upkeep, create a token that's a copy of enchanted artifact\. then if you control eight or more artifacts with the same name as one another, you win the game",
         _say(*_on(UPKEEP, MakeToken(copy_of="attached"), _less("winning with eight alike")))),
        (r"at the beginning of your upkeep, each opponent loses x life and you scry x, where x is the number of zombies you control",
         _say(*_on(UPKEEP, LoseLife(Count(Filter(subtypes=("Zombie",))), who=OPPONENTS)))),
        (r"at the beginning of your upkeep, any number of target players each mill two cards\. if you're the monarch, each of those players mills ten cards instead",
         _say(*_on(UPKEEP, Mill(2), _less("more players, or ten as monarch")))),
        (r"at the beginning of each player's draw step, that player draws two additional cards", _say(*_on(DRAW_STEP, Draw(2), who=YOU), _less("the others draw too"))),
        (r"at the beginning of your end step, discover 5", _say(*_on(END_STEP, Draw(), _less("or cast at once")))),
        (r"at the beginning of your end step, if you gained life this turn, create a 1/1 white cat creature token\. then if you have the city's blessing, .+",
         _say(*_on(END_STEP, _tok("1/1 white Cat creature token"), _less("copies with the city's blessing"), condition=Was("gained life")))),
        (r"at the beginning of combat on your turn, create a token that's a copy of equipped creature, except the token isn't legendary\. that token gains haste",
         _say(*_on("first main phase", MakeToken(copy_of="attached", but=But(keywords=("haste",), not_legendary=True))))),
        (r"at the beginning of combat on your turn, create a 1/1 red goblin creature token\. that token attacks this combat if able",
         _say(*_on("first main phase", _tok("1/1 red Goblin creature token")))),
        (r"at the beginning of combat on your turn, another target creature you control gains haste and gets \+x/\+x until end of turn, where x is that creature's power",
         _say(*_on("first main phase", Boost(Value("power", of="target"), Value("power", of="target"), what=replace(_MINE, other=True), keywords=("haste",), target=True)))),
        (r"at the beginning of combat on your turn, draw a card\. then you may exile an artifact or creature card from your hand\. if you do, .+",
         _say(*_on("first main phase", Draw(), _less("a copy of a card exiled for it")))),
        # ---- abilities ------------------------------------------------------------------------------------------------------
        (r"(\{t\}): (another )?target creature (?:you control )?gains protection from (?:the color of your choice|colorless or from the color of your choice|the card type of your choice) until end of turn", _hexproof),
        (r"(\{W/P\}, \{t\}): choose a color\. (another )?target creature you control gains toxic 1 and hexproof from that color until end of turn\. it can't be blocked .+", _hexproof),
        (r"(\{.+?): permanents your opponents control lose hexproof and indestructible until end of turn", lambda m: _use(m[1], _less("they lose hexproof and indestructible"))),
        (r"(\{.+?): creatures your opponents control attack this turn if able", lambda m: _use(m[1], _less("they must attack"))),
        (r"(\{.+?): target creature (?:with power 3 or less )?can't be blocked this turn", lambda m: _use(m[1], _less("for combat"))),
        (r"(\{.+?): target merfolk creature can't be blocked this turn", lambda m: _use(m[1], _less("for combat"))),
        (r"(\{.+?): \{this\} can't be blocked this turn except by creatures with haste", lambda m: _use(m[1], _less("for combat"))),
        (r"(\{.+?): target creature with defender can attack this turn as though it didn't have defender", lambda m: _use(m[1], _less("for combat"))),
        (r"(\{.+?): regenerate another target elf", lambda m: _use(m[1], _less("regeneration"))),
        (r"(put a -1/-1 counter on \{this\}): untap \{this\}", lambda m: _use(m[1], Untap(Filter(name=SELF)))),
        (r"(\{.+?): adapt (\d+)", _chapters),
        (r"(\{t\}): reveal any number of artifact cards in your hand\. add \{C\}\{C\} for each card revealed this way",
         lambda m: _use("{T}", AddMana("CC", times=Count(of(ARTIFACT), zone=HAND)))),
        (r"(\{t\}): put a charge counter on \{this\}\. add x mana of any one color, where x is the number of charge counters on \{this\}",
         lambda m: _use("{T}", PutCounters("charge", 1), AddMana(any=1, times=Counters("charge")))),
        (r"(\{.+?): \{this\} becomes a (\d+/\d+) ([\w -]+?) creature(?: with (.+?))? until end of turn\. it's still a land", _animate),
        (r"(\{.+?): \{this\} becomes a copy of target land, except it has this ability", lambda m: _use(m[1], _copy_land())),
        (r"(\{X\}, \{t\}): \{this\} becomes a copy of target nontoken artifact you control with mana value x", lambda m: _use(m[1], _copy_artifact())),
        (r"(\{t\}, sacrifice \{this\}): put your commander into your hand from the command zone", lambda m: _use(m[1], CommanderToHand())),
        (r"(-\d+): you get an emblem with \"creatures you control get \+(\d)/\+(\d) and have flying\.?\"", _emblem),
        (r"sacrifice \{this\}: creatures you control gain indestructible until end of turn\. the ring tempts you",
         lambda m: _use("Sacrifice {this}", Boost(0, 0, what=_MINE, keywords=("indestructible",)), _less("the Ring"))),
        (r"- (\{.+?): target player draws three cards, then discards three cards\. activate only if seven or more cards are in your graveyard",
         lambda m: _use(m[1], Draw(3), Discard(3), condition=AtLeast(Count(ANY, zone=GRAVEYARD), 7))),
        (r"(\+1): exile the top card of your library\. you may cast that card\. if you don't, \{this\} deals 2 damage to each opponent",
         lambda m: _use(m[1], ExileTopToPlay(1), _less("or the damage instead"), sorcery_speed=True, per_turn=1)),
        (r"(-8): draw seven cards\. then if your library has no cards in it, you win the game",
         lambda m: _use(m[1], Draw(7), If(AtMost(Count(zone="library"), 0), (WinIf(),)), sorcery_speed=True, per_turn=1)),
        (r"(-10): you gain 7 life, draw seven cards, then put up to seven permanent cards from your hand onto the battlefield",
         lambda m: _use(m[1], GainLife(7), Draw(7), _less("putting cards into play"), sorcery_speed=True, per_turn=1)),
        (r"(\+1): exile the top card of your library face down and look at it\. create a 2/2 colorless spirit creature token\. when that token leaves the battlefield, put the exiled card into your hand",
         lambda m: _use(m[1], _tok("2/2 colorless Spirit creature token"), _less("a card when the token goes"), sorcery_speed=True, per_turn=1)),
        (r"(0): put a \+1/\+1 counter on each creature you control\. those creatures gain flying until your next turn",
         lambda m: _use(m[1], Boost(1, 1, what=_MINE, keywords=("flying",)), _less("counters, that stay"), sorcery_speed=True, per_turn=1)),
        (r"(0): you draw a card and lose 1 life\. proliferate", lambda m: _use(m[1], Draw(), LoseLife(1), _less("proliferate"), sorcery_speed=True, per_turn=1)),
        (r"(-1): target player mills four cards\. then exile each opponent's graveyard",
         lambda m: _use(m[1], Mill(4), ExileObject(ANY, zone=GRAVEYARD, each=True), sorcery_speed=True, per_turn=1)),
        (r"(-1): exile another target permanent you own, then return it to the battlefield under your control",
         lambda m: _use(m[1], ExileObject(Filter(whose=YOU, other=True), returns="at once"), sorcery_speed=True, per_turn=1)),
        (r"(discard a card): you may cast a creature spell from your graveyard this turn\. activate only once each turn",
         lambda m: _use(m[1], Grant(CastFromGraveyard(of(CREATURE), per_turn=1)), per_turn=1)),
        (r"(\{t\}): you may cast target zombie creature card from your graveyard this turn",
         lambda m: _use(m[1], Grant(CastFromGraveyard(Filter(types=(CREATURE,), subtypes=("Zombie",)), per_turn=1), "target"))),
        (r"(\{.+?): return target creature card from your graveyard to the battlefield\. it gains haste\. exile it at the beginning of the next end step\. .+",
         lambda m: _use(m[1], Return(of(CREATURE), to=BATTLEFIELD, but=But(keywords=("haste",), until="end step")), sorcery_speed=True)),
        (r"(\{t\}, sacrifice \{this\}): exile each opponent's graveyard", lambda m: _use(m[1], ExileObject(ANY, zone=GRAVEYARD, each=True))),
        (r"(\{.+?): draw a card, then you lose life equal to the number of cards in your hand", lambda m: _use(m[1], Draw(), LoseLife(Count(ANY, zone=HAND)))),
        (r"(\{t\}): draw two cards\. target opponent gains control of \{this\}\. activate only during your turn", lambda m: _use(m[1], Draw(2), GiveItself())),
        (r"(\{t\}): you and target opponent each draw a card", lambda m: _use(m[1], Draw(), _less("they draw too"))),
        (r"(\{t\}): each player may draw a card, then each player who drew a card this way gains 1 life", lambda m: _use(m[1], Draw(), GainLife(1), _less("the others too"))),
        (r"(\{.+?): each opponent mills cards equal to the number of cards in your hand", lambda m: _use(m[1], MillThem(Count(ANY, zone=HAND)))),
        (r"(\{.+?): each opponent mills cards equal to the number of cards in their hand", lambda m: _use(m[1], MillThem(hand=True))),
        (r"(\{.+?): each player discards their hand, then draws cards equal to the greatest number of cards a player discarded this way",
         lambda m: _use(m[1], NewHands("most", who=EACH))),
        (r"(\{.+?): target player mills two cards\. if two cards that share a color were milled this way, repeat this process",
         lambda m: _use(m[1], Mill(2), _less("and again for a shared colour"))),
        (r"(\{.+?): reveal cards from the top of your library until you reveal a basic land card\. put that card into your hand and all other cards revealed this way into your graveyard",
         lambda m: _use(m[1], RevealForBasic())),
        (r"(\{.+?): look at the top six cards of your library\. you may put a creature card with mana value less than or equal to the number of lands you control from among them "
         r"onto the battlefield\. put the rest on the bottom of your library in a random order",
         lambda m: _use(m[1], Dig(6, of(CREATURE, max_value=Count(of(LAND))), to=BATTLEFIELD))),
        (r"(\{.+?, discard a card): look at the top x cards of your library, where x is the number of artifacts you control\. put one of those cards into your hand .+",
         lambda m: _use(m[1], Dig(Count(of(ARTIFACT)), take=1))),
        (r"(\{.+?): (?:you may )?put a land card from your hand onto the battlefield tapped", lambda m: _use(m[1], May((PutFromHand(of(LAND), tapped=True),)))),
        (r"(\{W\}, \{t\}): search your library for a land card, reveal it, put it into your hand, then shuffle\. activate only if an opponent controls more lands than you",
         lambda m: _use(m[1], Search(of(LAND)), condition=BehindOnLands())),
        (r"remove three quest counters from \{this\} and sacrifice it: search your library for up to two basic land cards, put them onto the battlefield tapped, then shuffle",
         lambda m: _use("Remove three quest counters from {this}, sacrifice {this}", Search(_BASIC_LAND, to=BATTLEFIELD, count=2, tapped=True))),
        (r"(\{.+?, remove a \+1/\+1 counter from \{this\}): target player searches their library for a basic land card, puts it onto the battlefield tapped, then shuffles",
         lambda m: _use(m[1], Search(_BASIC_LAND, to=BATTLEFIELD, tapped=True), _less("or another player does"))),
        (r"(\{.+?): for each creature token you control, create a token that's a copy of that creature", lambda m: _use(m[1], CopyEachToken())),
        (r"(\{.+?): double the number of each kind of counter on target artifact, creature, or land",
         lambda m: _use(m[1], DoubleCounters("", on=Filter(types=(ARTIFACT, CREATURE, LAND), whose=YOU)))),
        (r"(\{.+?): double the number of each kind of counter on up to two target creatures and/or artifacts you control",
         lambda m: _use(m[1], DoubleCounters("", on=Filter(types=(ARTIFACT, CREATURE), whose=YOU)), _less("and on a second one"))),
        (r"(\{.+?): put a \+1/\+1 counter on each green creature that entered this turn", lambda m: _use(m[1], CountersOnNew(of(CREATURE, colours="G")))),
        (r"(\{.+?): create a 0/1 red kobold creature token named kobolds of kher keep", lambda m: _use(m[1], MakeToken("token|Kobolds of Kher Keep|0/1|R|Kobold|creature|"))),
        (r"(\{.+?): create a blood token(?:\. this ability costs .+)?", lambda m: _use(m[1], MakeToken("token|Blood|0/0||Blood|artifact|"), _less("what the Blood does"))),
        (r"(\{.+?): create a 1/1 colorless phyrexian mite artifact creature token with toxic 1 and \"this creature can't block\.?\"",
         lambda m: _use(m[1], MakeToken("token|Phyrexian Mite|1/1||Phyrexian Mite|artifact creature|"), _less("toxic"))),
        (r"(\{0\}): untap enchanted creature\. activate only during your turn and only once each turn", lambda m: _use(m[1], Untap(Filter(name="attached")), per_turn=1)),
        (r"(0): add \{C\}\{C\}\{C\}", lambda m: _use(m[1], AddMana("CCC"), sorcery_speed=True, per_turn=1)),
        (r"\{this\} enters tapped unless you control two or fewer other lands", _say(("enters", EntersTapped(unless=AtMost(Count(of(LAND)), 2))))),
        # ---- spells ---------------------------------------------------------------------------------------------------------
        (r"each opponent mills fourteen cards", _say(("cast", MillThem(14)))),
        (r"when you cycle this card, each opponent mills four cards", _say(*_on("cycled", MillThem(4)))),
        (r"return any number of permanent cards with different names from your graveyard to the battlefield",
         _say(("cast", Return(Filter(types=(ARTIFACT, CREATURE, ENCHANTMENT, LAND, "Planeswalker")), to=BATTLEFIELD, each=True)))),
        (r"\{this\} deals five times x damage to each of up to x targets", _say(("cast", Damage(Value("X", times=5))), ("cast", _less("and further targets")))),
        (r"\{this\} deals 1 damage to each opponent and each creature and planeswalker they control",
         _say(("cast", Damage(1, to="each opponent")), ("cast", ShrinkThem(1)))),
    )


def _monument() -> Said:
    return _on(DISCARDED, NthThisTurn(((Draw(),), (MakeToken("Treasure"),), (LoseLife(3, who=OPPONENTS),))), what=ANY)


def _entered_untapped(m: re.Match[str]) -> Said:
    from .clauses import effects
    inner = effects(_cap(m[1]))
    return None if inner is None else _on(ENTERS, IfTapped(inner))


def _discard_one() -> object:
    from .words import DiscardCost
    return DiscardCost()


def _copy_land() -> object:
    from .vocabulary import BecomeCopy
    return BecomeCopy(of(LAND))


def _copy_artifact() -> object:
    from .vocabulary import BecomeCopy
    return BecomeCopy(Filter(types=(ARTIFACT,), token=False, whose=YOU, min_value="X", max_value="X"))


@lru_cache(maxsize=None)
def _table() -> tuple[tuple[re.Pattern[str], Callable[[re.Match[str]], Said]], ...]:
    return tuple((re.compile(p, re.I), f) for p, f in _lines())


def deeds_line(line: str, text: str, parts: Parts) -> bool:
    """True: this line is one of these, and is put where it belongs."""
    text = re.sub(r"^(?:[a-z][\w' ]+ )?- (?=when|at )", "", text.strip(" .")) if not text.startswith("- {") else text
    text = re.sub(r"^- (?=when|at |\{t\})", "", text)
    for pattern, build in _table():
        if (m := pattern.fullmatch(text)) and (said := build(m)) is not None:
            for x in said:
                if isinstance(x, Ability):
                    parts["abilities"].append(replace(x, key=f"ability {len(parts['abilities']) + 1}"))
                elif isinstance(x, Trigger):
                    parts["triggers"].append(x)
                elif isinstance(x, tuple):
                    parts[x[0]].append(x[1])
                else:
                    parts["static"].append(x)
            return True
    return False


__all__ = ["deeds_line"]
