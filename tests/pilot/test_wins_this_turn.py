"""Long chains that win this turn, as the old pilot found them: mana before an untap, a loan of our own creature, haste first."""

from __future__ import annotations

import pytest
from test_deck_hashaton import carried_out, list_of, made

from commander_lab.pilot.decks import sisay
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.state import Action, Kind, PASS, State, replace
from commander_lab.pilot.tactics import riches
from commander_lab.pilot.tactics.floated import floats, in_haste
from commander_lab.pilot.tactics.planner import in_order, of_recipe
from commander_lab.pilot.tactics.search import Goal, by_steps

SISAY, TYVAR, SHANG, BIRDS = "Sisay, Weatherlight Captain", "Tyvar, Jubilant Brawler", "Shang-Chi, Master of Kung Fu", "Birds of Paradise"
SELVALA, SCEPTER, IORETH, MARVIN = "Selvala, Heart of the Wilds", "Loki's Scepter", "Ioreth of the Healing House", "Marvin, Murderous Mimic"
CARDS = list_of("cedh-pod-v1/sisay.txt")
RECIPES = {r.name: r for r in sisay.DECK.recipes}
LOOP = RECIPES["Ioreth and Marvin"]


def wins_with(state: State) -> list[str]:
    """The engines that win this turn; each plan is carried out, step by step."""
    out = []
    for r in sisay.DECK.recipes:
        if r.loop and (plan := of_recipe(replace(in_order(state), memo={}), sisay.DECK, r)) is not None and riches.prospect(plan.after, sisay.DECK, r) == 1.0:
            assert riches.prospect(carried_out(state, plan.steps), sisay.DECK, r) == 1.0
            out.append(r.name)
    return out


# ---- mana before an untap ----------------------------------------------------------------------------------------------
def floated(state: State) -> set[str]:
    return {a.source.name for a in floats(state, Wishes()) if a.source is not None}


def test_a_source_is_tapped_before_tyvar_untaps_it() -> None:
    state = made(CARDS, field=(TYVAR, BIRDS, "Bayou"))
    assert floated(state) == {BIRDS}                                      # a creature: he untaps no land
    tap = next(iter(floats(state, Wishes())))
    after = carried_out(state, (tap,))
    use = next(a for a in actions(after, Wishes(only=frozenset({TYVAR}))) if a.kind is Kind.ACTIVATE and a.ability == "untap")
    then = carried_out(after, (use, PASS))
    assert len(then.pool) == 1 and not next(t for t in then.me.battlefield if t.card.name == BIRDS).tapped


@pytest.mark.parametrize("there", [
    dict(field=(BIRDS, "Bayou")),                                         # nothing untaps it
    dict(field=(TYVAR, BIRDS, "Bayou"), tapped=(BIRDS,)),                 # it is tapped already
    dict(field=(TYVAR, "Bayou", "Sol Ring")),                             # no creature makes mana
])
def test_and_only_then(there: dict) -> None:
    assert floated(made(CARDS, **there)) == set()


# ---- a loan of our own creature -----------------------------------------------------------------------------------------
def lent(state: State) -> set[str]:
    return {r.name for a in actions(state, Wishes(only=frozenset({SCEPTER}))) if a.kind is Kind.CAST for p in a.picks for r in p.refs}


def test_the_scepter_wakes_our_own_source() -> None:
    state = made(CARDS, hand=(SCEPTER,), field=(SELVALA, "Lotho, Corrupt Shirriff", "Plateau", "Taiga", "Bayou"), tapped=(SELVALA,))
    assert SELVALA in lent(state)
    cast = next(a for a in actions(state, Wishes(only=frozenset({SCEPTER}))) if a.kind is Kind.CAST and any(r.name == SELVALA for p in a.picks for r in p.refs))
    after = carried_out(state, (cast, PASS, PASS))
    ours = [t for t in after.me.battlefield if t.card.name == SELVALA]
    assert len(ours) == 1 and not ours[0].tapped and not ours[0].until


def test_no_loan_of_one_that_stands_ready_or_makes_nothing() -> None:
    state = made(CARDS, hand=(SCEPTER,), field=(SELVALA, "Lotho, Corrupt Shirriff", "Plateau", "Taiga", "Bayou"))
    assert not {SELVALA, "Lotho, Corrupt Shirriff"} & lent(state)


# ---- a loop whose source is tapped ----------------------------------------------------------------------------------------
def test_a_loop_begins_with_what_untaps_its_source() -> None:
    state = made(CARDS, field=(SISAY, SHANG, SELVALA, IORETH, MARVIN, "Taiga", "Bayou"), tapped=(SELVALA,))
    assert riches.prospect(state, sisay.DECK, LOOP) == 1.0


def test_but_not_if_all_of_it_is_tapped() -> None:
    state = made(CARDS, field=(SISAY, SHANG, SELVALA, IORETH, MARVIN, "Taiga", "Bayou"), tapped=(SELVALA, IORETH, MARVIN))
    assert riches.prospect(state, sisay.DECK, LOOP) == 0.0


# ---- haste is a piece of a win this turn -------------------------------------------------------------------------------------
def test_haste_is_wanted_first() -> None:
    state = made(CARDS, field=(SISAY, BIRDS, "Bayou", "Command Tower"))
    assert SHANG in in_haste(state, LOOP).pieces[0] and in_haste(state, LOOP).pieces[1:] == LOOP.pieces


@pytest.mark.parametrize("there", [
    dict(field=(SISAY, SHANG, "Bayou")),                                  # it is there
    dict(field=(SISAY, SELVALA, IORETH, MARVIN, "Bayou")),                # nobody has to wait
])
def test_haste_is_no_piece_where_it_changes_nothing(there: dict) -> None:
    assert in_haste(made(CARDS, **there), LOOP) == LOOP


# ---- the chains themselves ------------------------------------------------------------------------------------------------
LANDS = ("Bayou", "Mana Confluence", "Otawara, Soaring City", "Forbidden Orchard")
CHAINS = {
    "Tyvar untaps the Birds, then five searches": dict(hand=("Taiga",), field=(SISAY, TYVAR, "Spider-Woman, Stunning Savior", BIRDS, *LANDS)),
    "Selvala, then Marvin beside Ioreth": dict(hand=("Taiga",), field=(SISAY, SHANG, IORETH, "City of Brass", "Forbidden Orchard", "Tundra", "Underground Sea")),
}


@pytest.mark.parametrize("name", CHAINS)
def test_the_chain_is_found(name: str) -> None:
    assert wins_with(made(CARDS, **CHAINS[name]))


@pytest.mark.parametrize("there", [
    dict(hand=("Taiga",), field=(SISAY, "Spider-Woman, Stunning Savior", BIRDS, *LANDS)),                                                 # without Tyvar
    dict(hand=("Taiga",), field=(SISAY, TYVAR, "Spider-Woman, Stunning Savior", BIRDS, *LANDS), against=("Cursed Totem",)),               # no ability of a creature
    dict(field=(SISAY, SHANG, "City of Brass", "Tundra", "Underground Sea")),                                             # too little mana
])
def test_no_win_is_seen_where_there_is_none(there: dict) -> None:
    assert not wins_with(made(CARDS, **there))


def test_the_search_ends_at_its_limit() -> None:
    state = made(CARDS, **CHAINS["Tyvar untaps the Birds, then five searches"])
    goal = Goal(done=lambda s: False, left=lambda s: 0.0, wishes=Wishes())
    assert by_steps(state, goal, tries=5) == [] and goal.cut == [True]
