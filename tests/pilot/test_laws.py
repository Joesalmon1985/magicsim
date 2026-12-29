"""Laws asked on positions made by a machine from recorded ones (DESIGN 9a). A position is only a witness."""

from random import Random

import pytest
from desk import fixture

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.vocabulary import BATTLEFIELD, Dig, TapSelf
from commander_lab.pilot.decks import deck_of
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.compare import differences
from commander_lab.pilot.model.rules import matches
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


def false_in_the_end(plan, at: list[State]) -> list[str]:
    """What cannot be true in the position a plan ends in; ``at``: the positions its steps lead through. After an endless dig that position is
    an estimate: the steps hold the first use only, the position all it can find. Then it must be one the steps lead through before the
    dig, and more than that only creatures, or what else the dig may take, out of the library of that moment, each once and not yet ready."""
    end = plan.after
    wrong = list(differences(end, at[-1]))
    if not wrong or at[-1].stopped != "what the top cards are" or end.stopped:
        return wrong
    use = next(k for k in reversed(range(len(plan.steps))) if plan.steps[k].source is not None)
    digs = [e for a in find(plan.steps[use].source.name).abilities if a.key == plan.steps[use].ability for e in a.effects if isinstance(e, Dig) and e.to == BATTLEFIELD]
    if not digs:
        return wrong
    best = wrong
    for s in at[:use + 1]:
        here = {t.id for t in s.me.battlefield}
        old, new = (tuple(t for t in end.me.battlefield if (t.id in here) is known) for known in (True, False))
        size = end.me.library_size + len(new)
        said = [*differences(replace(end, me=replace(end.me, battlefield=old, library_size=size)), s)]
        names = [t.card.name for t in new]
        said += [f"{n} is not in the library" for n in names if n not in s.unseen]
        said += [f"{n} comes twice" for n in set(names) if names.count(n) > 1]
        said += [f"{t.card.name} is not what the dig takes" for t in new if not any(matches(e.what, t.card) for e in digs)]
        said += [f"{t.card.name} is ready at once" for t in new if not t.sick or t.tapped]
        said += [] if end.unseen == s.unseen - set(names) else ["the rest of the library is another"]
        said += [] if {o.name: o for o in end.others} == {o.name: o for o in s.others} else ["the opponents have changed"]
        best = min(best, said, key=len)
    return best


def followed(state: State, plan) -> list[State]:
    at = [state]
    for a in plan.steps:
        at.append(apply(at[-1], a))
    return at


@pytest.mark.parametrize("name", WITNESSES)
@pytest.mark.parametrize("seed", range(8))
def test_every_step_of_every_plan_can_be_paid(name: str, seed: int) -> None:
    """A payment leaves the later steps payable, whatever is taken away from the board."""
    state, _, commanders = fixture(name)
    rnd = Random(seed)
    board = tuple(t for t in state.me.battlefield if rnd.random() < 0.8)
    state = replace(state, me=replace(state.me, battlefield=board))
    for plan in plans(state, deck_of(tuple(commanders))):
        at = followed(state, plan)
        for s, a in zip(at, plan.steps):
            for x in a.payment.steps:
                t = s.thing(x.source.id) if isinstance(x, Tap) else None
                if t is not None and t.tapped:                       # only an ability without the tap symbol
                    assert x.ability >= len(t.card.mana_abilities) or TapSelf() not in t.card.mana_abilities[x.ability].extra, (plan.name, str(a))
        assert not false_in_the_end(plan, at), plan.name


def test_the_end_of_an_endless_dig_is_no_free_estimate() -> None:
    """The check above finds what is put wrongly into it."""
    state, _, commanders = fixture("kinnan_chord")
    plan = next(p for p in plans(state, deck_of(tuple(commanders))) if p.name == "all it can find")
    at, me = followed(state, plan), plan.after.me
    assert differences(plan.after, at[-1]) and not false_in_the_end(plan, at)
    found = [t for t in me.battlefield if t.id not in {b.id for s in at for b in s.me.battlefield}]
    assert len(found) > 5
    tapped = next(t for t in me.battlefield if t.tapped)
    lie = lambda **changes: replace(plan, after=replace(plan.after, me=replace(me, **changes)))              # noqa: E731
    first, rest = found[0], tuple(t for t in me.battlefield if t is not found[0])
    for wrong in (lie(library_size=me.library_size - 1), lie(life=me.life + 1), lie(graveyard=()),
                  lie(battlefield=rest),                                                                  # taken out of the library, and nowhere
                  lie(battlefield=(*rest, replace(first, sick=False))),
                  lie(battlefield=(*rest, replace(first, card=found[1].card))),
                  lie(battlefield=(*rest, replace(first, card=find("Island")))),
                  lie(battlefield=(*rest, replace(first, card=find("Grand Abolisher")))),                 # of no card of ours
                  lie(battlefield=tuple(replace(t, tapped=False) if t is tapped else t for t in me.battlefield)),
                  replace(plan, after=replace(plan.after, pool=plan.after.pool + "G")),
                  replace(plan, after=replace(plan.after, hand=(*plan.after.hand, first)))):
        assert false_in_the_end(wrong, at)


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
