"""One record of what the seat has set out to do, filled from each planner's own (docs/cedh/architecture/review-2026-12/C-planners.md, section 4).

The planners keep their searches and their records: ``turnplan.TurnPlan`` (Blue Farm, RogSi), ``coordinator.WinPlan`` (Kinnan, Sisay, Hashaton)
and RogThras's ``Plan`` with its next ``Step``. The adapters below read them; nothing is searched, and a field its planner does not know stays
empty (``unknown`` counts those). Two things in it decide something, each behind its switch in configs/agents/parts.toml:

* ``rank`` (switch ``plan_rank``): a win, a set-up that wins nothing yet, or development. A set-up gives way to an answer of the interaction
  part at level 1 or 2 (player._answer_first); a win never does.
* the reason a plan ended (switch ``turn_owner``): the rest of the turn is planned again and not passed (player._turn_owner).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, fields
from typing import Any

from . import parts

WIN, SETUP, DEVELOP = "win", "set-up", "development"
RANKS = (WIN, SETUP, DEVELOP)
RANK, OWNER = "plan_rank", "turn_owner"
ANSWERS = ("counterspell", "redirect")      # the reference advisers that hold a card for an opponent's spell
YIELDS_TO = 2                   # the level (arbiter.py) up to which an answer goes before a set-up


@dataclass(frozen=True)
class PlanStep:
    purpose: str = ""
    action: str = ""                    # cast, activate, land, crack, ... in the planner's own word
    card: str = ""
    card_id: str = ""
    target: tuple[str, ...] = ()        # names, best first; of a search: what it takes
    target_ids: tuple[str, ...] = ()
    mode: str = ""
    x: int | None = None
    payment: str = ""                   # the bridge's mana plan
    extra_costs: tuple[str, ...] = ()   # what is given up beside the mana
    needs: str = ""                     # the mana cost, or what must be there first
    expect: str = ""                    # what the planner counts on once it has resolved


@dataclass(frozen=True)
class Plan:
    owner: str                          # the module that carries it out
    rank: str
    objective: str
    turn: Any = None
    steps: tuple[PlanStep, ...] = ()    # those still to come
    reserved: tuple[str, ...] = ()      # cards of ours the steps use
    abandon_if: tuple[str, ...] = ()

    def unknown(self) -> dict[str, int]:
        """How many of its steps lack each field; the plan's own empty fields count once."""
        out = Counter(f.name for st in self.steps for f in fields(st) if getattr(st, f.name) in ("", (), None))
        out.update(n for n in ("reserved", "abandon_if") if not getattr(self, n))
        return dict(out)

    def record(self) -> dict[str, Any]:
        return {"owner": self.owner, "rank": self.rank, "for": self.objective[:120], "steps": len(self.steps), "unknown": self.unknown()}


# ---- adapters ---------------------------------------------------------------------------------------------------------------------------

def of_turn_plan(p: Any) -> Plan:
    steps = []
    for st in p.steps[p.idx:]:
        a = st.act
        names = tuple(a.extra) if a.target == "pile" else (a.target,) if a.target else ()
        steps.append(PlanStep(p.objective, a.kind, a.card, target=names, mode="pile" if a.target == "pile" else "",
                              extra_costs=() if a.target == "pile" else tuple(a.extra), expect=f"{len(st.after.hand)} in hand, {st.after.life} life"))
    return Plan("turnplan", WIN if p.kind == "victory" else DEVELOP, p.objective, p.turn, tuple(steps), tuple(sorted(p.reserved())),
                ("a step was refused", "an opponent acts and no answer is castable", "a step is not offered", "a step can no longer be paid"))


def of_win_plan(p: Any) -> Plan:
    from .resources import plan_of
    steps = []
    for st in p.route.steps:
        pay = plan_of(st.pay) if hasattr(st.pay, "taps") else None
        steps.append(PlanStep(st.text, st.kind, st.name, st.pid, tuple(str(x) for x in st.picks if x), x=st.x or None, payment=pay or "",
                              extra_costs=(st.give,) if st.give else (), needs=st.cost))
    held = tuple(sorted(Counter(p.hand) & Counter(s.card for s in steps)))
    return Plan("coordinator", p.rank, str(p.route.why or ""), p.turn, tuple(steps), held,
                ("the turn ends", "no route is left from the position", "no progress") + (("an answer at level 1 or 2",) if p.rank == SETUP else ()))


def of_rogthras(p: Any, step: Any = None, turn: Any = None) -> Plan:
    """RogThras plans one step at a time: the plan, and the step it takes now."""
    out = ()
    if step is not None:
        c = step.choice or {}
        out = (PlanStep(step.text, step.kind, str(c.get("name") or ""), str(c.get("id") or ""), tuple(step.names), tuple(map(str, step.targets)),
                        step.ability, step.x or None, str(getattr(step.payment, "plan", "") or ""), (step.give,) if step.give else (),
                        str(c.get("mana_cost") or "")),)
    rank = WIN if p.kind == "win" or p.kind == "dig" and p.then else SETUP if p.kind in ("dig", "setup") else DEVELOP
    return Plan("rogthras", rank, f"{p.line} + {p.then or p.finisher}: {p.reason}", turn, out)


def only_our_main(name: str, cat: Any) -> bool:
    """The card can be cast in our own main phase alone: no instant, no flash."""
    c = (cat.get(name) if cat is not None else None) or {}
    types = set(c.get("types") or [])
    return bool(types) and "Instant" not in types and not any(str(r).lower().startswith("flash") for r in c.get("rules") or [])


def note(player: Any) -> dict[str, Any] | None:
    """The plan that holds the turn, for the decision's record. RogThras's own record (``rog_lines``) already says the same of its plans."""
    from .coordinator import win_plan
    if not parts.on(RANK):
        return None
    held = win_plan(player.memory)
    if held is not None:
        return of_win_plan(held).record()
    return of_turn_plan(player.turn_plan).record() if player.turn_plan is not None else None


__all__ = ["DEVELOP", "Plan", "PlanStep", "RANKS", "SETUP", "WIN", "note", "only_our_main", "of_rogthras", "of_turn_plan", "of_win_plan"]
