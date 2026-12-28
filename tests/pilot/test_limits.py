"""How far life may be spent on cards is the owner's decision (commander_lab/pilot/limits.toml), at every life total and in every plan."""

import pytest

from commander_lab.pilot.cards import TABLE, find
from commander_lab.pilot.decks import rogsi
from commander_lab.pilot.limits import LIMITS
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.state import Item, PASS, Side, State, Thing, replace
from commander_lab.pilot.tactics import small


def test_every_limit_is_of_a_card_we_know() -> None:
    assert set(LIMITS) <= set(TABLE)


@pytest.mark.parametrize("held", [0, 1, 6, 12, 20, 23])
@pytest.mark.parametrize("life", [2, 10, 11, 14, 29, 30, 31, 40, 60])
def test_necropotence_keeps_ten_life_and_fills_a_hand_of_twenty(life: int, held: int) -> None:
    state = State(me=Side("me", life=life, library_size=80, battlefield=(Thing("n", find("Necropotence")),)), active="me",
                  hand=tuple(Thing(f"h{k}", find("Island")) for k in range(held)))
    n = 0
    while (a := next((a for a in actions(state, Wishes()) if a.source and a.source.id == "n"), None)) is not None:
        state, n = apply(apply(state, a), PASS), n + 1
        state = replace(state, fresh=float(n), stopped="")                      # as the memory counts them between two prompts
    assert n == min(max(0, 20 - held), max(0, life - 10)) and state.me.life == life - n


@pytest.mark.parametrize("life, more", [(1, False), (3, False), (11, True), (40, True)])
def test_ad_nauseam(life: int, more: bool) -> None:
    card = find("Ad Nauseam")
    state = State(me=Side("me", life=life, library_size=80), stack=(Item("a", card, True, "me", thing=Thing("a", card)),), active="me",
                  unseen=frozenset({"Dark Ritual", "Lotus Petal", "Brain Freeze", "Ad Nauseam"}))
    assert small.one_more(state, rogsi.DECK) is more
