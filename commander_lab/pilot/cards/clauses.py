"""The effects of the engine's rules text as our words: sentences put together from few patterns, each read whole or not at all."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import replace
from . import nouns
from .nouns import NUMBER, how_many, number, things
from .vocabulary import (AddMana, Boost, Bounce, But, CastFromGraveyard, Choose, Counter, Damage, Destroy, Dig, Discard, DiscardCost, Draw, Effect, ExileObject, ExileTopToPlay,
                         ExtraTurn, Filter, GainControl, GainLife, Grant, LoseGame, LoseLife, MakeSacrifice, MakeToken, May, Mill, MoreLandDrops, NewHands,
                         NextUpkeep, NewTargets, PutCounters, PutFromHand, Return, Sacrifice, Scry, Search, Tap, THAT_MUCH, Unsaid, Untap, Value)
from .words import ANY, Amount, BASIC, BATTLEFIELD, CREATURE, Count, Devotion, EACH, FOREVER, GRAVEYARD, HAND, IT, LAND, OPPONENT, OPPONENTS, SELF, TOP, TURN, YOU, of

E = tuple[Effect, ...]
COUNT = f"({NUMBER})"
_OBJECT = r"([\w' /+,-]+?)"


def count_of(word: str) -> Amount:
    n = number(word)
    return 1 if n is None else n


def _aim(text: str) -> Filter | str | None:
    """What is hurt or helped: a target, or this permanent, or what the trigger speaks of."""
    text = text.strip()
    if text in ("{this}", "it", "this creature"):
        return SELF if text != "it" else IT
    if text in ("that creature", "that permanent", "that card"):
        return IT
    if m := re.fullmatch(r"(?:up to one )?(?:another |other )?target (.+)", text):
        what = things(m[1])
        return replace(what, other=True) if what is not None and re.search(r"\b(an)?other target\b", text) else what
    return None


def _several(text: str) -> tuple[Filter, Amount, bool] | None:
    """``target creature``, ``up to two target artifacts``, ``two target lands``: what, how many, whether fewer will do."""
    m = re.fullmatch(rf"(?:(up to )?({NUMBER}) )?((?:an)?other )?target (.+)", text.strip())
    if m is None or (what := things(m[4])) is None:
        return None
    return replace(what, other=bool(m[3])) if m[3] else what, count_of(m[2] or "one"), bool(m[1])


def _all(text: str) -> Filter | None:
    m = re.fullmatch(r"(?:all|each) (.+)", text.strip())
    return things(m[1]) if m else None


# ---- one clause --------------------------------------------------------------------------------------------------
def _draw(m: re.Match[str]) -> E | None:
    each = m[1] or "you"
    who = {"you": YOU, "each player": EACH, "each opponent": OPPONENTS, "target opponent": OPPONENT}.get(each)
    return (Draw(count_of(m[2]), who=who),) if who else None


def _draw_for(m: re.Match[str]) -> E | None:
    n = how_many(m[1])
    return None if n is None else (Draw(n),)


def _life(m: re.Match[str]) -> E | None:
    who = {None: YOU, "you": YOU, "each opponent": OPPONENTS, "target opponent": OPPONENT, "that player": OPPONENT, "each player": EACH, "defending player": OPPONENT, "target player": OPPONENT}.get(m[1])
    n = count_of(m[3])
    if who is None:
        return None
    return (GainLife(n, who=who),) if m[2].startswith("gain") else (LoseLife(n, who=who),)


def _hurt(m: re.Match[str]) -> E | None:
    n, to = count_of(m[1]), m[2]
    if to in ("any target", "any other target"):
        return (Damage(n),)
    if to in ("each opponent", "you"):
        return (Damage(n, to=YOU if to == "you" else "each opponent"),)
    if to in ("target opponent", "target player", "that player", "target player or planeswalker", "target opponent or planeswalker", "defending player"):
        return (Damage(n, to="each opponent"), Unsaid("only one of them", trifle=True))
    what = _aim(to)
    return None if what is None or isinstance(what, str) else (Damage(n, to=what),)


def _destroy(m: re.Match[str]) -> E | None:
    if (every := _all(m[2])) is not None:
        return (Destroy(every, each=True),) if m[1] == "destroy" else (ExileObject(every, each=True),)
    if (some := _several(m[2])) is None:
        return None
    what, n, less = some
    return (Destroy(what, n),) if m[1] == "destroy" else (ExileObject(what, n, up_to=less),)


def _bounce(m: re.Match[str]) -> E | None:
    if m[1] == "{this}":
        return (Bounce(Filter(name=SELF)),)
    if (every := _all(m[1])) is not None:
        return (Bounce(every, each=True),)
    if (some := _several(m[1])) is not None:
        return (Bounce(some[0], some[1], up_to=some[2]),)
    own = re.fullmatch(rf"({NUMBER}) (.+ you control)", m[1])
    what = things(own[2]) if own else None
    return (Bounce(what, count_of(own[1])),) if own and what is not None else None                    # chosen, not aimed at: as good as


def _back(m: re.Match[str]) -> E | None:
    some = _several(m[1]) or ((what, count_of(own[1]), False) if (own := re.fullmatch(rf"({NUMBER}) (.+)", m[1])) and (what := things(own[2])) is not None else None)
    if some is None:
        return None
    to = {"your hand": HAND, "the battlefield": BATTLEFIELD, "the battlefield under your control": BATTLEFIELD, "the battlefield tapped": BATTLEFIELD, "the top of your library": TOP}[m[2]]
    return (Return(some[0], to=to, count=some[1], but=But(tapped="tapped" in m[2])),)


def _token(m: re.Match[str]) -> E | None:
    name = nouns.token(m[2])
    if name is None:
        return None
    count: Amount | None = how_many(m[3]) if m[3] else count_of(m[1])
    return None if count is None else (MakeToken(name, count, but=But(tapped=m[2].startswith("tapped"))),)


def _copy_token(m: re.Match[str]) -> E | None:
    to = m[1]
    if to in ("it", "that creature", "that token", "that card"):
        return (MakeToken(copy_of=IT),)
    what = _aim(to)
    return (MakeToken(copy_of=what),) if what is not None and what not in (SELF,) else None


def _counters(m: re.Match[str]) -> E | None:
    on = _aim(m[3])
    if on is not None:
        return (PutCounters(m[2], count_of(m[1]), on=on),)
    every = re.fullmatch(r"each (.+)", m[3])
    what = things(every[1]) if every else None
    return (Boost(count_of(m[1]), count_of(m[1]), what=what), Unsaid("counters, that stay", trifle=True)) if what is not None and m[2] == "+1/+1" else None


def _boost(m: re.Match[str]) -> E | None:
    who, power, tough, able = m[1], m[2], m[3], m[4]
    words = abilities_in(able) if able else ()
    if words is None:
        return None
    p, t = (0, 0) if power is None else (_signed(power), _signed(tough))
    if p is None or t is None:
        return None
    if who in ("{this}", "it", "that creature"):
        return (Boost(p, t, what=SELF if who == "{this}" else IT, keywords=words),)
    if (one := _aim(who)) is not None and not isinstance(one, str):
        return (Boost(p, t, what=one, keywords=words, target=True),)
    what = things(who)
    return (Boost(p, t, what=what, keywords=words),) if what is not None else None


def _signed(text: str) -> Amount | None:
    return None if text[1:].lower() == "x" and text[0] == "-" else "X" if text[1:].lower() == "x" else int(text)


ABLE = {"flying", "haste", "vigilance", "trample", "menace", "deathtouch", "lifelink", "reach", "indestructible", "hexproof", "first strike", "double strike", "shroud", "defender"}


def abilities_in(text: str) -> tuple[str, ...] | None:
    words = [w for w in re.split(r", and | and |, ", text.strip()) if w]
    return tuple(w.replace(" ", "_") for w in words) if words and set(words) <= ABLE else None


def _search(m: re.Match[str]) -> E | None:
    what = things(m[2])
    if what is None:
        return None
    rest = m[3]
    to = HAND if "into your hand" in rest else BATTLEFIELD if "onto the battlefield" in rest else GRAVEYARD if "into your graveyard" in rest else TOP if "on top" in rest else ""
    if not to or re.search(r"\b(?:if|and the other|unless|attach|counter|equal|where|with|then put|one of)\b", rest):
        return None
    return (Search(what, to=to, count=count_of(m[1]), tapped="tapped" in rest),)


def _dig(m: re.Match[str]) -> E | None:
    look, may, take, rest = count_of(m[1]), m[2], m[3], m[4]
    if re.fullmatch(r"one of (?:them|those cards)", take):
        what, n = ANY, 1
    elif k := re.fullmatch(rf"({NUMBER}) of (?:them|those cards)", take):
        what, n = ANY, count_of(k[1])
    elif k := re.fullmatch(rf"(?:up to )?({NUMBER}) (.+?)(?: from among them)?", take):
        what, n = things(k[2]), count_of(k[1])
    else:
        return None
    del may
    end = GRAVEYARD if "graveyard" in rest else "bottom"
    to = BATTLEFIELD if "onto the battlefield" in rest else HAND
    return None if what is None else (Dig(look, what, to=to, take=n, rest=end, tapped="battlefield tapped" in rest),)


def _give_up(m: re.Match[str]) -> E | None:
    who = {None: YOU, "you": YOU, "each opponent": OPPONENTS, "each player": EACH, "target opponent": OPPONENT, "target player": OPPONENT, "that player": OPPONENT, "defending player": OPPONENT}.get(m[1])
    what = Filter(name=SELF) if m[3] == "{this}" else things(m[3].removesuffix(" of their choice"))
    return None if who is None or what is None else (MakeSacrifice(replace(what, whose="anyone") if what.whose == YOU else what, who=who, count=count_of(m[2] or "one")),)


def _discard(m: re.Match[str]) -> E | None:
    who = {None: YOU, "you": YOU, "each opponent": OPPONENTS, "each player": EACH, "target opponent": OPPONENT, "target player": OPPONENT, "that player": OPPONENT}.get(m[1])
    return None if who is None else (Discard(count_of(m[2]), who=who, random=bool(m[3])),)


def _untap(m: re.Match[str]) -> E | None:
    do = Untap if m[1] == "untap" else Tap
    if m[2] == "{this}":
        return (do(Filter(name=SELF)),)
    if (every := _all(m[2])) is not None:
        return (do(every, each=True),)
    some = _several(m[2]) or ((what, count_of(k[1]), True) if (k := re.fullmatch(rf"up to ({NUMBER}) (.+)", m[2])) and (what := things(k[2])) is not None else None)
    return None if some is None else (do(some[0], some[1]),)


def _seize(m: re.Match[str]) -> E | None:
    what = _aim(m[1])
    return None if what is None or isinstance(what, str) else (GainControl(what, lasts=TURN if m[2] else FOREVER),)


def _counter(m: re.Match[str]) -> E | None:
    what = things(m[1]) if m[1] else ANY
    return None if what is None else (Counter(what, unless=m[2] or ""),)


def _from_hand(m: re.Match[str]) -> E | None:
    what = things(m[2])
    return None if what is None else (PutFromHand(what, count=count_of(m[1])),)


def _draw_by_size(m: re.Match[str]) -> E | None:
    what = things(m[2])
    return None if what is None else (Draw(Value(m[1], of=what)),)


def _divided(m: re.Match[str]) -> E | None:
    what = things(m[2])
    return None if what is None else (Damage(count_of(m[1]), to=what), Unsaid("divided", trifle=True))


def _short_copy(m: re.Match[str]) -> E | None:
    what = _aim(m[1])
    return None if what is None or what == SELF else (MakeToken(copy_of=what, but=But(keywords=("haste",), until="end step")),)


def _on_top(m: re.Match[str]) -> E | None:
    some = _several(m[1])
    return None if some is None else (Bounce(some[0], some[1], to=TOP, up_to=some[2]),)


def _nothing(text: str) -> Callable[[re.Match[str]], E]:
    return lambda m: (Unsaid(text, trifle=True),)


def _amount(text: str) -> Amount | None:
    """``the number of Elves on the battlefield``, ``Goblins you control``, ``{this}'s power``, ``your devotion to green``."""
    text = text.lower().strip(" .").removeprefix("the number of ")
    if m := re.fullmatch(r"your devotion to (white|blue|black|red|green)", text):
        return Devotion({"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}[m[1]])
    if text == "the greatest power among creatures you control":
        return Value("power", of=of(CREATURE, whose=YOU))
    if text.endswith(" on the battlefield"):
        what = things(text.removesuffix(" on the battlefield"))
        return None if what is None or what.whose != "anyone" or what.other else Count(what, whose=EACH)
    n = how_many(text)
    return None if n is None or isinstance(n, Count) and n.what.other else n


def _mana_each(m: re.Match[str]) -> E | None:
    n = _amount(m[2])
    return None if n is None else (AddMana("".join(re.findall(r"[WUBRGC]", m[1])), times=n),)


def _mana_x(m: re.Match[str]) -> E | None:
    n = _amount(m[2])
    return None if n is None else (AddMana(any=n, split=m[1] is None),)


def _tokens_x(m: re.Match[str]) -> E | None:
    name, n = nouns.token(m[1]), _amount(m[2])
    return None if name is None or n is None else (MakeToken(name, n, but=But(tapped=m[1].startswith("tapped"))),)


def _copy_spell(m: re.Match[str]) -> E:
    types = tuple(t.capitalize() for t in m[1].split(" or "))
    return (NewTargets(of(*types, whose=YOU) if m[2] else of(*types), copy=True),)


def _blink(m: re.Match[str]) -> E | None:
    if m[1] == "{this}":
        return (ExileObject(Filter(name=SELF), returns="at once"),)
    some = _several(m[1])
    return None if some is None else (ExileObject(some[0], some[1], up_to=some[2], returns="at once"),)


def _return_all(m: re.Match[str]) -> E | None:
    what = things(m[1])
    return None if what is None else (Return(what, to=BATTLEFIELD if "battlefield" in m[2] else HAND, but=But(tapped="tapped" in m[2]), each=True),)


def _lesser(m: re.Match[str]) -> E | None:
    what = things(m[1])
    return None if what is None else (Return(replace(what, max_value=Value("mana value", of=IT, plus=-1))),)


def _bring_back(m: re.Match[str]) -> E:
    """This card from our graveyard, or what has just died."""
    what = Filter(name=SELF if m[1] in ("{this}", "this card") else IT)
    return (Return(what, to=BATTLEFIELD if "battlefield" in m[2] else HAND, but=But(tapped="tapped" in m[2])),)


def _another(m: re.Match[str]) -> E | None:
    what = things(m[1])
    return None if what is None else (Bounce(replace(what, other=True)),)


_WHO = r"(?:(you|each opponent|each player|target opponent|target player|that player|defending player) )?"
_CLAUSES: tuple[tuple[re.Pattern[str], Callable[[re.Match[str]], E | None]], ...] = tuple((re.compile(p), f) for p, f in (
    (r"add (\{[wubrgcWUBRGC]\}) for each (.+)", _mana_each),
    (r"add an amount of (\{[wubrgcWUBRGC]\}) equal to (.+)", _mana_each),
    (r"add x mana (?:(of any one color)|in any combination of colors), where x is (.+)", _mana_x),
    (r"create [xX] (.+? tokens?(?: with [a-z, ]+?)?), [wW]here [xX] is (.+)", _tokens_x),
    (r"copy target (instant or sorcery|instant|sorcery) spell( you control)?(?:\. you may choose new targets for the copy)?", _copy_spell),
    (r"exile (.+?), then return (?:it|that card|those cards|them|that permanent) to the battlefield under (?:its owner's|their owner's|their owners'|your) control", _blink),
    (r"return all (.+?) from your graveyard to (your hand|the battlefield tapped|the battlefield)", _return_all),
    (r"return to your hand target (.+?) in your graveyard with lesser mana value", _lesser),
    (r"return (\{this\}|this card) from your graveyard to (your hand|the battlefield tapped|the battlefield)", _bring_back),
    (r"return (it|that card) to (the battlefield tapped|the battlefield|its owner's hand|your hand)(?: under (?:its owner's|your) control)?", _bring_back),
    (r"return another (.+? you control) to its owner's hand", _another),
    (r"(?i)create an? (food|treasure|clue) token or an? (food|treasure|clue) token", lambda m: (Choose(((MakeToken(m[1].capitalize()),), (MakeToken(m[2].capitalize()),))),)),
    (r"(you may return .+?)\. if you do, (?:\{this\}|it) gains indestructible until end of turn", lambda m: _keeping(m)),
    (r"look at the top (?:three|two|x) cards of your library, then put them back in any order", _nothing("the order of what lies on top")),
    (r"look at (?:the top card of target player's library|a card at random in target player's hand)\. (?:you )?draw a card at the beginning of the next turn's upkeep",
     lambda m: (NextUpkeep((Draw(),)),)),
    (r"after this (?:main )?phase, there is an additional combat phase(?: followed by an additional main phase)?", _nothing("a further combat")),
    (r"(?:you may )?tap or untap (?:enchanted|equipped) creature", lambda m: (Untap(Filter(name="attached")),)),
    (r"choose target (artifact card|creature card|instant or sorcery card) in your graveyard\. you may cast (?:that card|it) this turn",
     lambda m: None if things(m[1]) is None else (Grant(CastFromGraveyard(things(m[1]), per_turn=1), "target"),)),
    (r"target (?:player|opponent) mills half their library, rounded (up|down)", lambda m: (Mill(0, half=m[1]),)),
    (r"(?:\{this\}|it) deals damage equal to that creature's power to any target", lambda m: (Damage(Value("power", of=IT)),)),
    (r"put \{this\} on top of its owner's library", lambda m: (Bounce(Filter(name=SELF), to=TOP),)),
    (r"untap (?:it|that land|that creature|that artifact|that permanent)", lambda m: (Untap(Filter(name=IT)),)),
    (r"(untap|tap) (?:enchanted|equipped) (?:creature|land|permanent|artifact)", lambda m: ((Untap if m[1] == "untap" else Tap)(Filter(name="attached")),)),
    (r"tap or untap (target .+)", lambda m: _tap_or_untap(m)),
    (r"(?:target player|each opponent|target opponent) mills cards equal to the sacrificed creature's power", lambda m: (Mill(Value("power", of="sacrificed")),)),
    (r"you gain life equal to the sacrificed creature's power", lambda m: (GainLife(Value("power", of="sacrificed")),)),
    (r"(?:\{this\}|it) deals damage equal to its power to any target", lambda m: (Damage(Value("power")),)),
    (rf"{_WHO}(gains?|loses?) that much life", lambda m: _life_much(m)),
    (r"(?i)create a token that's a copy of (.+?)(?:, except it has haste\.|\. that token gains haste\.) (?:sacrifice|exile) (?:it|that token) at (?:the beginning of )?(?:the )?next end step", _short_copy),
    (rf"(?:(you|each player|each opponent|target opponent) )?draws? {COUNT} (?:additional )?cards?", _draw),
    (r"(?:you )?draw a card for each (.+)", _draw_for),
    (r"(?:you )?draw cards equal to the number of (.+)", _draw_for),
    (rf"{_WHO}(gains?|loses?) {COUNT} life", _life),
    (rf"(?:\{{this\}}|it) deals {COUNT} damage to (.+)", _hurt),
    (r"(destroy|exile) (.+)", _destroy),
    (r"return (.+) to (?:its owner's|their owners'|their owner's|your) hands?", _bounce),
    (r"return (.+) from your graveyard to (your hand|the battlefield under your control|the battlefield tapped|the battlefield)", _back),
    (r"put (.+) from your graveyard (?:onto|on) (the battlefield under your control|the battlefield tapped|the battlefield|the top of your library)", _back),
    (rf"create {COUNT} (.+? tokens?(?: with (?:[a-z, ]+?|\"[^\"]+\"|'[^']+'))?)(?: for each (.+))?", _token),
    (r"create a token that's a copy of (.+)", _copy_token),
    (rf"put {COUNT} ([+-]\d/[+-]\d|\w+) counters? on (.+)", _counters),
    (r"(.+?) gets? ([+-](?:\d+|x))/([+-](?:\d+|x))(?: and gains? (.+?))? until end of turn", _boost),
    (r"(.+?) gains?()() (.+?) until end of turn", lambda m: _boost_words(m)),
    (rf"search your library for (?:up to )?{COUNT} (.+?),? (?:and )?((?:reveal|put|exile) .+)", _search),
    (rf"look at the top {COUNT} cards of your library(?:, then|\.) (you may )?(?:reveal |put )(.+?)(?: into your hand| and put (?:it|them) into your hand|(?= onto the battlefield))(.*)", _dig),
    (rf"{_WHO}sacrifices? (?:{COUNT} )?(.+)", _give_up),
    (rf"{_WHO}discards? {COUNT} cards?( at random)?", _discard),
    (r"(untap|tap) (.+)", _untap),
    (r"gain control of (.+?)( until end of turn)?", _seize),
    (r"counter target (?:(.+) )?spell(?: unless its controller pays ((?:\{\w\})+))?", _counter),
    (rf"put {COUNT} (.+?) from your hand onto the battlefield", _from_hand),
    (rf"(?:scry|surveil) {COUNT}", lambda m: (Scry(count_of(m[1])),)),
    (rf"(?:you )?mill {COUNT} cards?", lambda m: (Mill(count_of(m[1]), who=YOU),)),
    (rf"(?:each player|each opponent|target player|target opponent|that player) mills {COUNT} cards?", lambda m: (Mill(count_of(m[1])),)),
    (r"take an extra turn after this one", lambda m: (ExtraTurn(),)),
    (rf"exile the top (?:{COUNT} )?cards? of your library\. (?:until (?:the )?end of (?:your next )?turn, )?you may play (?:it|them|that card|those cards|cards exiled this way)(?: this turn| until (?:the )?end of (?:your next )?turn)?",
     lambda m: (ExileTopToPlay(count_of(m[1] or "one")),)),
    (r"each player discards (?:their|his or her) hand, then draws (\w+) cards", lambda m: (NewHands(count_of(m[1])),)),
    (r"(?:put|return) (?:it|that card|\{this\}) (?:onto|to) the battlefield tapped", lambda m: None),
    (rf"\{{this\}} deals {COUNT} damage to each creature(?: and each player)?", lambda m: (Boost(0, Value("X", times=-1) if m[1] == "x" else -int(count_of(m[1])), what=of(CREATURE)), Unsaid("damage", trifle=True))),   # type: ignore[arg-type]
    (r"all creatures get (-\d+)/(-\d+) until end of turn", lambda m: (Boost(int(m[1]), int(m[2]), what=of(CREATURE)),)),
    (r"add ((?:\{[WUBRGC]\})+)", lambda m: (AddMana("".join(re.findall(r"[WUBRGC]", m[1]))),)),
    (rf"add {COUNT} mana of any (?:one )?color", lambda m: (AddMana(any=count_of(m[1])),)),
    (rf"add {COUNT} mana in any combination of (?:colors|\\{{\\w\\}}.*)", lambda m: (AddMana(any=count_of(m[1]), split=True),)),
    # what an opponent gets for it, what only helps, and what cannot be said here
    (r"(?:its|that creature's|that permanent's|that land's|that spell's) (?:controller|owner) (?:may |creates|gains|manifests|reveals|draws|loses).+", _nothing("its controller's share")),
    (r"exile (?:target player's graveyard|all graveyards|all cards from target player's graveyard|target opponent's graveyard)|proliferate|populate", _nothing("not weighed")),
    (r"target creature can't block this turn|target creature (?:you control )?can't be blocked this turn|a creature destroyed this way can't be regenerated|you gain life equal to the life lost this way", _nothing("not weighed")),
    (r"if this (?:spell|creature|permanent) was (?:kicked|overloaded|bargained).*", _nothing("only for its further price")),
    (r"you may play an additional land this turn", lambda m: (Grant(MoreLandDrops(1)),)),
    (rf"target player draws {COUNT} cards?(?: and loses (\\d+) life)?", lambda m: (Draw(count_of(m[1])), *((LoseLife(int(m[2])),) if m[2] else ()))),
    (r"target player takes an extra turn after this one", lambda m: (ExtraTurn(),)),
    (r"take an extra turn after this one\. at the beginning of that turn's end step, you lose the game", lambda m: (ExtraTurn(lose_after=True),)),
    (r"at the beginning of your next upkeep, pay ((?:\{\w\})+)\. if you don't, you lose the game", lambda m: (NextUpkeep((LoseGame(unless_paid=m[1]),)),)),
    (rf"each player shuffles (?:their|his or her) hand and graveyard into (?:their|his or her) library, then draws (\\w+) cards", lambda m: (NewHands(count_of(m[1]), shuffle=True),)),
    (rf"search your library for up to two basic land cards, reveal those cards, put one onto the battlefield tapped and the other into your hand, then shuffle",
     lambda m: (Search(of(LAND, supers=(BASIC,)), to=BATTLEFIELD, tapped=True), Search(of(LAND, supers=(BASIC,))))),
    (rf"\\{{this\\}} deals {COUNT} damage divided as you choose among (?:any number of|up to \\w+|one or two|one, two, or three) targets?", lambda m: (Damage(count_of(m[1])), Unsaid("divided", trifle=True))),
    (rf"\\{{this\\}} deals {COUNT} damage divided as you choose among (?:any number of|up to \\w+|one or two|one, two, or three) (?:target )(.+)", _divided),
    (r"create a token that's a copy of (.+?), except it has haste and .+(?:sacrifice|exile) .+", _short_copy),
    (r"draw cards equal to the greatest (power|mana value) among (.+)", _draw_by_size),
    (r"put (.+) on (?:the )?top of (?:its owner's|their owners') library", _on_top),
    (r"shuffle", _nothing("shuffle")),
    (r"the ring tempts you|you become the monarch|you take the initiative|venture into the dungeon|investigate|proliferate|goad .+|choose a background|you get an emblem .+",
     lambda m: (MakeToken("Clue"),) if m[0] == "investigate" else None),
    (r"it can't be regenerated|(?:they|that creature|it) can't be regenerated|untap it|reveal (?:it|them|that card)", _nothing("no matter")),
    (r"you have no maximum hand size for the rest of the game", _nothing("hand size")),
    (r"exile \{this\}", _nothing("exiled afterwards")),
))


def _boost_words(m: re.Match[str]) -> E | None:
    words = abilities_in(m[4])
    who = m[1]
    if words is None:
        return None
    if who in ("{this}", "it", "that creature"):
        return (Boost(0, 0, what=SELF if who == "{this}" else IT, keywords=words),)
    one = _aim(who)
    if one is not None and not isinstance(one, str):
        return (Boost(0, 0, what=one, keywords=words, target=True),)
    what = things(who)
    return (Boost(0, 0, what=what, keywords=words),) if what is not None else None


def _keeping(m: re.Match[str]) -> E | None:
    """What keeps it from being destroyed hangs on the return; that part has no weight."""
    inner = effects(m[1])
    return None if inner is None else (*inner, Unsaid("indestructible for the turn", trifle=True))


def _tap_or_untap(m: re.Match[str]) -> E | None:
    """We may choose to untap."""
    some = _several(m[1])
    return None if some is None else (Untap(some[0], some[1]),)


def _life_much(m: re.Match[str]) -> E | None:
    who = {None: YOU, "you": YOU, "each opponent": OPPONENTS, "target opponent": OPPONENT, "target player": OPPONENT}.get(m[1], "")
    n = Value(THAT_MUCH, of=IT)
    if not who:
        return None
    return (GainLife(n, who=who),) if m[2].startswith("gain") else (LoseLife(n, who=who),)


def _clause(text: str) -> E | None:
    text = re.sub(r"(tokens?)\. (?:It has|They have) (?=[\"'])", r"\1 with ", text.strip(" .,"))             # what the token can do, said after it
    low = lower(text)
    for pattern, build in _CLAUSES:
        if (m := pattern.fullmatch(low if "token" not in low else text[:1].lower() + text[1:])) and (found := build(m)) is not None:
            return found
    return None


def lower(text: str) -> str:
    """Small letters, but not in mana symbols."""
    return re.sub(r"\{([^}]+)\}", lambda m: "{" + (m[1] if m[1] == "this" else m[1].upper()) + "}", text.lower())


def effects(text: str) -> E | None:
    """All of a text of effects, or None."""
    text = text.strip(" .")
    if not text:
        return None
    if (one := _clause(text)) is not None:
        return one
    if m := re.fullmatch(r"[Yy]ou may pay ((?:\{[^}]+\})+)\. (?:If|When) you do, (.+)", text):
        if "{X}" in m[1]:
            return None
        inner = effects(m[2])
        return None if inner is None else (May(inner, cost=m[1]),)
    if m := re.fullmatch(r"[Yy]ou may (sacrifice|discard) (an?|another|two) (.+?)\. (?:If|When) you do, (.+)", text):
        inner, what = effects(m[4]), ANY if m[3] == "card" else things(m[3])
        if inner is None or what is None:
            return None
        what = replace(what, other=m[2] == "another", whose="anyone")
        n = 2 if m[2] == "two" else 1
        return (May(inner, giving=(Sacrifice(what, n) if m[1] == "sacrifice" else DiscardCost(what, n),)),)
    if m := re.fullmatch(r"[Yy]ou may (.+)", text):
        inner = effects(m[1])
        return None if inner is None else (May(inner),)
    for sign in (r"\. (?:Then )?", r", then ", r" and (?=\w+ )", r", and ", r", (?=\w+ )"):
        for cut in re.finditer(sign, text):
            head = _clause(text[:cut.start()])
            tail = effects(text[cut.end():]) if head is not None else None
            if head is not None and tail is not None:
                return (*head, *tail)
    return None


# ---- a whole line ------------------------------------------------------------------------------------------------


__all__ = ["COUNT", "abilities_in", "count_of", "effects", "lower"]
