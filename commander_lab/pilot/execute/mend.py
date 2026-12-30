"""What a position that is not as foreseen means for the plan in progress. Nothing is overlooked: every difference is judged by playing the
rest of the plan from the position as it is.

ENDS      the rest cannot be played any more, or does not lead where it was to lead
REPAIRED  it does, if some of it is paid for in another way
BETTER    it does, but we have more than foreseen, so that there may be a better plan
THE_SAME  it does, step for step
"""

from __future__ import annotations

from enum import Enum

from ..model.actions import Wishes, actions
from ..model.apply import apply
from ..model.compare import differences
from ..model.legal import refused
from ..model.state import Action, Kind, PASS, State, UNNAMED, replace
from ..tactics import Plan, combat
from .bind import bind

MANA = frozenset({"pool", "battlefield"})


class Verdict(Enum):
    ENDS = "ends"
    REPAIRED = "repaired"
    BETTER = "better"
    THE_SAME = "the same"


def judged(plan: Plan, at: int, foreseen: State, real: State) -> tuple[Verdict, Plan]:
    """The plan from step ``at`` on, which was to be played from ``foreseen``, and what becomes of it in ``real``."""
    differ = _kinds(foreseen, real)
    if "stack" in differ or real.stack and not real.stack[0].mine or (after := _played(plan, at, real, differ)) is None:         # the passes of the rest are for what lay there
        return Verdict.ENDS, plan
    if not plan.after.won and _more(foreseen, real):                                      # nothing is better than a win
        return Verdict.BETTER, after
    return (Verdict.THE_SAME if after.steps == plan.steps else Verdict.REPAIRED), after


def _kinds(a: State, b: State) -> frozenset[str]:
    return frozenset(d.split(":")[0] for d in differences(a, b))


def _more(foreseen: State, real: State) -> bool:
    """A card or a permanent that was not foreseen, and none that is missing. More mana is no such thing: the plan ends with it."""
    def held(s: State) -> list[str]:
        return sorted(t.card.name for t in (*s.hand, *s.me.battlefield))
    before, now = held(foreseen), held(real)
    for n in before:
        if n not in now:
            return False
        now.remove(n)
    return bool(now)


def _played(plan: Plan, at: int, state: State, differ: frozenset[str]) -> Plan | None:
    """The plan with its rest as it is played from here: a step that cannot be paid as planned is paid with what there is."""
    now, steps, last = state, list(plan.steps[:at]), None
    for step in plan.steps[at:]:
        if step.kind is not Kind.PASS:
            step = bind(step, now, plan.keep)
            if refused(now, step):
                again = _paid_anew(step, replace(now, stopped="") if now.stopped is UNNAMED else now)
                if again is None:
                    return None
                step = again
            last = now, step
        now = apply(now, step)
        steps.append(step)
    there = now.won or _kills(now, last) if plan.after.won else _kinds(plan.after, now) <= differ | MANA             # what differs now may differ then
    return replace(plan, steps=tuple(steps)) if there else None


def _kills(now: State, last: tuple[State, Action] | None) -> bool:
    """The attack at the end of the plan, with what its last play adds to our creatures."""
    before, play = last if last is not None else (now, PASS)
    card = before.thing(play.source.id) if play.source is not None else None
    grown = combat.growth(before, card, play.x) if card is not None and play.kind is Kind.CAST and combat.grows(card.card) else None
    return bool(combat.strike(now, grown) if grown is not None else combat.strike(now))


def _paid_anew(step: Action, state: State) -> Action | None:
    if step.source is None or step.kind is Kind.MANA:
        return None
    wishes = Wishes(only=frozenset({step.source.name}), payments=2)
    return next((a for a in actions(state, wishes) if _bare(a) == _bare(step) and not refused(state, a)), None)


def _bare(a: Action) -> Action:
    """The play without its mana: what it gives up, aims at and says must be the same."""
    return replace(a, payment=a.payment.price)


__all__ = ["Verdict", "judged"]
