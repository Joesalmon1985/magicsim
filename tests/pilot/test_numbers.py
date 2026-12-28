"""The numbers of a plan say what they are named for, however long the line is."""

import pytest
from test_deck_bluefarm import LINES, seat

from commander_lab.pilot.decks import bluefarm
from commander_lab.pilot.tactics import plans

LOOPS = [n for n in LINES if n.startswith("Breach")]


@pytest.mark.parametrize("line", LOOPS)
def test_a_loop_uses_each_card_up_once(line: str) -> None:
    """Cast again and again out of the graveyard, it is still the one card that is lost if the line fails."""
    where, more = LINES[line]
    state = seat("bluefarm", *where, **more)
    won = next(p for p in plans(state, bluefarm.DECK) if p.after.won)
    assert len(won.steps) > 20 and won.features.spent <= len(state.hand) + len(state.me.battlefield)
    assert won.features.spent == len(state.hand)
