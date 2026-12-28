"""An opponent's spell is read in the light of the combinations everybody knows. Laws over all recipes, whoever holds the cards."""

import pytest
from test_model import at

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import DECKS, ENGINE, WIN
from commander_lab.pilot.model import actions
from commander_lab.pilot.model.state import Item, PASS, Ref, Side, State, Thing, replace
from commander_lab.pilot.strategy import choose
from commander_lab.pilot.tactics import Aim, plans, threat
from commander_lab.pilot.tactics.numbers import measured
from commander_lab.pilot.weights import WEIGHTS

RECIPES = [pytest.param(r, id=f"{d.name}: {r.name}") for d in DECKS for r in d.recipes if r.aim in (WIN, ENGINE) and len(r.pieces) > 1]
ORACLE = "Thassa's Oracle"
TRIGGER = next(t.effects for t in find(ORACLE).triggers)


def on_stack(name: str, *effects) -> Item:
    return Item(f"{name}{len(effects)}", find(name), False, "Rival", tuple(effects), not effects)


def facing(*stack: Item, hand: str = "", field: str = "Island|Tundra|Volcanic Island", theirs: tuple[str, ...] = (), library: int = 90,
           seat: int = 0, **side) -> State:
    """The rival sits among others; what they hold and have in the library is not shown."""
    s = at(hand, field)
    rival = Side("Rival", 40, 5, library, tuple(Thing(f"r{k}", find(n)) for k, n in enumerate(theirs)), id="rival", **side)
    rest = [Side("a", 40, 5, 90, id="a"), Side("b", 40, 5, 90, id="b")]
    return replace(s, mine=False, active="Rival", others=(*rest[:seat], rival, *rest[seat:]), stack=stack)


def used(s: State) -> set[str]:
    """The card we answer with, whatever the taste; empty: we wait."""
    offered = plans(s, DECKS[1])
    best = [offered[choose(offered, WEIGHTS.plan, r / 10, None)] for r in range(10)]
    return {p.steps[0].source.name if p.aim is Aim.ANSWER else "" for p in best}


@pytest.mark.parametrize("recipe", RECIPES)
@pytest.mark.parametrize("seat", [0, 2])
def test_the_piece_that_closes_a_combination_wins_and_the_only_answer_is_used(recipe, seat: int) -> None:
    names = [g[0] for g in recipe.pieces]
    for k, name in enumerate(names):
        if find(name).is_land:
            continue
        s = facing(on_stack(name), hand="Force of Will|Brainstorm", theirs=tuple(names[:k] + names[k + 1:]), seat=seat)
        assert threat.wins_now(s, s.stack[0]) and threat.of(s, s.stack[0]) == threat.WINS, name
        assert "uncounterable" in find(name).keywords or used(s) == {"Force of Will"}, name


@pytest.mark.parametrize("recipe", RECIPES)
def test_without_its_other_pieces_a_card_is_judged_by_itself(recipe) -> None:
    for name in (n for g in recipe.pieces for n in g):
        s = facing(on_stack(name))
        alone = threat.facts.ends_game(find(name)) and not threat.facts.wins(find(name))
        assert threat.wins_now(s, s.stack[0]) is alone and threat.of(s, s.stack[0]) >= (0 if alone else threat.facts.threat(find(name)))


def test_what_lies_in_a_graveyard_counts_only_if_something_plays_out_of_it() -> None:
    grave = tuple(Thing(f"g{k}", find(n)) for k, n in enumerate(("Lion's Eye Diamond", "Brain Freeze")))
    s = facing(on_stack("Underworld Breach"), graveyard=grave)
    assert threat.wins_now(s, s.stack[0])
    s = facing(on_stack("Basalt Monolith"), graveyard=(Thing("k", find("Kinnan, Bonder Prodigy")),))
    assert not threat.wins_now(s, s.stack[0])


@pytest.mark.parametrize("empties", ["Demonic Consultation", "Tainted Pact"])
@pytest.mark.parametrize("answer", ["Force of Will", "Flusterstorm", "Force of Negation", "An Offer You Can't Refuse"])
def test_the_library_over_the_oracles_trigger_is_the_last_moment(empties: str, answer: str) -> None:
    s = facing(on_stack(empties), on_stack(ORACLE, *TRIGGER), hand=f"{answer}|Brainstorm", theirs=(ORACLE,))
    assert used(replace(s, table_casts=2)) == {answer}


@pytest.mark.parametrize("empties", ["Demonic Consultation", "Tainted Pact"])
def test_an_answer_that_stops_the_oracle_too_lets_the_library_go(empties: str) -> None:
    """The Oracle must still come, and without her they lose; what stops only the one is used on it."""
    assert used(facing(on_stack(empties), hand="Force of Will|Brainstorm")) == {""}
    assert used(facing(on_stack(empties), hand="Force of Negation|Brainstorm")) == {"Force of Negation"}
    assert used(facing(on_stack(empties), hand="Force of Will|Brainstorm", theirs=("Cavern of Souls",))) == {"Force of Will"}
    assert used(facing(on_stack(empties), hand="Force of Will|Brainstorm", theirs=("Underworld Breach",))) == {"Force of Will"}
    assert used(facing(on_stack(ORACLE), hand="Force of Will|Brainstorm", library=0)) == {"Force of Will"}


def test_the_trigger_is_answered_when_the_library_is_gone_and_not_before() -> None:
    full, empty = (facing(on_stack(ORACLE, *TRIGGER), hand="Trickbind", theirs=(ORACLE,), library=n) for n in (80, 1))
    assert used(full) == {""} and used(empty) == {"Trickbind"}


def test_each_copy_asks_for_its_price_and_a_faint_hope_is_better_than_none() -> None:
    top = on_stack("Demonic Consultation"), on_stack(ORACLE, *TRIGGER)
    rich = facing(*top, hand="Flusterstorm", theirs=(ORACLE, "Swamp", "Swamp", "Swamp"))
    answer = [threat.replace(p, name="") for s in (replace(rich, table_casts=2), replace(rich, table_casts=4)) for p in plans(s, DECKS[1]) if p.aim is Aim.ANSWER]
    assert answer[0].features.gain < answer[1].features.gain and used(replace(rich, table_casts=2)) == {"Flusterstorm"}
    small = facing(on_stack("Brainstorm"), hand="Flusterstorm", theirs=("Swamp",) * 3)
    assert used(small) == {""}


@pytest.mark.parametrize("n", [2, 10])
def test_one_copy_of_many_is_not_the_piece_that_closes(n: int) -> None:
    theirs = ("Underworld Breach", "Lion's Eye Diamond")
    one, many = (facing(*(replace(on_stack("Brain Freeze"), id=f"f{j}") for j in range(k)), hand="Force of Will|Brainstorm", theirs=theirs) for k in (1, n))
    assert used(one) == {"Force of Will"} and not threat.wins_now(many, many.stack[0])
    assert threat.of(many, many.stack[0]) < threat.of(one, one.stack[0])
    assert n < 10 or used(many) == {""}


@pytest.mark.parametrize("n, library, last", [(10, 30, True), (10, 28, True), (10, 27, False), (10, 31, False), (1, 3, True), (1, 4, False), (4, 90, False)])
def test_the_last_copy_that_is_needed_to_end_the_game_is_stopped(n: int, library: int, last: bool) -> None:
    """Each takes three cards of ours: one less and we live, or it changes nothing."""
    copies = [replace(on_stack("Brain Freeze"), id=f"f{k}", targets=(Ref("me", "me"),)) for k in range(n)]
    s = facing(*copies, hand="Force of Will|Brainstorm").with_me(library_size=library)
    assert threat.wins_now(s, s.stack[0]) is last and (used(s) == {"Force of Will"}) is last
    others = replace(s, stack=tuple(replace(i, targets=(Ref("a", "a"),)) for i in s.stack))
    assert not threat.wins_now(others, others.stack[0])


def test_an_answer_that_costs_us_the_game_next_turn_is_none() -> None:
    lands = "Island|Tundra|Volcanic Island|Underground Sea"
    top = on_stack("Demonic Consultation"), on_stack(ORACLE, *TRIGGER)
    assert used(facing(*top, hand="Pact of Negation", field=f"{lands}|Forest", theirs=(ORACLE,))) == {"Pact of Negation"}
    assert used(facing(*top, hand="Pact of Negation", field=lands, theirs=(ORACLE,))) == {""}


def test_a_card_is_lost_once_however_often_it_is_cast() -> None:
    """A loop out of the graveyard casts the same Petal thirty times; that is no reason to rather wait than win."""
    s = at("Lotus Petal", "Island")
    cast = next(a for a in actions(s) if a.source and a.source.name == "Lotus Petal")
    crack = replace(PASS, payment=replace(PASS.payment, sacrificed=(cast.source,)))
    once, often = (measured(s, DECKS[0], s, (cast, crack) * n, False).spent for n in (1, 30))
    assert once == often == 1
