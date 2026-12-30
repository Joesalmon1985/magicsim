"""A game that ended before its first turn is a failure, not a draw: it must be played again, not counted."""

import pytest

from commander_lab.runner import never_played

NOTHING = {"eliminated": [], "turns": None, "winner": None, "game_over": False}


def test_a_table_that_never_played() -> None:
    assert never_played(NOTHING)


@pytest.mark.parametrize("more", [{"turns": 12}, {"game_over": True}, {"winner": "Kinnan"}, {"eliminated": ["Kinnan"]}])
def test_what_was_played_counts(more: dict) -> None:
    assert not never_played({**NOTHING, **more})
