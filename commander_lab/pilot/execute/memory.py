"""What is kept between prompts: facts of the turn, and our own objects on the stack with the Actions behind them.

The prompt names no X, choice or purpose for a stack object; an Action we sent does. Everything else is read afresh.
"""

from __future__ import annotations

from collections import Counter as Bag
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from ..cards import called, find, vocabulary as v
from ..cards.card import Card
from ..cards.from_grave import SACRIFICED, GivesEncore, encore_of
from ..model.effects import MakeCopies
from ..model.move import paid
from ..cards.words_more import GivesStorm
from ..model.read import Knowledge, bind_commanders, lent_by, levelled, read, remember
from ..model.rules import all_abilities, leave_used, matches
from ..model.state import Action, Item, Kind, Pick, Ref, State, Thing, replace
from ..tactics.facts import words


@dataclass(frozen=True)
class Flying:
    """An object of ours on the stack, as sent."""
    name: str
    is_spell: bool
    item: Item


def still_promised(grants: tuple[v.Grant, ...], there: set[str]) -> tuple[v.Grant, ...]:
    """What was promised to one permanent is kept or void once that has left, also if the same card comes back."""
    return tuple(g for g in grants if not (isinstance(g.gives, v.Trigger) and isinstance(g.what, str)) or g.what in there or g.what in ("ours", v.SELF))


@dataclass
class Memory:
    me: str
    known: Knowledge
    last: State | None = None
    sent: Action | None = None                        # the last action given to the engine and not yet seen to happen
    flying: tuple[Flying, ...] = field(default=())    # the top first
    came: tuple[Thing, ...] = ()                      # entered or were discarded since the stack was last empty: what triggers speak of
    foreseen: tuple[Item, ...] = ()                   # the stack our last step was to lead to
    voices: dict[str, Action] = field(default_factory=dict)       # of a trigger of ours on the stack: the play that decided for it
    begun: Action | None = None                       # sent, and nobody has had priority since: what is asked now is asked to announce it
    before: Knowledge | None = None                   # what we knew when it was sent
    said: tuple[Action, ...] = ()                     # sent since the stack was last empty: they hold the answers for what they set off
    order: tuple[str, ...] = ()                       # whose turns came between our last two, in their order
    since: tuple[str, ...] | None = None              # and since our last one; None before we had one

    @classmethod
    def new(cls, me: str, deck: Iterable[str], commanders: Iterable[str]) -> "Memory":
        return cls(me, Knowledge(deck=Bag(map(called, deck)), commanders=tuple(map(called, commanders))))

    def send(self, action: Action) -> None:
        self.sent = self.begun = action
        self._use(action, True)
        self.before = self.known
        if self.last is not None and action.payment.steps:
            after = paid(self.last, action.payment)
            self.known = replace(self.known, bound=after.bound, used=self.known.used | set(after.used))
        if action.source is not None:
            self.said = (action, *self.said)
            if self.last is not None and action.kind in (Kind.CAST, Kind.LAND) and self.last.zone_of(action.source.id) == "graveyard" \
                    and (card := self.last.thing(action.source.id)) is not None:
                self.known = replace(self.known, used=self.known.used | set(leave_used(self.last, card.card, action.kind is Kind.LAND).used))

    def _turns(self, state: State) -> bool:
        """Is the next turn ours? Known once we had two turns: whoever of those between is still there and came last is before us."""
        if state.mine:
            self.order, self.since = self.since or self.order, ()
        elif self.since is not None and state.active and state.active not in self.since:
            self.since = (*self.since, state.active)
        there = [n for n in self.order if any(o.name == n and o.life > 0 for o in state.others)]
        return bool(there) and there[-1] == state.active

    def undo(self, action: Action) -> None:
        """The engine took this play back: it was no cast, and it is not on the stack."""
        self.sent = self.begun = None
        if self.before is not None:                            # the mana is back where it was
            self.known, self.before = replace(self.known, bound=self.before.bound, used=self.before.used), None
        self._use(action, False)
        self.said = tuple(a for a in self.said if a != action)
        f = next((f for f in self.flying if f.item.action == action), None)
        if f is None:
            return
        self.flying = tuple(g for g in self.flying if g is not f)
        if not f.is_spell:
            return
        k, casts = self.known, dict(self.known.commander_casts)
        if f.item.zone == "command":
            casts[f.name] = max(0, casts.get(f.name, 0) - 1)
        last = max((i for i, c in enumerate(k.our_casts) if c.name == f.name), default=len(k.our_casts))
        self.known = replace(k, casts=k.casts - 1, table_casts=k.table_casts - 1, creature_casts=k.creature_casts - f.item.card.is_creature,
                             our_casts=(*k.our_casts[:last], *k.our_casts[last + 1:]),
                             commander_casts=tuple(sorted(casts.items())))

    def _use(self, action: Action, now: bool) -> None:
        """An ability for once a turn is used up when it is sent, and is there again if the engine takes it back."""
        thing = self.last.thing(action.source.id) if self.last is not None and action.source is not None else None
        if thing is None or action.kind not in (Kind.ACTIVATE, Kind.MANA) or not any(a.key == action.ability and a.per_turn for a in all_abilities(self.last, thing)):     # type: ignore[arg-type]
            return
        k = self.known
        self.known = replace(k, used=k.used | {thing.id} if now else k.used - {thing.id})

    def see(self, req: Any, failed: frozenset[str] = frozenset()) -> State:
        """Read a prompt and bring the turn facts up to date. ``failed``: ids of our spells that were cast and had no effect."""
        self.known = remember(req, self.known.at(req.turn or 0, req.active_player or "", req.step or "", self.me))
        if lent := lent_by(req) - self.known.lent:
            self.known = replace(self.known, lent=self.known.lent | lent)
        state = bind_commanders(read(req, self.known), req.legal.choices)
        if once := _once(state) - self.known.used:
            self.known = replace(self.known, used=self.known.used | once)
            state = replace(state, used=tuple(sorted(self.known.used)))
        last = self.last if self.last is not None and self.last.turn == state.turn else None
        self._count_casts(last, state)
        worn, levels = self.known.hosts, self.known.levels
        self._own_objects(last, state, req.action_type == "GAME_SELECT", failed)
        there = {t.id for t in state.me.battlefield}
        self.known = replace(self.known, grants=still_promised(self.known.grants, there))
        self.known = replace(self.known, hosts=tuple((a, b) for a, b in self.known.hosts if a in there and b in there))
        if self.known.hosts != worn:
            hosts = dict(self.known.hosts)
            state = state.with_me(battlefield=tuple(replace(t, attached=hosts.get(t.id, "")) for t in state.me.battlefield))
        if self.known.levels != levels:
            state = state.with_me(battlefield=tuple(levelled(t, self.known.levels) for t in state.me.battlefield))
        self._bans(last, state, req)
        self.came = (*_new(last, state), *self.came)
        if new := _guests(last, state):
            self.known = replace(self.known, guests=(*self.known.guests, *new.items()))
            state = state.with_me(battlefield=tuple(replace(t, until=new.get(t.id, t.until)) for t in state.me.battlefield))
        self.known = replace(self.known, commander_casts=_most(state.commander_casts, self.known.commander_casts))
        top = self.known.top if last is None or state.me.library_size >= last.me.library_size else ()
        self.known = replace(self.known, top=top, hit=self.known.hit | _hit(last, state))
        state = replace(state, casts=self.known.casts, creature_casts=self.known.creature_casts, table_casts=self.known.table_casts, other_casts=self.known.other_casts, our_casts=self.known.our_casts,
                        commander_casts=self.known.commander_casts, grants=self.known.grants, turns=self.known.turns, owed=self.known.owed, promised=self.known.promised, fresh=float(self.known.coming), hit=self.known.hit,
                        ours_next=self._turns(state), top=tuple(n for n in self.known.top if n in state.unseen), stack=self._linked(state))
        if req.action_type == "GAME_SELECT" and not state.stack:
            self.said = self.came = ()
        self.last = state
        return state

    # ---- counting ------------------------------------------------------------------------------------------------
    def _count_casts(self, last: State | None, now: State) -> None:
        before = Bag((i.card.name, i.mine) for i in (last.stack if last else ()) if i.is_spell)
        here = Bag((i.card.name, i.mine) for i in now.stack if i.is_spell)
        cards = {i.card.name: i.card for i in now.stack}
        k = self.known
        for (name, mine), n in (here - before).items():
            if "storm" in cards[name].keywords or mine and any(isinstance(s, GivesStorm) and matches(s.what, cards[name]) for s, _ in now.statics):
                n = int(before[(name, mine)] == 0)
            k = replace(k, table_casts=k.table_casts + n, casts=k.casts + n * mine,
                        creature_casts=k.creature_casts + n * (mine and cards[name].is_creature),
                        other_casts=k.other_casts if mine else (*k.other_casts, *([cards[name]] * n)),
                        our_casts=(*k.our_casts, *([cards[name]] * n)) if mine else k.our_casts)
        self.known = k

    def _own_objects(self, last: State | None, now: State, priority: bool, failed: frozenset[str]) -> None:
        """Our sent action is on the stack now, or has happened already; objects that left the stack have resolved."""
        action = self.sent
        if priority:                                                              # until then it may still be asking for its costs
            self.sent = self.begun = None
        there = [i for i in reversed(now.stack) if i.mine]                         # what flies already is taken out, the oldest first

        def taken(f: Flying) -> bool:
            i = next((i for i in there if _same(f, i)), None)
            if i is not None:
                there.remove(i)
            return i is not None
        still = [(f, taken(f)) for f in reversed(self.flying)]
        if action is not None and action.source is not None and action.kind in (Kind.CAST, Kind.ACTIVATE) and last is not None:
            thing = last.thing(action.source.id)
            spell = action.kind is Kind.CAST
            ability = None if spell or thing is None else next((a for a in all_abilities(last, thing) if a.key == action.ability), None)
            if thing is not None and taken(new := Flying(thing.card.name, spell, Item(
                    action.source.id, thing.card, True, self.me, ability.effects if ability else (), spell, action,
                    action.targets, thing=thing, zone=last.zone_of(action.source.id)))):
                still.append((new, True))
                self.sent = None
                if spell and last.zone_of(action.source.id) == "command":
                    self._commander_cast(thing.card.name)
        for f, flies in still:
            if flies:
                continue
            if f.is_spell and f.item.id not in failed and now.zone_of(f.item.id) in ("graveyard", "battlefield", "exile"):
                self._resolved(f.item)
                self._worn(f.item)
            elif not f.is_spell and last is not None and now.step != "CLEANUP":
                aside = sum(e.n for e in f.item.effects if isinstance(e, v.ExileThenHand) and isinstance(e.n, int))
                self._worn(f.item)
                self._resolved(f.item)
                self.known = replace(self.known, coming=self.known.coming + min(aside, max(0, last.me.library_size - now.me.library_size)),
                                     promised=self.known.promised + v.promised(f.item.effects))
        self.flying = tuple(f for f, flies in reversed(still) if flies)

    def _bans(self, last: State | None, now: State, req: Any) -> None:
        """What an opponent forbade us for this turn: it leaves the stack and no permanent shows it. A play that the engine offers although
        it would be forbidden says that it did not resolve."""
        here = {i.id for i in now.stack}
        answered = {t.id for i in (last.stack if last else ()) if i.mine for t in i.targets}
        for i in last.stack if last is not None else ():
            if i.mine or i.id in here or i.id in answered:
                continue
            for e in (*(i.card.cast if i.is_spell else ()), *i.effects):
                g = e.gives if isinstance(e, v.Grant) else None
                if isinstance(g, v.Forbid) and (g.who == v.OPPONENTS or g.who == "target" and any(t.name == self.me for t in i.targets)):
                    self.known = replace(self.known, grants=(*self.known.grants, replace(e, gives=replace(g, who=v.YOU))))         # type: ignore[type-var]
        if theirs := [e for e in self.known.grants if isinstance(e.gives, v.Forbid) and e.gives.who == v.YOU and e.gives.action == v.CAST]:
            castable = [t.card for t in now.hand if any(str(c.get("id")) == t.id and str(c.get("action")) == "cast" for c in req.legal.choices or [])]
            self.known = replace(self.known, grants=tuple(e for e in self.known.grants if e not in theirs or not any(matches(e.gives.what, c) for c in castable)))

    def put_on_top(self, names: tuple[str, ...]) -> None:
        """We are putting these back, the first of them topmost. Of several questions about one lot the first says it all."""
        if not set(names) <= set(self.known.top):
            self.known = replace(self.known, top=names)

    def _commander_cast(self, name: str) -> None:
        casts = dict(self.known.commander_casts)
        casts[name] = casts.get(name, 0) + 1
        self.known = replace(self.known, commander_casts=tuple(sorted(casts.items())))

    def _resolved(self, item: Item) -> None:
        """What holds from now on and no board shows. An ability gives leave or a turn as a spell does; what else it owes is counted where it is seen to go."""
        for e in item.card.cast if item.is_spell else [e for e in item.effects if isinstance(e, (v.Grant, v.ExtraTurn, GivesEncore))]:
            if isinstance(e, v.Grant):
                if e.what == "target" and isinstance(e.gives, v.CastFromGraveyard):
                    if not item.targets:
                        continue
                    e = replace(e, gives=replace(e.gives, what=v.Filter(name=item.targets[0].name)))
                elif e.what == "target" and isinstance(e.gives, v.Trigger):                 # promised to one permanent (Saffi Eriksdotter)
                    if not item.targets:
                        continue
                    e = replace(e, what=item.targets[0].id, by=item.card.name if e.by else "")
                self.known = replace(self.known, grants=(*self.known.grants, e))
            elif isinstance(e, GivesEncore) and item.targets:
                self.known = replace(self.known, grants=(*self.known.grants, encore_of(item.targets[0].name, find(item.targets[0].name).cost)))
            elif isinstance(e, v.ExtraTurn):
                self.known = replace(self.known, turns=(e.lose_after, *self.known.turns))
            elif isinstance(e, v.NextUpkeep):
                self.known = replace(self.known, owed=(*self.known.owed, *(x.unless_paid for x in e.effects if isinstance(x, v.LoseGame))), promised=self.known.promised + v.promised((e,)))
            elif isinstance(e, v.Search) and e.to == v.TOP and item.action and (p := item.action.pick("search")):
                self.known = replace(self.known, top=tuple(r.name for r in p.refs))

    def _worn(self, item: Item) -> None:
        """An Aura that came, or an ability that attaches: what it was put on is there for as long as both are."""
        what = item.card.cast if item.is_spell else item.effects
        if not item.is_spell and any(isinstance(e, v.PutCounters) and e.kind == "level" for e in what):
            self.known = replace(self.known, levels=(*self.known.levels, item.id))
        if item.targets and any(isinstance(e, v.Attach) for e in what):
            hosts = {a: b for a, b in self.known.hosts if a != item.id}
            self.known = replace(self.known, hosts=(*hosts.items(), (item.id, item.targets[0].id)))

    def _cause(self, card: Card) -> Thing | None:
        """What a trigger of this card speaks of, if only one thing that came fits."""
        about = {t.id: t for trig in card.triggers if trig.when in (v.ENTERS, v.DISCARDED) and isinstance(trig.what, v.Filter)
                 for t in self.came if matches(trig.what, t.card, thing=t, whose=v.YOU, asker=card)}
        return next(iter(about.values())) if len(about) == 1 else None

    def _linked(self, state: State) -> tuple[Item, ...]:
        """Our objects on the stack with the Actions that made them; what storm made lies above the spell it copies."""
        left = list(reversed(self.flying))
        out: list[Item] = []
        voices, self.voices = self.voices, {}
        expected = [e for e in reversed(self.foreseen) if e.mine and not e.is_spell]
        for i in reversed(state.stack):
            f = next((f for f in left if i.mine and _same(f, i)), None)
            if f is not None:
                left.remove(f)
                gone = f.is_spell and state.zone_of(f.item.id) in ("graveyard", "exile", "battlefield")          # the card is there: a copy is left
                thing = (None if f.is_spell else state.thing(f.item.id)) or f.item.thing or i.thing                  # by the id we sent: two may have one name
                i = replace(i, id=f.item.id, action=f.item.action, thing=thing, zone=f.item.zone, targets=i.targets or f.item.targets,
                            is_copy=gone)
            elif i.mine and i.is_spell and "storm" in i.card.keywords:
                i = replace(i, is_copy=True)
            elif i.mine and out and out[0].is_spell and out[0].card is i.card and "storm" in i.card.keywords:
                i = replace(i, effects=(MakeCopies(out[0], self.known.table_casts - 1),))        # type: ignore[arg-type]
            elif i.mine and not i.is_spell:
                by = voices.get(i.id) or next((a for a in self.said if any(p.of == i.card.name for p in a.picks)), None) or next(
                    (a for a in self.said if a.kind is Kind.CAST and a.source and a.source.name == i.card.name), None) or next(iter(self.said), None)
                if by is not None:                                                  # it stays the voice of the play that set it off, whatever is played above it
                    self.voices[i.id] = by
                e = next((e for e in expected if e.card is i.card and e.effects == i.effects), None)
                if e is not None:
                    expected.remove(e)
                if by is not None and by.kind is Kind.CAST and by.source and by.source.name == i.card.name and i.thing and not state.zone_of(by.source.id):
                    by = replace(by, source=i.thing.ref)                            # a card with two sides has a new id once it is there: X is still its own
                i = replace(i, trigger=True, action=by or _told(i, state), cause=i.cause or self._cause(i.card) or e and e.cause and _here(e.cause, state))
            out.insert(0, i)
        return _aimed_at_the_stack(tuple(out), state)


def _aimed_at_the_stack(stack: tuple[Item, ...], state: State) -> tuple[Item, ...]:
    """The engine names a spell that is aimed at by the id of its card, but shows the spell itself without one: the next below of that name."""
    known = {t.id for s in (state.me, *state.others) for t in (s, *s.battlefield, *s.graveyard)}

    def meant(k: int, r: Ref) -> Ref:
        below = next((i for i in stack[k + 1:] if i.card.name == r.name), None) if r.id not in known else None
        return Ref(below.id, r.name) if below is not None else r
    return tuple(replace(i, targets=tuple(meant(k, r) for r in i.targets), named=tuple(r.id for r in i.targets)) if i.targets else i for k, i in enumerate(stack))


def _here(t: Thing, state: State) -> Thing:
    """As it is now; a card that had no id yet when it was foreseen, by its name. What came back at once has the id it had: it is not new."""
    return state.thing(t.id) or next((b for b in state.me.battlefield if b.card is t.card), t)


def _same(f: Flying, i: Item) -> bool:
    """One object: the card and, of an ability, what it does; a trigger of the same card is another. Unread words tell nothing."""
    unread = not i.effects or not f.item.effects or any(isinstance(e, v.Unsaid) and not e.trifle for e in i.effects)
    return f.name == i.card.name and f.is_spell == i.is_spell and (i.is_spell or unread or i.effects == f.item.effects)


def _new(last: State | None, now: State) -> tuple[Thing, ...]:
    """What came onto a battlefield, or out of our hand into our graveyard."""
    if last is None:
        return ()
    there = {t.id for s in (last.me, *last.others) for t in s.battlefield}
    held = {t.id for t in last.hand}
    return (*(t for s in (now.me, *now.others) for t in s.battlefield if t.id not in there), *(t for t in now.me.graveyard if t.id in held))


def _guests(last: State | None, now: State) -> dict[str, str]:
    """What an effect of ours that is over by now has brought for this turn only, and where it goes at the end of it."""
    if last is None:
        return {}
    left = {i.id for i in now.stack}
    ends = {to for i in last.stack if i.mine and i.id not in left for e in words(i.card.cast if i.is_spell else i.effects) if (to := _leaves_to(e))}
    ours = {t.id for t in last.me.battlefield}
    return {t.id: next(iter(ends)) for t in now.me.battlefield if t.id not in ours} if len(ends) == 1 else {}


def _leaves_to(e: v.Effect) -> str:
    if isinstance(e, v.GainControl):
        return "gone" if e.lasts == v.TURN else ""
    return "" if not isinstance(e, (v.Return, v.MakeToken)) or not e.but.until else SACRIFICED if e.but.until == SACRIFICED else "exile"


def _told(item: Item, state: State) -> Action | None:
    """Of a trigger nobody planned: the mode, as far as the kind of its target tells it."""
    modes = next((e.modes for e in item.effects if isinstance(e, v.Choose)), ())
    if not modes or not item.targets:
        return None
    there = any(t.id == item.targets[0].id for s in (state.me, *state.others) for t in s.battlefield)
    fit = [k for k, effects in enumerate(modes) for e in effects[:1] if there == (v.BATTLEFIELD in getattr(e, "zones", (v.BATTLEFIELD,)))]
    return Action(Kind.ANSWER, Ref("", item.card.name), picks=(Pick("mode", word=str(fit[0]), of=item.card.name),)) if len(fit) == 1 else None


def _once(state: State) -> frozenset[str]:
    """Triggers for once a turn that we see on the stack. The stack names the card only: of two alike nobody can say which it was."""
    bearers = Bag(t.card.name for t in state.me.battlefield)
    return frozenset(f"once:{t.id}:{trig.when}" for i in state.stack if i.mine and not i.is_spell and bearers[i.card.name] == 1
                     for t in state.me.battlefield if t.card.name == i.card.name for trig in t.card.triggers if trig.once and trig.effects == i.effects)


def _hit(last: State | None, now: State) -> frozenset[str]:
    """Whom our attackers reached: the combat seen last is over, and nobody had blocked."""
    if last is None or not now.mine or not last.combat or now.combat and now.step in ("DECLARE_ATTACKERS", "DECLARE_BLOCKERS"):
        return frozenset()
    struck = {t.id for t in last.me.battlefield if (t.power if t.power is not None else t.card.power or 0) > 0}
    return frozenset(a.whom for a in last.combat if a.attacker.id in struck and not a.blockers and any(o.name == a.whom for o in now.others))


def _most(a: tuple[tuple[str, int], ...], b: tuple[tuple[str, int], ...]) -> tuple[tuple[str, int], ...]:
    names = {n for n, _ in (*a, *b)}
    return tuple(sorted((n, max(dict(a).get(n, 0), dict(b).get(n, 0))) for n in names))
