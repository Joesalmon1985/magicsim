"""Further sentences of effects, each read whole or not at all; ``clauses`` tries them after its own."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import replace

from . import nouns
from .nouns import number, things
from .words_more import MANA_SPENT
from .vocabulary import Amass, Grant, DIES, THAT_MUCH, Mill, RevealUntil, Trigger, Value, GainLife, GiveItself, Search, Damage, But, DiscardCost, Attach, May, WinGame, Boost, Discard, Draw, Effect, ExileObject, MakeSacrifice, MakeToken, PutCounters, Return, ShuffleItself, Untap, Unsaid
from .words import ANY, BATTLEFIELD, BOTTOM, CREATURE, Count, Filter, GRAVEYARD, IT, OPPONENT, PERMANENT_TYPES, SELF, YOU, of

E = tuple[Effect, ...]


def _from_grave(m: re.Match[str]) -> E | None:
    """A card in a graveyard: whose graveyard says whose card."""
    what = things(m[2])
    if what is None or what.whose != "anyone":
        return None
    whose = {"your": YOU, "an opponent's": OPPONENT}.get(m[3], "anyone")
    return (ExileObject(replace(what, whose=whose), zone=GRAVEYARD, up_to=bool(m[1])),)


def _protected(m: re.Match[str]) -> E | None:
    """Keywords and protection from colours: the protection has no word here, the keywords do."""
    from .clauses import effects
    inner = effects(f"{m[1]} {m[2]} until end of turn")
    return None if inner is None else (*inner, Unsaid("protection from colours besides", trifle=True))


def _while_turn(m: re.Match[str]) -> E | None:
    """"Until end of turn, ... gain trample": the same said the other way round."""
    from .clauses import effects
    inner = effects(f"{m[1]} until end of turn")
    return inner if inner is not None and all(isinstance(e, Boost) for e in inner) else None


def _support(m: re.Match[str]) -> E | None:
    what = things("other creature")
    return None if what is None else (PutCounters("+1/+1", 1, on=what), Unsaid("and on further creatures", trifle=True))


def _then_gone(m: re.Match[str]) -> E | None:
    from .clauses import effects
    inner = effects(m[1])
    return None if inner is None else (MakeSacrifice(Filter(name=SELF), who=YOU), *inner)


def _each_other_kind(m: re.Match[str]) -> E | None:
    what = things(m[2])
    return None if what is None else (Boost(0, -int(m[1]), what=what), Unsaid("damage", trifle=True))


def _or_gone(m: re.Match[str]) -> E:
    """Kept by a payment; without it the permanent is sacrificed."""
    gone = (MakeSacrifice(Filter(name=SELF), who=YOU),)
    if m[1].startswith("pay "):
        return (May((), cost=m[1][4:].upper(), otherwise=gone),)
    return (May((), giving=(DiscardCost(ANY, 1),), otherwise=gone),)


def _loot(m: re.Match[str]) -> E:
    return (May((Draw(), Discard())),)


def _attach(m: re.Match[str]) -> E | None:
    what = things(m[1])
    return None if what is None or what.whose != YOU else (Attach(what),)


def _two_tokens(m: re.Match[str]) -> E | None:
    from .clauses import effects
    one, two = effects(f"create {m[1]}"), effects(f"create {m[2]}")
    return None if one is None or two is None or not all(isinstance(e, MakeToken) for e in (*one, *two)) else (*one, *two)


def _attacking(m: re.Match[str]) -> E | None:
    """Tokens that come in attacking: that they strike at once is left out."""
    name = nouns.token(m[2])
    n = number(m[1])
    return None if name is None or not isinstance(n, int) else (MakeToken(name, n, but=But(tapped=True)), Unsaid("they attack at once", trifle=True))


def _may_lose_(m: re.Match[str]) -> E | None:
    from .clauses import effects
    inner = effects(m[1].removeprefix("have ").replace("{this} deal ", "{this} deals ").replace(" lose ", " loses "))
    return None if inner is None else (May(inner),)


def _for_each(m: re.Match[str]) -> E | None:
    """A boost until end of turn as large as a number of things."""
    from .clauses import effects
    one = effects(f"{m[1]} gets +0/+0 until end of turn")
    n = nouns.how_many(m[4])
    if one is None or len(one) != 1 or not isinstance(one[0], Boost) or not isinstance(n, Count):
        return None
    p, t = int(m[2]), int(m[3])
    return (replace(one[0], power=replace(n, times=p) if p else 0, toughness=replace(n, times=t) if t else 0),)


def _two_searches(m: re.Match[str]) -> E | None:
    one, two = things(m[1]), things(m[2])
    return None if one is None or two is None else (Search(one), Search(two))


def _returned_with(m: re.Match[str]) -> E:
    return (Return(Filter(name=IT), to=BATTLEFIELD, but=But(counters=(m[1],))),)


def _revealed(m: re.Match[str]) -> E | None:
    what = things(m[1])
    return None if what is None else (RevealUntil(what, 1),)


def _promised(m: re.Match[str]) -> E:
    """"When target creature dies this turn": promised to it."""
    back = Trigger(DIES, (Return(Filter(name=IT), to=BATTLEFIELD),), what=of(CREATURE, whose=YOU))
    return (Grant(back, "target", by=SELF),)


def _to_bottom(m: re.Match[str]) -> E | None:
    what = things(m[2])
    return None if what is None else (Return(what, to=BOTTOM, up_to=bool(m[1])),)


def _copy_artifact(m: re.Match[str]) -> E:
    kinds = tuple(w.capitalize() for w in m[3].split())
    return (MakeToken(copy_of=IT, but=But(types=("Creature", *kinds), pt=m[2], if_noncreature=True)),)


def _own_power(m: re.Match[str]) -> E:
    n = Value("power", of="sacrificed") if m[2].startswith("the sacrificed") else Value("power")
    if m[1].startswith("draw") or m[1].startswith("you draw"):
        return (Draw(n),)
    return (GainLife(n),)


def _named_token(pt: str, colour: str, kinds: str) -> str | None:
    """A token from words in small letters: its kinds are written large."""
    return nouns.token(f"{pt} {colour} {kinds.title()} creature token")


def _tokens_spent(m: re.Match[str]) -> E | None:
    name = _named_token(m[1], m[2], m[3])
    if name is not None and m[4]:
        kind, _, rest = name.split("|", 2)
        name = "|".join((kind, " ".join(w if w == "of" else w.capitalize() for w in m[4].split()), rest))
    return None if name is None else (MakeToken(name, Value(MANA_SPENT)),)


def _tokens_of_value(m: re.Match[str]) -> E | None:
    name = _named_token(m[1], m[2], m[3])
    return None if name is None else (MakeToken(name, Value("mana value", of=IT), but=But(keywords=("haste",) if m[4] else ())),)


MORE: tuple[tuple[str, Callable[[re.Match[str]], E | None]], ...] = (
    (r"amass orcs (\d+)", lambda m: (Amass("Orc Army", int(m[1])),)),
    (r"you gain life equal to that creature's toughness", lambda m: (GainLife(Value("toughness", of=IT)),)),
    (r"create a token that's a copy of it, except the token isn't legendary", lambda m: (MakeToken(copy_of=IT, but=But(not_legendary=True)),)),
    (r"(?:\{this\}|it) deals x damage to each opponent, where x is the number of colors that spell is", lambda m: (Damage(Value("colours", of=IT), to="each opponent"),)),
    (r"create x (\d+/\d+) (white|blue|black|red|green) ([a-z ]+?) creature tokens(?: named ([a-z ']+?))?, where x is the amount of mana spent to cast it", _tokens_spent),
    (r"create x (\d+/\d+) (white|blue|black|red|green) ([a-z ]+?) creature tokens, where x is the mana value of that spell(\. they gain haste until end of turn)?", _tokens_of_value),
    (r"(?:you may )?exile (up to one )?target ((?:[a-z]+ )?card) from (a|an opponent's|your) graveyard", _from_grave),
    (r"(.+?) (gains? (?:[a-z ]+, )*?[a-z ]+?),? and (?:gains? )?protection from (?:each color|white|blue|black|red|green|all colors) until end of turn", _protected),
    (r"until end of turn, (.+ gains? .+)", _while_turn),
    (r"(?:\{this\}|it) connives", lambda m: (Draw(), Discard(), Unsaid("a counter if that was no land", trifle=True))),
    (r"support (?:[2-9])", _support),
    (r"shuffle \{this\} into its owner's library", lambda m: (ShuffleItself(),)),
    (r"you get (?:\{e\}|\{E\}| )+", lambda m: (Unsaid("energy", trifle=True),)),
    (r"sacrifice \{this\}\. when you do, (.+)", _then_gone),
    (r"(?:\{this\}|it) deals (\d+) damage to each (non-?[a-z]+ creature)", _each_other_kind),
    (r"that creature is an? [a-z]+ in addition to its other (?:creature )?types", lambda m: (Unsaid("a further type", trifle=True),)),
    (r"sacrifice (?:\{this\}|it) unless you (pay (?:\{[0-9wubrgcWUBRGC]\})+|discard a card)", _or_gone),
    (r"you may (\{this\} deals? \d+ damage to .+|have (?:that player|target opponent|each opponent) loses? \d+ life)", lambda m: _may_lose_(m)),
    (r"you may draw a card\. if you do, discard a card", _loot),
    (r"you win the game", lambda m: (WinGame(),)),
    (r"attach \{this\} to target (.+)", _attach),
    (r"create (an? \d+/\d+ .+? tokens?(?: with [a-z, ]+?)?) and (an? \d+/\d+ .+? tokens?(?: with [a-z, ]+)?)", _two_tokens),
    (r"(.+?) gets? \+(\d+)/\+(\d+) until end of turn for each (.+)", _for_each),
    (r"search your library for (an? [a-z ]+? card) and (an? [a-z ]+? card), reveal (?:them|those cards), put them into your hand, then shuffle", _two_searches),
    (r"((?:you )?draw cards|you gain life) equal to (the sacrificed creature's power|\{this\}'s power)", _own_power),
    (r"(?:target opponent|an opponent) gains control of \{this\}", lambda m: (GiveItself(),)),
    (r"proliferate,? then proliferate again|proliferate twice", lambda m: (Unsaid("not weighed", trifle=True),)),
    (r"regenerate \{this\}", lambda m: (Unsaid("regeneration", trifle=True),)),
    (r"attach \{this\} to (?:it|that creature)", lambda m: (Attach(Filter(name=IT)),)),
    (r"return (?:it|that card) to the battlefield(?: under (?:its owner's|your) control)? with an? (flying|\+1/\+1) counter on it", _returned_with),
    (r"(?:you )?draw that many cards", lambda m: (Draw(Value(THAT_MUCH, of=IT)),)),
    (r"if this is the fourth time this ability has resolved this turn, transform \{this\}", lambda m: (Unsaid("the other side after the fourth", trifle=True),)),
    (r"reveal cards from the top of your library until you reveal an? ([a-z ]+? card)\. put (?:that card|it) onto the battlefield and the rest on the bottom of your library in a random order", _revealed),
    (r"when target (creature) is put into your graveyard from the battlefield this turn, return that card to the battlefield", _promised),
    (r"put (up to one )?target ((?:[a-z]+ )?card) from your graveyard on the bottom of your library", _to_bottom),
    (r"exile the top card of your library", lambda m: (Mill(1, who=YOU, exile=True),)),
    (r"any number of target players each mill (\w+) cards", lambda m: None if not isinstance(n := number(m[1]), int) else (Mill(n),)),
    (r"choose target permanent card in your graveyard that was put there from the battlefield this turn\. return it to your hand",
     lambda m: (Return(Filter(types=tuple(sorted(PERMANENT_TYPES)), fell=True)),)),
    (r"create a token that's a copy of (it)\. if the token isn't a creature, it becomes an? (\d+/\d+) ([a-z ]+?) creature in addition to its other types", _copy_artifact),
)


_AFTER = re.compile(r"(?:(?:it|they|that token|those tokens) gains? haste(?: until end of turn)?(?: and attacks? this combat if able)?|"
                    r"(sacrifice|exile) (?:it|them|that token|those tokens) at the beginning of the next end step)")


_THOSE = re.compile(r"(untap those creatures)|those creatures gain (.+?) until end of turn")


def of_those(head: E, sentence: str) -> E | None:
    """A sentence about all the creatures just spoken of."""
    from .clauses import abilities_in
    m = _THOSE.fullmatch(sentence.lower().strip(" ."))
    if m is None or not head:
        return None
    of = next((e.what for e in head if isinstance(e, Boost) and isinstance(e.what, Filter) and not e.target), None)
    if of is None:
        return None
    if m[1]:
        return (*head, Untap(of, each=True))
    words = abilities_in(m[2])
    return None if words is None else (*head, Boost(0, 0, what=of, keywords=words))


def of_the_token(head: E, sentence: str) -> E | None:
    """A sentence about the token just made: its haste, or that it does not stay."""
    m = _AFTER.fullmatch(sentence.lower().strip(" ."))
    if m is None or not head or not (isinstance(head[-1], MakeToken) or isinstance(head[-1], Return) and head[-1].to == BATTLEFIELD):
        return None
    made = head[-1]
    but = replace(made.but, until="end step") if m[1] else replace(made.but, keywords=(*made.but.keywords, "haste"))
    return (*head[:-1], replace(made, but=but))


__all__ = ["MORE", "of_the_token", "of_those"]
