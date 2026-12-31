"""Cards described in cards/common_more.py, played in the model, with what must not happen beside it."""

import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import deck_of
from commander_lab.pilot.model.actions import actions
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.rules import power
from commander_lab.pilot.model.state import PASS, State, Thing, replace
from commander_lab.pilot.tactics import goodturn, loops

DECK = deck_of(("Kinnan, Bonder Prodigy",))
FIVE = "Swamp|Badlands|Bayou|Underground Sea|Watery Grave"


def dead(s: State, names: str) -> State:
    return s.with_me(graveyard=tuple(Thing(f"g{k}", find(n)) for k, n in enumerate(names.split("|"))))


def after(s: State, name: str) -> State:
    a = next(a for a in actions(s) if a.source is not None and a.source.name == name)
    return loops.settled(apply(s, a), (a,)).after


def names(things: tuple[Thing, ...]) -> set[str]:
    return {t.card.name for t in things if t.card.is_creature}


def test_the_living_and_the_dead_change_places() -> None:
    s = dead(at("Living Death", FIVE + "|Llanowar Elves", other="Reclamation Sage|Sol Ring"), "Craterhoof Behemoth|Thassa's Oracle|Ponder")
    end = after(s, "Living Death")
    assert names(end.me.battlefield) == {"Craterhoof Behemoth", "Thassa's Oracle"} and "Llanowar Elves" in names(end.me.graveyard)
    assert not names(end.others[0].battlefield) and "Reclamation Sage" in names(end.others[0].graveyard) and len(end.others[0].battlefield) == 1


@pytest.mark.parametrize("dead_ones, ours, now", [("Craterhoof Behemoth|Terror of the Peaks", "", True), ("Llanowar Elves", "|Terror of the Peaks", False)])
def test_who_has_more_among_the_dead_plays_it(dead_ones: str, ours: str, now: bool) -> None:
    s = replace(dead(at("Living Death", FIVE + ours), dead_ones), lands_played=1).with_me(library_size=60)
    plan = goodturn.develop(s, DECK)
    assert (plan is not None and any(a.source is not None and a.source.name == "Living Death" for a in plan.steps)) == now


def test_a_power_that_is_counted() -> None:
    s = at("", "Adeline, Resplendent Cathar|Llanowar Elves|Faeburrow Elder")
    here = {t.card.name: power(s, t) for t in s.me.battlefield if t.card.is_creature}
    assert here["Adeline, Resplendent Cathar"] == 3 and here["Faeburrow Elder"] == 2


@pytest.mark.parametrize("name", ["Dark Deal", "Shatterskull Smashing", "Torment of Hailfire", "Approach of the Second Sun", "Winds of Rath", "Kozilek's Command",
                                  "Devastating Onslaught", "Drown in the Loch", "Fire Covenant", "Selective Obliteration", "Slaughter the Strong", "Wear // Tear"])
def test_it_can_be_cast(name: str) -> None:
    lands = "Swamp|Badlands|Bayou|Underground Sea|Watery Grave|Sacred Foundry|Godless Shrine|Eldrazi Temple|Ancient Tomb|Wastes|Sol Ring"
    s = dead(at(name, lands, other="Reclamation Sage|Sol Ring|Craterhoof Behemoth"), "Ponder")
    if name == "Drown in the Loch":
        s = replace(s, others=tuple(replace(o, graveyard=tuple(Thing(f"x{k}", find("Island")) for k in range(9))) for o in s.others))
    assert any(a.source is not None and a.source.name == name for a in actions(s))


def test_a_land_that_needs_company() -> None:
    few, many = at("Field of the Dead", "|".join(["Swamp", "Badlands"])), at("Field of the Dead", "Swamp|Badlands|Bayou|Underground Sea|Watery Grave|Island")
    assert not any(t.token for t in after(few, "Field of the Dead").me.battlefield) and any(t.token for t in after(many, "Field of the Dead").me.battlefield)


def test_a_hand_is_counted_before_it_goes() -> None:
    s = at("Dark Deal|Ponder|Brainstorm|Opt", "Swamp|Badlands|Bayou").with_me(library_size=60)
    a = next(a for a in actions(s) if a.source is not None and a.source.name == "Dark Deal")
    assert apply(apply(s, a), PASS).fresh == 2
    s = at("Dark Deal", "Swamp|Badlands|Bayou").with_me(library_size=60)
    assert apply(apply(s, next(a for a in actions(s) if a.source is not None and a.source.name == "Dark Deal")), PASS).fresh == 0
