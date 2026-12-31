"""Spells that are also lands: every card of the pool that has a land on its other side can be played as that land."""

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.generic import other_sides
from commander_lab.pilot.cards.vocabulary import EntersTapped, PayLife
from commander_lab.pilot.model.actions import actions
from commander_lab.pilot.model.apply import apply, settle
from commander_lab.pilot.model.state import Kind, Side, State, Thing

LANDS = sorted(n for n, s in other_sides().items() if "Land" in s["types"] and not find(n).is_land)


@pytest.mark.parametrize("name", LANDS)
def test_it_can_be_played_as_its_land(name: str) -> None:
    state = State(me=Side("me", library_size=50), hand=(Thing("p1", find(name)),), active="me", colours="WUBRG")
    played = [apply(state, a) for a in actions(state) if a.kind is Kind.LAND]
    assert played and all(s.me.battlefield[0].card.is_land and s.me.battlefield[0].card.mana_abilities for s in played)


@pytest.mark.parametrize("name", ["Temple Garden", "Sea Gate, Reborn", "Fell Mire"])
def test_a_land_that_asks_for_life_need_not_come_tapped(name: str) -> None:
    (enters,) = find(name).enters
    assert isinstance(enters, EntersTapped) and isinstance(enters.unless, PayLife)


def test_a_graveyard_is_any_graveyard() -> None:
    """Animate Dead and its like take the dearest creature of an opponent too; Persist and Victimize look in our own."""
    them = Side("them", graveyard=(Thing("p9", find("Craterhoof Behemoth")),), library_size=50)
    ours = (Thing("p5", find("Solemn Simulacrum")), Thing("p6", find("Wood Elves")))
    def names(card: str) -> set[str]:
        state = State(me=Side("me", graveyard=ours, battlefield=(Thing("p4", find("Llanowar Elves")),), library_size=50), others=(them,), pool="WUBRGBB", hand=(Thing("p1", find(card)),),
                      active="me", colours="WUBRG")
        return {r.name for a in actions(state) if a.kind is Kind.CAST for r in (*a.targets, *(q for p in a.picks if p.what == "target" for q in p.refs))}
    assert "Craterhoof Behemoth" in names("Animate Dead") and "Craterhoof Behemoth" in names("Reanimate")
    assert names("Persist") == names("Victimize") == {"Solemn Simulacrum", "Wood Elves"}


@pytest.mark.parametrize("name", ["Noxious Revival"])
def test_a_card_goes_from_the_graveyard_to_the_top_and_is_drawn_next(name: str) -> None:
    state = State(me=Side("me", graveyard=(Thing("p5", find("Dark Ritual")),), library_size=50), pool="G", hand=(Thing("p1", find(name)),), active="me", colours="G")
    (after, *_) = [settle(apply(state, a)) for a in actions(state) if a.kind is Kind.CAST]
    assert after.top == ("Dark Ritual",) and after.me.library_size == 51 and "Dark Ritual" not in {t.card.name for t in after.me.graveyard}


def test_what_yawgmoths_will_lets_us_cast_is_gone_afterwards() -> None:
    state = State(me=Side("me", graveyard=(Thing("p5", find("Dark Ritual")),), library_size=50), pool="BBBB", hand=(Thing("p1", find("Yawgmoth's Will")),), active="me", colours="B")
    (after, *_) = [settle(apply(state, a)) for a in actions(state) if a.kind is Kind.CAST]
    (again, *_) = [settle(apply(after, a)) for a in actions(after) if a.kind is Kind.CAST]
    assert again.pool == "BBB" and not again.me.graveyard and not [a for a in actions(again) if a.kind is Kind.CAST]
