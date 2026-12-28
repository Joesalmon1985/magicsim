"""A plan that needs a land takes the one that costs us least of those that do."""

import pytest
from test_riches import position

from commander_lab.pilot.decks import kinnan
from commander_lab.pilot.model.state import Kind, replace
from commander_lab.pilot.tactics.planner import of_recipe

RECIPE = next(r for r in kinnan.DECK.recipes if r.name == "endless mana")
FIELD = ("Kinnan, Bonder Prodigy", "Ancient Tomb")


def lands(*hand: str) -> list[str]:
    state, _ = position((*hand, "Basalt Monolith"), FIELD)
    plan = of_recipe(replace(state, unseen=frozenset({"Island", "Forest"}), lands_played=0), kinnan.DECK, RECIPE)
    assert plan is not None and plan.certain
    return [a.source.name for a in plan.steps if a.kind is Kind.LAND and a.source]


@pytest.mark.parametrize("other", ["Flooded Strand", "Misty Rainforest", "Island", "Command Tower"])
@pytest.mark.parametrize("answer", ["Otawara, Soaring City", "Boseiju, Who Endures"])
def test_the_land_that_is_an_answer_stays_in_hand(answer: str, other: str) -> None:
    assert lands(answer, other) == lands(other, answer) == [other]


@pytest.mark.parametrize("answer", ["Otawara, Soaring City", "Boseiju, Who Endures"])
def test_but_it_is_played_if_no_other_will_do(answer: str) -> None:
    assert lands(answer) == [answer]
