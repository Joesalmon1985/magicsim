"""A prompt that belongs to an Action, answered from the Action's own fields. None: the Action says nothing about it."""

from __future__ import annotations

import re

from ..cards import called, find, in_plain_letters
from ..cards.card import parts_of
from ..cards.vocabulary import Choose, DiscardCost, ExileCost, HAND, MakeToken, PayLife, ReturnCost, Sacrifice, Tap as TapIt, Untap
from ..cards.words import TapSelf
from ..model.effects import worth_untapping
from ..model.guard import names_a_colour, safest
from ..model.mana import abilities_of, of_itself
from ..model.move import steps_of
from ..model.rules import all_abilities
from ..model.state import Action, Item, Kind, Pick, Ref, State, Tap, Thing, meant, replace
from ..wire import answers as w
from ..wire.prompts import Ask, Option, Prompt, Topic
from .send import mana_words, words_of

COLOURS = "WUBRG"                                       # the order in which the engine asks for them


ENTERING = ("imprint", "enter paying")                 # said for the play, asked by a trigger of the card that enters


def asked_by(state: State, current: Action | None, announced: bool) -> Action | None:
    """What was decided for the object that asks, and nothing else. The engine shows it on top of the stack, from the moment it is
    announced; only a mana ability, a land and a play that is not there yet ask from outside. What a mana ability has set off asks for itself. ``announced``: it has been seen there.
    None: nobody decided anything for it."""
    top = state.stack[0] if state.stack else None
    if top is None or current is not None and (current.kind is Kind.MANA and not (announced and top.mine and top.trigger) or not announced and current.kind is not Kind.LAND and not _shown(current, top)):
        return current and _own(current)
    if not top.mine:
        return None
    if top.trigger:
        return _of_trigger(top.action, top.card.name, top.cause) if top.action is not None else None
    a = top.action or (current if current is not None and _shown(current, top) else None)
    return a and _own(a)


def _shown(a: Action, top: Item) -> bool:
    return top.mine and a.source is not None and a.source.name == top.card.name and (a.kind is Kind.CAST) == top.is_spell


def _own(a: Action) -> Action:
    """An Aura asks what it is for as it is cast, though the model lets it choose as it enters (Animate Dead)."""
    aura = a.source.name if a.source is not None and "Aura" in find(a.source.name).subtypes else ""
    return replace(a, picks=tuple(k for k in a.picks if not k.of or k.of == aura and k.what == "target"))


def _of_trigger(a: Action, name: str, about: Thing | None) -> Action:
    """A trigger has no targets and no payment of its own but what stands in its picks."""
    entering = a.kind in (Kind.CAST, Kind.LAND) and a.source is not None and a.source.name == name
    picks = (*_share(tuple(k for k in a.picks if k.of == name), about), *(k for k in a.picks if entering and not k.of and k.what in ENTERING))
    return Action(Kind.ANSWER, Ref("", name), picks=picks)


def _share(picks: tuple[Pick, ...], about: Thing | None) -> tuple[Pick, ...]:
    """Several triggers of one card ask the same, each about something else: the answers from the "may" about this one to the next."""
    at = [k for k, p in enumerate(picks) if p.what == "may" and p.refs]
    first = next((k for k in at if about is not None and meant(picks[k].refs[0], about)), None)
    return picks if first is None else picks[first:next((k for k in at if k > first), len(picks))]


UNTAPPING = (Topic.WHICH_TO_UNTAP, Topic.TAP_OR_UNTAP)


def untapping(p: Prompt) -> w.Answer | None:
    """Our lands, and not tapped: as the card is described."""
    lands = p.named("Land")
    return w.NO if p.topic is Topic.TAP_OR_UNTAP else w.choose(lands.key) if lands is not None else None


def reply(p: Prompt, a: Action, state: State, asked: int, before: State | None = None) -> w.Answer | None:
    """``a``: from ``asked_by``. ``asked``: how many prompts of this topic the Action has had already. ``before``: the position in which
    it was sent, with its sources untapped and still there."""
    if p.topic is Topic.HAND_LIMIT:
        return None
    if p.topic in UNTAPPING:
        return untapping(p)
    if p.topic is Topic.COUNTER_OR_HASTE:
        return w.NO                                                                # haste: as the model has it
    if p.topic is Topic.X:
        return w.amount(max(p.low, min(a.x, p.high)))
    if p.topic is Topic.MODE:
        return _mode(p, a)
    if p.topic in (Topic.MAY, Topic.PAY_TAX, Topic.PAY_UPKEEP) and (said := _may(p, a, state)) is not None:
        return said
    if p.ask is Ask.AMOUNTS:
        return _split(p, a, asked, before or state)
    if p.topic is Topic.ABILITY and a.kind is Kind.MANA:
        words = mana_words(a, state)
        texts = [(o, re.sub(r"<[^>]+>", "", o.name).strip().lower()) for o in p.options]
        o = next((o for o, t in texts if t == words), None) or next((o for o, t in texts if words in t), None)
        return w.choose(o.key) if o else None
    if p.topic is Topic.ABILITY:
        return _ability(p, a)
    if p.topic in (Topic.OTHER_COST, Topic.ADDED_COST) and _of_another(a, state):
        return None
    if p.topic is Topic.OTHER_COST:
        return _way(p, a)
    if p.topic in (Topic.COLOUR, Topic.MANA_TYPE) or p.options and {o.name for o in p.options} <= set(w.COLOUR_NAMES.values()):
        return _colour(p, a, asked, state, before or state)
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
    if p.topic is Topic.ADDED_COST and a.source is not None:
        return _yes_no(any(way.key in parts_of(a.ability) for way in find(a.source.name).optional))
    if p.topic is Topic.CONFIRM_TARGET:
        return w.YES
    if p.ask is Ask.ONE_OF:
        return _one_of(p, a, state, asked)
    return None


# which question each answer of a plan belongs to. "none" says that nothing will be asked
ASKED_AS: dict[str, frozenset[Topic]] = {
    "search": frozenset({Topic.FIND, Topic.TAKE_IT}), "cast it": frozenset({Topic.CAST_IT}), "imprint": frozenset({Topic.ENTER_CHOICE, Topic.FIND}),
    "enter paying": frozenset({Topic.PAY_TO_ENTER, Topic.ENTER_CHOICE, Topic.DISCARD, Topic.SACRIFICE}), "colour": frozenset({Topic.COLOUR, Topic.MANA_TYPE}),
    "copy": frozenset({Topic.TARGET, Topic.FIND}), "discard": frozenset({Topic.DISCARD}), "may": frozenset({Topic.MAY, Topic.PAY_TAX}), "mode": frozenset({Topic.MODE}),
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
    if a.kind is Kind.CAST and a.source and re.match(r"\w+ .+ or .+\?$", p.text):      # "Sacrifice a legendary creature or {2}?": the printed cost first
        others = [way.key for way in find(a.source.name).ways if way.instead]
        if others:
            return _yes_no(not parts_of(a.ability) & set(others))
    if (two := re.match(r"Create an? (\w+) token or an? (\w+) token\?$", p.text)) and state.stack and (mode := a.pick("mode")):        # yes: the first
        meant = [e for c in state.stack[0].effects if isinstance(c, Choose) for e in c.modes[int(mode.word or 0)]]
        return _yes_no(any(isinstance(e, MakeToken) and e.token == two[1] for e in meant))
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


def _ability(p: Prompt, a: Action) -> w.Answer | None:
    """Which side or ability of the card is played. Ways to cast it that are abilities of their own (overload, escape) are named."""
    if not p.options:
        return None
    if a.kind is Kind.ACTIVATE:
        said = words_of(a, replace(p.options[0], abilities=tuple(o.name for o in p.options)))
        return w.choose(next((o for o in p.options if said and said in o.name), p.options[0]).key)
    name = a.source.name if a.source else ""
    side = find(name).back if a.ability == "back" else name.partition(" // ")[0]                # of two halves the first, not both
    named = next((o for o in p.options if any(x in o.name.replace(name, "").lower() for x in parts_of(a.ability))), None)
    plain = [o for o in p.options if o.name.startswith("Play ") == (a.kind is Kind.LAND) and side in o.name and "Cast fused " not in o.name]
    return w.choose((named or min(plain, key=lambda o: len(o.name), default=p.options[0])).key)


_PRICES = {PayLife: "life", ExileCost: "exile", Sacrifice: "sacrifice", ReturnCost: "return", DiscardCost: "discard"}


def _of_another(a: Action, state: State) -> bool:
    """The spell whose price is asked for is announced: it lies on top. Is that a card our play says nothing about?"""
    top = state.stack[0] if state.stack else None
    return top is not None and top.mine and top.is_spell and a.source is not None and a.source.name != top.card.name


def _way(p: Prompt, a: Action) -> w.Answer | None:
    """The engine names an alternative cost by its keyword (evoke, dash) or by nothing but its price, and says whose it is. The last
    option is the printed cost: for the plain cast, and for ways that are no alternative cost to the engine (a kicker, one cost of two)."""
    if not p.options or a.source is None:
        return None
    card = find(a.source.name)
    way = next((x for x in card.ways if x.key in parts_of(a.ability) and x.zone == HAND and not x.instead), None)
    plain = next((o for o in p.options if "no alternative cost" in o.name), p.options[-1])
    ours = [o for o in p.options if o is not plain and (whose := re.search(r"\(source: (.+)\)$", o.name)) and called(whose[1]) == card.name]
    if way is None or not ours:
        return w.choose(plain.key)
    prices = {_PRICES[type(c)] for c in way.extra if type(c) in _PRICES}

    def fits(o: Option) -> tuple[bool, int]:
        text = o.name.lower()
        return f"with {way.key} alternative" in text, sum(x in text for x in prices)
    return w.choose(max(ours, key=fits).key)


def _colour(p: Prompt, a: Action, asked: int, state: State, before: State) -> w.Answer | None:
    """First the sources that pay, in their order, then the mana the play itself makes: one question for each mana, or one for all of one colour."""
    by_name = {o.name: o for o in p.options}
    pick, taps = a.pick("colour"), [(s, _made(s, before)) for s in _taps(a)]
    if p.topic is Topic.MANA_TYPE:                                          # what another permanent adds: only if there are several to choose from
        due = [(s, c) for s, (own, more) in taps if len(set(own)) > 1 for c in more]
        word = pick.word[::-1] if pick else ""                              # of mana made for itself it stands last
        rest = [s.makes[-1] for s, _ in taps if len(s.makes) > 1]
    else:                                                                   # one that makes several colours at once asks for each
        due = [(s, c) for s, (own, _) in taps if _asks(s, before) for c in (own if len(set(own)) > 1 else own[:1])]
        word, rest = pick.word if pick else "", [s.makes[0] for s, _ in taps]
    if len(p.options) == len(COLOURS) and asked >= len(due) and pick is None and a.source is not None and names_a_colour(find(a.source.name)):
        return w.choose(by_name[w.COLOUR_NAMES[safest(state)]].key)
    asked = _at(asked, [s for s, _ in due], state, before)
    at, own = asked - len(due), [c for _, c in due]
    wanted = [*own[asked:], *(word[at:] + word[:at] if at > 0 else word), *own[:asked], *rest]
    return next((w.choose(by_name[n].key) for c in wanted if (n := w.COLOUR_NAMES[c]) in by_name), None)


def _at(asked: int, due: list[Tap], state: State, before: State) -> int:
    """Which of these questions is put now. The engine leaves one out if what is still owed allows only one colour, so counting is not
    enough: the last source that is tapped or gone by now is the one that asks. A source that does not tap, or is paid for by one that
    asks as well, shows nothing: then the count holds."""
    def used(s: Tap) -> bool:
        t, was = state.thing(s.source.id), before.thing(s.source.id)
        return was is not None and not was.tapped and (t is None or t.tapped)
    if any(s.feeds or not _spends(s, before) for s in due):
        return asked
    at = [k for k, s in enumerate(due) if used(s)]
    if not at:
        return asked
    first = next(k for k, s in enumerate(due) if s == due[at[-1]])
    return min(max(asked, first), at[-1])


def _spends(s: Tap, before: State) -> bool:
    """It is tapped or given up for its mana."""
    t = before.thing(s.source.id)
    abilities = abilities_of(before, t) if t else ()
    return s.ability < len(abilities) and any(isinstance(c, TapSelf) or c == Sacrifice() for c in abilities[s.ability].extra)


def _split(p: Prompt, a: Action, asked: int, before: State) -> w.Answer | None:
    """"Distribute mana among colors": how much of each, in the order of the colours. What another permanent adds to it stands last in
    the word, and is asked for afterwards."""
    pick = a.pick("colour")
    words = [s.makes for s in _taps(a) if _asks(s, before) and any(len(set(o)) > 1 for o in _options(s, before))][asked:]      # while a play is paid: each source in turn
    words += [pick.word] if pick else []
    if not words or p.items != len(COLOURS) or len(words[0]) < p.total_low:
        return None
    return w.amounts([words[0][:p.total_low].count(c) for c in COLOURS])


def _taps(a: Action) -> list[Tap]:
    """In the order in which they make their mana: what pays for a filter comes before it."""
    def each(s: object) -> list[Tap]:
        return [t for f in s.feeds for t in each(f)] + [s] if isinstance(s, Tap) else []
    return [t for s in a.payment.steps for t in each(s)]


def _options(s: Tap, before: State) -> tuple[str, ...]:
    """What this source can make by itself. One that came to us later is read from its card."""
    thing = before.thing(s.source.id) or Thing(s.source.id, find(s.source.name))
    abilities = abilities_of(before, thing)
    return of_itself(before, thing, abilities[s.ability]) if s.ability < len(abilities) else ()


def _asks(s: Tap, before: State) -> bool:
    return len(set(_options(s, before))) > 1


def _made(s: Tap, before: State) -> tuple[str, str]:
    """Its own mana, and what other permanents add to it."""
    own = max((o for o in _options(s, before) if s.makes.startswith(o)), key=len, default=s.makes)
    n = len(own)
    while own and s.makes.startswith(own, n):                               # three times as much, of the same
        n += len(own)
    return s.makes[:n], s.makes[n:]


def _one_of(p: Prompt, a: Action, state: State, asked: int) -> w.Answer | None:
    pay = a.payment
    due = a.targets[asked:] if p.topic is Topic.TARGET else a.targets            # each is asked for once; the same words again are the cost
    refs = {Topic.SACRIFICE: (*pay.price.sacrificed, *pay.sacrificed), Topic.DISCARD: pay.discarded, Topic.EXILE_COST: pay.exiled, Topic.TAP_COST: (*pay.price.tapped, *pay.tapped),
            Topic.FIND: _picked(a, "search")}.get(p.topic, ())
    if pay.exiled and p.text.startswith("Select card (selected"):                # a price in cards that the engine puts without saying what for (Araumi)
        refs = pay.exiled
    sought = _picked(a, "search") if re.search(r"\bcards\b.*\(selected [1-9]", p.text) else ()
    if sought and p.may_decline and p.chosen >= len(sought) and _first(p, sought, state) is None:
        return w.NO                                                            # "any number of": what the plan goes on with is there, and no more
    if p.topic is Topic.TAP_COST and refs:                                     # what the plan names, and more of its kind: not what is tapped or given up itself
        own = {r.id for r in (a.source, *pay.sacrificed, *pay.price.sacrificed) if r is not None}
        named = _first(p, refs, state) or next((o for o in p.options if o.key not in own), None)
        return w.choose(named.key) if named is not None else None
    fit = [k.refs for k in a.picks if p.topic in ASKED_AS[k.what]]
    for group in (refs, due, *fit, pay.exiled, pay.discarded,
                  pay.returned, pay.price.sacrificed, pay.sacrificed, pay.tapped, *(k.refs for k in a.picks), a.targets):
        if (o := _first(p, group, state)) is not None:
            return w.choose(o.key)
    return _untapped(p, a, state)


def _picked(a: Action, what: str) -> tuple[Ref, ...]:
    pick = a.pick(what)
    return pick.refs if pick else ()


def _first(p: Prompt, refs: tuple[Ref, ...], state: State | None = None) -> Option | None:
    """By id; a card that was in the library when we decided is known by its name only. What is chosen already is no longer listed."""
    for r in refs:
        if r.id.startswith("stack:"):
            if (o := _on_stack(p, r, state)) is not None:
                return o
            continue
        for o in p.options:
            if o.key == r.id or r.id.startswith("lib:") and o.name == r.name or o.is_player and o.name == r.name:
                return o
    return None


def _on_stack(p: Prompt, r: Ref, state: State | None) -> Option | None:
    """A spell or ability that waits has no id where it is shown, and one where it is asked for: its name tells it, and of several of one
    name its place, for what came later has the higher number."""
    listed = sorted((o for o in p.options if o.name == r.name and not o.is_player), key=lambda o: (len(o.key), o.key))
    if not listed:
        return None
    alike = sorted((int(i.id.split(":")[1]) for i in state.stack if i.card.name == r.name and i.id.startswith("stack:")) if state is not None else ())
    height = int(r.id.split(":")[1])
    return listed[min(alike.index(height) if height in alike else 0, len(listed) - 1)]


def _untapped(p: Prompt, a: Action, state: State) -> w.Answer | None:
    """"Untap up to two lands": those the model takes, in its order; what is chosen already is no longer listed. Asked
    for targets before it is paid for, those that will be tapped for it count as tapped. "Min 5": the rest are any that are offered."""
    card, thing = (find(a.source.name), state.thing(a.source.id)) if a.source else (None, None)
    if card is None:
        return None
    top = state.stack[0] if state.stack else None
    does = top.effects if top is not None and top.trigger and top.card is card else next((b.effects for b in all_abilities(state, thing) if b.key == a.ability), ()) if a.kind is Kind.ACTIVATE and thing else card.cast
    e = next((e for e in does if isinstance(e, Untap) and not e.each), None)
    if e is None:
        return None
    listed = {o.key for o in p.options}
    used = {s.source.id for s in steps_of(a.payment) if isinstance(s, Tap)} | {r.id for r in a.payment.tapped}
    then = state.with_me(battlefield=tuple(replace(t, tapped=True) if t.id in used else t for t in state.me.battlefield))
    best = next((t for t in worth_untapping(then, e, thing) if t.id in listed), None)
    if best is None and (least := re.search(r"min (\d+)\)", p.text)) and p.chosen < int(least[1]):
        return w.choose(p.options[0].key)
    return w.choose(best.id) if best else w.NO


__all__ = ["ASKED_AS", "asked_by", "meant_for", "reply"]
