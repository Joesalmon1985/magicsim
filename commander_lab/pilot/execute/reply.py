"""A prompt that belongs to an Action, answered from the Action's own fields. None: the Action says nothing about it."""

from __future__ import annotations

import re

from ..cards import find, in_plain_letters
from ..cards.vocabulary import Choose, Tap as TapIt, Untap
from ..model.effects import worth_untapping
from ..model.rules import all_abilities
from ..model.state import Action, Item, Kind, Pick, Ref, State, Tap, replace
from ..wire import answers as w
from ..wire.prompts import Ask, Option, Prompt, Topic
from .send import mana_words

COLOURS = "WUBRG"                                       # the order in which the engine asks for them


ENTERING = ("imprint", "enter paying")                 # said for the play, asked by a trigger of the card that enters


def asked_by(state: State, current: Action | None, announced: bool) -> Action | None:
    """What was decided for the object that asks, and nothing else. The engine shows it on top of the stack, from the moment it is
    announced; only a mana ability, a land and a play that is not there yet ask from outside. ``announced``: it has been seen there.
    None: nobody decided anything for it."""
    top = state.stack[0] if state.stack else None
    if top is None or current is not None and (current.kind is Kind.MANA or not announced and current.kind is not Kind.LAND and not _shown(current, top)):
        return current and _own(current)
    if not top.mine:
        return None
    if top.trigger:
        return _of_trigger(top.action, top.card.name) if top.action is not None else None
    a = top.action or (current if current is not None and _shown(current, top) else None)
    return a and _own(a)


def _shown(a: Action, top: Item) -> bool:
    return top.mine and a.source is not None and a.source.name == top.card.name and (a.kind is Kind.CAST) == top.is_spell


def _own(a: Action) -> Action:
    return replace(a, picks=tuple(k for k in a.picks if not k.of))


def _of_trigger(a: Action, name: str) -> Action:
    """A trigger has no targets and no payment of its own but what stands in its picks."""
    entering = a.kind in (Kind.CAST, Kind.LAND) and a.source is not None and a.source.name == name
    picks = (*(k for k in a.picks if k.of == name), *(k for k in a.picks if entering and not k.of and k.what in ENTERING))
    return Action(Kind.ANSWER, Ref("", name), picks=picks)


def reply(p: Prompt, a: Action, state: State, asked: int) -> w.Answer | None:
    """``a``: from ``asked_by``. ``asked``: how many prompts of this topic the Action has had already."""
    if p.topic is Topic.HAND_LIMIT:
        return None
    if p.topic is Topic.X:
        return w.amount(max(p.low, min(a.x, p.high)))
    if p.topic is Topic.MODE:
        return _mode(p, a)
    if p.topic in (Topic.MAY, Topic.PAY_TAX, Topic.PAY_UPKEEP) and (said := _may(p, a, state)) is not None:
        return said
    if p.ask is Ask.AMOUNTS:
        return _split(p, a, asked)
    if p.topic is Topic.ABILITY and a.kind is Kind.MANA:
        words = mana_words(a)
        o = next((o for o in p.options if words in re.sub(r"<[^>]+>", "", o.name).lower()), None)
        return w.choose(o.key) if o else None
    if p.topic in (Topic.ABILITY, Topic.OTHER_COST):
        return _way(p, a)
    if p.topic in (Topic.COLOUR, Topic.MANA_TYPE) or p.options and {o.name for o in p.options} <= set(w.COLOUR_NAMES.values()):
        return _colour(p, a, asked)
    if p.topic is Topic.CARD_NAME:
        pick = a.pick("name")
        return w.spell_out(in_plain_letters(pick.word)) if pick else None
    if p.topic is Topic.PHYREXIAN:
        return w.YES if asked < a.payment.phyrexian else w.NO
    if p.topic is Topic.PAY_TO_ENTER:
        pick = a.pick("enter paying")
        return _yes_no(pick.word == "yes") if pick else None
    if p.topic is Topic.ENTER_CHOICE and p.ask is Ask.YES_NO:
        said = a.pick("imprint") is not None or a.pick("enter paying") is not None
        return w.YES if said else None if a.kind is Kind.ANSWER else w.NO                # a trigger with nothing said: see what the model did with it
    if p.topic is Topic.TAKE_IT:
        return _yes_no(any(r.name in p.names for r in _picked(a, "search")))
    if p.topic is Topic.CAST_IT:
        return _yes_no(a.pick("cast it") is not None) if a.pick("search") else None
    if p.topic is Topic.BARGAIN:
        return _yes_no(bool(a.payment.price.sacrificed) and a.ability == "bargain")
    if p.topic is Topic.CONFIRM_TARGET:
        return w.YES
    if p.ask is Ask.ONE_OF:
        return _one_of(p, a, state, asked)
    return None


# which question each answer of a plan belongs to. "none" says that nothing will be asked
ASKED_AS: dict[str, frozenset[Topic]] = {
    "search": frozenset({Topic.FIND, Topic.TAKE_IT}), "cast it": frozenset({Topic.CAST_IT}), "imprint": frozenset({Topic.ENTER_CHOICE, Topic.FIND}),
    "enter paying": frozenset({Topic.PAY_TO_ENTER, Topic.ENTER_CHOICE, Topic.DISCARD}), "colour": frozenset({Topic.COLOUR, Topic.MANA_TYPE}),
    "copy": frozenset({Topic.TARGET, Topic.FIND}), "discard": frozenset({Topic.DISCARD}), "may": frozenset({Topic.MAY}), "mode": frozenset({Topic.MODE}),
    "name": frozenset({Topic.CARD_NAME}), "none": frozenset(), "order": frozenset({Topic.TRIGGER_ORDER}), "put": frozenset({Topic.FIND, Topic.TARGET}),
    "sacrifice": frozenset({Topic.SACRIFICE, Topic.TARGET}), "target": frozenset({Topic.TARGET, Topic.FIND}), "untap": frozenset({Topic.TARGET})}


def meant_for(k: Pick, p: Prompt) -> bool:
    """An answer the plan holds for this very question. If the question is nevertheless put as one nobody planned, the answer was lost."""
    return p.topic in ASKED_AS[k.what] and not (k.refs and p.options and k.what not in ("mode", "may") and _first(p, k.refs) is None)


def _yes_no(yes: bool) -> w.Answer:
    return w.YES if yes else w.NO


def _may(p: Prompt, a: Action, state: State) -> w.Answer | None:
    """"You may ...": of the trigger that resolves, else of the play itself. A search of two zones is asked zone by zone."""
    if (zone := re.match(r"Search your (library|graveyard) for", p.text)) and (sought := _picked(a, "search")):
        return _yes_no(any((state.zone_of(r.id) == "graveyard") == (zone[1] == "graveyard") for r in sought))
    if p.text.startswith("Tap a creature to reduce the cost"):              # our payment is for the whole cost, or names who taps
        return _yes_no(bool(a.payment.tapped))
    if p.text.startswith("Use effect of ") and (a.pick("copy") or a.source and a.source.name in p.text):
        return _yes_no(a.pick("copy") is not None)
    if (way := re.match(r"(Tap|Untap) that permanent\?", p.text)) and (mode := a.pick("mode")) and state.stack:
        meant = [e for c in state.stack[0].effects if isinstance(c, Choose) for e in c.modes[int(mode.word or 0)]]
        return _yes_no(any(isinstance(e, Untap if way[1] == "Untap" else TapIt) for e in meant))
    if p.text.startswith("Do you want to pay {X} to put it"):               # it was sent with the play what pays for it
        return w.YES
    said = a.pick("may")
    return _yes_no(said.word == "yes") if said else None


def _mode(p: Prompt, a: Action) -> w.Answer | None:
    """Modes are numbered in the text from 1, as printed; the list may leave out those chosen or not possible."""
    pick = a.pick("mode")
    mode = tuple(int(k) for k in pick.word.split(",") if k) if pick else a.mode
    if not mode and pick is None:
        return None
    if p.chosen < len(mode):
        wanted = mode[p.chosen]
        numbered = next((o for o in p.options if o.name.startswith(f"{wanted + 1}.")), None)
        return w.choose((numbered or p.options[min(wanted, len(p.options) - 1)]).key)
    done = next((o for o in p.options if o.name in ("Done", "None")), None)
    return w.choose(done.key) if done else w.NO


def _way(p: Prompt, a: Action) -> w.Answer | None:
    """The option that names our way of casting; without one the plain cast, which comes last among alternatives."""
    words = [o.name.lower() for o in p.options]
    if a.ability:
        for o, text in zip(p.options, words):
            if a.ability.lower() in text:
                return w.choose(o.key)
    plain = next((o for o, text in zip(p.options, words) if text.startswith(("play ", "cast "))
                  and " alternative" not in text and " with " not in text), None)
    return w.choose((plain or p.options[-1 if p.topic is Topic.OTHER_COST else 0]).key) if p.options else None


def _colour(p: Prompt, a: Action, asked: int) -> w.Answer | None:
    by_name = {o.name: o for o in p.options}
    pick = a.pick("colour")
    taps = [s for s in _taps(a) if p.topic is Topic.COLOUR or len(s.makes) > 1]
    word = (pick.word[::-1] if p.topic is Topic.MANA_TYPE else pick.word) if pick else ""      # what another permanent adds stands last
    wanted = list(word[asked:] + word[:asked])                              # one question for each mana, or one for all of one colour
    if p.topic is Topic.MANA_TYPE:
        wanted += [s.makes[-1] for s in taps[asked:] + taps[:asked]]
    else:                                                                   # a source that makes several colours asks for each
        made = [c for s in taps for c in (s.makes if len(set(s.makes)) > 1 else s.makes[:1])]
        wanted += made[asked:] + made[:asked]
    return next((w.choose(by_name[n].key) for c in wanted if (n := w.COLOUR_NAMES[c]) in by_name), None)


def _split(p: Prompt, a: Action, asked: int) -> w.Answer | None:
    """"Distribute mana among colors": how much of each, in the order of the colours. What another permanent adds to it stands last in
    the word, and is asked for afterwards."""
    pick = a.pick("colour")
    words = [pick.word] if pick else [s.makes for s in _taps(a) if len(s.makes) > 1][asked:]          # while a play is paid: each source in turn
    if not words or p.items != len(COLOURS) or len(words[0]) < p.total_low:
        return None
    return w.amounts([words[0][:p.total_low].count(c) for c in COLOURS])


def _taps(a: Action) -> list[Tap]:
    out: list[Tap] = []
    for s in a.payment.steps:
        if isinstance(s, Tap):
            out += [f for f in s.feeds if isinstance(f, Tap)] + [s]
    return out


def _one_of(p: Prompt, a: Action, state: State, asked: int) -> w.Answer | None:
    pay = a.payment
    due = a.targets[asked:] if p.topic is Topic.TARGET else a.targets            # each is asked for once; the same words again are the cost
    refs = {Topic.SACRIFICE: (*pay.price.sacrificed, *pay.sacrificed), Topic.DISCARD: pay.discarded, Topic.EXILE_COST: pay.exiled, Topic.TAP_COST: (*pay.price.tapped, *pay.tapped),
            Topic.FIND: _picked(a, "search")}.get(p.topic, ())
    fit = [k.refs for k in a.picks if p.topic in ASKED_AS[k.what]]
    for group in (refs, due, *fit, pay.exiled, pay.discarded,
                  pay.returned, pay.price.sacrificed, pay.tapped, *(k.refs for k in a.picks), a.targets):
        if (o := _first(p, group)) is not None:
            return w.choose(o.key)
    return _untapped(p, a, state)


def _picked(a: Action, what: str) -> tuple[Ref, ...]:
    pick = a.pick(what)
    return pick.refs if pick else ()


def _first(p: Prompt, refs: tuple[Ref, ...]) -> Option | None:
    """By id; a card that was in the library when we decided is known by its name only. What is chosen already is no longer listed."""
    for r in refs:
        for o in p.options:
            if o.key == r.id or r.id.startswith("lib:") and o.name == r.name or o.is_player and o.name == r.name:
                return o
    return None


def _untapped(p: Prompt, a: Action, state: State) -> w.Answer | None:
    """"Untap up to two lands": those the model takes, in its order; what is chosen already is no longer listed."""
    card, thing = (find(a.source.name), state.thing(a.source.id)) if a.source else (None, None)
    if card is None:
        return None
    top = state.stack[0] if state.stack else None
    does = top.effects if top is not None and top.trigger and top.card is card else next((b.effects for b in all_abilities(state, thing) if b.key == a.ability), ()) if a.kind is Kind.ACTIVATE and thing else card.cast
    e = next((e for e in does if isinstance(e, Untap) and not e.each), None)
    if e is None:
        return None
    listed = {o.key for o in p.options}
    best = next((t for t in worth_untapping(state, e, thing) if t.id in listed), None)
    return w.choose(best.id) if best else w.NO


__all__ = ["ASKED_AS", "asked_by", "meant_for", "reply"]
