"""A play the engine does not list because it cannot tell that it is payable: its mana is made first, in an order that works."""

from test_deck_hashaton import made
from test_deck_sisay import CARDS, DEREVI, SELVALA, SISAY

from commander_lab.pilot.cards import find
from commander_lab.pilot.execute.send import floated_first
from commander_lab.pilot.model import apply
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.legal import refused
from commander_lab.pilot.model.state import Action, Kind, State, Thing


def search(state: State) -> Action | None:
    return next((a for a in actions(state, Wishes(wants=frozenset({DEREVI}), only=frozenset({SISAY, SELVALA}))) if a.kind is Kind.ACTIVATE and a.source.name == SISAY), None)


def test_what_a_source_costs_is_made_before_it() -> None:
    """Selvala makes as much as our strongest creature has power, for {G}; the engine counts neither."""
    state = made(CARDS, field=(SISAY, SELVALA, "Lotho, Corrupt Shirriff", "Magda, Brazen Outlaw", "Emiel the Blessed"))
    state = state.with_me(battlefield=(*state.me.battlefield, Thing("token", find("Treasure"), token=True)))
    play = search(state)
    assert play is not None
    steps = floated_first(play, state)
    assert [(a.kind, a.source.name) for a in steps] == [(Kind.MANA, "Treasure"), (Kind.MANA, SELVALA), (Kind.ACTIVATE, SISAY)]
    for a in steps:
        assert not refused(state, a)
        state = apply(state, a)
    assert not {"Treasure"} & {t.card.name for t in state.me.battlefield}


def test_plain_lands_are_no_reason() -> None:
    """The engine counts them itself: then something else forbids the play, and mana made for it would be lost."""
    state = made(CARDS, field=(SISAY, "Bayou", "Plateau", "Tundra", "Savannah", "Volcanic Island"))
    play = search(state)
    assert play is not None and floated_first(play, state) == ()
