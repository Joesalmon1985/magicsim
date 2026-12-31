"""A spell that finds basic lands is for casting: it is worth its land, there may be several of one name, and a commander is no card in hand."""

from dataclasses import replace

import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import deck_of
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.apply import apply, settle
from commander_lab.pilot.model.state import Kind, State
from commander_lab.pilot.tactics import facts, goodturn
from commander_lab.pilot.tactics.value import value

DECK = deck_of(("Kinnan, Bonder Prodigy",))


def lands(s: State) -> list[str]:
    return sorted(t.card.name for t in s.me.battlefield if t.card.is_land)


@pytest.mark.parametrize("spell", ["Rampant Growth", "Nature's Lore", "Cultivate", "Sakura-Tribe Elder", "Three Visits"])
def test_with_nothing_better_to_do_it_is_cast(spell: str) -> None:
    s = replace(at(spell, "Tropical Island|Breeding Pool|Yavimaya Coast", unseen="Forest|Island|Ponder"), colours="GU", lands_played=1, more=(("Forest", 5), ("Island", 4))).with_me(library_size=12)
    plan = goodturn.develop(s, DECK)
    assert plan is not None and any(a.source is not None and a.source.name == spell for a in plan.steps)


def test_what_finds_the_card_we_need_waits_for_it() -> None:
    """The counterexample: a search for anything is worth more than a card, and is not spent on nothing."""
    assert not facts.finds_only_basics(find("Demonic Tutor")) and not facts.finds_only_basics(find("Crop Rotation"))
    assert facts.finds_only_basics(find("Cultivate")) and not facts.finds_only_basics(find("Island"))


def test_one_forest_after_the_other() -> None:
    s = replace(at("Cultivate", "Tropical Island|Breeding Pool|Yavimaya Coast", unseen="Forest"), lands_played=1).with_me(library_size=3)
    def cast(s: State) -> State:
        (a,) = [a for a in actions(s, Wishes(wants=frozenset({"Forest"}))) if a.kind is Kind.CAST and len(a.picks) == 2][:1]
        return settle(apply(s, a))
    after = cast(replace(s, more=(("Forest", 2),)))
    assert not after.stopped and "Forest" in lands(after) and [t.card.name for t in after.hand] == ["Forest"]
    assert after.unseen == {"Forest"} and after.more == () and after.me.library_size == 1 and len({*after.places}) == len(after.me.battlefield) + 1 + len(after.me.graveyard)
    assert "not to be found" in cast(s.with_me(library_size=1)).stopped                     # there was only one


def test_a_commander_in_hand_is_worth_casting() -> None:
    s = replace(at("Llanowar Elves", "Tropical Island|Breeding Pool"), lands_played=1)
    ours = replace(s, hand=tuple(replace(t, commander=True) for t in s.hand))
    (a,) = [a for a in actions(ours) if a.kind is Kind.CAST][:1]
    assert value(settle(apply(ours, a)), DECK) > value(ours, DECK)
