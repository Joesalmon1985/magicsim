"""A win that is proven is taken, before all that only may win, however the numbers stand; for every deck and position of the tests."""

import pytest
from desk import FIXTURES, fixture
from test_deck_bluefarm import LINES, seat
from test_deck_rogthras import FINALE, KILL

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import bluefarm, deck_of, rogthras
from commander_lab.pilot.decks.recipe import Deck
from commander_lab.pilot.model.state import State, Thing, replace
from commander_lab.pilot.strategy.choose import choose, inclined
from commander_lab.pilot.tactics import plans
from commander_lab.pilot.weights import WEIGHTS


def recorded(name: str) -> tuple[State, Deck]:
    state, _, commanders = fixture(name)
    return state, deck_of(tuple(commanders))


PLACES = {**{n: (lambda w=w, m=m: (seat("bluefarm", *w, **m), bluefarm.DECK)) for n, (w, m) in LINES.items()},
          "Finale of RogThras": lambda: (seat("rogthras", FINALE, KILL, theirs=10), rogthras.DECK),
          **{p.stem: (lambda n=p.stem: recorded(n)) for p in sorted(FIXTURES.glob("*.json")) if p.stem != "questions"}}


@pytest.mark.parametrize("held", [0, 2, 7])
@pytest.mark.parametrize("place", PLACES)
def test_a_proven_win_that_nobody_is_seen_to_stop_is_taken(place: str, held: int) -> None:
    state, deck = PLACES[place]()
    state = replace(state, others=tuple(replace(o, hand_size=held, known_hand=()) for o in state.others))
    offered = plans(state, deck)
    if not any(p.certain and p.after.won and not p.features.known for p in offered):
        pytest.skip("no proven win here")
    for style in WEIGHTS.style:
        for draw in (0.0, 0.5, 0.99):
            chosen = offered[choose(offered, inclined(style), draw)]
            assert chosen.certain and chosen.after.won, (style, chosen.name)


def test_an_answer_that_is_seen_leaves_it_to_strategy() -> None:
    """Then to wait, or to protect it first, may be better: the numbers decide."""
    where, more = LINES["Oracle and Consultation"]
    state = seat("bluefarm", *where, **more)
    first = replace(state.others[0], hand_size=1, known_hand=(find("Force of Will"), find("Swan Song")),
                    battlefield=tuple(Thing(f"i{k}", find("Island")) for k in range(5)))
    offered = plans(replace(state, others=(first, *state.others[1:])), bluefarm.DECK)
    won = [p for p in offered if p.after.won]
    assert won and all(p.features.known for p in won)
    dear = {**inclined("even"), "known_wins": -100.0}
    assert not offered[choose(offered, dear, 0.0)].after.won
