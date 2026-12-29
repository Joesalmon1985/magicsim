"""Cards in our exile that something lets us play: the engine's list of plays shows them, and the model takes them as it takes our hand."""

from types import SimpleNamespace

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.execute.memory import Memory
from commander_lab.pilot.model.actions import actions
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.state import Kind, State
from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.tactics import plans

SPELLS = ("Gitaxian Probe", "Rite of Flame", "Sol Ring", "Ragavan, Nimble Pilferer")
LANDS = ("Badlands", "Ancient Tomb")
DECK = next(d for d in DECKS if d.name == "RogSi")


def request(exile: tuple[str, ...], offered: tuple[str, ...], turn: int = 2, lands: int = 0, field: tuple[str, ...] = ("Badlands", "Volcanic Island")) -> SimpleNamespace:
    def things(names: tuple[str, ...], where: str) -> list[dict]:
        return [{"id": f"{where}{k}", "name": n, "is_land": find(n).is_land} for k, n in enumerate(names)]
    mine = {"name": "me", "is_you": True, "life": 40, "library_size": 60, "hand_size": 0, "exile": things(exile, "x"), "battlefield": things(field, "b")}
    choices = [{"id": f"x{exile.index(n)}", "name": n, "action": "activate", "playable_abilities": [("Play " if find(n).is_land else "Cast ") + n]} for n in offered]
    return SimpleNamespace(observation={"board": [mine], "land_drops_used": lands}, turn=turn, active_player="me", step="PRECOMBAT_MAIN", player_name="me", message="",
                           action_type="GAME_SELECT", legal=SimpleNamespace(choices=choices))


def memory() -> Memory:
    return Memory.new("me", [*SPELLS, *LANDS, "Swamp", "Volcanic Island"], [])


def plays(s: State) -> set[str]:
    return {a.source.name for a in actions(s) if a.source and a.source.id.startswith("x")}


@pytest.mark.parametrize("name", [*SPELLS, *LANDS])
def test_only_what_is_offered_is_played(name: str) -> None:
    exile = (name, "Mana Vault")
    assert plays(memory().see(request(exile, (name,)))) == {name}
    assert plays(memory().see(request(exile, ()))) == set()


@pytest.mark.parametrize("name", [*SPELLS, *LANDS])
def test_it_leaves_the_exile_and_is_used_up(name: str) -> None:
    s = memory().see(request((name,), (name,)))
    a = next(a for a in actions(s) if a.source and a.source.name == name)
    after = apply(s, a)
    assert not after.me.exile and not plays(after)
    assert after.lands_played == (a.kind is Kind.LAND)


def test_leave_is_remembered_for_this_turn_only() -> None:
    """The engine lists what can be paid now: with the lands tapped the card is still ours to play."""
    m = memory()
    m.see(request(("Rite of Flame",), ("Rite of Flame",)))
    assert plays(m.see(request(("Rite of Flame",), ()))) == {"Rite of Flame"}
    assert plays(m.see(request(("Rite of Flame",), (), turn=3))) == set()


def test_a_second_land_is_not_played_from_there() -> None:
    assert plays(memory().see(request(("Ancient Tomb",), ("Ancient Tomb",), lands=1))) == set()


@pytest.mark.parametrize("name", ["Gitaxian Probe", "Sol Ring", "Ancient Tomb"])
def test_a_plan_plays_it(name: str) -> None:
    found = plans(memory().see(request((name,), (name,))), DECK)
    assert any(a.source and a.source.name == name for p in found for a in p.steps)
