"""Sentences of spells and triggers that ``words_standing`` and a few older words say; ``clauses`` asks after its own."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import replace

from . import nouns
from .vocabulary import (ATTACKS, ENTERS, CastFromGraveyard, Grant, Scry, Ability, AddMana, Boost, But, CAST, CannotLose, Damage, Destroy, Dig, DiscardCost, Draw, Effect, EntersAsCopy, ExileObject, ExileTopToPlay, ExtraTrigger,
                         ExtraTurn, Filter, Forbid, HasAbility, HITS_PLAYER, If, LoseLife, MakeSacrifice, MakeToken, Mill, MoreLandDrops, NewHands, PutCounters, Sacrifice, Search,
                         SPELL_CAST, StaysOut, TAP, Tax, TapOther, Trigger, Unsaid, Untap, Value, Way)
from .words import (ARTIFACT, All, AtLeast, BATTLEFIELD, CardTypes, CAST_FROM_ELSEWHERE, CREATURE, Colours, Count, Counters, DRAW_CARDS, EACH, ENCHANTMENT, ExileCost, GRAVEYARD, HAND,
                    INSTANT, IT, LAND, NONCREATURE, OPPONENT, OPPONENTS, PLANESWALKER, SEARCH, SELF, SORCERY, TurnIs, Was, YOU, either, of)
from .words_more import CheaperByCounters, ToughnessInCombat
from .words_standing import (CheaperSelf, ChoosesColour, CopyOurTokens, DamageTimes, DevotionBelow, DrawsTwice, EachHurtsItsOwner, EquipFor, HalfCopies, Ignite, LifeAtLeast,
                             MoreCounters, MoreLife, MoreOfTheSame, NoCreatureWhile, OfOneType, While, ZoneTax)

E = tuple[Effect, ...]

_COMMANDER = Value("mana value", of=Filter(name="our commander"))
_OURS = Filter(whose=YOU)
_ALL_GO = Destroy(of(CREATURE), each=True)          # said before the tokens are made, which it spares


def _less(text: str) -> Unsaid:
    return Unsaid(text, trifle=True)


def _say(*said: object) -> Callable[[re.Match[str]], E]:
    return lambda m: said  # type: ignore[return-value]


def _bounded(m: re.Match[str]) -> E | None:
    what = nouns.things(m[2])
    return None if what is None else (Search(Filter(types=(), max_value=Count(what)), to=HAND),)


def _either(m: re.Match[str]) -> E | None:
    first, second = nouns.things(m[1]), nouns.things(m[2])
    return None if first is None or second is None or first.either or second.either else (Search(either(first, second), to=HAND),)


def _many(count: object, tapped: bool, *words: str) -> MakeToken:
    name = nouns.token(" ".join(words))
    assert name is not None, words
    return MakeToken(name, count, but=But(tapped=tapped))  # type: ignore[arg-type]


def _big(word: str) -> int | str | None:
    return 14 if word == "fourteen" else nouns.number(word)


STANDING: tuple[tuple[str, Callable[[re.Match[str]], E | None]], ...] = (
    (r"search your library for an instant card or a card with flash, reveal it, put it into your hand, then shuffle",
     _say(Search(either(of(INSTANT), Filter(keyword="flash")), to=HAND))),
    (r"you may cast a spell with mana value (?:\d+|x) or less from your hand without paying its mana cost", _say(_less("a spell of ours for nothing"))),
    (r"cipher", _say(_less("no copies later"))),
    (r"search your library for a creature or land card and reveal it\. put it onto the battlefield tapped if it's a land card\. otherwise, put it into your hand\. then shuffle",
     _say(Search(of(CREATURE, LAND), to=HAND), _less("a land comes onto the battlefield instead"))),
    (r"target creature you control gains protection from each color until end of turn",
     _say(Boost(0, 0, what=of(CREATURE, whose=YOU), keywords=("hexproof",), target=True), _less("and in combat"))),
    (r"one or two target creatures can't block this turn", _say(_less("for combat"))),
    (r"mill (\w+) cards\. you may put a land card from among them into your hand",
     lambda m: None if nouns.number(m[1]) is None else (Dig(nouns.number(m[1]), of(LAND), to=HAND, rest=GRAVEYARD),)),
    (r"target creature becomes (?:white|blue|black|red|green) and gains haste until end of turn",
     _say(Boost(0, 0, what=of(CREATURE), keywords=("haste",), target=True))),
    (r"target player mills twice x cards", _say(Mill(Value("X", times=2), who="target"))),
    (r"each opponent mills (\w+) cards", lambda m: None if _big(m[1]) is None else (Mill(_big(m[1]), who=OPPONENTS),)),
    (r"each opponent mills cards equal to the number of cards in your hand", _say(Mill(Count(zone="hand"), who=OPPONENTS))),
    (r"target player takes two extra turns after this one", _say(ExtraTurn(), ExtraTurn())),
    (r"add x mana in any combination of \{B\} and/or \{R\}, where x is the sacrificed creature's mana value",
     _say(AddMana(any=Value("mana value", of="sacrificed"), among="BR", split=True))),
    (r"each player discards (?:their|his or her) hand, then draws cards equal to the greatest number of cards a player discarded this way", _say(NewHands("most"))),
    (r"you draw x cards and you lose x life, where x is the mana value of a commander you own on the battlefield or in the command zone",
     _say(Draw(_COMMANDER), LoseLife(_COMMANDER))),
    (r"search your library for a card with mana value less than or equal to the number of (lands) you control, reveal it, put it into your hand, then shuffle",
     lambda m: _bounded(re.match(r"(.*?)(lands)", "lands"))),
    (r"search your library for (an? [a-z]+(?: plains)? card) or (an? card with [a-z]+|an? creature card with mana value \d or less), reveal it, put it into your hand, then shuffle", _either),
    (r"search your library for up to two land cards, put them onto the battlefield tapped, then shuffle", _say(Search(of(LAND), to=BATTLEFIELD, count=2, tapped=True))),
    (r"(?:then )?if you control three or more deserts, create two 2/2 black zombie creature tokens",
     lambda m: (If(AtLeast(Count(Filter(subtypes=("Desert",))), 3), (_many(2, False, "2/2 black Zombie creature token"),)),)),
    (r"exile the top three cards of your library\. until the end of your next turn, you may play those cards", _say(ExileTopToPlay(3))),
    (r"if this spell was cast from a graveyard, you may play cards this way without paying their mana costs", _say(_less("free when cast again from the graveyard"))),
    (r"target player mills four cards\. then exile each opponent's graveyard", _say(Mill(4), _less("their graveyards are exiled"))),
    (r"create x 1/1 white soldier creature tokens\. if x is 5 or more, destroy all other creatures",
     _say(If(AtLeast("X", 5), (_ALL_GO,)), _many("X", False, "1/1 white Soldier creature token"))),
    (r"you gain x life\. create x 1/1 colorless phyrexian mite artifact creature tokens with toxic 1 and \"this creature can't block\.\" if x is 5 or more, destroy all other creatures",
     lambda m: _mites()),
    (r"destroy all creatures, then any number of target players each mill half their library, rounded down",
     _say(Destroy(of(CREATURE), each=True), _less("half of a library milled besides"))),
    (r"create two 4/4 white angel warrior creature tokens with flying\. non-angel creatures you control gain indestructible until your next turn",
     lambda m: (_many(2, False, "4/4 white Angel Warrior creature token with flying"),
                Boost(0, 0, what=of(CREATURE, without=("Angel",), whose=YOU), keywords=("indestructible",)))),
    (r"create x tokens that are copies of target token you control\. then tokens you control gain indestructible until your next turn\. you gain 1 life for each token you control",
     lambda m: _common_good()),
    (r"until end of turn, your life total can't change, and permanents you control gain hexproof and indestructible",
     _say(Boost(0, 0, what=_OURS, keywords=("hexproof", "indestructible")), _less("our life total stays"))),
    (r"you and permanents you control gain hexproof until end of turn", _say(Boost(0, 0, what=_OURS, keywords=("hexproof",)), _less("and we ourselves"))),
    (r"if the gift was promised, permanents you control also gain indestructible until end of turn", _say(_less("for the gift"))),
    (r"(?:- )?if you cast this spell during your main phase, put a \+1/\+1 counter on each of those creatures and they gain vigilance until end of turn",
     _say(_less("counters in our main phase"))),
    (r"permanents you control with counters on them gain hexproof and indestructible until end of turn\. prevent all damage that would be dealt to those permanents this turn",
     _say(Boost(0, 0, what=Filter(counter="+1/+1", whose=YOU), keywords=("hexproof", "indestructible")), _less("other counters, and no damage to them"))),
    (r"target creature gains double strike until end of turn", _say(Boost(0, 0, what=of(CREATURE), keywords=("double_strike",), target=True))),
    (r"(?:- )?that creature also gains trample until end of turn if you control a creature with power 4 or greater", _say(_less("trample with a large creature"))),
    (r"draw a card\. until end of turn, target creature gains trample and gets \+1/\+0 for each card you've drawn this turn",
     _say(Draw(), Boost(1, 0, what=of(CREATURE), keywords=("trample",), target=True))),
    (r"target creature you control deals damage equal to its power to each other creature and each opponent", _say(Ignite())),
    (r"destroy target creature\. if that creature dies this way, its controller creates two tokens that are copies of that creature, except their power is half that "
     r"creature's power and their toughness is half that creature's toughness\. round up each time", _say(HalfCopies())),
    (r"choose a creature type\. draw a card for each permanent you control of that type", _say(OfOneType("draw"))),
    (r"choose a creature type\. destroy all creatures that aren't of the chosen type", _say(OfOneType("destroy others"))),
    (r"choose a creature type\. return all creatures that aren't of the chosen type to their owners' hands", _say(OfOneType("bounce others"))),
    (r"for each token you control, create a token that's a copy of that permanent", _say(CopyOurTokens())),
    (r"each creature deals 1 damage to its controller", _say(EachHurtsItsOwner())),
    (r"exile target artifact or enchantment\. if this spell was kicked, exile target nonland permanent instead",
     _say(ExileObject(of(ARTIFACT, ENCHANTMENT)), _less("more when kicked"))),
    (r"exile \{this\}\. each player shuffles their hand and graveyard into their library, then draws seven cards\. you untap up to six lands",
     _say(NewHands(7, shuffle=True), Untap(of(LAND, whose=YOU), count=6))),
    (r"choose artifact, creature, or land\. tap all untapped permanents of the chosen type target player controls, or untap all tapped permanents of that type "
     r"that player controls", _say(Untap(of(LAND, whose=YOU), each=True), _less("another type, or tapped"))),
    (r"surveil 2, then choose an instant or sorcery card in your graveyard\. you may cast it this turn\. if that spell would be put into your graveyard, exile it instead",
     _say(Scry(2), Grant(CastFromGraveyard(of(INSTANT, SORCERY), exiled_after=True, per_turn=1), "target"))),
    (r"destroy target enchantment\. create x 1/1 green saproling creature tokens, where x is that card's mana value",
     lambda m: (MakeToken(nouns.token("1/1 green Saproling creature token"), Value("mana value", of="target")), Destroy(of(ENCHANTMENT)))),  # type: ignore[arg-type]
    (r"destroy up to x target artifacts and/or enchantments\. create twice x (1/1 black and green pest creature tokens) with \"when this token dies, you gain 1 life\.\"",
     lambda m: _pests(m)),
    (r"\{this\} deals x damage to each of them", _say(Damage("X"), _less("only the first target"))),
)


def _mites() -> E:
    from .vocabulary import GainLife
    return (GainLife("X"), If(AtLeast("X", 5), (_ALL_GO,)), _many("X", False, "1/1 colorless Phyrexian Mite artifact creature token"), _less("their poison"))


def _pests(m: re.Match[str]) -> E | None:
    name = nouns.token("1/1 black and green Pest creature token")
    return None if name is None else (MakeToken(name, Value("X", times=2)), _less("our targets destroyed besides"))


def _common_good() -> E:
    from .vocabulary import GainLife
    return (MakeToken(copy_of=Filter(token=True, whose=YOU), count="X"), GainLife(Count(Filter(token=True))),
            _less("our tokens are indestructible for a turn"))


# ---- whole lines -------------------------------------------------------------------------------------------------------------
_THEIRS_OR_OURS = of(CREATURE, whose=YOU)
_COLOUR = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}
_ME = Filter(name=SELF)                               # ``model.standing`` puts the card's own name there


def _creatures(**more: object) -> Filter:
    return of(CREATURE, whose=YOU, **more)


def _more(n: str) -> int:
    return int(nouns.number(n) or 0)


def _when(condition: object, *gives: object) -> list:
    return [While(condition, g) for g in gives]  # type: ignore[arg-type]


def _while(m: re.Match[str]) -> list | None:
    """"as long as <condition>, <who> get +N/+N and have ..." """
    from .clauses import abilities_in
    asked = _asked(m["asked"])
    words = abilities_in(m["words"]) if m["words"] else ()
    if asked is None or words is None:
        return None
    who = m["who"]
    what = _ME if who == "{this}" else _creatures() if who == "creatures you control" else None
    return None if what is None else _when(asked, Boost(int(m["p"] or 0), int(m["t"] or 0), what=what, keywords=words))


def _asked(text: str) -> object | None:
    if m := re.fullmatch(r"you have (\d+) or more life", text):
        return LifeAtLeast(int(m[1]))
    if text == "you have at least 7 life more than your starting life total":
        return LifeAtLeast(47)
    if m := re.fullmatch(r"\{this\} has (\w+) or more (\w+) counters on it", text):
        return AtLeast(Counters(m[2]), _more(m[1]))
    if m := re.fullmatch(r"there are (\w+) or more card types among cards in your graveyard", text):
        return AtLeast(CardTypes(), _more(m[1]))
    if m := re.fullmatch(r"you control (\w+) or more (lands|creatures)", text):
        return AtLeast(Count(of(LAND if m[2] == "lands" else CREATURE)), _more(m[1]))
    if text == "you have the city's blessing":                     # once gained it stays; we only see ten permanents now
        return AtLeast(Count(), 10)
    return None


def _jetmir(m: re.Match[str]) -> list:
    out: list = []
    for n, word in (("three", "vigilance"), ("six", "trample"), ("nine", "double_strike")):
        out += _when(AtLeast(Count(of(CREATURE)), _more(n)), Boost(1, 0, what=_creatures(), keywords=(word,)))
    return out


def _their_damage(m: re.Match[str]) -> DamageTimes:
    times = {"double": 2, "triple": 3}[m["times"]]
    return DamageTimes(times, noncombat=bool(m["noncombat"]), ourselves=False)


def _spells(words: str) -> Filter | None:
    kinds = re.split(r",? (?:or )?|, ", words)
    return Filter(subtypes=tuple(k.capitalize() for k in kinds if k))


def _cheaper(m: re.Match[str]) -> CheaperSelf | None:
    said = m[1]
    table = {"the greatest power among creatures you control": (_creatures(), "greatest power"), "the total power of creatures you control": (_creatures(), "power"),
             "the total mana value of noncreature artifacts you control": (of(ARTIFACT, without=(CREATURE,), whose=YOU), "value"),
             "the total mana value of historic permanents you control": (replace(nouns.things("historic"), whose=YOU), "value")}
    return CheaperSelf(*table[said]) if said in table else None


_STATIC: tuple[tuple[str, Callable[[re.Match[str]], object]], ...] = (
    # counters
    (r"if an effect would put one or more counters on a permanent you control, it puts twice that many of those counters on that permanent instead",
     lambda m: MoreCounters(_OURS, kind="", times=2, effects_only=True)),
    (r"if an effect would create one or more tokens under your control, it creates twice that many of those tokens instead", lambda m: None),
    (r"if one or more \+1/\+1 counters would be put on (a creature|a permanent|an artifact or creature) you control, that many plus one \+1/\+1 counters are put on it instead",
     lambda m: MoreCounters(_counted(m[1]), plus=1)),
    (r"if one or more \+1/\+1 counters would be put on a creature you control, twice that many \+1/\+1 counters are put on that creature instead",
     lambda m: MoreCounters(_creatures(), times=2)),
    (r"if one or more counters would be put on an artifact or creature you control, that many plus one of each of those kinds of counters are put on it instead",
     lambda m: MoreCounters(of(ARTIFACT, CREATURE, whose=YOU), kind="", plus=1)),
    (r"if you would get one or more counters, you get that many plus one of each of those kinds of counters instead", lambda m: _less("counters of our own")),
    (r"if you would create one or more treasure tokens, instead create those tokens plus an additional treasure token",
     lambda m: MoreOfTheSame(1, also=("Treasure",), only=("Treasure",))),
    # damage, draws, life
    (r"if a source (?:you control )?would deal (?P<noncombat>)damage to an opponent or a permanent an opponent controls, that source deals (?P<times>double) that damage to that player or permanent instead",
     _their_damage),
    (r"if a source you control would deal (?P<noncombat>)damage to an opponent or a permanent an opponent controls, it deals (?P<times>double) that damage instead", _their_damage),
    (r"if a source you control would deal (?P<noncombat>noncombat )damage to an opponent or a permanent an opponent controls, it deals (?P<times>double) that damage to that player or permanent instead",
     _their_damage),
    (r"if a source you control would deal damage to a permanent or player, it deals triple that damage (?:to that permanent or player )?instead",
     lambda m: DamageTimes(3, ourselves=True)),
    (r"if a red source you control would deal damage to an opponent or a permanent an opponent controls, it deals that much damage plus (\d+) instead",
     lambda m: DamageTimes(plus=int(m[1]), what=Filter(colours="R"))),
    (r"if a source would deal damage to you or a permanent you control, prevent half that damage, rounded up", lambda m: _less("we take half")),
    (r"if you would draw a card except the first one you draw in each of your draw steps, draw two cards instead", lambda m: DrawsTwice()),
    (r"if you would gain life, you gain that much life plus (\d+) instead", lambda m: MoreLife(plus=int(m[1]))),
    (r"if you would gain life, you gain twice that much life instead", lambda m: MoreLife(times=2)),
    (r"if an opponent would draw a card except the first one they draw in each of their draw steps, instead that player skips that draw and you draw a card",
     lambda m: (Forbid(DRAW_CARDS, who=OPPONENTS, per_turn=1), _less("and we draw theirs"))),
    # under a condition
    (r"as long as (?P<asked>.+?), (?P<who>creatures you control|\{this\}) (?:get|gets) \+(?P<p>\d+)/\+(?P<t>\d+)(?:(?:,)? (?:and )?ha(?:ve|s) (?P<words>[a-z ]+?))?(?:, and attacks each combat if able)?", _while),
    (r"(?P<who>creatures you control|\{this\}) (?:get|gets) \+(?P<p>\d+)/\+(?P<t>\d+)(?P<words>) (?:as long as|if) (?P<asked>.+)", _while),
    (r"saprolings you control get \+2/\+2 as long as you have the city's blessing",
     lambda m: _when(AtLeast(Count(), 10), Boost(2, 2, what=_creatures(subtypes=("Saproling",))))),
    (r"creatures you control get \+1/\+0 and have vigilance as long as you control three or more creatures\. creatures you control also get \+1/\+0 and have trample as long as you "
     r"control six or more creatures\. creatures you control also get \+1/\+0 and have double strike as long as you control nine or more creatures", _jetmir),
    (r"equipment you control have equip \{0\} as long as you control three or more artifacts", lambda m: _when(AtLeast(Count(of(ARTIFACT)), 3), EquipFor())),
    (r"as long as \{this\} is equipped, if an ability of \{this\} or an equipment attached to it triggers, that ability triggers an additional time",
     lambda m: _when(AtLeast(Count(Filter(subtypes=("Equipment",)), zone="worn"), 1), ExtraTrigger(_ME))),
    (r"as long as \{this\} is attached to a creature, your opponents can't cast spells during your turn", lambda m: _when(Was("attached"), Forbid(CAST, who=OPPONENTS, during=YOU))),
    (r"during your turn, creatures you control have (hexproof)", lambda m: _when(TurnIs(YOU), Boost(0, 0, what=_creatures(), keywords=(m[1],)))),
    (r"as long as this card is in your graveyard and you control an? (mountain|island), creatures you control have (haste|flying)",
     lambda m: While(AtLeast(Count(Filter(subtypes=(m[1].capitalize(),))), 1), Boost(0, 0, what=_creatures(), keywords=(m[2],)), from_grave=True)),
    (r"as long as your devotion to (white|blue|black|red|green)(?: and (white|blue|black|red|green))? is less than (\w+), \{this\} isn't a creature",
     lambda m: NoCreatureWhile(DevotionBelow(_COLOUR[m[1]] + _COLOUR.get(m[2] or "", ""), _more(m[3])))),
    # what we own is guarded, or larger
    (r"other (merfolk(?: creatures you control)?) get \+1/\+1 and have islandwalk",
     lambda m: (Boost(1, 1, what=_creatures(subtypes=("Merfolk",), other=True)), _less("islandwalk"))),
    (r"skeletons you control and other zombies you control get \+1/\+1 and have deathtouch",
     lambda m: Boost(1, 1, what=either(_creatures(subtypes=("Skeleton",)), _creatures(subtypes=("Zombie",), other=True)), keywords=("deathtouch",))),
    (r"other non-human creatures you control get \+1/\+1 and have undying",
     lambda m: (Boost(1, 1, what=_creatures(without=("Human",), other=True)), Unsaid("they have undying", helps=True))),
    (r"each creature you control with a \+1/\+1 counter on it has (trample)", lambda m: Boost(0, 0, what=_creatures(counter="+1/+1"), keywords=(m[1],))),
    (r"attacking creatures you control have double strike", lambda m: Boost(0, 0, what=_creatures(), keywords=("double_strike",))),
    (r"you, planeswalkers you control, and other creatures you control have hexproof",
     lambda m: (Boost(0, 0, what=either(_creatures(other=True), of(PLANESWALKER, whose=YOU)), keywords=("hexproof",)), _less("and we ourselves"))),
    (r"other artifact creatures you control have hexproof", lambda m: Boost(0, 0, what=_creatures(both=(ARTIFACT,), other=True), keywords=("hexproof",))),
    (r"other treefolk and forests you control have indestructible",
     lambda m: Boost(0, 0, what=Filter(subtypes=("Treefolk", "Forest"), whose=YOU, other=True), keywords=("indestructible",))),
    (r"other creatures you control with flying have indestructible",
     lambda m: Boost(0, 0, what=_creatures(keyword="flying", other=True), keywords=("indestructible",))),
    (r"each creature you control with toughness greater than its power assigns combat damage equal to its toughness rather than its power",
     lambda m: ToughnessInCombat(_creatures(hardy=True))),
    (r"enchanted creature gets \+(\d)/\+(\d) for each (other )?enchantment (you control|on the battlefield)(?: and has (first strike))?",
     lambda m: _auras(m)),
    (r"equipped creature gets \+1/\+1 for each color among permanents you control", lambda m: Boost(Colours(), Colours(), what="attached")),
    (r"equipped creature gets \+10/\+10 and loses flying", lambda m: (Boost(10, 10, what="attached"), Unsaid("it loses flying", helps=True))),
    (r"equipped creature gets \+3/\+3 and has protection from each color that's not in your commander's color identity",
     lambda m: (Boost(3, 3, what="attached"), _less("protection from colours"))),
    (r"enchanted creature gets \+1/\+1 and has protection from creatures", lambda m: (Boost(1, 1, what="attached"), Unsaid("protection from creatures", helps=True))),
    (r"enchanted creature gets \+4/\+4, has flying and first strike, and is an angel in addition to its other types",
     lambda m: Boost(4, 4, what="attached", keywords=("flying", "first_strike"))),
    (r"enchanted creature gets \+1/\+0 and has lifelink and ward \{2\}", lambda m: Boost(1, 0, what="attached", keywords=("lifelink",))),
    (r"enchanted creature gets \+2/\+2 and has \"whenever this creature attacks, untap all lands you control\"",
     lambda m: (Boost(2, 2, what="attached"), Trigger(ATTACKS, (Untap(of(LAND, whose=YOU), each=True),), what="attached"))),
    (r"equipped creature gets \+1/\+0, has \"whenever you cast a noncreature spell, this creature deals 1 damage to each opponent,\" and is a wizard in addition to its other types",
     lambda m: (Boost(1, 0, what="attached"), Trigger(SPELL_CAST, (Damage(1, to="each opponent"),), what=NONCREATURE, condition=Was("attached")))),
    (r"equipped creature gets \+1/\+1 and has trample and \"whenever this creature deals combat damage to a player or planeswalker, create that many treasure tokens\.?\"",
     lambda m: (Boost(1, 1, what="attached", keywords=("trample",)), Trigger(HITS_PLAYER, (MakeToken("Treasure", Value("power", of=IT)),), what="attached"))),
    (r"creatures you control have vigilance and \"\{T\}: add one mana of any color\. spend this mana only to cast a creature spell\.?\"",
     lambda m: (Boost(0, 0, what=_creatures(), keywords=("vigilance",)),
                HasAbility(_creatures(), Ability("any", extra=(TAP,), effects=(AddMana(any=1, only=of(CREATURE), only_spells=True),))))),
    (r"if a triggered ability of a colorless spell you control or another colorless permanent you control triggers, that ability triggers an additional time",
     lambda m: ExtraTrigger(Filter(colours="C"))),
    (r"if a land or bird you control entering the battlefield causes a triggered ability of a permanent you control to trigger, that ability triggers an additional time",
     lambda m: ExtraTrigger(when=ENTERS, cause=either(of(LAND), Filter(subtypes=("Bird",))))),
    # costs
    (r"this spell costs \{X\} less to cast, where x is (.+)", _cheaper),
    (r"affinity for forests", lambda m: CheaperSelf(Filter(subtypes=("Forest",), whose=YOU))),
    (r"spells you cast from your graveyard cost \{(\d)\} less to cast", lambda m: ZoneTax(-int(m[1]), ("graveyard",))),
    (r"spells your opponents cast from graveyards or from exile cost \{2\} more to cast", lambda m: _less("dearer for opponents from graveyard and exile")),
    (r"each spell you cast that's a ([a-z]+, [a-z]+, or [a-z]+) costs \{(\d)\} less to cast", lambda m: Tax(-int(m[2]), who=YOU, what=_spells(m[1]))),
    (r"([a-z]+) spells and ([a-z]+) spells you cast cost \{1\} less to cast for each \+1/\+1 counter on \{this\}",
     lambda m: CheaperByCounters(Filter(subtypes=(m[1].capitalize(), m[2].capitalize())))),
    (r"spells your opponents cast that target a merfolk you control cost \{2\} more to cast|abilities your opponents activate that target a merfolk you control cost \{2\} more to activate",
     lambda m: _less("dearer for opponents to aim at")),
    # locks and rules
    (r"players can cast spells only during their own turns", lambda m: (Forbid(CAST, who=OPPONENTS, during=YOU), Forbid(CAST, during="not theirs"))),
    (r"spells and abilities your opponents control can't cause their controller to search their library", lambda m: Forbid(SEARCH, who=OPPONENTS)),
    (r"permanent cards in graveyards can't enter the battlefield", lambda m: StaysOut(Filter(without=(INSTANT, SORCERY)), zones=("graveyard",))),
    (r"players can't cast noncreature spells from graveyards or exile", lambda m: Forbid(CAST_FROM_ELSEWHERE, what=NONCREATURE)),
    (r"each player may play an additional land on each of their turns", lambda m: MoreLandDrops(1)),
    (r"you can't lose the game and your opponents can't win the game", lambda m: CannotLose()),
    (r"untap (?:all artifacts you control|\{this\}) during each other player's untap step", lambda m: _less("untapped again in others' turns, which the board shows")),
    (r"players have no maximum hand size", lambda m: _less("hand size")),
    (r"if an opponent would begin an extra turn, that player skips that turn instead", lambda m: _less("no extra turns for opponents")),
    (r"combat damage that would be dealt by creatures you control can't be prevented|prevent all damage that would be dealt to attacking creatures you control|"
     r"creatures you control with \+1/\+1 counters on them can't be blocked|each creature you control can block an additional creature each combat|"
     r"equipped creature has nonbasic landwalk|equipped creature has first strike as long as it's blocking or blocked by a goblin or orc", lambda m: _less("for combat")),
    (r"as long as equipped creature is legendary, it has hexproof", lambda m: _less("hexproof for a legend")),
)


def _counted(words: str) -> Filter:
    return _creatures() if words == "a creature" else of(ARTIFACT, CREATURE, whose=YOU) if words == "an artifact or creature" else _OURS


def _auras(m: re.Match[str]) -> Boost:
    n = Count(of(ENCHANTMENT, other=bool(m[3])), whose=EACH if m[4] == "on the battlefield" else YOU)
    own = int(bool(m[3]))                          # "other": the Aura that says it is not counted
    return Boost(replace(n, times=int(m[1]), plus=-int(m[1]) * own), replace(n, times=int(m[2]), plus=-int(m[2]) * own), what="attached", keywords=("first_strike",) if m[5] else ())


def _copies(text: str, parts: dict[str, list]) -> bool:
    """Lines about how a permanent enters."""
    if text == "you may have {this} enter as a copy of a creature or planeswalker you control, except it enters with an additional +1/+1 counter on it if it's a creature, " \
               "it enters with an additional loyalty counter on it if it's a planeswalker, and it isn't legendary":
        parts["enters"].append(EntersAsCopy(of(CREATURE, PLANESWALKER, whose=YOU), but=But(counters=("+1/+1",), not_legendary=True)))
    elif text == "you may have {this} enter the battlefield as a copy of a creature you control, except it's a shapeshifter rogue in addition to its other types":
        parts["enters"].append(EntersAsCopy(of(CREATURE, whose=YOU), but=But(types=("Shapeshifter", "Rogue"))))
    elif text == "you may have {this} enter tapped as a copy of any land on the battlefield":
        parts["enters"].append(EntersAsCopy(of(LAND), but=But(tapped=True)))
    elif text == "as {this} enters, choose a color" or text == "as {this} enters, choose a colour":
        parts["enters"].append(ChoosesColour())
    else:
        return False
    return True


def _ways(text: str, parts: dict[str, list]) -> bool:
    """Other ways to cast the card."""
    if m := re.fullmatch(r"evoke-exile a (white|blue|black|red|green) card from your hand", text):
        parts["ways"].append(Way("evoke", extra=(ExileCost(Filter(colours=_COLOUR[m[1]], other=True)),), then=(MakeSacrifice(_ME, who=YOU),)))
    elif m := re.fullmatch(r"flashback-sacrifice a (mountain)", text):
        parts["ways"].append(Way("flashback", extra=(Sacrifice(Filter(subtypes=(m[1].capitalize(),))),), zone=GRAVEYARD))
    elif m := re.fullmatch(r"you may sacrifice a nontoken (white|blue|black|red|green) creature rather than pay this spell's mana cost", text):
        parts["ways"].append(Way("pitch", extra=(Sacrifice(of(CREATURE, colours=_COLOUR[m[1]], token=False)),)))
    elif text == "you may pay {W} and tap four untapped creatures you control with flying rather than pay this spell's mana cost":
        parts["ways"].append(Way("pitch", "{W}", extra=(TapOther(_creatures(keyword="flying"), 4),)))
    elif text == "as an additional cost to cast this spell, sacrifice an artifact or discard a card":
        parts["extra"].append(DiscardCost())
        parts["ways"].append(Way("sacrifice", None, extra=(Sacrifice(of(ARTIFACT)),), instead=True))
    elif text == "you may cast {this} from your graveyard or from exile":
        parts["ways"].append(Way("graveyard", cost=None, zone=GRAVEYARD))
        parts["static"].append(_less("and from exile"))
    else:
        return False
    return True


def _levels(text: str, parts: dict[str, list]) -> bool:
    """A Class: the next level is bought as a sorcery; the lines after the price are there from that level on."""
    if not (m := re.fullmatch(r"((?:\{\w\})+): level (\d)", text)):
        return False
    have = AtLeast(0, Counters("level")) if m[2] == "2" else All((AtLeast(Counters("level"), 1), AtLeast(1, Counters("level"))))
    parts["abilities"].append(Ability(f"ability {len(parts['abilities']) + 1}", m[1].upper(), sorcery_speed=True, condition=have, effects=(PutCounters("level"),)))
    return True


_AT_LEVEL_3 = "if you would put one or more counters on a permanent or player, put twice that many of each of those kinds of counters on that permanent or player instead"


def standing_line(line: str, text: str, parts: dict[str, list]) -> bool:
    """A whole line, ``text`` in small letters. True: put where it belongs."""
    text = re.sub(r"^- ", "", text)
    if _copies(text, parts) or _ways(text, parts) or _levels(text, parts):
        return True
    if text == _AT_LEVEL_3:
        parts["static"].append(MoreCounters(_OURS, kind="", times=2))       # ``from_level`` gates it
        return True
    if text.startswith("if an effect would create one or more tokens under your control"):
        return False
    if text == "if an effect would put one or more counters on a permanent you control, it puts twice that many of those counters on that permanent instead":
        parts["static"].append(MoreCounters(_OURS, kind="", times=2, effects_only=True))
        return True
    for pattern, build in _STATIC:
        if (m := re.fullmatch(pattern, text)) and (found := build(m)) is not None:
            for s in found if isinstance(found, (tuple, list)) else (found,):
                parts["triggers" if isinstance(s, Trigger) else "static"].append(s)
            return True
    return False

def from_level(parts: dict[str, list], sizes: dict[str, int], level: int) -> None:
    """What a Class has said since ``sizes`` was taken is there from this level on."""
    have = AtLeast(Counters("level"), level - 1)
    parts["static"][sizes["static"]:] = [s if isinstance(s, Unsaid) else While(have, s) for s in parts["static"][sizes["static"]:]]
    for key in ("triggers", "abilities"):
        parts[key][sizes[key]:] = [replace(x, condition=have if x.condition is None else All((have, x.condition))) for x in parts[key][sizes[key]:]]


__all__ = ["STANDING", "from_level", "standing_line"]
