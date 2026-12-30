"""The numbers of a plan, for strategy: measured alike for a win, a good turn, an answer, an attack and a block."""

from __future__ import annotations

from collections.abc import Iterable

from ..decks.recipe import Deck
from ..model.actions import Wishes
from ..model.rules import spell_cost
from ..model.state import Action, Kind, State, replace
from ..weights import WEIGHTS
from . import facts, risk
from .plan import Aim, Features, Plan
from .proof import prove
from .rewrite import stopped
from .search import Line, mana_at_hand
from .value import debt, hoped, mana_next_turn, value
from .wanted import wanted

BIG_DRAW = 4.0                                        # cards that count as a draw towards a win


def needed(deck: Deck) -> frozenset[str]:
    return frozenset(n for r in deck.recipes for g in (*r.pieces, r.also) for n in g)


def plan_of(state: State, deck: Deck, aim: Aim, name: str, line: Line, saved: float = 0.0, saves_game: float = 0.0) -> Plan | None:
    """The plan with its numbers. What it claims is checked first: None if a step may not be done, and a win only if it is one."""
    proof = prove(state, line.steps)
    if not proof.legal:
        return None
    after = line.after if proof.won or not line.after.won else proof.after
    if after.chance != proof.after.chance:                                  # the proof saw one more thing that chance decides
        after = replace(after, chance=proof.after.chance, luck=proof.after.luck)
    if line.after.won and not proof.won:
        aim = Aim.DEVELOP
    f = measured(state, deck, after, line.steps, proof.clear, saved, saves_game)
    return Plan(aim, name, line.steps, after, proof.certain, f.wins, risk.of_plan(state, line.steps)[1], needed(deck), f)


def measured(state: State, deck: Deck, after: State, steps: tuple[Action, ...], clear: bool, saved: float = 0.0, saves_game: float = 0.0,
             exposed: float = 0.0) -> Features:
    """``clear``: nothing was unknown on the way but what the position's own chance counts."""
    rates = WEIGHTS.rates
    danger, _, known = risk.of_plan(state, steps)
    new = after.fresh - state.fresh                                        # some may be on their way already
    here = value(state, deck)
    chance = after.chance / state.chance * (1.0 if clear else rates["win_at_most"]) if after.won else by_draw(after, state)
    gain = 0.0 if after.won else (1.0 - chance) * (hoped(after, state, deck, here) - here + saved)     # what we hold after a win is worth nothing
    one = bool(known and not chance and not saved)                         # a turn of several plays: their answer takes one of them
    stake = _stake(state, deck, steps, here, gain) if one else 1.0
    cast = {a.source.id for a in steps if a.kind is Kind.CAST and a.source is not None}              # one thrown away is a card less already
    return Features(
        wins=chance, cards=len(after.hand) + new - len(state.hand), gain=gain + saved * after.won,
        mana=float(mana_next_turn(after) - mana_next_turn(state)), life=max(0, after.me.life) / 40.0,
        answers=float(answers_ready(after)), risk=danger, known=float(known), stake=stake,
        spent=float(_used_up(state, steps)) if not one else min(1.0, _used_up(state, steps)),
        danger=max((facts.threat(i.card) / 10.0 for i in state.stack if not i.mine), default=0.0), round=float(state.round),
        saves_game=saves_game, exposed=exposed, lost=(1.0 - chance) * (debt(state) > 0.0),
        answers_used=(1 - chance) * sum(1 for t in state.hand if t.id in cast and facts.answers(t.card)))


def _stake(state: State, deck: Deck, steps: tuple[Action, ...], here: float, gain: float) -> float:
    """What the turn loses with the spell gone that they would stop, as a part of its gain. One answer stops one spell, and no ability."""
    if gain <= 0.0:
        return 1.0
    w = Wishes(wants=wanted(state, deck), payments=2)
    left = min((hoped(stopped(state, steps, k, w), state, deck, here) - here for k in risk.exposed(state, steps)), default=0.0)
    return min(1.0, max(0.0, (gain - left) / gain))


def _used_up(state: State, steps: tuple[Action, ...]) -> int:
    """Cards of ours, from hand or in play, that this casts, sacrifices or discards: each once, however often a loop plays it. What
    comes out of the library or the graveyard on the way was not ours to lose, and a token is no card: what it was worth is in the gain."""
    ours = {t.id for zone in (state.hand, state.me.battlefield, state.me.command) for t in zone if not t.token}
    cast = {a.source.id for a in steps if a.kind is Kind.CAST and a.source is not None}
    return len(ours & (cast | {r.id for a in steps for r in (*a.payment.sacrificed, *a.payment.discarded)}))


def by_draw(after: State, before: State) -> float:
    """The chance to win with cards we cannot name yet; some may have been on their way already."""
    new = after.fresh - before.fresh
    p = after.chance / before.chance
    return p * min(WEIGHTS.rates["win_at_most"], WEIGHTS.rates["win_for_each_fresh_card"] * new) if new >= BIG_DRAW and not after.won else 0.0


def answers_ready(state: State) -> int:
    """Answers in hand that we could pay for now, each alone."""
    mana = mana_at_hand(state)
    n = 0
    for t in state.hand:
        if facts.answers(t.card):
            costs = [c.value for w in (None, *t.card.ways) if (c := spell_cost(state, t, w, 0)) is not None]
            n += bool(costs) and min(costs) <= mana
    return n


def only(*plans: Plan | None) -> list[Plan]:
    return [p for p in plans if p is not None]


def undominated(plans: Iterable[tuple[Plan, tuple[float, ...]]]) -> list[Plan]:
    """Without those that another one beats in some respect and equals in all others: that is no matter of taste. Of equals the first."""
    found = list(plans)
    return [p for i, (p, a) in enumerate(found) if not any(
        all(y >= x for x, y in zip(a, b)) and (b != a or j < i) for j, (_, b) in enumerate(found) if j != i)]


__all__ = ["BIG_DRAW", "answers_ready", "by_draw", "measured", "needed", "only", "plan_of", "undominated"]
