"""Cards that belong together draw each other in a deck without recipes: and only there, and only if the list has them all."""

from __future__ import annotations

from commander_lab.pilot.decks import DECKS, deck_from
from commander_lab.pilot.decks.together import known, of_list
from commander_lab.pilot.model.state import replace
from commander_lab.pilot.tactics.goodturn import develop
from commander_lab.pilot.tactics.value import value
from commander_lab.pilot.tactics.wanted import wanted

from test_wanted import position

BLOOD, BOND = "Exquisite Blood", "Sanguine Bond"


def test_whole_or_not_at_all() -> None:
    assert [c.name for c in of_list({BLOOD, BOND, "Forest"})] == ["exquisite-sanguine"]
    assert not of_list({BLOOD, "Forest"})


def test_how_far_on() -> None:
    [c] = of_list({BLOOD, BOND, "Vito, Thorn of the Dusk Rose"})
    assert c.part(frozenset()) == c.part(frozenset({BLOOD})) == c.part(frozenset({BOND, "Vito, Thorn of the Dusk Rose"})) == 0.0
    assert c.part(frozenset({BLOOD, BOND})) == 1.0


def test_every_piece_is_named_once_and_the_six_are_untouched() -> None:
    assert len({n for n, _, _ in known()}) == len(known())
    assert not any(d.together for d in DECKS)


def drains(hand: tuple[str, ...], board: tuple[str, ...], unseen: set[str], whole: bool = True):
    state = replace(position(hand, board)[0], unseen=frozenset(unseen))
    return state, deck_from(("Nobody",), {*hand, *board, *unseen} if whole else {*hand, *board})


def test_a_search_looks_for_the_other_half() -> None:
    others = {BOND, "Phyrexian Arena", "Grave Titan", "Swamp", "Forest", "Beast Within"}
    state, deck = drains(("Demonic Tutor",), (BLOOD, "Swamp", "Swamp"), others)
    assert BOND in wanted(state, deck)
    alone, bare = drains(("Demonic Tutor",), ("Swamp", "Swamp"), others)
    assert not bare.together and value(state, deck) >= value(state, bare)


def test_both_in_play_are_better_than_one_and_in_hand() -> None:
    held, deck = drains((BLOOD, BOND), ("Swamp",) * 5, {"Forest"})
    one, _ = drains((BLOOD,), ("Swamp",) * 5 + (BOND,), {"Forest"})
    both, _ = drains((), ("Swamp",) * 5 + (BLOOD, BOND), {"Forest"})
    bare = deck_from(("Nobody",), {"Forest"})
    assert value(both, deck) - value(both, bare) > value(one, deck) - value(one, bare) >= value(held, deck) - value(held, bare) > 0


def test_the_second_half_is_cast_before_another_card_of_that_cost() -> None:
    state, deck = drains((BOND, "Gray Merchant of Asphodel"), ("Swamp",) * 5 + (BLOOD,), {"Forest"})
    plan = develop(state, deck)
    assert plan is not None
    names = {t.id: t.card.name for t in state.hand}
    cast = [names[a.source.id] for a in plan.steps if a.kind.name == "CAST"]
    assert cast == [BOND]
