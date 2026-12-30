"""A plan outlives a harmless difference: its rest is played from the position as it is, paid with what there is, as long as it leads
where it was to lead. What makes it impossible ends it, and more than was foreseen is thought about. A RogThras plan of 145 steps was begun anew 193 times in one turn because more mana was left than foreseen."""

import pytest
from test_carrying_out import LANDS, LISTS, SPENDER, after, cards, made, quick  # noqa: F401  (quick: whether it thinks is asked, not what comes of it)

from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.cards import find
from commander_lab.pilot.execute.mend import Verdict, judged
from commander_lab.pilot.execute.pilot import PATIENCE, Phase, Pilot, Progress
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.state import PASS, State, Tap, Thing, replace
from commander_lab.pilot.tactics import Aim, Plan, complete
from commander_lab.pilot.wire.prompts import Option

SIX = [d for d in DECKS if d.name in LISTS]


def begun(deck) -> tuple[Pilot, State, tuple]:
    """A plan casts Sol Ring, and then the spender. Sol Ring is there."""
    state = made(cards(deck.name), hand=("Sol Ring", SPENDER), field=LANDS)
    steps, there = after(state, "Sol Ring")
    rest, end = after(there, SPENDER)
    pilot = Pilot(state.me.name, cards(deck.name), deck.commanders, "a seed")
    pilot.offered = {t.id: Option(t.id, t.card.name) for t in (*there.hand, *there.me.battlefield, *there.me.command)}
    pilot.progress = Progress(Phase.ACTIVE, Plan(Aim.DEVELOP, "a good turn", (*steps, *rest), end, True), len(steps), there, complete(state, deck))
    return pilot, there, rest[0].payment.steps


def tapped(state: State, ids: set[str]) -> State:
    return replace(state, me=replace(state.me, battlefield=tuple(replace(t, tapped=t.tapped or t.id in ids) for t in state.me.battlefield)))


@pytest.mark.parametrize("deck", SIX, ids=lambda d: d.name)
def test_more_mana_than_foreseen_does_not_end_it(deck) -> None:
    pilot, there, _ = begun(deck)
    pilot._priority(replace(there, pool="G"))
    assert pilot.record.kind == "step" and pilot.counts.judged == {"the same": 1}


@pytest.mark.parametrize("deck", SIX, ids=lambda d: d.name)
def test_another_source_pays_when_the_one_it_counted_on_is_tapped(deck) -> None:
    pilot, there, payment = begun(deck)
    meant = {s.source.id for s in payment if isinstance(s, Tap)}
    assert meant
    pilot._priority(tapped(there, meant))
    assert pilot.counts.judged == {"repaired": 1}
    assert pilot.record.kind == "step" and not meant & {s.source.id for s in pilot.sent.action.payment.steps if isinstance(s, Tap)}


@pytest.mark.parametrize("deck", SIX, ids=lambda d: d.name)
def test_it_ends_when_the_rest_cannot_be_paid(deck) -> None:
    pilot, there, _ = begun(deck)
    pilot._priority(tapped(there, {t.id for t in there.me.battlefield}))
    assert pilot.record.kind == "plan" and pilot.counts.judged == {"ends": 1}


@pytest.mark.parametrize("deck", SIX, ids=lambda d: d.name)
def test_life_lost_on_the_way_is_no_matter_to_it(deck) -> None:
    pilot, there, _ = begun(deck)
    pilot._priority(replace(there, me=replace(there.me, life=there.me.life - 3)))
    assert pilot.record.kind == "step" and pilot.counts.judged == {"the same": 1}


@pytest.mark.parametrize("deck", SIX, ids=lambda d: d.name)
def test_a_card_that_it_needs_is_gone(deck) -> None:
    pilot, there, _ = begun(deck)
    pilot._priority(replace(there, hand=tuple(t for t in there.hand if t.card.name != SPENDER)))
    assert pilot.record.kind == "plan" and pilot.counts.judged == {"ends": 1}


@pytest.mark.parametrize("deck", SIX, ids=lambda d: d.name)
def test_a_card_nobody_foresaw_is_thought_about(deck) -> None:
    """The rest could be played, but there may be better now. A plan that wins goes on."""
    pilot, there, _ = begun(deck)
    more = replace(there, hand=(*there.hand, Thing("found", find("Lotus Petal"))))
    going = pilot.progress
    pilot._priority(more)
    assert pilot.record.kind == "plan" and pilot.counts.judged == {"better": 1}
    won = replace(going.plan, after=replace(going.plan.after, won=True))
    assert judged(won, going.at, there, more)[0] is Verdict.ENDS                              # it is said to win, and does not: no word is taken for it


def test_our_spell_is_no_longer_on_the_stack() -> None:
    """The passes of the rest were for it: without it they would end the turn."""
    state = made(cards("Kinnan"), hand=("Sol Ring", SPENDER), field=LANDS)
    steps, there = after(state, "Sol Ring")
    cast, end = apply(state, steps[0]), after(there, SPENDER)
    plan = Plan(Aim.DEVELOP, "a good turn", (*steps, *end[0]), end[1], True)
    assert judged(plan, 1, cast, cast)[0] is Verdict.THE_SAME
    assert judged(plan, 1, cast, replace(cast, stack=()))[0] is Verdict.ENDS


def test_a_plan_that_breaks_again_and_again_is_left_alone_this_turn() -> None:
    pilot, there, _ = begun(SIX[0])
    pilot.memory.last, going = there, pilot.progress
    first = next(a for a in going.plan.steps if a is not PASS).source
    for n in range(1, PATIENCE + 1):
        assert first not in pilot._refused[1]
        pilot.progress = Progress(Phase.ACTIVE, going.plan, going.at, there, going.had)
        pilot._break(("pool: G foreseen,  real",))
    assert n == PATIENCE and first in pilot._refused[1]
    pilot.memory.last = replace(there, round=there.round + 1)
    pilot.progress = Progress(Phase.ACTIVE, going.plan, going.at, there, going.had)
    pilot._break(("pool: G foreseen,  real",))
    assert pilot._breaks[1].total() == 1                               # another turn, another count
