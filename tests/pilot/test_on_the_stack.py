"""An answer hits the spell it was meant for: the engine shows a waiting spell without an id and asks for it with one."""

import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import deck_of
from commander_lab.pilot.execute.reply import _first
from commander_lab.pilot.execute.unplanned import unplanned
from commander_lab.pilot.model.state import Item, Ref, State, replace
from commander_lab.pilot.wire.prompts import Ask, Option, Prompt, Topic

DECK = deck_of(("Kinnan, Bonder Prodigy",))
FREEZE, CHAIN, CONSULT = "Brain Freeze", "Chain of Vapor", "Demonic Consultation"


def waiting(*names: str) -> State:
    """The first named lies at the bottom."""
    items = [Item(f"stack:{k}:{n}", find(n), False, "other", is_spell=True) for k, n in enumerate(names, 1)]
    return replace(at("", "Island"), stack=tuple(reversed(items)))


def listed(*options: tuple[str, str]) -> Prompt:
    return Prompt(Ask.ONE_OF, Topic.TARGET, tuple(Option(k, n) for k, n in options))


@pytest.mark.parametrize("order", [1, -1])
def test_the_spell_that_was_meant(order: int) -> None:
    p = listed(*(("p7", CHAIN), ("p9", CONSULT))[::order])
    found = _first(p, (Ref(f"stack:1:{CONSULT}", CONSULT),), waiting(CONSULT, CHAIN))
    assert found is not None and found.key == "p9"


@pytest.mark.parametrize("height, key", [(1, "p98"), (2, "p101"), (3, "p102")])
def test_of_several_of_one_name_the_one_at_that_height(height: int, key: str) -> None:
    """Numbers, not letters: 98 comes before 101."""
    p = listed(("p102", FREEZE), ("p98", FREEZE), ("p101", FREEZE))
    found = _first(p, (Ref(f"stack:{height}:{FREEZE}", FREEZE),), waiting(FREEZE, FREEZE, FREEZE))
    assert found is not None and found.key == key


def test_what_is_not_listed_is_not_replaced_by_another() -> None:
    assert _first(listed(("p7", CHAIN)), (Ref(f"stack:1:{CONSULT}", CONSULT),), waiting(CONSULT, CHAIN)) is None


PLAYERS = tuple(Option(k, n, is_player=True, you=n == "me") for k, n in (("p4", "caster"), ("p3", "me"), ("p1", "third")))


def redirected(to: str) -> State:
    """Our Misdirection resolves on a Brain Freeze aimed at this player."""
    freeze = Item("stack:1:Brain Freeze", find(FREEZE), False, "caster", is_spell=True, targets=(Ref(to, to),))
    ours = Item("stack:2:Misdirection", find("Misdirection"), True, "me", is_spell=True, targets=(Ref("p361", FREEZE),))
    state = at("", "Island")
    first = state.others[0]
    return replace(state, stack=(ours, freeze), others=(replace(first, name="caster", id="p4"), replace(first, name="third", id="p1")))


@pytest.mark.parametrize("was", ["p4", "p1", "p3"])
@pytest.mark.parametrize("order", [1, -1])
def test_a_new_target_is_another_one(was: str, order: int) -> None:
    said = unplanned(Prompt(Ask.ONE_OF, Topic.TARGET, PLAYERS[::order]), redirected(was), DECK)
    assert said["choice"] not in {was, "p3"}


@pytest.mark.parametrize("order", [1, -1])
def test_a_search_for_two_players_is_ours_first(order: int) -> None:
    """Scheming Symmetry: two target players. Then the one who holds least."""
    ours = Item("stack:1:Scheming Symmetry", find("Scheming Symmetry"), True, "me", is_spell=True)
    state = at("", "Swamp")
    first = state.others[0]
    state = replace(state, stack=(ours,), others=(replace(first, name="caster", id="p4", hand_size=6), replace(first, name="third", id="p1", hand_size=2)))
    assert unplanned(Prompt(Ask.ONE_OF, Topic.TARGET, PLAYERS[::order]), state, DECK)["choice"] == "p3"
    rest = tuple(o for o in PLAYERS if not o.you)[::order]
    assert unplanned(Prompt(Ask.ONE_OF, Topic.TARGET, rest), state, DECK)["choice"] == "p1"


def test_harm_is_not_for_us() -> None:
    """Brain Freeze puts cards into a graveyard: it neither draws nor searches."""
    ours = Item("stack:1:Brain Freeze", find(FREEZE), True, "me", is_spell=True)
    state = at("", "Island")
    state = replace(state, stack=(ours,), others=(replace(state.others[0], name="third", id="p1"),))
    assert unplanned(Prompt(Ask.ONE_OF, Topic.TARGET, PLAYERS[1:]), state, DECK)["choice"] == "p1"


def test_a_hand_is_looked_at_that_is_not_ours() -> None:
    ours = Item("stack:1:Gitaxian Probe", find("Gitaxian Probe"), True, "me", is_spell=True)
    state = at("", "Island")
    state = replace(state, stack=(ours,), others=(replace(state.others[0], name="third", id="p1"),))
    assert unplanned(Prompt(Ask.ONE_OF, Topic.TARGET, PLAYERS[1:]), state, DECK)["choice"] == "p1"
