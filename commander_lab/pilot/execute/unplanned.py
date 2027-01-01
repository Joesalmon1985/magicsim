"""Prompts no Action covers: put to the pure functions of tactics. Every use is counted; the fewer, the better."""

from __future__ import annotations

import re
from collections.abc import Callable

from ..cards import find
from ..cards.card import cost_of
from ..cards.text import gives_to_its_target
from ..cards.vocabulary import IT, LAND, Dig, Draw, LoseGame, MakeToken, May, NewTargets, NextUpkeep, Search, YOU
from ..decks.recipe import Deck, WIN
from ..model.apply import apply, settle
from ..model.rules import best_card_type, best_type, matches
from ..model.state import Action, Item, Kind, PASS, State, Thing, replace
from ..tactics import facts, priced, small
from ..tactics.asked import decide, played, welcome, worth_now
from ..tactics.features import HAND_LIMIT
from ..tactics.hands import to_keep
from ..tactics.planner import later
from ..tactics.search import mana_at_hand
from ..tactics.value import on_board
from ..wire import answers as w
from ..wire.prompts import Ask, Option, Prompt, Topic
from .reply import UNTAPPING, reply, untapping

# asked by the rules of the game rather than by one of our plays: no plan can foresee them, so they are not counted
LIFE_TO_KEEP = 10             # a card is not worth more than this much of our life
EXPECTED = frozenset({Topic.MULLIGAN, Topic.STARTING_PLAYER, Topic.TO_BOTTOM, Topic.COMMAND_ZONE, Topic.BACK_TO_HAND, Topic.PAY_TAX, Topic.PAY_UPKEEP,
                      Topic.TRIGGER_ORDER, Topic.EFFECT_ORDER, Topic.OPENING, Topic.HAND_LIMIT})
# asked again and again while one of ours resolves; the answer hangs on what the last card was, so it cannot stand in the plan
REPEATED = frozenset({Topic.AGAIN, Topic.LOOK_AGAIN, Topic.TO_TOP})

# what is chosen while a play is announced: who names nothing takes the play back
CHOSEN_AT_ONCE = frozenset({Topic.TARGET, Topic.SACRIFICE, Topic.DISCARD, Topic.EXILE_COST, Topic.TAP_COST, Topic.FIND})


def weighed(p: Prompt, state: State, deck: Deck, asked: int) -> w.Answer | None:
    """The answer of an object of ours on the stack that nobody planned: what leaves the best position. None: the model does not know
    what the question is about."""
    def says(a: Action) -> w.Answer | None:
        whom = any(o.is_player for o in p.options)                                       # silence about players is a gap in the description, not a "no"
        nothing = p.ask is Ask.ONE_OF and p.may_decline and not whom and not (a.targets or a.picks or a.mode or a.source is None)
        return w.NO if nothing and a.kind is Kind.ANSWER else reply(p, a, state, asked)
    if p.topic is Topic.CREATURE_TYPE and (named := best_type(state)):
        return w.spell_out(named)                                                        # as the model does when it enters
    if p.topic is Topic.CARD_TYPE and (kinds := {o.name: o.key for o in p.options}):
        return w.choose(kinds[best_card_type(state, tuple(k for k in kinds if k != LAND) or tuple(kinds))])
    if p.topic is Topic.ENTER_CHOICE and (said := _welcomed(p, state, deck)) is not None:
        return said
    if p.topic in UNTAPPING:
        return untapping(p)
    if p.topic is Topic.COUNTER_OR_HASTE:
        return w.NO
    if p.topic is Topic.OTHER_COST:
        return _way(p, state, deck, asked)
    if p.topic is Topic.ADDED_COST:                                                        # not paid if we see nothing that it brings
        return _as_cast(p, state, deck, asked) or w.NO
    for item in state.stack[:1]:                                                           # who asks lies on top; no other speaks for it
        if item.mine and (a := _decided(p, state, item, deck, lambda a: says(a) is not None)) is not None:
            return says(a)
    if p.topic is Topic.ABILITY:
        for name in sorted(p.names):
            if (a := played(state, name, deck, lambda a: says(a) is not None)) is not None:
                return says(a)
    return _welcomed(p, state, deck) if p.topic is Topic.MAY else None


def _way(p: Prompt, state: State, deck: Deck, asked: int) -> w.Answer | None:
    """How a spell is cast that nobody planned: for nothing if that is offered; else the best way we can pay for. The engine lists the
    printed cost without asking whether it can be paid, any other only if it can."""
    if (free := next((o for o in p.options if "without paying its mana cost" in o.name), None)) is not None:
        return w.choose(free.key)
    if (said := _as_cast(p, state, deck, asked)) is not None:
        return said
    other = next((o for o in p.options if "no alternative cost" not in o.name), None)
    return w.choose(other.key) if other is not None else None


def _as_cast(p: Prompt, state: State, deck: Deck, asked: int) -> w.Answer | None:
    """What the best cast of this spell that we can pay for says to the question."""
    here, names = state, sorted(p.names)
    if state.stack and (top := state.stack[0]).mine and top.is_spell:                      # it is announced: seen as it lay before
        thing, below = top.thing or Thing(top.id, top.card), state.stack[1:]
        here = replace(state, stack=below).with_me(command=(*state.me.command, thing)) if top.zone == "command" else replace(state, stack=below, hand=(*state.hand, thing))
        names = [top.card.name]
    for name in names:
        if (a := played(here, name, deck, lambda a: a.kind is Kind.CAST)) is not None:
            return reply(p, a, here, asked)
    return None


def _decided(p: Prompt, state: State, item: Item, deck: Deck, fits: Callable[[Action], bool]) -> Action | None:
    """What we look for is weighed as the plan would: by the win of next turn too."""
    if p.topic is not Topic.FIND or not state.mine:
        return decide(state, item, deck, fits)
    pieces = frozenset(n for r in deck.recipes if r.aim == WIN for g in r.pieces for n in g if n in state.unseen)
    return decide(state, item, deck, fits, later(deck), pieces)


def decided(state: State, item: Item, deck: Deck) -> Action | None:
    """What we shall say when this trigger of ours asks, known before it does. A price in mana is answered as the question will be."""
    if priced.of(item) is None:
        return decide(state, item, deck)
    if _about(item) and item.cause is None:                                               # which card, the question will say
        return None
    if (bought := _bought(state, item, deck)) is not None:
        return decide(state, item, deck, lambda a: _agreed(a) == bought)
    if _about(item):                                                                      # the model does not see what comes of it: a card
        yes = small.pays(cost_of(priced.price(state, item)).value, state, 2.0)
        return decide(state, item, deck, lambda a: _agreed(a) == yes)
    return priced.answered(state, item, deck)


def _about(item: Item) -> bool:
    """It makes a copy of the card that set it off."""
    return any(isinstance(e, MakeToken) and e.copy_of == IT for m in item.effects if isinstance(m, May) for e in m.effects)


def _agreed(a: Action) -> bool:
    return any(k.what == "may" and k.word == "yes" for k in a.picks)


def _bought(state: State, item: Item, deck: Deck, names: frozenset[str] = frozenset()) -> bool | None:
    """Our trigger offers for mana what hangs on the card it speaks of (``names``: as the question says): is the position better with it?
    None: no such trigger, or the model does not see what comes of it."""
    if priced.of(item) is None or not _about(item):
        return None
    cause = item.cause or next((t for t in reversed(state.me.graveyard) if t.card.name in names), None)
    if cause is None:
        return None
    if mana_at_hand(state) < cost_of(priced.price(state, item)).value:
        return False
    item = replace(item, cause=cause)
    alone = replace(state, stack=(item,), stopped="")                                     # with all that comes of it, but not what waits below
    yes = decide(alone, item, deck, _agreed)
    after = settle(apply(replace(alone, stack=(replace(item, action=yes, targets=yes.targets),)), PASS)) if yes is not None else None
    if after is None or after.stopped or after.stack:
        return None
    return worth_now(after, deck) > worth_now(replace(alone, stack=()), deck)


def _welcomed(p: Prompt, state: State, deck: Deck) -> w.Answer | None:
    """The whole trigger or nothing of it."""
    if p.ask is not Ask.YES_NO or not state.stack or not state.stack[0].mine or state.stack[0].is_spell:
        return None
    yes = welcome(state, state.stack[0], deck)
    return None if yes is None else w.YES if yes else w.NO


def unplanned(p: Prompt, state: State, deck: Deck) -> w.Answer:
    """Always an answer the engine accepts."""
    if p.ask is Ask.AMOUNT:
        return w.amount(p.low)
    if p.ask is Ask.AMOUNTS:
        return w.amounts([p.total_low if i == 0 else 0 for i in range(p.items)])
    if p.ask is Ask.PILE:
        return {"pile": 1}
    if p.ask is Ask.YES_NO:
        return w.YES if _agrees(p, state, deck) else w.NO
    if p.topic is Topic.CARD_NAME:
        return w.spell_out(p.options[0].name if p.options else "Island")
    if not p.options:
        return w.NO
    return _pick(p, state, deck)


def plain(p: Prompt, state: State) -> w.Answer:
    """When there is no time to weigh it: what a question of this kind takes, and nothing that costs us. A tax is paid by the short rule: a pact
    that is not paid loses the game."""
    if p.topic is Topic.PAY_TAX:
        return w.YES if small.pays(cost_of(p.cost).value, state, _at_stake(p, state)) else w.NO
    if p.ask is Ask.AMOUNT:
        return w.amount(p.low)
    if p.ask is Ask.AMOUNTS:
        return w.amounts([p.total_low if i == 0 else 0 for i in range(p.items)])
    if p.ask is Ask.PILE:
        return {"pile": 1}
    return w.choose(p.options[0].key) if p.options and not p.may_decline else w.NO


def _agrees(p: Prompt, state: State, deck: Deck) -> bool:
    """What we do not know is agreed to only if it is free, and no question is worth our last life, however often it is asked."""
    if p.life >= state.me.life:
        return False
    if p.topic is Topic.LOOK_AGAIN:
        return small.look_again(state, deck, p.seen, p.life, later(deck))
    if p.topic is Topic.MULLIGAN:
        return not small.keep_hand(state, deck)
    top = state.stack[0] if state.stack else None
    if p.topic in (Topic.PAY_UPKEEP, Topic.PAY_TAX) and top is not None and top.mine and priced.of(top) is not None and not _about(top):
        now = priced.asking(state, p.cost)
        return (a := decided(now, now.stack[0], deck)) is not None and priced.said(a) == "yes"
    if p.topic in (Topic.PAY_UPKEEP, Topic.BACK_TO_HAND):
        return False
    if p.topic is Topic.PAY_TAX:
        if state.stack and state.stack[0].mine and (bought := _bought(state, state.stack[0], deck, p.names)) is not None:
            return bought
        return small.pays(cost_of(p.cost).value, state, _at_stake(p, state))
    if p.topic is Topic.AGAIN:
        return small.one_more(state, deck)
    if p.topic is Topic.PHYREXIAN:
        return state.me.life > 6
    if p.topic is Topic.KEEP_FOR_LIFE:
        return _kept_for_life(p, state, deck)
    if p.topic is Topic.DISCARD and re.search(r"^Discard a card and (?:draw|search your library|exile the top)", p.text, re.I):
        return len(state.hand) >= 2 and state.me.library_size > 3                         # the least of them for one that is new
    if p.topic is Topic.PAY_TO_ENTER:
        return state.me.life > 4
    if p.price:
        return False                                                                      # nobody can say what it brings: the model has been asked before
    if p.topic is Topic.MAY and state.stack:                                             # more cards than the library holds lose the game
        n = sum(e.n if isinstance(e.n, int) else 1 for e in facts.words(state.stack[0].effects) if isinstance(e, Draw) and e.who == YOU)
        return not n or n < state.me.library_size
    return True


def _kept_for_life(p: Prompt, state: State, deck: Deck) -> bool:
    """The card in our hand and less life, or the same card on top, to be drawn instead of another. Life enough stays for a turn of theirs."""
    card = next((t for t in state.hand if t.card.name in p.names), None)
    if card is None or state.me.life - p.life < LIFE_TO_KEEP:
        return False
    kept = state.with_me(life=state.me.life - p.life)
    back = replace(state, hand=tuple(t for t in state.hand if t is not card), top=(card.card.name, *state.top))
    return worth_now(kept, deck) > worth_now(back, deck)


def _at_stake(p: Prompt, state: State) -> float:
    """The game, for a pact; otherwise a card."""
    cards = [find(n) for n in p.names] + [i.card for i in state.stack[:1]]
    pact = any(isinstance(e, LoseGame) for c in cards for x in c.cast if isinstance(x, NextUpkeep) for e in x.effects)
    return 100.0 if pact else 2.0


def _pick(p: Prompt, state: State, deck: Deck) -> w.Answer:
    if p.topic is Topic.STARTING_PLAYER:
        return w.choose(next((o for o in p.options if o.you), p.options[0]).key)
    if p.topic is Topic.TO_BOTTOM and p.may_decline and (thing := _things(p, state)[0]) and small.kept_on_top(thing, deck, state):
        return w.NO
    if p.topic is Topic.HAND_LIMIT:                                                       # asked card by card; the seven were chosen at once
        kept = to_keep(state, deck, HAND_LIMIT)
        if (gone := [t for t in _things(p, state) if t.id not in kept]):
            return _of(p, small.least(gone, deck, state))
    if p.topic in (Topic.TO_BOTTOM, Topic.DISCARD, Topic.HAND_LIMIT):
        return _of(p, small.least(_things(p, state), deck, state))
    if p.topic is Topic.TO_TOP:                                                           # the last one named lies on top
        order = small.on_top(state, deck, [o.name for o in p.options], later(deck))
        return w.choose(max(p.options, key=lambda o: order.index(o.name)).key)
    if p.topic is Topic.SACRIFICE:
        return _of(p, small.to_lose(_things(p, state), deck))
    if p.topic is Topic.FIND and _gives_up(p, state):
        return _of(p, small.least(_things(p, state), deck, state))
    if p.topic is Topic.FIND:
        fit = _sought(p, state)
        return _of(p, small.dearest(fit, deck)) if fit or not p.may_decline else w.NO
    if p.topic is Topic.TARGET:
        was = _aimed_already(state)
        return w.choose(min(p.options, key=lambda o: (o.key in was, _aim(o, state, deck))).key)
    return _of(p, small.dearest(_things(p, state), deck))


def _gives_up(p: Prompt, state: State) -> bool:
    """Only "Select a card", and all of them lie in our hand: nothing is found there, something is given up. Gemstone Caverns before the
    game was answered with the best card, a Thassa's Oracle in one game and the only tutor in another (tr-f01)."""
    held = {t.id for t in state.hand}
    return bool(held) and all(o.key in held for o in p.options) and not re.search(r"\b(?:onto|cast|play|reveal|battlefield|top)\b", p.text, re.I)


def _aimed_already(state: State) -> frozenset[str]:
    """New targets for a spell: what it is aimed at as it is. To name that again changes nothing."""
    top = state.stack[0] if state.stack else None
    if top is None or not top.mine or not any(isinstance(e, NewTargets) for e in facts.words(top.card.cast if top.is_spell else top.effects)):
        return frozenset()
    names = {t.name for t in top.targets}
    return frozenset(t.id for i in state.stack[1:] if i.card.name in names for t in i.targets) | frozenset(n for i in state.stack[1:] if i.card.name in names for n in i.named)


def _aim(o: Option, state: State, deck: Deck) -> tuple[bool, float, str]:
    """What lets us draw or search is for us, then for who is furthest from winning by cards. A spell may draw for us beside its
    target (Gitaxian Probe), so there only a search counts, and what its own text gives to the player it names. Of all else that the model does not know we expect
    harm: to others, and there to what is worth most or to who has least life left."""
    top = state.stack[0] if state.stack else None
    if o.is_player and top is not None and top.mine and top.is_spell and gives_to_its_target(top.card.name):
        return not o.you, 0.0, o.name
    if o.is_player and top is not None and top.mine and any(isinstance(e, Search if top.is_spell else (Draw, Search)) and e.who == YOU for e in facts.words(top.card.cast if top.is_spell else top.effects)):
        return not o.you, next((s.hand_size for s in state.others if s.name == o.name), 0), o.name
    for s in state.others:
        if o.is_player and o.name == s.name:
            return False, s.life, o.name
        for t in s.battlefield:
            if t.id == o.key:
                return False, -on_board(t, deck), o.key
    return not o.whose or o.you, 0.0, o.key


def _sought(p: Prompt, state: State) -> list[Thing]:
    """What the search that asks may take: the engine may list the rest of the library beside it, and refuses it in silence."""
    top, things = state.stack[0] if state.stack else None, _things(p, state)
    if top is None or not top.mine:
        return things
    x = top.action.x if top.action is not None else 0
    asks = [e for e in facts.words(top.card.cast if top.is_spell else top.effects) if isinstance(e, (Search, Dig))]
    return things if not asks else [t for t in things if any(matches(e.what, t.card, thing=t, x=x, asker=top.card) for e in asks)]


def _things(p: Prompt, state: State) -> list[Thing]:
    return [state.thing(o.key) or Thing(o.key, find(o.name)) for o in p.options]


def _of(p: Prompt, best: list[Thing]) -> w.Answer:
    keys: dict[str, Option] = {o.key: o for o in p.options}
    return w.choose(next((keys[t.id] for t in best if t.id in keys), p.options[0]).key)


__all__ = ["CHOSEN_AT_ONCE", "EXPECTED", "REPEATED", "decided", "plain", "unplanned", "weighed"]
