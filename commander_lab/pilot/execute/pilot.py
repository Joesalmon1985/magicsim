"""The plan in progress and the action in progress. Between them they answer every prompt.

    plan:    NONE -> ACTIVE -> DONE | BROKEN(reason) -> NONE
    action:  SENT -> asked* -> on the stack -> resolved | UNDONE

At each priority the position is compared with the one foreseen. While they agree nothing is thought over again.
"""

from __future__ import annotations

from collections import Counter as Bag
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, fields
from dataclasses import replace as fresh_copy
from enum import Enum
from random import Random
from typing import Any, TypeVar

from ..budget import Bank, Spent
from ..cards import called, find
from ..cards.card import cost_of
from ..cards.text import effects_said
from ..cards.vocabulary import Counter
from ..decks import DECKS, deck_from
from ..learn.record import Offer, Record, Seen
from ..model.actions import Refused, actions
from ..model.apply import apply
from ..model.compare import differences, draw_step
from ..model.pay import pay
from ..model.state import Action, Kind, PASS, Ref, State, UNNAMED, replace
from ..strategy import choose, inclined, worth
from ..tactics import Aim, Plan, complete, plans
from ..tactics.defence import attacks, blocks
from ..tactics.priced import price
from ..tactics.planner import later
from ..tactics.small import on_top, spent_later
from ..wire import answers as w
from ..wire.prompts import Ask, Option, Prompt, Topic, parse
from ..wire.stops import AGAIN, END, Stop
from .bind import bind
from .cause import cause_of
from .memory import Memory
from .mend import Verdict, judged
from .reply import asked_by, meant_for, reply
from .send import floated_first, is_offered, made_first, pays_for_itself, start
from .rounds import Rounds
from .unplanned import CHOSEN_AT_ONCE, EXPECTED, REPEATED, decided, plain, unplanned, weighed


# where a play shows what it did; tapped or untapped permanents, mana and life only tell how it was paid
T = TypeVar("T")
PATIENCE = 3                                                       # times the same plan may break in one turn
OUTCOME = frozenset({"stack", "hand", "graveyard", "library", "command zone"})


class Phase(Enum):
    NONE = "none"
    ACTIVE = "active"
    DONE = "done"
    BROKEN = "broken"


@dataclass
class Progress:
    """The plan we follow. ``at``: the step to come. ``foreseen``: the position after the step sent last. ``had``: what was
    ``complete`` when it was made."""
    phase: Phase = Phase.NONE
    plan: Plan | None = None
    at: int = 0
    foreseen: State | None = None
    had: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Sent:
    """A step on its way, of a plan or not: compared with what came of it as soon as that can be seen."""
    action: Action
    before: State
    foreseen: State


@dataclass
class Counts:
    prompts: int = 0
    unplanned: Bag = field(default_factory=Bag)                    # by topic
    broken: Bag = field(default_factory=Bag)                       # by what differed
    plans: int = 0
    undone: int = 0
    lost: int = 0                                                  # answers a plan held that did not reach the question: must stay 0
    not_offered: int = 0                                           # plays the model allowed and the engine did not
    kept: int = 0                                                  # steps played without thinking again
    judged: Bag = field(default_factory=Bag)                       # what a difference meant for the plan in progress: see mend.py
    stops: Bag = field(default_factory=Bag)                        # windows we asked for
    unknown: Bag = field(default_factory=Bag)                      # cards of our deck by names the table does not have: must stay empty
    seen: Bag = field(default_factory=Bag)                         # of our steps: as foreseen, differs, beyond the model


def _in_our_words(p: Prompt) -> Prompt:
    """The engine writes some cards' names another way than we do."""
    return fresh_copy(p, options=tuple(fresh_copy(o, name=called(o.name)) for o in p.options), names=frozenset(map(called, p.names)), seen=tuple(map(called, p.seen)))


class Pilot:
    def __init__(self, me: str, deck: Iterable[str], commanders: Iterable[str], seed: str = "",
                 aim: Aim | None = None) -> None:
        self.memory = Memory.new(me, deck, commanders)
        ours = self.memory.known.deck
        self.deck = deck_from(self.memory.known.commanders, ours, sum(k for n, k in ours.items() if find(n).is_land))
        self.weights = inclined(self.deck.style)
        self.aim = aim
        self.random = Random(f"{seed}:{me}")
        self.progress = Progress()
        self.counts = Counts()
        self.record: Record = Record()
        self.sent: Sent | None = None
        self.seen: Seen | None = None                              # what was found out about it at this prompt
        self.current: Action | None = None                         # whose prompts we answer
        self.asked: Bag = Bag()
        self.attacked = ""                                         # whom the attacker just named attacks
        self.attacks: tuple[tuple[str, str], ...] | None = None    # attackers still to be named, and whom each attacks
        self.offered: dict[str, Option] = {}                       # what the engine lets us play at this prompt
        self.decided: tuple[str, Action] | None = None              # for our trigger that resolves next: its id, and what we shall say
        self.exact = False                                         # this bridge carries out a payment to the letter
        self.unknown: tuple[str, ...] = ()                         # cards of our deck without a description, or not of our list, seen first at this prompt
        self.blocked = ""                                          # what is not tried again this turn, found at this prompt
        self._refused: tuple[tuple[int, str], Refused] = ((0, ""), frozenset())
        self._tried: set[tuple[tuple[int, str], str, str, Ref]] = set()          # when, against what, and with what
        self._begun: tuple[tuple[int, str, int], set[tuple[str, tuple]]] = (0, "", 0), set()       # plans begun this turn, and from where
        self._breaks: tuple[tuple[int, str, int], Bag] = (0, "", 0), Bag()                 # how often a plan broke this turn
        self._meant: tuple[tuple[int, str], dict[str, float]] = ((0, ""), {})
        self.bank = Bank()                                         # of thinking, for a turn
        self.rounds = Rounds()
        self.spent = False                                         # the thinking for this prompt had to stop

    def _strange(self, state: State) -> None:
        """A card of one of our decks that we have no description for is guessed at from its text, and one that is in our hand but not on our
        list goes by another name: either is a fault of ours, said once in the game's record."""
        if self.deck not in DECKS:
            return
        ours = self.memory.known.deck
        found = {n for n in ours if not find(n).known} if self.counts.prompts == 1 else set()
        found |= {t.card.name for t in state.hand if not t.token and (not t.card.known or t.card.name not in ours and t.card.name not in self.deck.commanders)}
        self.unknown = tuple(sorted(found - set(self.counts.unknown)))
        self.counts.unknown.update(self.unknown)

    def stop(self, offered: bool) -> Stop | None:
        """How far the pass just decided goes. ``offered``: the engine lets us play something now."""
        state = self.memory.last
        if state is None or state.mine or not state.ours_next or not offered:
            return None
        if state.step == "POSTCOMBAT_MAIN" and not state.stack:
            return END
        return AGAIN if state.step == "END_TURN" and len(state.stack) == 1 and state.stack[0].mine else None

    # ---- every prompt --------------------------------------------------------------------------------------------
    def answer(self, req: Any) -> w.Answer:
        self.counts.prompts += 1
        self.record, self.seen, self.blocked, self.unknown, self.spent = Record(), None, "", (), False
        before = self.bank.used, self.bank.now
        said = self._answer(req)
        work = int(self.bank.used - (before[0] if before[1] == self.bank.now else 0.0))
        self.record = replace(self.record, work=work, out_of_time=self.spent, seen=self.seen, blocked=self.blocked, unknown=self.unknown)
        return said

    def _answer(self, req: Any) -> w.Answer:
        prompt = _in_our_words(parse(req))
        self.exact = w.numbered(req)
        told = w.outcomes(req)
        if self.current is not None and self.current.source is not None:
            back = next((o for o in told if o.undone and o.id == self.current.source.id), None)
            if back is not None:
                self._undone(self.current, back.why)
        state = self.memory.see(req, frozenset(o.id for o in told if o.failed))
        self._strange(state)
        if prompt.ask is not Ask.ATTACKERS and prompt.topic is not Topic.TARGET:
            self.attacks = None
        if prompt.ask is not Ask.PRIORITY:
            state = self._with_decided(state)
        if prompt.ask is Ask.PRIORITY:
            self.offered = {o.key: o for o in prompt.options}
            return self._priority(state)
        if prompt.ask is Ask.ATTACKERS:
            if self.attacks is None:                                                    # decided once for all; with several to attack it asks again after each
                offers = self._in_time(state, lambda: attacks(state, self.deck, frozenset(o.key for o in prompt.options)))
                if offers is None:
                    return w.NO
                plan = self._fight("attack", offers)
                self.attacks = tuple((a.id, whom.name) for a, whom in zip(plan.steps[0].targets[::2], plan.steps[0].targets[1::2]))
            able = [(i, name) for i, name in self.attacks if prompt.option(i)]
            self.attacked = able[0][1] if able else ""
            self.record = replace(self.record, kind="attack", action=f"attack {self.attacked} with {able[0][0]}" if able else "no more attacks")
            self.attacks = tuple(able[1:])
            # All still to come: the bridge names one after the other and then ends the attack, unless it is asked whom one attacks.
            return {"attackers": ",".join(i for i, _ in able)} if able else w.NO
        if prompt.ask is Ask.BLOCKERS:
            offers = self._in_time(state, lambda: blocks(state, self.deck, frozenset(o.key for o in prompt.options)))
            if offers is None:
                return w.NO
            plan = self._fight("block", offers)
            to = plan.steps[0].targets
            return w.block([(b.id, a.id) for b, a in zip(to[::2], to[1::2])]) if to else w.NO
        return self._question(prompt, state)

    def _in_time(self, state: State, think: Callable[[], T]) -> T | None:
        """Within what this turn has left for it. None: it did not come to an end."""
        try:
            with self.bank.purse(state.turn):
                return think()
        except Spent:
            self.spent = True
            return None

    def _fight(self, kind: str, offered: tuple[Plan, ...]) -> Plan:
        """Attacks and blocks are plans like all others."""
        k = choose(offered, self.weights, self.random.random(), self.aim)
        self.record = Record(kind=kind, plan=offered[k].name, aim=offered[k].aim.value, action=str(offered[k].steps[0]), chosen=k, offers=self._shown(offered))
        return offered[k]

    def _shown(self, offered: tuple[Plan, ...]) -> tuple[Offer, ...]:
        return tuple(Offer(p.aim.value, p.name, tuple(map(str, p.steps)), p.certain, round(worth(p, self.weights), 3), p.features.vector()) for p in offered)

    def _question(self, p: Prompt, state: State) -> w.Answer:
        if p.topic is Topic.TRIGGER_ORDER and (o := self._lowest(p, state)) is not None:
            self.record = Record(kind="answer", action=f"{o.name} first", topic=p.topic.value)
            return w.choose(o.key)
        a = asked_by(state, self.current, self.memory.sent is None)
        if a is not None and (said := reply(p, a, state, self.asked[p.topic], self.sent.before if self.sent is not None else None)) is not None:
            self.asked[p.topic] += 1
            self.record = Record(kind="answer", action=str(a), topic=p.topic.value)
            return said
        if (done := self._foreseen_done(p, state)) is not None:
            self.record = Record(kind="answer", action="as foreseen", topic=p.topic.value)
            return w.YES if done else w.NO
        if p.topic is Topic.DRAWN_GAME:
            self.record = Record(kind="answer", action="no draw", topic=p.topic.value)
            return w.YES if self.rounds.drawn(state) else w.NO
        if p.ask is Ask.YES_NO and self.rounds.enough(state):
            self.record = Record(kind="answer", action="it has gone round often enough", topic=p.topic.value)
            return w.NO
        if p.topic is Topic.PAY_TAX and self._wins_without(state):
            self.record = Record(kind="answer", action="the mana is for the win", topic=p.topic.value)
            return w.NO
        if p.topic is Topic.TARGET and self.attacked and (o := p.named(self.attacked)):
            return w.choose(o.key)
        if p.topic is Topic.TO_TOP:
            self.memory.put_on_top(tuple(on_top(state, self.deck, [o.name for o in p.options], later(self.deck))))
        counted = p.topic not in EXPECTED | REPEATED
        lost = next((str(k) for k in (a.picks if a is not None else ()) if meant_for(k, p)), "")
        self.counts.lost += bool(lost)
        said = self._in_time(state, lambda: weighed(p, state, self.deck, self.asked[p.topic])) if counted else None
        if said is not None and not (said == w.NO and self._cancels(p)):
            self.asked[p.topic] += 1
            self.rounds.agreed(state, said == w.YES)
            self.record = Record(kind="weighed", topic=p.topic.value, lost=lost)
            return said
        if counted:
            self.counts.unplanned[p.topic.value] += 1
        self.record = Record(kind="unplanned", topic=p.topic.value, counted=counted, lost=lost)
        said = self._in_time(state, lambda: unplanned(p, state, self.deck)) or plain(p, state)
        self.rounds.agreed(state, said == w.YES)
        return said

    def _cancels(self, p: Prompt) -> bool:
        """A play of ours is being announced, so "no" takes the whole of it back: the card was read without the target or the price it asks
        for. Only a further target may be left out."""
        sent = self.memory.begun
        return sent is not None and sent.kind in (Kind.CAST, Kind.ACTIVATE) and p.ask is Ask.ONE_OF and p.topic in CHOSEN_AT_ONCE \
            and not (p.topic is Topic.TARGET and self.asked[p.topic])

    def _foreseen_done(self, p: Prompt, state: State) -> bool | None:
        """"You may", asked by a trigger of ours in the middle of a plan: whether the position the plan goes on from has it done."""
        s = self.sent
        if p.ask is not Ask.YES_NO or self.progress.phase is not Phase.ACTIVE or s is None or s.action is not PASS or s.foreseen.stopped:
            return None
        if not state.stack or not state.stack[0].trigger or not s.before.stack or s.before.stack[0].id != state.stack[0].id:
            return None
        return any(getattr(s.foreseen, f.name) != getattr(s.before, f.name) for f in fields(State) if f.name != "stack")

    def _wins_without(self, state: State) -> bool:
        """An opponent asks for mana that the rest of a winning plan needs: they get what they get. Not if a spell asks: that counters ours."""
        plan, top = self.progress.plan, state.stack[0] if state.stack else None
        if plan is None or self.progress.phase is not Phase.ACTIVE or not plan.after.won or top is None or top.mine or top.is_spell or any(isinstance(e, Counter) for e in top.effects):
            return False
        return spent_later(plan.steps[self.progress.at:], state)

    def _lowest(self, p: Prompt, state: State) -> Option | None:
        """Of triggers that come at once: the one that lies lowest in the position foreseen, of those not on the stack yet."""
        left = [i for i in reversed(self.sent.foreseen.stack) if i.mine] if self.sent is not None else []
        for i in state.stack:
            if i.mine and (same := next((j for j in left if j.card is i.card and (j.is_spell or j.effects == i.effects)), None)):
                left.remove(same)
        fit = [o for i in left[:1] for o in p.options if o.name == i.card.name]
        return next((o for o in fit if effects_said(left[0].card, o.text) == left[0].effects), fit[0] if fit else None)

    # ---- priority ------------------------------------------------------------------------------------------------
    def _priority(self, state: State) -> w.Answer:
        waits = self._compare(state)
        if state.stack and not state.stack[0].mine:                             # an opponent acts: our plan waits
            return self._think(state)
        if self.progress.phase is Phase.ACTIVE:
            if not waits and self._comes_between(state):
                plan = self.progress.plan
                self.record = Record(kind="step", plan=plan.name if plan else "", action="pass, for what came between", step=self.progress.at, steps=len(plan.steps) if plan else 0)
                return self._send(PASS, state, follow=False)                     # the plan stands where it stood
            return self._send(PASS, state) if waits else self._next(state)      # waits: something of theirs resolved, ours has not yet
        return self._think(state)

    def _compare(self, state: State) -> bool:
        """Hold what came of the last step against the model. True: it has not happened yet, what they put above it comes first."""
        s, go = self.sent, self.progress
        if s is not None:
            if s.action is PASS and not self._differs(s.before, state):
                return True
            self.sent = None
            expected = draw_step(s.foreseen, s.before, state)
            if expected.stopped is UNNAMED:                                     # all but the names of the cards drawn is foreseen, and compared
                expected = replace(expected, stopped="")
            chancy = bool(s.foreseen.luck or s.foreseen.lots)                    # in this very step: what came of it we see now
            differ = () if expected.stopped else self._differs(expected, state)
            word = "beyond" if expected.stopped else "by chance" if chancy else "differs" if differ else "as foreseen"
            self.seen = Seen(word, str(s.action) + (f" {s.before.stack[0].card.name}" if s.action is PASS else ""),
                             cause_of(s.before, expected, state, differ), differ)
            self.counts.seen[word] += 1
            made = s.action if s.action is not PASS else s.before.stack[0].action if s.before.stack else None
            if chancy and go.phase is Phase.ACTIVE:
                self.progress = go = Progress(Phase.DONE)
            elif made is not None and not s.foreseen.stopped and any(d.split(":")[0] in OUTCOME for d in differ):
                # it did something else: not the same again this turn. A draw that came is no such case: what is missing went another way
                self._refuse(made)
        if go.phase is Phase.ACTIVE and go.foreseen is not None:
            on = go.foreseen.stopped is UNNAMED and go.plan is not None and go.at < len(go.plan.steps)        # it goes on without knowing them
            if go.foreseen.stopped and not on:
                self.progress = Progress(Phase.DONE)
            elif (differ := self._differs(go.foreseen, state)) and not self._comes_between(state) and not self._came_already(state) and not self._goes_on(state):
                self._break(differ)
        return False

    def _comes_between(self, state: State) -> bool:
        """A trigger of ours that was not foreseen lies above what was (a rule of the game, a designation, what the model does not read): it
        resolves first, and then the position is held against the plan. What is known of it may already end the plan."""
        go, n = self.progress, len(state.stack) - len(self.progress.foreseen.stack) if self.progress.foreseen is not None else 0
        if go.plan is None or go.foreseen is None or n <= 0 or not all(i.mine and i.trigger for i in state.stack[:n]):
            return False
        now = state
        for _ in range(n):
            after = apply(now, PASS)
            now = replace(now, stack=now.stack[1:]) if after.stopped else after                # what we cannot read is seen once it has resolved
        return (not self._differs(go.foreseen, now) or judged(go.plan, go.at, go.foreseen, now)[0] is not Verdict.ENDS)

    def _came_already(self, state: State) -> bool:
        """What our next pass was to bring has happened while an opponent's object resolved, as foreseen: a lock that counters by a trigger
        does it before we pass. The plan goes on behind that pass."""
        go = self.progress
        if go.plan is None or go.foreseen is None or go.at >= len(go.plan.steps) or go.plan.steps[go.at] is not PASS \
                or not go.foreseen.stack or not go.foreseen.stack[0].mine:
            return False
        after = apply(go.foreseen, PASS)
        if after.stopped or self._differs(after, state):
            return False
        self.progress = replace(go, at=go.at + 1, foreseen=after)
        return True

    def _goes_on(self, state: State) -> bool:
        """The rest of the plan leads where it was to lead, whatever differs. With more than was foreseen it is thought over all the same."""
        go = self.progress
        if go.plan is None or go.foreseen is None:
            return False
        verdict, plan = judged(go.plan, go.at, go.foreseen, state)
        self.counts.judged[verdict.value] += 1
        if verdict in (Verdict.ENDS, Verdict.BETTER):
            return False
        self.progress = replace(go, plan=plan, foreseen=state)
        return True

    @staticmethod
    def _differs(foreseen: State, state: State) -> tuple[str, ...]:
        locks = {(s, who) for s, who in state.statics if who != state.me.name} - set(foreseen.statics)
        return (*differences(foreseen, state), *(("the table: a new lock",) if locks else ()))

    def _next(self, state: State) -> w.Answer:
        go = self.progress
        assert go.plan is not None
        if go.at >= len(go.plan.steps) or not (state.stack or go.plan.after.won) and complete(state, self.deck) - go.had:      # better than it was made for
            self.progress = Progress(Phase.DONE)
            return self._think(state)
        step = go.plan.steps[go.at]
        step = PASS if step.kind is Kind.PASS else bind(step, state, go.plan.keep)        # what is asked while it resolves looks for this very PASS
        if not self._offers(step):
            if first := floated_first(step, state):
                go.plan = replace(go.plan, steps=(*go.plan.steps[:go.at], *first, *go.plan.steps[go.at + 1:]))
                return self._next(state)
            self._break((f"not offered: {step}",))
            return self._think(state)
        go.at += 1
        self.counts.kept += 1
        self.record = Record(kind="step", plan=go.plan.name, action=str(step), step=go.at, steps=len(go.plan.steps))
        return self._send(step, state)

    def _think(self, state: State) -> w.Answer:
        now = state.turn
        if self._refused[0] != now:
            self._refused = now, frozenset()
        reason = self.record.broken
        draw, avoid = self.random.random(), self._refused[1] | self._in_vain(state) | self.rounds.in_vain(state)
        while True:
            with self.bank.purse(now) as purse:
                offered = plans(state, self.deck, avoid, self._meant_now(now))
            self.spent |= purse.empty
            k = choose(offered, self.weights, draw, self.aim)
            plan = offered[k]
            if plan.steps[0].source is not None and (plan.name, state.key) in self._begun[1]:         # it was begun from this very position, and led back to it
                avoid |= {plan.steps[0].source}
                continue
            if self._offers(plan.steps[0]):
                break
            if first := floated_first(plan.steps[0], state):
                plan = replace(plan, steps=(*first, *plan.steps[1:]))
                break
            self.counts.not_offered += 1                                        # the model allows what the engine does not: a fault to repair
            avoid |= {plan.steps[0].source, *self._unlisted(state)}             # type: ignore[arg-type]
        self.record = Record(kind="plan", plan=plan.name, aim=plan.aim.value, action=str(plan.steps[0]), steps=len(plan.steps), step=1,
                             broken=reason, chosen=k, offers=self._shown(offered), later=tuple("; ".join(map(str, turn)) or "nothing" for turn in plan.later), cut=tuple(sorted(state.memo.get("cut", ()))))
        if plan.aim is Aim.HOLD:
            return self._send(PASS, state, follow=False)
        if plan.aim is Aim.PROTECT and plan.steps[0].source is not None:        # it carries what it protects: it may be answered itself
            meant = self._meant_now(now)
            saved = [meant.get(i.card.name, 0.0) for i in state.stack if i.mine and i.id in {r.id for r in state.stack[0].targets}]
            meant[plan.steps[0].source.name] = max(saved, default=0.0)
        if not state.stack:
            self._tried.clear()
        elif not state.stack[0].mine and plan.steps[0].source is not None and plan.steps[0].kind is not Kind.MANA:
            self._tried.add((now, state.stack[0].id, state.stack[0].owner, plan.steps[0].source))
            self.rounds.answered(state, plan.steps[0].source)
        if plan.aim in (Aim.ANSWER, Aim.PROTECT):                               # beside the plan in progress, which goes on after it
            return self._send(plan.steps[0], state, follow=False)
        self.counts.plans += 1
        if self._begun[0] != state.turn:
            self._begun = state.turn, set()
        self._begun[1].add((plan.name, state.key))
        if plan.aim in (Aim.WIN, Aim.DRAW) or any(plan.name == r.name for r in self.deck.recipes):
            what = max(0.0, worth(plan, self.weights))
            self._meant_now(now).update({a.source.name: what for a in plan.steps if a.kind is Kind.CAST and a.source is not None})
        self.progress = Progress(Phase.ACTIVE, plan, at=1, had=complete(state, self.deck))
        return self._send(plan.steps[0], state)

    def _in_vain(self, state: State) -> frozenset[Ref]:
        """What we have used already against the very object on top, and it is still there: once more would do as little."""
        top = state.stack[0] if state.stack else None
        return frozenset(r for now, item, owner, r in self._tried if top is not None and (now, item, owner) == (state.turn, top.id, top.owner))

    def _meant_now(self, now: tuple[int, str]) -> dict[str, float]:
        """What the spells of this turn's plans were for: whoever stops one stops that. It outlives the plan, which ends when they act."""
        if self._meant[0] != now:
            self._meant = now, {}
        return self._meant[1]

    def _unlisted(self, state: State) -> set[Ref]:
        """What else the model would let us play now and the engine does not list. What forbids one card is seldom about that card alone,
        and to find them one by one is to plan as often."""
        return {a.source for a in actions(state) if a.source is not None and not self._offers(a) and not floated_first(a, state)}

    def _offers(self, a: Action) -> bool:
        """The engine lists every play it allows, only mana abilities it does not. What would have to pay for itself is not to be had so."""
        return a.source is None or a.kind is Kind.MANA or not pays_for_itself(a) and a.source.id in self.offered and is_offered(a, self.offered[a.source.id])

    def _send(self, a: Action, state: State, follow: bool = True) -> w.Answer:
        if a.source is not None or state.stack and state.stack[0].mine:
            after = apply(state, a)
            said = self._made_up(state) if a is PASS and after.stopped else state if a is PASS and self._is_decided(state) else None
            if said is not None:
                if (mana := self._for_price(said)) is not None:
                    self.progress.at -= follow and self.progress.phase is Phase.ACTIVE       # letting it resolve is still the step to take
                    said = self._send(mana, state, follow)
                    return {**said, "mana_plan": ",".join((*filter(None, (said.get("mana_plan"),)), *w.WHAT_FLOATS))}
                state, after = said, apply(said, a)
            self.sent = Sent(a, state, after)
            self.memory.foreseen = self.sent.foreseen.stack
            if follow:
                self.progress.foreseen = self.sent.foreseen
        if a.kind is not Kind.PASS:
            self.memory.send(a)
            self.current, self.asked, self.attacked = a, Bag(), ""
        elif state.stack:
            self.current = state.stack[0].action
            self.asked = Bag()
        else:
            self.current = None
        return start(a, self.exact, self.offered.get(a.source.id) if a.source else None, state)

    def _made_up(self, state: State) -> State | None:
        """What our trigger on top will ask is decided now, by the same value as when it asks: then we know what comes of it."""
        top = state.stack[0]
        if not top.trigger or top.action is not None or self.rounds.enough(state) or (said := self._in_time(state, lambda: decided(state, top, self.deck))) is None:
            return None
        self.decided = top.id, said
        self.memory.voices[top.id] = said                              # not that of the mana we make for it
        return self._with_decided(state)

    def _for_price(self, state: State) -> Action | None:
        """We shall pay for it as it resolves, and the engine would choose what is tapped for that: so the mana is made before."""
        top = state.stack[0]
        cost = price(state, top) if top.action is not None and any(k.what == "may" and k.word == "yes" for k in top.action.picks) else ""
        planned = top.action.payment if top.action is not None and top.action.payment.steps else None      # with the sources it was weighed with
        paid = planned or pay(state, cost_of(cost)) if cost else None
        return next(iter(made_first(paid, state)[0]), None) if paid is not None else None

    def _is_decided(self, state: State) -> bool:
        """Our trigger on top has its answer, but not all the mana for it need be made yet."""
        return self.decided is not None and bool(state.stack) and state.stack[0].id == self.decided[0] and state.stack[0].action == self.decided[1]

    def _with_decided(self, state: State) -> State:
        """The position with that decision beside the object it is for, as long as it lies on top."""
        if self.decided is None or not state.stack or state.stack[0].id != self.decided[0] or state.stack[0].action is not None:
            return state
        return replace(state, stack=(replace(state.stack[0], action=self.decided[1]), *state.stack[1:]))

    # ---- what went wrong -----------------------------------------------------------------------------------------
    def _undone(self, sent: Action, why: str = "") -> None:
        """The engine took a play back. It is not sent again this turn: the same payment would fail the same way.
        After two different payments the card is left alone until the next turn."""
        self.memory.undo(sent)
        self.current = None
        if self.sent is not None:
            self.sent, self.seen = None, Seen("differs", str(sent), "taken back by the engine", (why,))
        self.counts.undone += 1
        self._refuse(sent)
        self._begun = self._begun[0], set()                       # the position is the same because nothing happened, not because we went round
        self._break((f"undone: {sent}" + (f" ({why})" if why else ""),))

    def _refuse(self, sent: Action) -> None:
        last = self.memory.last
        now = last.turn if last is not None else (0, "", 0)
        old = self._refused[1] if self._refused[0] == now else frozenset()
        again = sent.source is not None and any(isinstance(a, Action) and a.source == sent.source for a in old)
        self._refused = now, old | {sent.source if again else sent}                 # type: ignore[arg-type]
        self.blocked = str(sent.source.name if again and sent.source else sent)

    def _break(self, why: tuple[str, ...]) -> None:
        if self.progress.phase is Phase.ACTIVE:
            self.counts.broken[why[0].split(":")[0]] += 1
            self._broken_again()
            self.record = Record(kind="broken", broken=why)
        self.progress = Progress(Phase.BROKEN)

    def _broken_again(self) -> None:
        """The same plan, broken off after the same first step for the third time this turn, would be broken off for ever: that step is left
        alone until the next turn."""
        plan, last = self.progress.plan, self.memory.last
        first = next((a for a in plan.steps if a.source is not None), None) if plan is not None else None
        if plan is None or first is None or last is None:
            return
        if self._breaks[0] != last.turn:
            self._breaks = last.turn, Bag()
        again = plan.name, first.kind, first.source, first.ability, len(plan.steps)
        self._breaks[1][again] += 1
        if self._breaks[1][again] >= PATIENCE:
            now, old = self._refused
            self._refused = last.turn, (old if now == last.turn else frozenset()) | {first.source}
            self.blocked = first.source.name

    def rejected(self) -> None:
        """The engine did not take the answer: whatever we sent did not happen."""
        if self.memory.sent is not None:
            sent = self.memory.sent
            self._undone(sent)
            if sent.kind is Kind.MANA:                                   # whatever colour we ask for: this source gives none now
                self._refuse(sent)


__all__ = ["Counts", "Phase", "Pilot", "Progress"]
