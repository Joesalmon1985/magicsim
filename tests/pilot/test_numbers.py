"""The numbers of a plan say what they are named for, however long the line is."""

import pytest
from test_deck_bluefarm import LINES, seat

from commander_lab.pilot.decks import bluefarm
from commander_lab.pilot.model.state import replace
from commander_lab.pilot.strategy.choose import inclined, worth
from commander_lab.pilot.tactics import plans
from commander_lab.pilot.tactics.numbers import by_draw
from commander_lab.pilot.tactics.value import value

LOOPS = [n for n in LINES if n.startswith("Breach")]


@pytest.mark.parametrize("line", LOOPS)
def test_a_loop_uses_each_card_up_once(line: str) -> None:
    """Cast again and again out of the graveyard, it is still the one card that is lost if the line fails."""
    where, more = LINES[line]
    state = seat("bluefarm", *where, **more)
    won = next(p for p in plans(state, bluefarm.DECK) if p.after.won)
    assert len(won.steps) > 20 and won.features.spent <= len(state.hand) + len(state.me.battlefield)
    assert won.features.spent == len(state.hand)


@pytest.mark.parametrize("line", LOOPS)
def test_a_proven_win_goes_before_all_that_may_win(line: str) -> None:
    where, more = LINES[line]
    offered = plans(seat("bluefarm", *where, **more), bluefarm.DECK)
    weights = inclined(bluefarm.DECK.style)
    best = max(offered, key=lambda p: worth(p, weights))
    assert best.certain and best.after.won, [(p.name, round(worth(p, weights), 1)) for p in offered]


def test_the_position_counts_for_the_part_in_which_we_do_not_win() -> None:
    where, more = LINES["Breach found by a tutor"]
    state = seat("bluefarm", *where, **more)
    state = replace(state, unseen=state.unseen - {"Underworld Breach"})                 # no win is proved: beside one no draw is planned
    draw = next(p for p in plans(state, bluefarm.DECK) if p.features.wins and not p.after.won)
    chance = by_draw(draw.after, state)
    assert 0 < chance < 1 and draw.features.gain == pytest.approx((1 - chance) * (value(draw.after, bluefarm.DECK) - value(state, bluefarm.DECK)))
