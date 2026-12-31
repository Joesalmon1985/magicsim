"""The turns after this one: what they show, that they use only what is known, and that nothing of it runs unless it is asked for."""

from dataclasses import replace

import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import deck_of
from commander_lab.pilot.model.state import Kind, State
from commander_lab.pilot.tactics import goodturn
from commander_lab.pilot.tactics.horizon import HORIZON, Horizon, follow
from commander_lab.pilot.tactics.planner import _Then

DECK = deck_of(("Kinnan, Bonder Prodigy",))
TWO = Horizon(turns=2)


def names(turn) -> list[str]:
    return [a.source.name for a in turn if a.source is not None and a.kind in (Kind.CAST, Kind.LAND)]


def developed(s: State, h: Horizon):
    return goodturn.develop(s, DECK, horizon=h)


def test_it_is_off_unless_the_build_says_otherwise() -> None:
    assert HORIZON.turns == 0
    s = replace(at("Forest|Llanowar Elves", "Island"), colours="GU")
    assert developed(s, HORIZON).later == ()


def test_the_schedule_names_what_each_turn_can_pay() -> None:
    """A land each turn, and the dear creature only once there is mana for it."""
    s = replace(at("Forest|Island|Solemn Simulacrum", "Tropical Island|Yavimaya Coast", unseen="Ponder|Opt|Negate"), colours="GU")
    plan = developed(s, TWO)
    assert len(names(plan.steps)) == 1 and find(names(plan.steps)[0]).is_land
    assert len(plan.later) == 2 and "Solemn Simulacrum" in names(plan.later[0]) and len([n for n in names(plan.later[0]) if find(n).is_land]) == 1
    assert "Solemn Simulacrum" not in names(plan.later[1])


@pytest.mark.parametrize("unseen", ["Ponder|Opt|Negate", "Craterhoof Behemoth|Gaea's Cradle|Mana Crypt"])
def test_what_we_shall_draw_is_not_known(unseen: str) -> None:
    """The same turns whatever the library holds: nothing of it is named."""
    s = replace(at("Forest|Island|Solemn Simulacrum", "Tropical Island|Yavimaya Coast", unseen=unseen), colours="GU")
    said = [n for turn in developed(s, TWO).later for n in names(turn)]
    assert not set(said) & set(unseen.split("|"))


def test_opponents_and_our_own_position_are_not_touched() -> None:
    s = replace(at("Forest|Solemn Simulacrum", "Tropical Island|Yavimaya Coast|Mystic Sanctuary", other="Llanowar Elves"), colours="GU")
    before = s.key
    developed(s, TWO)
    assert s.key == before


def test_a_game_that_ends_is_not_played_on() -> None:
    """No library: there is no next turn to see."""
    s = replace(at("Forest|Llanowar Elves", "Island"), colours="GU").with_me(library_size=0)
    seen = follow(s, DECK, TWO, lambda there, work: goodturn.develop(there, DECK, horizon=Horizon(), work=work), _Then())
    assert seen.turns == () and seen.worth == 0.0
