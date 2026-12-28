"""A plan carried out as the link sends it: ids as the engine gives them, prices told before they are paid, questions put to ``reply``."""

from collections import Counter

from commander_lab.pilot.cards import find
from commander_lab.pilot.execute.bind import bind
from commander_lab.pilot.execute.reply import asked_by, reply
from commander_lab.pilot.execute.send import entries, start
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.effects import Scene
from commander_lab.pilot.model.state import Action, Kind, Pick, Ref, State, Thing, UNKNOWN, replace
from commander_lab.pilot.tactics.planner import in_order
from commander_lab.pilot.wire import answers as w
from commander_lab.pilot.wire.prompts import Ask, Option, Prompt, Topic

COSTS = {"sacrificed": Topic.SACRIFICE, "discarded": Topic.DISCARD, "exiled": Topic.EXILE_COST, "returned": Topic.TARGET, "tapped": Topic.TAP_COST}
CHOICES = {"search": Topic.FIND, "discard": Topic.DISCARD, "sacrifice": Topic.SACRIFICE, "target": Topic.TARGET, "copy": Topic.TARGET, "put": Topic.TARGET,
           "untap": Topic.TARGET, "imprint": Topic.FIND}
SETTLED = {"order", "none", "colour", "cast it"}                       # asked in other forms: by the order foreseen, or with the mana


def renamed(state: State, count: list[int], needed: str) -> State:
    """What was found or made has the id the engine gave it, wherever it lies and wherever the stack speaks of it. What was milled has a
    name now: none the plan speaks of."""
    fallen = [n for n in sorted(state.unseen) if n not in needed][:state.milled]
    if len(fallen) == state.milled:
        state = replace(state, milled=0, unseen=state.unseen - set(fallen),
                        me=replace(state.me, graveyard=(*state.me.graveyard, *(Thing(f"lib:{n}", find(n)) for n in fallen))))
    new: dict[str, str] = {}

    def named(t: Thing | None) -> Thing | None:
        if t is None or not t.id.startswith(("lib:", "token:")):
            return t
        if t.id not in new:
            count[0] += 1
            new[t.id] = f"e{count[0]}"
        return replace(t, id=new[t.id])
    me = state.me
    me = replace(me, battlefield=tuple(map(named, me.battlefield)), graveyard=tuple(map(named, me.graveyard)), exile=tuple(map(named, me.exile)))
    hand = tuple(map(named, state.hand))
    stack = tuple(replace(i, thing=named(i.thing), cause=named(i.cause), id=new.get(i.id, i.id), source=new.get(i.source, i.source)) for i in state.stack)
    return replace(state, me=me, hand=hand, stack=stack)


class Questions:
    """The prompts of one play, or of one object that resolves, each with everything on the list that may lie there."""

    def __init__(self, state: State, a: Action) -> None:
        self.state, self.a = state, a
        self.asked: Counter[Topic] = Counter()

    def listed(self, topic: Topic) -> list[Option]:
        s = self.state
        zones = [s.hand, *(z for o in (s.me, *s.others) for z in (o.battlefield, o.graveyard, o.exile))]
        out = [Option(t.id, t.card.name) for z in zones for t in z] + [Option(i.id, i.card.name) for i in s.stack]
        if topic is Topic.FIND:
            out += [Option(f"q{k}", n) for k, n in enumerate(sorted(s.unseen))]
        return out + [Option(o.id, o.name, is_player=True) for o in (s.me, *s.others)] if topic is Topic.TARGET else out

    def put(self, topic: Topic, refs: tuple[Ref, ...], what: str) -> None:
        """One question for each; what is chosen is no longer on the list."""
        options = self.listed(topic)
        for r in refs:
            if r.id == UNKNOWN.id:
                return                                                 # which card it is, is seen only then
            meant = next((o for o in options if o.key == r.id), None) or next(
                (o for o in options if o.name == r.name and (o.is_player or o.key[0] == "q")), None)
            assert meant is not None, f"{self.a}: {what} {r} is nowhere"
            self.says(topic, Ask.ONE_OF, w.choose(meant.key), options=tuple(options))
            options.remove(meant)

    def says(self, topic: Topic, ask: Ask, wanted: object, **more: object) -> None:
        said = reply(Prompt(ask, topic, **more), self.a, self.state, self.asked[topic])                       # type: ignore[arg-type]
        assert said == wanted, f"{self.a}: {topic.value}, said {said}, meant {wanted}"
        self.asked[topic] += 1

    def pick(self, k: Pick) -> None:
        if k.what == "may":
            self.says(Topic.MAY, Ask.YES_NO, w.YES if k.word == "yes" else w.NO, text="Do it?")
        elif k.what == "enter paying":
            self.says(Topic.PAY_TO_ENTER, Ask.YES_NO, w.YES if k.word == "yes" else w.NO)
        elif k.what == "name":
            self.says(Topic.CARD_NAME, Ask.ONE_OF, w.spell_out(k.word))
        elif k.what == "mode":
            for n, m in enumerate(int(c) for c in k.word.split(",") if c):
                self.says(Topic.MODE, Ask.ONE_OF, w.choose(f"m{m}"), chosen=n, options=tuple(Option(f"m{i}", f"{i + 1}. words") for i in range(6)))
        elif k.what in CHOICES:
            self.put(CHOICES[k.what], k.refs, k.what)
        else:
            assert k.what in SETTLED, f"nobody asks {k}"


def played(state: State, a: Action) -> None:
    """What the engine asks before the play is on the stack: X, the targets, then what is given up for it."""
    own = asked_by(replace(state, stack=()), a, False)
    assert own is not None and a.source is not None
    q = Questions(state, own)
    if a.x:
        q.says(Topic.X, Ask.AMOUNT, w.amount(a.x), high=999)
    q.put(Topic.TARGET, a.targets, "a target")
    if a.kind in (Kind.CAST, Kind.ACTIVATE):                           # a mana ability gives up all of its kind, or itself
        for part, topic in COSTS.items():
            q.put(topic, tuple(r for r in getattr(a.payment, part) if r.id != a.source.id), part)
    if a.kind is Kind.LAND:
        for k in own.picks:
            q.pick(k)


def resolves(state: State) -> None:
    """What is asked while the top of the stack resolves."""
    top = state.stack[0]
    if not top.mine or top.action is None:
        return
    here = replace(state, stack=(replace(top, trigger=bool(Scene(top).asks)), *state.stack[1:]))
    a = asked_by(here, None, True)
    if a is None:
        return
    may = a.pick("may")
    for k in a.picks:
        if k.what == "may" or may is None or may.word == "yes":
            Questions(here, a).pick(k)


def as_sent(state: State, steps: tuple[Action, ...]) -> tuple[State, int]:
    """The end of the plan, and how many prices were paid while something resolved: each must have been sent with the play before it."""
    state, count, due, paid, needed = in_order(state), [0], [], 0, str(steps)
    for a in steps:
        if a.kind is not Kind.PASS:
            a = bind(a, state)
            if a.source is not None:
                played(state, a)
            own = list(entries(a.payment, state))
            sent = [e for e in start(a, True, None, state).get("mana_plan", "").split(",") if e]
            assert sent[:len(own)] == own, (str(a), sent, own)
            due = sent[len(own):]
        elif state.stack:
            resolves(state)
        after = apply(state, a)
        for p in after.prices[len(state.prices):]:
            need = list(entries(p, state))
            assert due[:len(need)] == need, f"{a}: paid with {need}, but told the engine {due}"
            due, paid = due[len(need):], paid + 1
        state = renamed(after, count, needed)
    return state, paid


__all__ = ["as_sent"]
