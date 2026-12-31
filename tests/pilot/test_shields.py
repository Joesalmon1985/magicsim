"""Damage that is prevented kills nobody: a Fog saves us from a deadly attack, and is kept for one."""


import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import deck_of
from commander_lab.pilot.model.apply import apply, resolve_top
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.state import Assault, State, replace
from commander_lab.pilot.tactics import goodturn
from commander_lab.pilot.tactics.defence import fought, survivals

DECK = deck_of(("Kinnan, Bonder Prodigy",))
LANDS = "Plains|Forest|Swamp|Tundra|Bayou|Savannah"
BIG = "Leveler"                                       # 10/10


def attacked(hand: str, ours: str, life: int) -> State:
    s = at(hand, ours, other=BIG).with_me(life=life)
    return replace(s, mine=False, step="DECLARE_BLOCKERS", combat=tuple(Assault(t.ref, s.me.name) for t in s.others[0].battlefield))


@pytest.mark.parametrize("name", ["Fog", "Darkness", "Teferi's Protection", "Inkshield", "Comeuppance", "Riot Control", "Constant Mists", "Moonmist", "Selfless Squire"])
def test_it_saves_us(name: str) -> None:
    s = attacked(name, LANDS, 3)
    assert name in {p.steps[0].source.name for p in survivals(s, DECK)}


def test_a_creature_that_gives_itself_up() -> None:
    assert [p.steps[0].source.name for p in survivals(attacked("", LANDS + "|Spore Frog", 3), DECK)] == ["Spore Frog"]


@pytest.mark.parametrize("name", ["Glacial Chasm", "Solitary Confinement", "Blazing Archon"])
def test_what_stands_shields_us_already(name: str) -> None:
    s = attacked("Fog", f"{LANDS}|{name}", 3)
    assert not fought(s, s.combat).lost and not list(survivals(s, DECK))


def test_not_when_we_live_anyway() -> None:
    """The counterexample: with life enough it is kept."""
    assert not list(survivals(attacked("Fog", LANDS, 40), DECK))


def test_not_in_our_own_turn() -> None:
    s = replace(at("Fog|Teferi's Protection", LANDS), lands_played=1)
    assert goodturn.develop(s, DECK) is None


def test_once_is_enough() -> None:
    """After the first Fog the attack still stands, and a second would do nothing."""
    s = attacked("Fog|Darkness", LANDS, 3)
    a = next(a for a in actions(s, Wishes(payments=1)) if a.source is not None and a.source.name == "Fog")
    after = resolve_top(apply(s, a))
    assert after.grants and not list(survivals(after, DECK))
    assert not find("Fog").static
