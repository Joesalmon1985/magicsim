"""What a card says about mana, read to its last word: how much, which colours, and what it may be spent on."""

import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.card import cost_of
from commander_lab.pilot.cards.manatext import mana
from commander_lab.pilot.cards.vocabulary import CHOSEN, AddMana, MoreMana
from commander_lab.pilot.cards.words import Count, Counters, Devotion, Filter
from commander_lab.pilot.model.actions import actions
from commander_lab.pilot.model.apply import apply, settle
from commander_lab.pilot.model.mana import sources
from commander_lab.pilot.model.move import paid
from commander_lab.pilot.model.pay import payments
from commander_lab.pilot.model.state import Kind, Side, State, Thing, replace


def thing(name: str, k: int = 0, **more: object) -> Thing:
    return Thing(f"p{k or abs(hash(name)) % 10000}", find(name), **more)            # type: ignore[arg-type]


def board(*things: Thing, others: tuple[Side, ...] = (), colours: str = "WUBRG") -> State:
    return State(me=Side("me", battlefield=things, library_size=50), others=others, active="me", colours=colours)


def makes(state: State, name: str) -> set[str]:
    return {"".join(sorted(m)) for s in sources(state) if s.ref.name == name for m in s.makes}


@pytest.mark.parametrize("text, said", [
    ("Add {C}{C}. Spend this mana only to cast artifact spells.", AddMana("CC", only=Filter(types=("Artifact",)), only_spells=True)),
    ("Add {C}{C}. This mana can't be spent to cast a nonartifact spell.", AddMana("CC", only=Filter(types=("Artifact",)))),
    ("Add one mana of any color. Spend this mana only to cast a creature spell of the chosen type.",
     AddMana(any=1, only=Filter(types=("Creature",), subtypes=(CHOSEN,)), only_spells=True)),
    ("Add one mana of any color. Spend this mana only to cast a legendary spell.", AddMana(any=1, only=Filter(supers=("Legendary",)), only_spells=True)),
    ("Add {R}{R}. If that mana is spent on a creature spell, it gains haste until end of turn.", AddMana("RR")),
    ("Add {C} for each charge counter on {this}.", AddMana("C", times=Counters("charge"))),
    ("Choose a color. Add an amount of mana of that color equal to your devotion to that color.", AddMana(any=Devotion(""))),
    ("Add three mana in any combination of {R} and/or {G}.", AddMana(any=3, among="RG", split=True)),
    ("For each color among permanents you control, add one mana of that color.", AddMana(any=1, among="own permanents", each=True)),
    ("Add X mana of any one color, where X is the number of creatures you control.", AddMana(any=Count(Filter(types=("Creature",))))),
])
def test_the_text(text: str, said: AddMana) -> None:
    assert mana(text) == said


@pytest.mark.parametrize("text", [
    "Add {G}{U}. Spend this mana only to cast spells with mana value 5 or greater or spells with {X} in their mana costs.",
    "Add {W}{U}{B}{R}{G}. This mana can't be spent to pay generic mana costs.",
    "Add one mana of any color. Each opponent draws a card.",
])
def test_what_is_not_understood_is_not_mana(text: str) -> None:
    assert mana(text) is None


def test_mana_for_artifacts_pays_for_nothing_else() -> None:
    state = board(thing("The Mightstone and Weakstone", 1), thing("Mishra's Workshop", 2))
    assert payments(state, cost_of("{5}"), spell=find("Myr Battlesphere"))
    assert not payments(state, cost_of("{2}"), spell=find("Kozilek, Butcher of Truth"))
    assert payments(state, cost_of("{2}"), ability_of=find("Voltaic Key"))                # the Mightstone's may


def test_what_is_over_of_it_is_not_counted_on() -> None:
    state = board(thing("Mishra's Workshop", 2))
    (pay, *_) = payments(state, cost_of("{1}"), spell=find("Voltaic Key"))
    after = paid(state, pay)
    assert after.pool == "" and after.bound == "CC"
    free = board(thing("Thran Dynamo", 3))
    (pay, *_) = payments(free, cost_of("{1}"), spell=find("Voltaic Key"))
    assert paid(free, pay).pool == "CC" and paid(free, pay).bound == ""


def test_urza_lands_need_each_other() -> None:
    tower, mine, plant = (thing(n, k) for k, n in enumerate(("Urza's Tower", "Urza's Mine", "Urza's Power Plant"), 1))
    assert makes(board(tower, mine), "Urza's Tower") == {"C"}
    assert makes(board(tower, mine, plant), "Urza's Tower") == {"CCC"}


def test_devotion_goes_to_the_colour_chosen() -> None:
    state = board(thing("Nykthos, Shrine to Nyx", 1), *(thing("Forest", k) for k in (2, 3)), thing("Llanowar Elves", 4), thing("Leyline of Abundance", 5))
    assert "GGG" in makes(state, "Nykthos, Shrine to Nyx") and not any("U" in m for m in makes(state, "Nykthos, Shrine to Nyx"))


def test_a_stone_sees_what_their_lands_can_make_and_no_more() -> None:
    them = Side("them", battlefield=(thing("Command Tower", 7), thing("Exotic Orchard", 8), thing("Island", 9)), command=(thing("Adeline, Resplendent Cathar", 10, commander=True),))
    assert makes(board(thing("Fellwar Stone", 1), others=(them,)), "Fellwar Stone") == {"W", "U"}


def test_a_pool_reflects_our_lands_colourless_too() -> None:
    state = board(thing("Reflecting Pool", 1), thing("Island", 2), thing("Ancient Tomb", 3), colours="UB")
    assert makes(state, "Reflecting Pool") == {"U", "C"}


def test_once_each_turn_is_once() -> None:
    state = board(thing("Three Tree Mascot", 1), thing("Forest", 2), thing("Forest", 3))
    assert sources(state)
    used = replace(state, used=("p1",))
    assert not [s for s in sources(used) if s.ref.name == "Three Tree Mascot"]


def test_an_enchanted_land_makes_more() -> None:
    land = thing("Forest", 1)
    assert makes(board(land, thing("Fertile Ground", 2, attached="p1")), "Forest") == {"".join(sorted("G" + c)) for c in "WUBRG"}
    assert makes(board(land, thing("Utopia Sprawl", 2, attached="p1", imprint="U")), "Forest") == {"GU"}
    assert makes(board(land, thing("Wolfwillow Haven", 2)), "Forest") == {"G"}


def test_a_planeswalkers_mana_uses_the_stack() -> None:
    assert not any(a.is_mana for a in find("Chandra, Torch of Defiance").abilities)


@pytest.mark.parametrize("name", ["Chromatic Sphere", "The Great Henge", "Grove of the Burnwillows"])
def test_what_comes_with_the_mana_is_not_forgotten(name: str) -> None:
    assert any(len(a.effects) > 1 for a in find(name).abilities)


def test_a_swamp_gives_a_black_more_with_crypt_ghast_and_a_forest_does_not() -> None:
    assert any(isinstance(x, MoreMana) and x.what.subtypes == ("Swamp",) and x.mana == "B" for x in find("Crypt Ghast").static)
    for land, made in (("Swamp", {"BB"}), ("Forest", {"G"})):
        assert makes(board(thing(land, 1), thing("Crypt Ghast", 2)), land) == made


@pytest.mark.parametrize("spell, colour", [("Llanowar Elves", "G"), ("Dark Ritual", "B"), ("Ponder", "U")])
def test_mana_from_a_trigger_comes_in_the_colour_that_is_needed(spell: str, colour: str) -> None:
    """Lotus Cobra and a land that makes nothing: the spell in hand can be paid by the trigger alone, and only in its colour."""
    s = replace(board(thing("Lotus Cobra", 1)), hand=(thing("Maze of Ith", 2), thing(spell, 3)))
    after = [settle(apply(s, a)) for a in actions(s) if a.kind is Kind.LAND]
    assert [z.pool for z in after] == [colour]
    assert all(any(a.kind is Kind.CAST and a.source.name == spell for a in actions(z)) for z in after)


def test_with_nothing_to_cast_there_is_one_colour_and_not_five() -> None:
    s = replace(board(thing("Lotus Cobra", 1), colours="BG"), hand=(thing("Maze of Ith", 2),))
    (after,) = [settle(apply(s, a)) for a in actions(s) if a.kind is Kind.LAND]
    assert after.pool in ("B", "G")


@pytest.mark.parametrize("lock, ours, theirs", [
    ("Karn, the Great Creator", {"Llanowar Elves", "Island", "Sol Ring"}, {"Llanowar Elves", "Island"}),
    ("Linvala, Keeper of Silence", {"Llanowar Elves", "Island", "Sol Ring"}, {"Sol Ring", "Island"}),
    ("Clarion Conqueror", {"Island"}, {"Island"})])
def test_a_lock_on_abilities_stops_mana_of_those_it_names(lock: str, ours: set[str], theirs: set[str]) -> None:
    """In our hands it binds the others; in theirs it binds us. Lands go on making mana, but not a land that is an artifact."""
    mine = [thing(n, k) for k, n in enumerate(("Llanowar Elves", "Island", "Sol Ring"))]
    def left(s: State) -> set[str]:
        return {x.ref.name for x in sources(s)}
    assert left(board(*mine, thing(lock, 9))) == ours
    assert left(board(*mine, others=(Side("you", battlefield=(thing(lock, 9),)),))) == theirs
    assert left(board(thing("Seat of the Synod", 1), others=(Side("you", battlefield=(thing(lock, 9),)),))) == (set() if "Sol Ring" not in theirs else {"Seat of the Synod"})


def test_a_creature_becomes_mana() -> None:
    """How much is known once we know which creature; that it is black is known before."""
    s = replace(at("Sacrifice", "Swamp|Leveler"), lands_played=1)
    a = next(a for a in actions(s) if a.source is not None and a.source.name == "Sacrifice")
    assert settle(apply(s, a)).pool.count("B") == find("Leveler").value


@pytest.mark.parametrize("creature", ["Leveler", "Llanowar Elves", "Memnite"])
def test_burnt_offering_makes_as_much_as_the_creature_cost(creature: str) -> None:
    """Runs tr-w02n p1-153, p2-257, p2-286: the pilot fell over the amount, as it did not say which creature was given up."""
    s = replace(at("Burnt Offering|Rakdos Cackler", f"Swamp|{creature}"), lands_played=1)
    ways = [a for a in actions(s) if a.source is not None and a.source.name == "Burnt Offering"]
    made = {settle(apply(s, a)).pool for a in ways}
    assert ways and {len(m) for m in made} == {find(creature).value} and set("".join(made)) <= set("BR")


def test_without_a_creature_burnt_offering_is_no_play() -> None:
    s = replace(at("Burnt Offering", "Swamp|Sol Ring"), lands_played=1)
    assert not [a for a in actions(s) if a.source is not None and a.source.name == "Burnt Offering"]


def test_high_tide_doubles_our_islands() -> None:
    s = replace(at("High Tide", "Island|Tundra|Forest"), lands_played=1)
    a = next(a for a in actions(s) if a.source is not None and a.source.name == "High Tide")
    after = settle(apply(s, a))
    makes = {m for x in sources(after) for m in x.makes}
    assert {"UU"} <= makes and "GU" not in makes and "UG" not in makes                 # the counterexample: a Forest makes no more
