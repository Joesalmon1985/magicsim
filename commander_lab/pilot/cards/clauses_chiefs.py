"""Sentences that commanders print and few other cards do: effects, occasions and what stands before a colon. Each is read whole or not
at all; where less is done than the card does, that is said."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import replace

from . import nouns
from .nouns import things
from .vocabulary import (ATTACKS, AddMana, Boost, But, Dig, Discard, Draw, Effect, ENTERS, ExileObject, ExileTopToPlay, HITS_PLAYER, If, LoseLife, MakeSacrifice,
                         MakeToken, May, Mill, PutFromHand, Return, RevealUntil, Search, Tap, Unsaid, Untap, Value)
from .words import (ARTIFACT, AtLeast, BATTLEFIELD, CREATURE, Condition, Count, Counters, EACH, Filter, GRAVEYARD, HAND, IT, LAND, OPPONENT, OPPONENTS,
                    PERMANENT_TYPES, SELF, Was, YOU, of)
from .words_chiefs import Bring, DrainEmptyHands, Gather

E = tuple[Effect, ...]
Found = list[tuple[str, Filter | str, str]] | None


def _less(text: str) -> Unsaid:
    return Unsaid(text, trifle=True)


def _token(text: str, count: object = 1, **but: object) -> MakeToken:
    name = nouns.token(text)
    assert name is not None, text
    return MakeToken(name, count, but=But(**but))  # type: ignore[arg-type]


def _again(text: str) -> E | None:
    from .clauses import effects
    return effects(text)


def _say(*said: object) -> Callable[[re.Match[str]], E]:
    return lambda m: said  # type: ignore[return-value]


def _named(m: re.Match[str]) -> E | None:
    what = things(m[1])
    return None if what is None else (Search(what, to=GRAVEYARD), _less("this becomes a copy of it for the turn"))


def _by_counters(m: re.Match[str]) -> E:
    n = Counters(m[1])
    return (Search(of(CREATURE, max_value=n, min_value=n), to=BATTLEFIELD),)


def _attacking(m: re.Match[str]) -> E | None:
    inner = _again(m[1])
    return None if inner is None else (*inner, _less("it attacks at once"))


def _for_now(m: re.Match[str]) -> E | None:
    return _again(m[1] + " until end of turn")


_ARTIFACT_CREATURE = of(CREATURE, both=(ARTIFACT,), whose=YOU)
_NEW_PERMANENT = Filter(types=tuple(sorted(PERMANENT_TYPES)))
_FREE_OF_ALL = (ExileTopToPlay(1), _less("and what is free of the others' cards"))

CHIEFS: tuple[tuple[str, Callable[[re.Match[str]], E | None]], ...] = (
    (r"put target creature card from a graveyard onto the battlefield under its owner's control", _say(Return(of(CREATURE), to=BATTLEFIELD))),
    (r"that creature is (?:white|blue|black|red|green) and is an? [a-z]+ in addition to its other (?:creature )?types", _say(_less("its colour and type"))),
    (r"search your library for a creature card with mana value equal to the number of ([a-z]+) counters on \{this\}, put it onto the battlefield, then shuffle", _by_counters),
    (r"search your library for (an? [a-z]+ permanent card) and put it into your graveyard\. if you do, \{this\} becomes a copy of that card until end of turn\. then shuffle", _named),
    (r"mill two cards, then return a nonland card of an opponent's choice from your graveyard to your hand",
     _say(Mill(2, who=YOU), Unsaid("an opponent chooses which nonland card comes back", helps=True))),
    (r"draw cards equal to the sacrificed creature's toughness, then discard cards equal to its power",
     _say(Draw(Value("toughness", of="sacrificed")), Discard(Value("power", of="sacrificed")))),
    (r"(?:you )?lose life equal to the sacrificed creature's toughness", _say(LoseLife(Value("toughness", of="sacrificed")))),
    (r"target artifact creature's controller sacrifices it\. that player may search their library for a noncreature artifact card, put it onto the battlefield, then shuffle",
     _say(If(AtLeast(Count(_ARTIFACT_CREATURE), 1), (MakeSacrifice(_ARTIFACT_CREATURE, who=YOU),
                                                     Search(Filter(types=(ARTIFACT,), without=(CREATURE,)), to=BATTLEFIELD))))),
    (r"shuffle your library, then exile the top card\. until end of turn, you may play that card without paying its mana cost", _say(ExileTopToPlay(1))),
    (r"each player adds ((?:\{[WUBRGC]\})+)", lambda m: (AddMana("".join(re.findall(r"[WUBRGC]", m[1]))),)),
    (r"each player reveals the top card of their library\. for each nonland card revealed this way, add \{G\} and you gain 1 life\. then each player draws a card",
     _say(Draw(1, who=EACH), _less("mana and life by what is revealed"))),
    (r"discard a card, then draw a card\. if a land card is discarded this way, draw an additional card", _say(Discard(), Draw(), _less("one more card for a land"))),
    (r"look at the top x cards of your library, where x is the greatest mana value among artifacts you control\. you may put an artifact card from among them "
     r"onto the battlefield\. put the rest on the bottom of your library in any order",
     _say(Dig(Value("mana value", of=of(ARTIFACT, whose=YOU)), of(ARTIFACT), to=BATTLEFIELD))),
    (r"reveal the top four cards of your library\. put any number of legendary cards from among them into your hand and the rest into your graveyard\. "
     r"create a treasure token for each card put into your graveyard this way",
     _say(Dig(4, Filter(supers=("Legendary",)), to=HAND, take=4, rest=GRAVEYARD), _less("a Treasure for each that goes to the graveyard"))),
    (r"(up to one target .+? gains? .+?) until your next turn", _for_now),
    (r"each player discards a card\. then you draw a card for each card type among cards discarded this way",
     _say(Discard(1, who=OPPONENTS), Discard(1), Draw(), _less("more cards for more types"))),
    (r"reveal the top ten cards of your library\. for each card type, you may put a card of that type from among the revealed cards into your hand\. "
     r"put the rest on the bottom of your library in a random order", _say(Dig(10, take=4))),
    (r"discard any number of cards, then draw that many cards plus one", _say(Draw(), _less("or more given up and as many more drawn"))),
    (r"each opponent may investigate\. each opponent who doesn't loses 1 life\. you investigate x times, where x is one plus the number of opponents who investigated this way",
     _say(MakeToken("Clue"), _less("more clues, or life lost, as they choose"))),
    (r"starting with you, each player votes for evidence or bribery\. for each evidence vote, investigate\. for each bribery vote, create a treasure token",
     _say(MakeToken("Treasure"), MakeToken("Clue", Count(zone="players", whose=OPPONENT)), _less("they may vote for Treasures"))),
    (r"reveal the top card of your library and put that card into your hand\. each opponent loses life equal to that card's mana value",
     _say(Draw(), _less("each opponent loses its mana value"))),
    (r"exile any number of target nonland permanents you control, then return those cards to the battlefield under their owner's control",
     _say(ExileObject(Filter(without=(LAND,), whose=YOU), returns="at once", up_to=True), _less("only one of them"))),
    (r"each player exiles cards from the top of their library until they exile a nonland card\. you may cast any number of spells from among the nonland cards "
     r"exiled this way without paying their mana costs", _say(*_FREE_OF_ALL)),
    (r"exile the top card of each player's library, then you may cast any number of spells from among those cards without paying their mana costs", _say(*_FREE_OF_ALL)),
    (r"exile the top four cards of your library\. until end of turn, you may cast noncreature spells from among those cards without paying their mana costs",
     _say(ExileTopToPlay(1), _less("and more of the four"))),
    (r"(?:then )?if you have eleven or more cards in your hand, you may cast an instant or sorcery spell from your hand without paying its mana cost",
     _say(_less("a free spell with a full hand"))),
    (r"draw a card for each aura and equipment attached to it", _say(Draw(Count(Filter(subtypes=("Aura", "Equipment")), zone="worn")))),
    (r"draw a card for each equipped attacking creature you control",
     _say(If(AtLeast(Count(Filter(subtypes=("Equipment",)), zone="worn"), 1), (Draw(),)), _less("and for other equipped attackers"))),
    (r"(?:then )?if \{this\} has power (\d+) or greater, create two treasure tokens",
     lambda m: (If(AtLeast(Value("power"), int(m[1])), (MakeToken("Treasure", 2),)),)),
    (r"(you may put a land card from your hand onto the battlefield)\. if you don't, (draw a card)", lambda m: _either_way_may(m)),
    (r"you may put an (angel, demon, or dragon) creature card from your hand onto the battlefield tapped and attacking that opponent", lambda m: _angels(m)),
    (r"(return target .+? from your graveyard to the battlefield tapped) and attacking", _attacking),
    (r"untap it and all samurai you control\. after this phase, there is an additional combat phase",
     _say(Untap(Filter(name=SELF)), Untap(of(subtypes=("Samurai",), whose=YOU), each=True), _less("a further combat"))),
    (r"create a tapped and attacking token that's a copy of up to one other target nontoken creature you control\. you get \{E\}\{E\}\. at the beginning of the next "
     r"end step, sacrifice that token unless you pay an amount of \{E\} equal to its mana value",
     _say(MakeToken(copy_of=of(CREATURE, other=True, token=False, whose=YOU), but=But(tapped=True, until="end step")), _less("energy may keep it"))),
    (r"reveal cards from the top of your library until you reveal a creature card\. put that card onto the battlefield tapped and attacking and the rest on the bottom "
     r"of your library in a random order", _say(RevealUntil(of(CREATURE), 1), _less("it attacks at once"))),
    (r"choose target creature card in your graveyard\. if that card's mana value is less than or equal to the number of experience counters you have, return it to "
     r"the battlefield\. otherwise, put it into your hand", _say(Return(of(CREATURE)), _less("into play with enough experience"))),
    (r"create a tapped 0/1 black wizard creature token with \"whenever you cast a noncreature spell, this token deals 1 damage to each opponent\.\" "
     r"then if you control four or more wizards, transform \{this\}",
     _say(_token("0/1 black Wizard creature token", tapped=True), _less("the token's damage and the other side"))),
    (r"create a blood token for each player who lost life this turn", _say(MakeToken("Blood", Count(zone="players hit")), _less("others who lost life besides"))),
    (r"each opponent with no cards in hand loses (\d+) life", lambda m: (DrainEmptyHands(int(m[1])),)),
    (r"you gain life equal to that creature's toughness", lambda m: _gain_toughness()),
    (r"create a 2/1 blue phyrexian myr artifact creature token\. then you may choose a token you control\. if you do, each other token you control becomes a copy of that token",
     _say(_token("2/1 blue Phyrexian Myr artifact creature token"), _less("the other tokens may become copies"))),
    (r"create a tarmogoyf token", _say(MakeToken("token|Tarmogoyf|0/1|G|Lhurgoyf|creature|"), _less("it grows with the graveyards"))),
    (r"draw a card\. each player may put a land card from their hand onto the battlefield, then each opponent who didn't draws a card",
     _say(Draw(), May((PutFromHand(of(LAND)),)), _less("what the others do"))),
    (r"goad that creature", _say(_less("goad"))),
    (r"\{this\} can't be blocked this turn", _say(_less("for combat"))),
    (r"\{this\} gains indestructible until end of turn\. tap it", _say(Boost(0, 0, keywords=("indestructible",)), Tap(Filter(name=SELF)))),
    (r"attach up to one target equipment you control to \{this\}", _say(Gather(Filter(subtypes=("Equipment",), whose=YOU)))),
    (r"put an aura or equipment card from your hand or graveyard onto the battlefield attached to \{this\}", _say(Bring(Filter(subtypes=("Aura", "Equipment"))))),
    (r"each opponent sacrifices a permanent of their choice\. transform \{this\}",
     _say(MakeSacrifice(Filter(), who=OPPONENTS), _less("the other side"))),
    (r"until your next turn, \{this\} becomes a copy of target creature with a counter on it, except it's 7/5 and it has this ability", lambda m: _shape()),
    (r"for each opponent, create a 1/1 white human creature token that's tapped and attacking that player or a planeswalker they control",
     _say(_token("1/1 white Human creature token", Count(zone="players", whose=OPPONENT), tapped=True), _less("they attack at once"))),
    (r"draw that many cards, then you may put a permanent card from your hand onto the battlefield",
     _say(Draw(), May((PutFromHand(_NEW_PERMANENT),)), _less("one more card for each further attacker"))),
    (r"target attacking creature connives x, where x is the number of attacking creatures", _say(Draw(), Discard(), _less("more for more attackers, and counters"))),
    (r"target attacking creature can't be blocked this turn\. it connives\. then choose another attacking creature with lesser power\. that creature gains double strike until end of turn",
     _say(Draw(), Discard(), _less("for combat, and a counter"))),
    (r"that player draws an additional card", _say(Draw(), _less("the other players draw too"))),
)


def _either_way_may(m: re.Match[str]) -> E:
    return (May((PutFromHand(of(LAND)),), otherwise=(Draw(),)),)


def _angels(m: re.Match[str]) -> E:
    what = of(CREATURE, subtypes=("Angel", "Demon", "Dragon"))
    return (May((PutFromHand(what, tapped=True),)), _less("it attacks at once"))


def _gain_toughness() -> E:
    from .vocabulary import GainLife
    return (GainLife(Value("toughness", of=IT)),)


def _shape() -> E:
    from .vocabulary import BecomeCopy
    return (BecomeCopy(of(CREATURE, counter="+1/+1"), but=But(pt="7/5")), _less("other counters, and it stays until our next turn"))


# ---- occasions ---------------------------------------------------------------------------------------------------
def _attackers(kind: str) -> Found:
    what = things(kind)
    return None if what is None or what.either else [(ATTACKS, replace(what, whose=YOU), YOU)]


def _strikers(m: re.Match[str]) -> Found:
    what = things(m[1])
    if what is None or what.either or what.whose != YOU:
        return None
    return [(HITS_PLAYER, replace(what, counter="+1/+1") if m[2] else what, YOU)]


TRIGGERS: tuple[tuple[str, Callable[[re.Match[str]], Found]], ...] = (
    (r"whenever you attack", lambda m: [(ATTACKS, of(CREATURE, whose=YOU), YOU)]),
    (r"whenever you attack with one or more (.+)", lambda m: _attackers(m[1])),
    (r"whenever one or more (.+? you control)( with counters on them)? deals? combat damage to a player", _strikers),
    (r"whenever \{this\} attacks? (?:an opponent)?", lambda m: [(ATTACKS, SELF, YOU)]),
    (r"whenever \{this\} attack", lambda m: [(ATTACKS, SELF, YOU)]),
    (r"whenever \{this\} enters or deals combat damage to a player", lambda m: [(ENTERS, SELF, YOU), (HITS_PLAYER, SELF, YOU)]),
    (r"whenever this creature enters or transforms into \{this\}", lambda m: [(ENTERS, SELF, YOU)]),
)


def tail_of(head: str, when: list[tuple[str, Filter | str, str]], tail: str) -> str:
    """What follows an occasion, said in words that are read."""
    tail = re.sub(r"^if \{this\} is in the command zone or on the battlefield, ", "", tail)                # from the command zone nothing is watched
    if all(w == HITS_PLAYER and what == SELF for w, what, _ in when):
        tail = re.sub(r"^create that many (.+? tokens?)\.?$", r"create x \1, where x is {this}'s power", tail)
    if all(w == ENTERS and what == SELF for w, what, _ in when):
        tail = re.sub(r"^(attach up to one target Equipment you control) to it\b", r"\1 to {this}", tail)
    return tail


_ASKED = {"you cast it": "cast", "you gained life this turn": "gained life", "your team gained life this turn": "gained life",
          "an opponent discarded a card this turn": "opponent discarded", "a player lost 4 or more life this turn": "player lost much life",
          "you've cast a noncreature spell this turn": "cast noncreature"}


def asked_if(text: str, ability: bool = False) -> Condition | None:
    """What an occasion or an ability asks besides. What the position does not record (life gained this turn) never holds, so that the
    model does less than the card; only for an occasion or a colon, never for "if ..., instead"."""
    text = text.lower().strip(" .,")
    if text == "you've cast three or more spells this turn":
        return AtLeast(Count(zone="cast this turn"), 3)
    return None if ability or text not in _ASKED else Was(_ASKED[text])


# ---- before the colon --------------------------------------------------------------------------------------------
def station(cost: str) -> tuple[str, Condition | None]:
    """A Spacecraft's ability that is there from so many charge counters."""
    m = re.match(r"STATION (\d+)\+ (?=\{)", cost)
    return (cost, None) if m is None else (cost[m.end():], AtLeast(Counters("charge"), int(m[1])))


def ability_text(text: str) -> str:
    """Among modes, damage to one player or planeswalker is life one opponent loses: never all of them."""
    return re.sub(r"\{this\} deals (\d+) damage to target player or planeswalker", r"target opponent loses \1 life", text) if text.startswith("Choose ") else text


__all__ = ["CHIEFS", "TRIGGERS", "ability_text", "asked_if", "station", "tail_of"]
