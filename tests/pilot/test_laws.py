"""Laws asked on positions made by a machine from recorded ones (DESIGN 9a). A position is only a witness."""

from random import Random

import pytest
from desk import fixture

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.vocabulary import TapSelf
from commander_lab.pilot.decks import deck_of
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.compare import differences
from commander_lab.pilot.model.state import State, Tap, Thing, replace
from commander_lab.pilot.strategy import choose, inclined
from commander_lab.pilot.tactics import plans
from commander_lab.pilot.tactics.features import measure
from commander_lab.pilot.weights import WEIGHTS

WITNESSES = ("rogsi_turn3", "kinnan_chord", "rogsi_breach")


def best(state: State, commanders: list[str]):
    deck = deck_of(tuple(commanders))
    offered = plans(state, deck)
    return offered[choose(offered, inclined(deck.style), 0.0)]


def shape(plan) -> tuple:
    """A plan without the names of its objects."""
    return plan.aim, plan.name, tuple((a.kind, a.source and a.source.name, a.x, sorted(r.name for r in a.targets)) for a in plan.steps)


def renamed(state: State, rnd: Random) -> State:
    """Other numbers for our things, in another order. Attachments and marks by id do not occur in the witnesses."""
    numbers = iter(rnd.sample(range(1000, 9000), 300))

    def zone(things: tuple[Thing, ...]) -> tuple[Thing, ...]:
        out = [replace(t, id=f"p{next(numbers)}") for t in things]
        rnd.shuffle(out)
        return tuple(out)
    me = replace(state.me, battlefield=zone(state.me.battlefield), graveyard=zone(state.me.graveyard), command=zone(state.me.command))
    return replace(state, me=me, hand=zone(state.hand))


def alone(state: State) -> State:
    """The same table with opponents who have done nothing: a goldfish game, told by the position alone."""
    return replace(state, others=tuple(replace(o, battlefield=(), graveyard=(), exile=(), known_hand=()) for o in state.others))


@pytest.mark.parametrize("name", WITNESSES)
@pytest.mark.parametrize("seed", range(4))
def test_names_and_order_of_things_change_nothing(name: str, seed: int) -> None:
    state, _, commanders = fixture(name)
    assert not state.stack
    a, b = best(state, commanders), best(renamed(state, Random(seed)), commanders)
    assert a.aim is b.aim and a.name == b.name and a.after.won == b.after.won
    assert a.features.gain == pytest.approx(b.features.gain, abs=0.01) and a.features.wins == b.features.wins
    assert shape(a) == shape(b)                                       # play for play: no tie is decided by a number


@pytest.mark.parametrize("name", WITNESSES)
@pytest.mark.parametrize("seed", range(3))
def test_seats_change_nothing(name: str, seed: int) -> None:
    state, _, commanders = fixture(name)
    others = list(state.others)
    Random(seed).shuffle(others)
    assert shape(best(replace(state, others=tuple(others)), commanders)) == shape(best(state, commanders))


@pytest.mark.parametrize("name", WITNESSES)
def test_a_card_without_use_changes_no_plan(name: str) -> None:
    """A second Island of an opponent does not matter to what we do."""
    state, _, commanders = fixture(name)
    first, *rest = state.others
    more = replace(first, battlefield=(*first.battlefield, Thing("x1", find("Island"), tapped=True)))
    assert shape(best(replace(state, others=(more, *rest)), commanders)) == shape(best(state, commanders))


@pytest.mark.parametrize("name", WITNESSES)
def test_a_table_without_opposition_is_only_a_smaller_risk(name: str) -> None:
    state, _, commanders = fixture(name)
    here, there = best(state, commanders), best(alone(state), commanders)
    assert there.features.risk <= here.features.risk
    assert not here.features.wins or there.features.wins >= here.features.wins


@pytest.mark.parametrize("name", WITNESSES)
def test_the_same_question_has_the_same_answer(name: str) -> None:
    """Nothing is remembered between two calls."""
    state, _, commanders = fixture(name)
    first = shape(best(state, commanders))
    for other in WITNESSES:
        s, _, c = fixture(other)
        best(s, c)
    assert shape(best(state, commanders)) == first


@pytest.mark.parametrize("name", WITNESSES)
@pytest.mark.parametrize("seed", range(8))
def test_every_step_of_every_plan_can_be_paid(name: str, seed: int) -> None:
    """A payment leaves the later steps payable, whatever is taken away from the board."""
    state, _, commanders = fixture(name)
    rnd = Random(seed)
    board = tuple(t for t in state.me.battlefield if rnd.random() < 0.8)
    state = replace(state, me=replace(state.me, battlefield=board))
    for plan in plans(state, deck_of(tuple(commanders))):
        s = state
        for a in plan.steps:
            for x in a.payment.steps:
                t = s.thing(x.source.id) if isinstance(x, Tap) else None
                if t is not None and t.tapped:                       # only an ability without the tap symbol
                    assert x.ability >= len(t.card.mana_abilities) or TapSelf() not in t.card.mana_abilities[x.ability].extra, (plan.name, str(a))
            s = apply(s, a)
        assert not differences(plan.after, s)


def test_every_feature_has_its_weight_and_every_weight_its_feature() -> None:
    from commander_lab.pilot.tactics.plan import Features
    assert set(Features().terms()) == set(WEIGHTS.plan)
    assert all(set(t) <= set(WEIGHTS.plan) for t in WEIGHTS.style.values())
    seen: set[str] = set()
    for name in WITNESSES:
        state, deck, commanders = fixture(name)
        seen |= set(measure(state, deck_of(tuple(commanders))))
        everything = tuple(Thing(f"y{k}", find(n)) for k, n in enumerate(deck))
        token = Thing("y999", find("Treasure"), token=True)
        seen |= set(measure(replace(state, me=replace(state.me, battlefield=(*everything, token)), hand=everything), deck_of(tuple(commanders))))
    assert seen <= set(WEIGHTS.position)
