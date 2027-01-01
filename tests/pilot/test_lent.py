"""Cards in our exile that something lets us play: the engine's list of plays shows them, and the model takes them as it takes our hand."""

from types import SimpleNamespace

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.execute.memory import Memory
from commander_lab.pilot.model.actions import actions
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.state import Kind, State, replace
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


def test_what_an_aura_was_put_on_is_remembered() -> None:
    """The board does not show it. When either is gone, so is the bond."""
    field, m = ("Badlands", "Volcanic Island", "Swamp"), Memory.new("me", ["Wild Growth", "Badlands", "Volcanic Island", "Swamp"], [])

    def at(names: tuple[str, ...], hand: tuple[str, ...] = (), stack: bool = False) -> State:
        req = request((), (), field=names)
        mine = req.observation["board"][0]
        for k, c in enumerate(mine["battlefield"]):
            c["id"] = "g" if c["name"] == "Wild Growth" else f"b{k}"
        mine["hand"] = [{"id": "g", "name": n} for n in hand]
        if stack:
            req.observation["stack"] = [{"id": "g", "name": "Wild Growth", "owner": "me"}]
        return m.see(req)
    before = at(field, hand=("Wild Growth",))
    cast = next((a for a in actions(replace(before, pool="G")) if a.kind is Kind.CAST and a.targets and a.targets[0].id == "b1"), None)
    assert cast is not None
    m.send(cast)
    at(field, stack=True)
    after = at((*field, "Wild Growth"))
    assert next(t for t in after.me.battlefield if t.id == "g").attached == "b1"
    assert next(t for t in at((*field, "Wild Growth")).me.battlefield if t.id == "g").attached == "b1"
    assert not any(t.attached for t in at((field[0],)).me.battlefield) and not m.known.hosts


def test_what_an_ability_allows_holds_after_it_has_resolved() -> None:
    """Emry: the engine offered the cast from the graveyard, and the pilot did not know that it had the leave it had asked for."""
    from commander_lab.pilot.cards import find, vocabulary as v
    from commander_lab.pilot.execute.memory import Memory
    from commander_lab.pilot.model.state import Item, Ref

    emry = find("Emry, Lurker of the Loch")
    ability = next(a for a in emry.abilities if any(isinstance(e, v.Grant) for e in a.effects))
    memory = Memory.new("me", ["Ornithopter"], [])
    memory._resolved(Item("x", emry, True, "me", ability.effects, False, targets=(Ref("g1", "Ornithopter"),)))
    [grant] = memory.known.grants
    assert isinstance(grant.gives, v.CastFromGraveyard) and grant.gives.what.name == "Ornithopter"


def test_an_ability_does_not_do_again_what_its_card_does_when_cast() -> None:
    from commander_lab.pilot.cards import find
    from commander_lab.pilot.execute.memory import Memory
    from commander_lab.pilot.model.state import Item

    memory = Memory.new("me", [], [])
    memory._resolved(Item("x", find("Yawgmoth's Will"), True, "me", (), False))
    assert not memory.known.grants
