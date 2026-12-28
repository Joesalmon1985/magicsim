"""A turn gives nothing away that it could keep: what stays pays before what is used up, nothing is tapped for mana that is not spent, and a
source that a lock shuts is not played for its mana. Laws over every card of the kind, not over the cards they were found with."""

import pytest
from desk import fixture

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards import vocabulary as v
from commander_lab.pilot.cards.card import TABLE
from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.model.mana import sources
from commander_lab.pilot.model.rules import forbidden
from commander_lab.pilot.model.state import State, Tap, Thing, replace
from commander_lab.pilot.tactics import facts
from commander_lab.pilot.tactics.planner import plans
from commander_lab.pilot.tactics.value import value


def position(deck: str, field: tuple[str, ...], hand: tuple[str, ...], command: tuple[str, ...] = ()) -> tuple[State, object]:
    state, _, _ = fixture("rogsi_turn3")
    def things(names: tuple[str, ...], where: str, **more) -> tuple[Thing, ...]:
        return tuple(Thing(f"{where}{k}", find(n), token=n == "Treasure", imprint="B" if facts.needs_imprint(find(n)) else "", **more) for k, n in enumerate(names))
    me = replace(state.me, battlefield=things(field, "b"), graveyard=(), hand_size=len(hand), command=things(command, "c", commander=True))
    return replace(state, me=me, hand=things(hand, "h"), stack=(), pool="", commander_casts=()), next(d for d in DECKS if d.name == deck)


def mana_of(name: str) -> tuple:
    """What this permanent alone can do for a payment."""
    state, _ = position("Kinnan", (name,), ())
    return sources(state)


ONE_USE = sorted(n for n in TABLE if find(n).known and not find(n).is_land and (s := mana_of(n)) and all(x.gone and not x.cost.value and x.partner is None for x in s))
STAYS = sorted(n for n in TABLE if find(n).known and (s := mana_of(n)) and not any(x.gone or x.cost.value or x.partner for x in s))
SHUT = sorted(n for n in TABLE if find(n).known and "Artifact" in find(n).types and not find(n).is_land and find(n).cost is not None and mana_of(n))


def test_there_are_cards_of_each_kind() -> None:
    assert len(ONE_USE) >= 2 and len(STAYS) > 60 and len(SHUT) >= 15, (ONE_USE, len(STAYS), len(SHUT))


@pytest.mark.parametrize("name", ONE_USE)
def test_what_stays_pays_before_what_is_used_up(name: str) -> None:
    state, deck = position("Sisay", ("Forbidden Orchard", "Tarnished Citadel", "Tropical Island", name, name, "Lotho, Corrupt Shirriff"),
                           ("Relic of Legends",), ("Sisay, Weatherlight Captain",))
    first = [a for p in plans(state, deck) for a in p.steps[:1] if a.source is not None and a.source.id in ("h0", "c0")]
    assert first and all(not a.payment.sacrificed for a in first)


@pytest.mark.parametrize("name", STAYS)
def test_nothing_is_tapped_for_mana_that_is_not_spent(name: str) -> None:
    """Take any one source out of a payment: the rest is too little."""
    state, deck = position("Kinnan", (name, "Birds of Paradise", "Kinnan, Bonder Prodigy"), ("Grim Monolith", "Dispel", "Pongify"))
    for p in plans(state, deck):
        for a in p.steps[:1]:
            taps = [s for s in a.payment.steps if isinstance(s, Tap)]
            due = sum(1 for s in a.payment.steps if not isinstance(s, Tap))
            assert all(sum(len(t.makes) for t in taps if t is not one) < due for one in taps), (p.name, str(a), [t.source.name for t in taps])


@pytest.mark.parametrize("name", SHUT)
def test_a_source_that_a_lock_shuts_is_worth_no_more_in_play_than_in_hand(name: str) -> None:
    state, deck = position("Blue Farm", ("Badlands", "Underground Sea"), ())
    ouphe = replace(state.others[0], battlefield=(Thing("ouphe", find("Collector Ouphe")),))
    state = replace(state, others=(ouphe, *state.others[1:]))
    c = find(name)
    if not forbidden(state, v.ACTIVATE, c, mana_ability=True) or c.is_creature or facts.draws_while_here(c) or facts.finds_while_here(c):
        pytest.skip("it has a use besides, or the lock does not reach it")
    held = replace(state, hand=(Thing("it", c),))
    there = replace(state, me=replace(state.me, battlefield=(*state.me.battlefield, Thing("it", c, imprint="B"))))
    assert value(there, deck) <= value(held, deck)
