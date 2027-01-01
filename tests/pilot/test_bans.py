"""What an opponent forbids for a turn leaves the stack and no permanent shows it: the pilot has to remember it. And a permanent that came
back without its creature type is none, whatever is printed on it."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from commander_lab.pilot.cards import find
from commander_lab.pilot.execute.memory import Memory
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.mana import sources
from commander_lab.pilot.model.state import PASS, Kind, State

DECK = ["Finale of Devastation", "Trophy Mage", "Forest", "Swan Song", "Enduring Vitality"]
CAPTAIN = {"owner": "o", "name": "Ranger-Captain of Eos", "source_card": "Ranger-Captain of Eos",
           "ability_text": "Sacrifice Ranger-Captain of Eos: Your opponents can't cast noncreature spells this turn."}
SILENCE = {"owner": "o", "name": "Silence"}
HAND = [{"id": "h1", "name": "Finale of Devastation"}, {"id": "h2", "name": "Trophy Mage"}, {"id": "h3", "name": "Swan Song"}]
FORESTS = [{"id": f"f{k}", "name": "Forest", "tapped": False, "is_land": True} for k in range(4)]


def see(m: Memory, *stack: dict, turn: int = 3, listed: tuple[str, ...] = (), field: list[dict] | None = None) -> State:
    me = {"name": "me", "is_you": True, "life": 40, "library_size": 60, "hand_size": 3, "hand": HAND, "battlefield": field or FORESTS,
          "mana_pool": {"G": 3, "U": 3, "C": 3}}
    board = [me, {"name": "o", "life": 40, "library_size": 60, "battlefield": []}]
    return m.see(SimpleNamespace(observation={"board": board, "stack": list(stack)}, turn=turn, active_player="me", step="PRECOMBAT_MAIN", player_name="me",
                                 action_type="GAME_SELECT", legal=SimpleNamespace(choices=[{"id": i, "action": "cast"} for i in listed])))


def castable(state: State) -> set[str]:
    return {a.source.name for a in actions(state, Wishes()) if a.kind is Kind.CAST and a.source is not None}


@pytest.fixture
def m() -> Memory:
    return Memory.new("me", DECK, [])


@pytest.mark.parametrize(("ban", "left"), [(CAPTAIN, {"Trophy Mage"}), (SILENCE, set())])
def test_what_they_forbade_is_forbidden_for_the_turn(m: Memory, ban: dict, left: set[str]) -> None:
    assert {"Finale of Devastation", "Trophy Mage"} <= castable(see(m))
    see(m, ban)
    assert castable(see(m)) == left
    assert castable(see(m)) == left, "at every later decision of the turn"
    assert {"Finale of Devastation", "Trophy Mage"} <= castable(see(m, turn=4)), "and no longer"


def test_while_it_is_on_the_stack_we_may_still_answer(m: Memory) -> None:
    see(m)
    assert not see(m, SILENCE).grants


def test_what_the_engine_offers_is_not_forbidden(m: Memory) -> None:
    """Somebody countered it: we did not see that, but we see what we may cast."""
    see(m, SILENCE)
    assert "Finale of Devastation" in castable(see(m, listed=("h1", "h2")))


def test_a_creature_offered_says_nothing_against_a_ban_on_the_others(m: Memory) -> None:
    see(m, CAPTAIN)
    assert castable(see(m, listed=("h2",))) == {"Trophy Mage"}


def test_what_we_forbade_them_does_not_bind_us(m: Memory) -> None:
    see(m, {**SILENCE, "owner": "me"})
    assert "Finale of Devastation" in castable(see(m))


@pytest.mark.parametrize(("body", "taps"), [({"power": "3", "toughness": "3"}, True), ({}, False)])
def test_what_came_back_as_an_enchantment_does_not_tap_for_mana(m: Memory, body: dict, taps: bool) -> None:
    state = see(m, field=[*FORESTS, {"id": "e", "name": "Enduring Vitality", "tapped": False, "summoning_sick": False, **body}])
    assert any(s.ref.id == "e" for s in sources(state)) is taps


def test_a_trigger_for_once_a_turn_is_remembered(m: Memory) -> None:
    """Seen on the stack once, it is not to be expected of the next Elf of this turn; it is again in the turn after."""
    elves = [*FORESTS, {"id": "w", "name": "Elvish Warmaster", "tapped": False, "power": "2", "toughness": "2"}]
    came = {"owner": "me", "name": "Elvish Warmaster", "source_card": "Elvish Warmaster", "ability_text":
            "Whenever one or more other Elves you control enter, create a 1/1 green Elf Warrior creature token. This ability triggers only once each turn."}
    def expected(s: State) -> bool:
        elf = replace(s.hand[0], id="e", card=find("Llanowar Elves"))
        s = replace(s, stack=(), hand=(elf,))
        cast = next(apply(s, a) for a in actions(s, Wishes()) if a.kind is Kind.CAST)
        return any(i.card.name == "Elvish Warmaster" for i in apply(cast, PASS).stack)
    assert expected(see(m, field=elves))
    see(m, came, field=elves)
    assert not expected(see(m, field=elves))
    assert expected(see(m, field=elves, turn=4))
