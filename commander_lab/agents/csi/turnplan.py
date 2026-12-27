"""Committed turn plans for CSI-001: plan the whole turn, then execute it, re-planning only on a deviation.

Instead of asking "what is the best action right now?" at every priority, CSI-001 asks "what am I trying to achieve
this turn, and which sequence of actions does it?" once, at a planning point, and then follows the script:

* the **victory planner** is the planner's backward search (planner.search_win): a verified win this turn is an
  ordered sequence of actions (land drops, fetches, casts with their targets and piles, Lion's Eye Diamond cracks,
  escapes), each paid on the model's state after the one before, so the payment of the whole sequence is allocated
  at once: step 1 never spends the colour or source step 3 needs;
* the **turn plan** (TurnPlan) holds the objective, the steps and the model's expected state before each step;
* the **executor** (next_action, prompt_action) answers XMage from the script: the step's choice at priority, with
  the step's own payment as the mana plan, and the step's target, pile or search pick at the prompts that follow.
  While a plan runs it is the only owner of the decision: no adviser votes, no search runs;
* the **monitor** checks before each step that the game still matches the plan: the previous cast was not undone
  (a refused payment), no opponent's spell or ability waits on the stack, the step is offered and the model can
  still pay for it and time it. Any mismatch abandons the plan with its reason, and the decision is planned
  afresh from the state the game is actually in. One exception: opposing spells aimed at the plan's own spell on
  the stack (a counter, a theft) are defended, not abandoned to, while an answer can be cast (Move 'defend': the
  protect executioner casts it, and the plan waits for it and resumes; tr-r02 g04-2cec, g01-3c87).

Nothing here reads hidden information: plans are built from the seat-visible model state (state.build_state).
"""

from __future__ import annotations

import re

from dataclasses import dataclass, field, replace
from typing import Any

from . import own_draws, silenced
from .bf_model import apply as as_searched
from .model import CAVERN, CONSULT, LED, ORACLE, Act, AState, actions, apply, card_cost, kinds_of, pay, pay_typed, pile_in, random_discard, taxed
from .cardfacts import LIBRARY_EXILERS
from .tax_ways import cost_asked
from .stackread import defence_of, harmless_trigger as _harmless_trigger, past_its_trigger, win_spell_defence

# the kinds of step the executor maps onto XMage's offered choices (specialist._acts_for_choice)
SCRIPTABLE = ("land", "cast", "crack", "escape", "fetch", "flashback")
# a commander from the command zone, and an ability of a permanent of ours. Any deck could be planned with them; for now only a
# kit state (turbo.py) is, so that the plans of the decks measured before stay as they are. A comparison may open them
KIT_KINDS = ("commander", "activate")


def scriptable(s: AState, a: Act) -> bool:
    return a.kind in SCRIPTABLE or bool(s.kit) and a.kind in KIT_KINDS


@dataclass
class Step:
    act: Act
    before: AState                      # the model's expected state when the step is taken
    after: AState
    engine_only: bool = False           # an engine action inside one model action (a fetch's crack): not replayed
    under: bool = False                 # taken while the step before is on the stack (Lion's Eye Diamond under a tutor)


@dataclass
class TurnPlan:
    turn: int
    objective: str                      # "victory: oracle_consultation", ...
    kind: str                           # victory | development
    steps: list[Step]
    idx: int = 0                        # the next step to take
    issued: Act | None = None           # the last step handed to XMage, checked at the next decision
    issued_gy: int = -1                 # our graveyard's size when it was handed over (an escape exiles fuel)
    picking: Act | None = None          # the last step with a target or pile: its prompts follow the plan
    under_pick: Act | None = None       # the search still on the stack when an `under` step was taken: its pick comes after
    early: bool = False                 # the library went in reply to a Silence, before the Oracle's trigger: nothing is left but to pass
    bare: str = ""                      # our Silence that an opponent answered: the rest of the win waits for an empty stack and is asked again
    log: list[str] = field(default_factory=list)

    def labels(self) -> list[str]:
        return [st.act.label() for st in self.steps]

    @property
    def unprotected(self) -> bool:
        """A win whose Thassa's Oracle comes after the library is gone: the one risk a committed win may carry (committable)."""
        return self.kind == "victory" and bool(self.steps) and self.steps[-1].after.risk > 0

    def reserved(self) -> set[str]:
        """Cards the remaining steps use: never exiled to an escape cost, discarded or sacrificed."""
        out: set[str] = set()
        for st in self.steps[self.idx:]:
            out.add(st.act.card)
            if st.act.target and st.act.target != "pile":
                out.add(st.act.target)
            out.update(st.act.extra)
        if self.issued is not None:
            out.add(self.issued.card)
            out.update(self.issued.extra)
        return out

    def record(self) -> dict[str, Any]:
        return {"objective": self.objective, "kind": self.kind, "steps": self.labels(), "next": self.idx,
                "log": self.log[-4:]}


def make_plan(s: AState, acts: tuple[Act, ...], catalogue: Any, turn: int, objective: str,
              kind: str = "victory") -> TurnPlan | None:
    """The script of `acts` from `s`: None when a step cannot be scripted or the model cannot replay it."""
    if not acts or any(not scriptable(s, a) for a in acts):
        return None
    steps = []
    cur = s
    for a in acts:
        nxt = apply(cur, a, catalogue)
        if nxt is None:
            return None
        if a.kind == "land" and a.target:
            # a fetch land played and cracked in one model action is two engine actions: play it, then activate it
            steps.append(Step(Act("land", a.card), cur, nxt))
            steps.append(Step(Act("fetch", a.card, a.target), nxt, nxt, engine_only=True))
        elif a.extra[:1] == ("led",):
            # the tutor, then the Diamond while the tutor is on the stack: the hand is gone before the card found arrives
            steps.append(Step(replace(a, extra=()), cur, nxt))
            steps.append(Step(Act("crack", LED, a.extra[1]), nxt, nxt, under=True))
        else:
            steps.append(Step(a, cur, nxt))
        cur = nxt
    return TurnPlan(turn=turn, objective=objective, kind=kind, steps=steps)


def committable(s: AState, acts: tuple[Act, ...], risk: float, catalogue: Any) -> bool:
    """Whether the win `acts` make from `s` is planned to its end. A line that rests on a random outcome (Gamble's discard, Ad
    Nauseam's dig, a Consultation for one card of an unknown library), or on an opponent's choice (the split of a pile), is not: every step after the reveal is planned afresh. The
    one risk that is no dice is the fixed margin on Thassa's Oracle cast after the library is gone (model: it loses to a
    counter); it kept every such win from being committed (tr-r16 ia-fresh-02 rows 148 to 199). With Underworld Breach in play
    the turn is the loop executors': they know orders the search does not (a loop under way, the Oracle before the
    Consultation out of floating mana), and no such plan takes it from them."""
    if s.breach:
        return False
    cur = s
    for a in acts:
        if pile_in(a) is not None or a.kind == "cast" and a.card not in cur.hand and a.card not in cur.lent or a.kind == "land" and a.card not in cur.hand:
            return False                    # an opponent splits the pile: what comes after it is not there yet; or an earlier step has discarded the land
        nxt = as_searched(cur, a, catalogue)
        if nxt is None:
            return False
        if nxt.risk > cur.risk and (random_discard(a) or nxt.at_risk or cur.library_gone or not nxt.library_gone):
            return False
        cur = nxt
    return bool(cur.won) and risk <= cur.risk + 1e-3


def land_ahead(s: AState, acts: tuple[Act, ...], risk: float, catalogue: Any) -> tuple[Act, ...]:
    """``acts`` behind the land drop, when the win plays no land, still goes through with it and ends with more mana to spare: for a counter
    that asks for one or two, and no life is paid for it (F-144: Culling the Weak with City of Traitors in hand, which Lion's Eye Diamond then discarded:
    tr-r20 ia-fresh-07 s0 row 77). A tutor that opens the line goes first all the same: what it finds may ask for another land."""
    if not s.land_drop or not s.sorcery or any(a.kind in ("land", "fetch") for a in acts):
        return acts

    def spare(line: tuple[Act, ...]) -> tuple[int, int]:
        cur = s
        for a in line:
            cur = as_searched(cur, a, catalogue)
        return sum(n for _c, n in cur.pool) + sum(x.amount for x in cur.sources), cur.life
    lead = next((k for k, a in enumerate(acts) if a.kind != "cast" or a.target not in s.library), len(acts))
    best, (most, life) = acts, spare(acts)
    for a in actions(s, catalogue, set()):
        line = (*acts[:lead], a, *acts[lead:])
        if a.kind == "land" and committable(s, line, risk, catalogue) and (n := spare(line))[0] > most and n[1] >= life:
            best, most = line, n[0]
    return best


def answer_stays(s: AState, acts: tuple[Act, ...], risk: float, catalogue: Any) -> tuple[Act, ...]:
    """``acts`` with another land of the hand in place of one that answers from there (Otawara, Boseiju), where the win goes through with it and ends with no less
    mana: the answer covers the win (F-080, tr-r24 ia-fresh-18 s3 row 64: Otawara for the {U} of the Oracle, with Polluted Delta beside it)."""
    from .turn_order import ANSWER_LAND
    at = next((k for k, a in enumerate(acts) if a.kind == "land"), None)

    def answers(n: str) -> bool:
        return any(ANSWER_LAND.search(str(r)) for r in (catalogue.get(n) or {}).get("rules") or ())

    def spare(line: tuple[Act, ...]) -> int:
        cur = s
        for a in line:
            cur = as_searched(cur, a, catalogue)
        return sum(n for _c, n in cur.pool) + sum(x.amount for x in cur.sources)
    if at is None or not answers(acts[at].card):
        return acts
    before = s
    for a in acts[:at]:
        before = as_searched(before, a, catalogue)
    ways = [line for a in actions(before, catalogue, set()) if a.kind == "land" and not answers(a.card)
            and committable(s, line := (*acts[:at], a, *acts[at + 1:]), risk, catalogue) and spare(line) >= spare(acts)]
    return min(ways, key=lambda x: (-spare(x), x[at].card, x[at].target or ""), default=acts)


def _to_come(plan: "TurnPlan") -> list[Act]:
    """The steps left as the model plays them: a fetch land's play and crack, a tutor and the Diamond under it, are one act each."""
    out: list[Act] = []
    for k, st in enumerate(plan.steps[plan.idx:]):
        if k and st.engine_only and st.act.kind == "fetch":
            out[-1] = replace(out[-1], target=st.act.target)
        elif k and st.under:
            out[-1] = replace(out[-1], extra=("led", st.act.target))
        else:
            out.append(st.act)
    return out


def library_goes(plan: "TurnPlan") -> tuple[str, ...]:
    """The step just taken, where it exiles the whole library with no Oracle trigger waiting yet: when Demonic Consultation asks for
    a name, the search that says so is over (specialist._consultation_name reads it from ``csi_stack_win``)."""
    st = plan.steps[plan.idx - 1] if plan.idx else None
    return (st.act.card,) if st is not None and st.after.library_gone and not st.before.library_gone \
        and (plan.early or not st.before.oracle_trigger) and not st.act.target else ()


def still_wins(plan: "TurnPlan", s: AState, catalogue: Any) -> bool:
    """Whether the steps left take `s` to the win, each paid from what the ones before leave."""
    for a in _to_come(plan):
        try:
            s = as_searched(s, a, catalogue)
        except ValueError:              # the card of the step has left our hand
            return False
        if s is None:
            return False
    return bool(s.won)


OFFER = re.compile(r"pay ((?:\{[^{}]+\})+) and (?:create|draw|put|return)", re.I)


def optional_cost(message: str, top: dict, me: str) -> str:
    """The mana cost of a question that takes nothing from us but a chance when it is not paid: an opponent's trigger that then only
    gives them something, or an offer of ours ("Pay {2}{U} and create ...?"). "" for any other question, a counter unless we pay
    and our own upkeep among them."""
    msg = message.strip()
    if (offer := OFFER.match(msg)) and "life" not in msg.lower():
        return offer[1]
    return cost_asked(msg, top, me)


# steps after which the rest of the turn is planned afresh: they bring unknown cards (a draw, a wheel, a dig)
REVEALS = ("draw", "wheel", "ad_nauseam", "necro", "borne")


def plan_development(s: AState, valuer: Any, catalogue: Any, relevant: set[str] | None, turn: int,
                     max_steps: int = 5, margin: float = 1.0, shortlist: int = 4) -> TurnPlan | None:
    """A development turn with no win this turn: the sequence of actions that most raises the plan value (the
    probability of winning on a later turn, the planner's next-turn horizon), chosen one step at a time on the
    model's state after the steps before, so every step's payment leaves what the later ones need. It stops at the
    first step that no longer beats ending the turn by `margin`, and after any step that reveals unknown cards."""
    from .knowledge import knowledge
    from .model import actions
    from .specialist import _passive
    acts: list[Act] = []
    cur = s
    for _ in range(max_steps):
        stay = valuer.value(_passive(cur, valuer)).value
        cands = []
        for a in actions(cur, catalogue, relevant):
            if not scriptable(cur, a):
                continue
            nxt = apply(cur, a, catalogue)
            if nxt is not None:
                cands.append((valuer.value(nxt, horizon=False).value, a, nxt))
        cands.sort(key=lambda t: -t[0])
        best = None
        for _cheap, a, nxt in cands[:shortlist]:
            v = valuer.value(nxt).value
            if best is None or v > best[0]:
                best = (v, a, nxt)
        if best is None or best[0] < stay + margin:
            break
        acts.append(best[1])
        cur = best[2]
        k = knowledge(best[1].card)
        if k is not None and k.fx in REVEALS:
            break
    if not acts:
        return None
    return make_plan(s, tuple(acts), catalogue, turn, "development: " + " ; ".join(a.label() for a in acts),
                     kind="development")


@dataclass
class Move:
    """What the executor wants: take a choice, pass priority, or give the decision back (abandon / done)."""
    kind: str                           # choice | pass | abandon | done | handover (a loop executor finishes)
    choice: dict | None = None
    act: Act | None = None
    reason: str = ""
    threat: dict | None = None          # defend: the opposing stack item aimed at the plan's spell
    guarded: str = ""                   # defend: our spell it is aimed at
    fallback: str = ""                  # defend: the abandon reason if no answer can be cast


def _defence(plan: TurnPlan, stack: list[dict], ours: list[dict], threats: list[dict]):
    """A victory plan's spell on the stack with opposing spells aimed at it (tr-r02 g04-2cec: Flare of Denial on
    our Green Sun's Zenith for Thrasios; g01-3c87: Commandeer on our Basalt Monolith; the plan was abandoned with
    Pact of Negation, Force of Negation, Sink into Stupor in hand). The targets are read from the stack (public).
    ('open', threat, our spell) for the topmost opposing spell aimed at the plan's spell, or at an answer of ours
    above it (a counter war), that no answer of ours covers yet; ('covered', threat, '') when every such spell
    has an answer of ours above it; None when any opposing item is not aimed at them (the plan is abandoned, as
    before)."""
    if plan.kind != "victory" or not threats:
        return None
    issued = {st.act.card for st in plan.steps[:plan.idx] if st.act.kind in ("cast", "escape", "flashback")}
    return defence_of(issued, stack, ours, threats)


def _last_chance(plan: TurnPlan, choices: list[dict], ours: list[dict], theirs: list[dict], me: str, catalogue: Any, acts_for_choice,
                 s: AState) -> dict | None:
    """The choice that exiles the library now, with our Oracle still a spell under an opponent's Silence: once that resolves nothing can
    answer her trigger. She resolves afterwards and finds the library gone (tr-r21 ia-fresh-09 row 248: 'waiting for the trigger', and the
    win came a round later or never). Tainted Pact asks for cards by the trigger it sees, so there only the trigger lets it go."""
    st = plan.steps[plan.idx] if plan.idx < len(plan.steps) else None
    if st is None or not st.before.oracle_trigger or st.act.card not in LIBRARY_EXILERS or plan.idx != len(plan.steps) - 1:
        return None
    hers = [it for it in ours if str(it.get("name")) == ORACLE]
    if not hers or st.act.card != CONSULT and not any(it.get("ability_text") for it in hers) \
            or not any(silenced.reaches(it, me, catalogue) for it in theirs):
        return None
    return next((c for c in choices if acts_for_choice(c, [st.act], s)), None)


def uncounterable(s: AState, card: str, catalogue: Any) -> bool:
    """Cast now, the spell needs Cavern of Souls' colour, and no counterspell stops it."""
    if not any(x.name == CAVERN for x in s.sources) or not (kinds := kinds_of(s, card, catalogue)):
        return False
    cost = taxed(s, card_cost(card, catalogue), True)
    return pay(s, cost) is None and pay_typed(s, cost, kinds) is not None


def _counters_nothing(plan: TurnPlan, it: dict, ours: list[dict], catalogue: Any) -> bool:
    """An opponent's counterspell aimed at a spell of ours that needed Cavern of Souls' colour, which cannot be countered (tr-r21 ia-fresh-04 s3,
    replayed from row 70: Daze at Thassa's Oracle ended the plan, and Tainted Pact's mana went into Opposition Agent)."""
    names = {str(x.get("name") if isinstance(x, dict) else x) for x in it.get("targets") or []}
    text = " ".join(str(r) for r in ((catalogue.get(it.get("name")) if catalogue is not None else None) or {}).get("rules") or []).lower()
    if it.get("ability_text") or "counter target" not in text or len(names) != 1 or not names <= {str(o.get("name")) for o in ours}:
        return False
    st = next((x for x in reversed(plan.steps[:plan.idx]) if x.act.kind == "cast" and x.act.card in names), None)
    return st is not None and uncounterable(st.before, st.act.card, catalogue)


def next_action(plan: TurnPlan, s: AState, choices: list[dict], stack: list[dict], me: str, catalogue: Any,
                acts_for_choice, opp_permanents: frozenset[str] = frozenset(),
                players: frozenset[str] = frozenset()) -> Move:
    """The executor at priority: the script's next step, a pass while our own stack resolves into it, or abandon.
    `opp_permanents`: names on the opponents' battlefields (an opposing stack item named after one is its trigger
    or ability, not a spell: the observation does not mark abilities)."""
    ours = [it for it in stack if (it.get("controller") or it.get("owner")) in (None, me)]
    theirs = [it for it in stack if it not in ours]
    harmless = [it for it in theirs if _harmless_trigger(it, opp_permanents, players) or past_its_trigger(it, stack, me) or _counters_nothing(plan, it, ours, catalogue)]

    on_stack = {str(it.get("name")) for it in ours}
    a = plan.issued
    if a is not None:
        # the monitor: did the last step happen? A cast still in hand (or an escape still in the graveyard with no
        # fuel exiled: an escaped instant that resolved is back in the graveyard, csi-dev40l g10's Brain Freeze) and
        # not on the stack was undone by XMage, a refused payment
        undone = (a.kind == "cast" and (a.card in s.hand or a.card in s.lent) and a.card not in on_stack and a.card not in s.battlefield) \
            or (a.kind == "escape" and a.card in s.graveyard and a.card not in on_stack
                and len(s.graveyard) >= plan.issued_gy) \
            or (a.kind in ("land", "fetch") and a.card in s.hand) \
            or (a.kind == "flashback" and a.card in s.graveyard and a.card not in on_stack) \
            or (a.kind == "commander" and any(n == a.card for n, _c in s.command))
        if undone:
            return Move("abandon", reason=f"payment or engine refused: {a.label()}")
        plan.issued = None
    if theirs and len(harmless) == len(theirs):
        # pod round 2 g06/g12/g13: Kinnan's verified wins were dropped for an opponent's Mystic Remora, Rhystic
        # Study or The Queen of Dale trigger; let it resolve and go on with the plan
        return Move("pass", reason=f"waiting for {theirs[-1].get('name')}'s trigger to resolve")
    if plan.idx < len(plan.steps) and plan.steps[plan.idx].act.card in LIBRARY_EXILERS and (first := own_draws.above_oracle(stack, me)):
        return Move("pass", reason=f"our own draw comes first ({first}): with the library exiled it would lose the game")
    if theirs:
        reason = f"opponent interaction: {theirs[0].get('name')} on the stack"
        now = _last_chance(plan, choices, ours, theirs, me, catalogue, acts_for_choice, s)
        if now is not None:
            plan.early = True
            return Move("choice", choice=now, act=plan.steps[plan.idx].act, reason=f"step {plan.idx + 1}/{len(plan.steps)}, before {theirs[0].get('name')} resolves:")
        guard = _defence(plan, stack, ours, [it for it in theirs if it not in harmless])
        if guard is not None:
            kind, threat, guarded = guard
            if kind == "covered":
                # our answer is on the stack above every opposing spell aimed at the plan: let it resolve
                return Move("pass", reason=f"waiting for our answer to {threat.get('name')} to resolve")
            return Move("defend", reason=f"{threat.get('name')} on the stack aimed at our {guarded}", threat=threat,
                        guarded=guarded, fallback=reason)
        if plan.early and plan.idx >= len(plan.steps) and ours:
            return Move("pass", reason=f"waiting for {', '.join(sorted(on_stack))} to resolve")
        return Move("abandon", reason=reason)
    if plan.idx >= len(plan.steps):
        if ours:
            # the last step still on the stack: its search, pile or loop follows the plan once it resolves
            return Move("pass", reason=f"waiting for {', '.join(sorted(on_stack))} to resolve")
        if plan.steps and plan.steps[-1].act.card == "Underworld Breach":
            # the model counts the Breach loop as one action: the loop executor (breach_loop) runs it from here
            return Move("done", reason="Underworld Breach resolved: the loop executor takes over")
        if plan.kind == "victory" and "kinnan_" in plan.objective:
            # the model counts Kinnan's assembled engine as the win; the loop, the outlet and Finale are the Kinnan
            # loop executor's (specialist._kinnan_step). The plan is handed over, not 'done' (tr-r01 g05-0fa8: three
            # such plans read 'all steps taken' and the last one's Finale was never cast)
            return Move("handover", reason=f"the engine is assembled, the win is not yet made: the Kinnan loop "
                                           f"executor takes over ({plan.objective})")
        return Move("done", reason="all steps taken")
    st = plan.steps[plan.idx]
    trigger = any(str(it.get("name")) == ORACLE and it.get("ability_text") for it in ours)
    if st.before.oracle_trigger and not trigger:
        # the step answers Thassa's Oracle's trigger, not the Oracle spell: let the creature resolve and its trigger
        # reach the stack (an answer to the spell would lose the Oracle to a counter, the library already gone)
        if ours:
            return Move("pass", reason=f"waiting for Thassa's Oracle's trigger before {st.act.label()}")
        return Move("abandon", reason="Thassa's Oracle's trigger did not arrive")
    if st.under:
        offered = [c for c in choices if acts_for_choice(c, [st.act], s)]
        if not ours or not offered:
            return Move("abandon", reason=f"no longer in time under the search: {st.act.label()}")
        plan.under_pick = plan.picking
        return Move("choice", choice=offered[0], act=st.act, reason=f"step {plan.idx + 1}/{len(plan.steps)}")
    if ours and not st.before.oracle_trigger:
        # the model resolves each step before the next: a step under our own spell goes after it resolves
        # (csi-fresh100 g55: Lion's Eye Diamond was cracked with Demonic Tutor still on the stack, so the hand it
        # discarded did not yet hold the Demonic Consultation the plan escaped next)
        return Move("pass", reason=f"waiting for {', '.join(sorted(on_stack))} to resolve before {st.act.label()}")
    offered = [c for c in choices if acts_for_choice(c, [st.act], s)]
    if not offered and st.act.kind in ("cast", "escape"):
        # the card is where the model did not put it: a Gifts Ungiven pile sent it to hand, not the graveyard
        # (csi-fresh100 g92: 'escape Demonic Consultation' in answer to the Oracle's trigger, with Consultation
        # offered from hand and {B} floating; the plan passed and the trigger resolved)
        alt = replace(st.act, kind="escape" if st.act.kind == "cast" else "cast")
        alt_offered = [c for c in choices if acts_for_choice(c, [alt], s)]
        if alt_offered and (apply(s, alt, catalogue) is not None or plan.idx == len(plan.steps) - 1):
            return Move("choice", choice=alt_offered[0], act=alt,
                        reason=f"step {plan.idx + 1}/{len(plan.steps)} ({alt.kind}, not {st.act.kind})")
    if plan.unprotected and not ours and not still_wins(plan, s, catalogue):
        return Move("abandon", reason=f"the board no longer carries the win: {st.act.label()} and what follows it")
    if offered and st.engine_only:
        return Move("choice", choice=offered[0], act=st.act, reason=f"step {plan.idx + 1}/{len(plan.steps)}")
    if st.act.kind == "land" and not st.engine_only:
        # the land drop of a fetch: the model plays it as 'land X -> target'; the engine offers the plain land
        offered = [c for c in choices if c.get("action") == "land" and str(c.get("name")) == st.act.card]
        if offered and st.act.card in s.hand and s.land_drop:
            return Move("choice", choice=offered[0], act=st.act, reason=f"step {plan.idx + 1}/{len(plan.steps)}")
    if offered and apply(s, st.act, catalogue) is not None:
        return Move("choice", choice=offered[0], act=st.act, reason=f"step {plan.idx + 1}/{len(plan.steps)}")
    if offered and plan.idx == len(plan.steps) - 1:
        # the last step, offered by the engine, which only offers what it can pay for: no later step needs the mana,
        # so the model's blind spot (a Treasure token, csi-dev40i g03) does not stop the win
        return Move("choice", choice=offered[0], act=st.act,
                    reason=f"step {plan.idx + 1}/{len(plan.steps)} (offered by the engine)")
    if ours:
        # a sorcery-speed step (or one not yet payable) under our own spells: let them resolve first
        return Move("pass", reason=f"waiting for {', '.join(sorted(on_stack))} to resolve before {st.act.label()}")
    if not offered:
        return Move("abandon", reason=f"step not offered by the engine: {st.act.label()}")
    return Move("abandon", reason=f"the model can no longer pay for or time {st.act.label()}")


LOSS_PROMPT = re.compile(r"discard|exile|sacrific|destroy|put .* (?:graveyard|bottom)", re.I)


def prompt_pick(plan: TurnPlan, names: list[str], message: str) -> str | None:
    """The executor at a follow-up prompt of the step just taken: its search target, or the next card of its pile.
    None leaves the prompt to the advisers."""
    a = plan.picking
    if a is not None and a.kind == "crack":
        a = plan.under_pick                    # the search under which Lion's Eye Diamond was cracked
    if a is None:
        return None
    if LOSS_PROMPT.search(message or ""):
        # a discard, exile or sacrifice is never the step's search (csi-dev40k g04: Demonic Tutor's target, Brain
        # Freeze, was still the pick when the cleanup discard came, and Brain Freeze was discarded)
        return None
    if a.target == "pile":
        for n in a.extra:
            if n in names:
                return n
        return None
    if a.target and a.target in names and a.kind in ("cast", "fetch", "land", "escape", "flashback", "activate"):
        return a.target
    return None


__all__ = ["Move", "REVEALS", "committable", "library_goes", "optional_cost", "still_wins", "SCRIPTABLE", "Step", "TurnPlan", "make_plan", "next_action", "plan_development",
           "prompt_pick", "win_spell_defence", "ORACLE"]
