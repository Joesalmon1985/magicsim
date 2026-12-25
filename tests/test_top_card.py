"""A fetch land is held while a tutored card lies on top of our library, and no longer (F-186)."""
from types import SimpleNamespace as NS

import pytest

from commander_lab.agents.csi import top_card


def prompt(turn, library, *graveyard):
    return NS(turn=turn, observation={"board": [{"is_you": False, "library_size": 5, "graveyard": [{"name": "Vampiric Tutor"}]},
                                                {"is_you": True, "library_size": library, "graveyard": [{"name": g} for g in graveyard]}]})


def held(*prompts):
    m = NS()
    for p in prompts:
        top_card.note(m, prompt(*p))
    return m.__dict__["scs_toptutor"]["turn"] >= 0


SEAL, VAMP = "Imperial Seal", "Vampiric Tutor"


@pytest.mark.parametrize("name, prompts, on_top", [
    ("cast after our draw: until the next one", [(1, 90), (1, 90, SEAL), (2, 90, SEAL)], True),
    ("drawn in the next turn's draw step", [(1, 90), (1, 90, SEAL), (2, 89, SEAL)], False),
    ("no prompt between the cast and the draw", [(1, 90), (2, 89, SEAL)], False),
    ("in our own upkeep", [(2, 90), (2, 90, VAMP)], True),
    ("in our own upkeep, then drawn", [(2, 90), (2, 90, VAMP), (2, 89, VAMP)], False),
    ("in an opponent's turn, then drawn in the same round", [(2, 90), (2, 90, VAMP), (2, 89, VAMP)], False),
    ("a draw step without a draw", [(1, 90), (1, 90, SEAL), (2, 90, SEAL), (2, 90, SEAL)], True),
    ("drawn at once with another card", [(1, 90), (1, 90, SEAL), (1, 89, SEAL, "Brainstorm")], False),
    ("a second one after the first was drawn", [(1, 90), (1, 90, SEAL), (2, 89, SEAL), (2, 89, SEAL, VAMP)], True),
    ("none", [(1, 90), (2, 89)], False)])
def test_the_card_on_top(name, prompts, on_top):
    assert held(*prompts) is on_top, name


def test_a_prompt_without_our_board_changes_nothing():
    top_card.note(m := NS(), NS(turn=1, observation={}))
    assert m.__dict__ == {}
