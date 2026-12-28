"""Sisay's deck: her engines found and completed, what turns them, and the wins that wait for the planner."""

import pytest
from desk import fixture
from test_deck_hashaton import carried_out, list_of, made, wins

from commander_lab.pilot.decks import DECKS, deck_of
from commander_lab.pilot.model import apply
from commander_lab.pilot.model.actions import Wishes, actions
from commander_lab.pilot.model.rules import power
from commander_lab.pilot.model.state import Action, Kind, PASS, State, replace
from commander_lab.pilot.tactics.planner import in_order, of_recipe
from commander_lab.pilot.tactics import Aim, ahead, plans, riches

SISAY, EMIEL, DEREVI, DOOM = "Sisay, Weatherlight Captain", "Emiel the Blessed", "Derevi, Empyrial Tactician", "Mount Doom"
IORETH, MARVIN, SELVALA = "Ioreth of the Healing House", "Marvin, Murderous Mimic", "Selvala, Heart of the Wilds"
CRADLE, TENDER, SAMUT, RELIC = "Gaea's Cradle", "Bloom Tender", "Samut, Hazoret's Champion", "Relic of Legends"
LOTHO, MAGDA = "Lotho, Corrupt Shirriff", "Magda, Brazen Outlaw"
LANDS = ("Bayou", "Plateau", "Tundra", "Savannah", "Volcanic Island")          # one for each of {W}{U}{B}{R}{G}

CARDS = list_of("cedh-pod-v1/sisay.txt")
DECK = next(d for d in DECKS if d.name == "Sisay")
RECIPES = {r.name: r for r in DECK.recipes}
UNTAPS, RETURNS, TURNS = "Derevi untaps the source", "Emiel brings the source back", "Ioreth and Marvin"


def stands(state: State, name: str) -> bool:
    here = {t.card.name for t in state.me.battlefield}
    return all(here & set(group) for group in RECIPES[name].pieces)


def built(state: State, name: str) -> bool:
    """The recipe has a plan of this turn after which all its pieces are in play; each step is carried out."""
    plan = of_recipe(in_order(state), DECK, RECIPES[name])
    return plan is not None and plan.certain and stands(carried_out(state, plan.steps), name)


# ---- the engines are put together ------------------------------------------------------------------------------------
ENGINES = {
    "Sisay finds Emiel, the source is Cradle": (UNTAPS, dict(field=(SISAY, DEREVI, CRADLE, LOTHO, MAGDA, *LANDS))),
    "Sisay finds Emiel, the source is Bloom Tender": (UNTAPS, dict(field=(SISAY, DEREVI, TENDER, LOTHO, MAGDA, *LANDS))),
    "Emiel is cast, the source is Selvala": (UNTAPS, dict(hand=(EMIEL,), field=(SISAY, DEREVI, SELVALA, "Savannah", "Tundra", "Plateau", "Bayou"))),
    "a tutor finds Emiel": (UNTAPS, dict(hand=("Eladamri's Call",), field=(SISAY, DEREVI, TENDER, "Bayou", "Tundra", "Plateau", "Savannah", "Sol Ring", "Command Tower"))),
    "Emiel for Selvala with haste": (RETURNS, dict(field=(SISAY, SELVALA, SAMUT, LOTHO, *LANDS))),
    "Marvin beside Ioreth and the Relic": (TURNS, dict(field=(SISAY, IORETH, RELIC, *LANDS))),
}


@pytest.mark.parametrize("line", ENGINES)
def test_engine_is_put_together(line: str) -> None:
    name, there = ENGINES[line]
    assert built(made(CARDS, **there), name)


NEAR = {
    "her power is too low for Emiel": (RETURNS, dict(field=(SISAY, SELVALA, SAMUT, *LANDS), tapped=(SELVALA,))),
    "no red for her search": (UNTAPS, dict(field=(SISAY, DEREVI, CRADLE, LOTHO, MAGDA, "Bayou", "Savannah", "Tundra", "Tropical Island", "Underground Sea"))),
    "one mana short of her search": (UNTAPS, dict(field=(SISAY, DEREVI, SELVALA, LOTHO, MAGDA, *LANDS[:4]), tapped=(SELVALA,))),
    "creatures locked": (UNTAPS, dict(field=(SISAY, DEREVI, CRADLE, LOTHO, MAGDA, *LANDS), against=("Cursed Totem",))),
    "our search is taken": (UNTAPS, dict(field=(SISAY, DEREVI, CRADLE, LOTHO, MAGDA, *LANDS), against=("Opposition Agent",))),
    "Emiel in exile": (UNTAPS, dict(field=(SISAY, DEREVI, CRADLE, LOTHO, MAGDA, *LANDS), exile=(EMIEL,))),
}


@pytest.mark.parametrize("near", NEAR)
def test_a_near_miss_is_no_engine(near: str) -> None:
    name, there = NEAR[near]
    assert not built(made(CARDS, **there), name)


# ---- the model turns them: one turn of a loop, twice, with the source used for its cost --------------------------------
def blink(state: State, what: str, source: str, pool: str = "") -> State:
    """Emiel blinks this card and after it the source, which was tapped for the cost or for the last play, is untapped.
    ``pool``: what may be used of the floating mana."""
    kept = state.pool
    for c in pool:
        kept = kept.replace(c, "", 1)
    for a in actions(replace(state, pool=pool), Wishes(only=frozenset({EMIEL}), payments=12)):
        if a.kind is Kind.ACTIVATE and a.targets[0].name == what:
            after = settled(replace(state, pool=pool), a)
            if not any(t.tapped for t in after.me.battlefield if t.card.name == source):
                return replace(after, pool="".join(sorted(after.pool + kept)))
    raise AssertionError(f"no blink of {what} that leaves {source} untapped")


def settled(state: State, a: Action) -> State:
    state = apply(state, a)
    while state.stack:
        state = apply(state, PASS)
    assert not state.stopped, state.stopped
    return state


def board(state: State) -> list[tuple[str, bool]]:
    return sorted((t.card.name, t.tapped) for t in state.me.battlefield)


LOOPS = {
    "Derevi, Cradle with six creatures": (DEREVI, CRADLE, (LOTHO, "Birds of Paradise")),
    "Derevi, Bloom Tender with five colours": (DEREVI, TENDER, (LOTHO, MAGDA)),
    "Derevi, Selvala": (DEREVI, SELVALA, (LOTHO, MAGDA)),
    "haste, Selvala": (SELVALA, SELVALA, (LOTHO, SAMUT)),
    "haste, Bloom Tender": (TENDER, TENDER, (LOTHO, SAMUT)),
}


@pytest.mark.parametrize("loop", LOOPS)
def test_the_model_turns_the_loop(loop: str) -> None:
    what, source, more = LOOPS[loop]
    state = in_order(made(CARDS, field=(SISAY, EMIEL, *((DEREVI,) if what == DEREVI else ()), source, *more)))
    own = "G" if source == SELVALA else ""                      # what her ability costs: it floats
    sizes, boards = [len(own)], [board(state)]
    state = replace(state, pool=own)
    for _ in range(2):
        state = blink(state, what, source, own)
        sizes.append(len(state.pool))
        boards.append(board(state))
    assert boards[0] == boards[1] == boards[2]
    assert sizes[0] < sizes[1] < sizes[2]


def test_the_model_burns_the_table() -> None:
    """Mount Doom, untapped by Derevi whom Emiel blinks: six mana for each point."""
    state = in_order(made(CARDS, field=(SISAY, EMIEL, DEREVI, DOOM)))
    state = replace(state, pool="BBRRGGGG")
    for life in (39, 38):
        ping = next(a for a in actions(replace(state, pool="BR" + "G"), Wishes(only=frozenset({DOOM}), payments=12)) if a.ability == "ping")
        after = settled(replace(state, pool="BRG"), ping)
        assert [o.life for o in after.others] == [life] * 3
        state = blink(replace(after, pool="GGG"), DEREVI, DOOM, "GGG") if life == 39 else after


def test_her_power_counts_the_colours_of_the_other_legends() -> None:
    state = made(CARDS, field=(SISAY, DEREVI, LOTHO, MAGDA, "Birds of Paradise"))
    assert power(state, state.me.battlefield[0]) == 2 + 5


RECORDED = {"sisay_derevi": UNTAPS, "sisay_haste": RETURNS, "sisay_ioreth": TURNS}      # round 24, won by the old pilot on that turn


@pytest.mark.parametrize("name", RECORDED)
def test_recorded_engine_is_put_together(name: str) -> None:
    state, _, commanders = fixture(name)
    assert deck_of(tuple(commanders)) is DECK
    assert built(state, RECORDED[name])


# ---- wins ------------------------------------------------------------------------------------------------------------
LINES = {
    "Derevi, Bloom Tender, Doom in play": dict(field=(SISAY, EMIEL, DEREVI, TENDER, DOOM, LOTHO, MAGDA)),
    "Derevi, Bloom Tender, Doom in the library": dict(field=(SISAY, EMIEL, DEREVI, TENDER, LOTHO, MAGDA)),
    "Derevi, Cradle, Selvala in the library": dict(field=(SISAY, EMIEL, DEREVI, CRADLE, LOTHO, MAGDA, *LANDS)),
    "haste, Selvala": dict(field=(SISAY, EMIEL, SELVALA, SAMUT, LOTHO, *LANDS)),
    "Ioreth, Marvin, the Relic": dict(field=(SISAY, IORETH, MARVIN, RELIC, LOTHO, *LANDS)),
    "Ioreth, Marvin, Selvala": dict(field=(SISAY, IORETH, MARVIN, SELVALA, LOTHO, SAMUT, *LANDS)),
    "Derevi, the Vault, Kinnan": dict(field=(SISAY, EMIEL, DEREVI, "Kinnan, Bonder Prodigy", "Mana Vault", LOTHO, *LANDS), tapped=LANDS),
}


@pytest.mark.parametrize("line", LINES)
def test_the_loop_wins(line: str) -> None:
    assert [p for p in plans(made(CARDS, **LINES[line]), DECK) if p.aim is Aim.WIN and p.certain]


@pytest.mark.parametrize("line", LINES)
def test_a_win_begun_is_still_a_win(line: str) -> None:
    """Whatever ends a plan on its way, the rest is found again: a loop is taken up in the middle of a turn, a land that burned is woken."""
    state = made(CARDS, **LINES[line])
    steps = next(p for p in plans(state, DECK) if p.certain and p.after.won).steps
    clear = []
    for k, a in enumerate(steps):
        state = apply(state, a)
        if not state.stack and not state.won:
            clear.append((k, state))
    for k, there in (*clear[:4], *clear[4:-1:max(1, len(clear) // 3)]):
        assert any(p.certain and p.after.won for p in plans(there, DECK)), f"after step {k}: {steps[k]}"


@pytest.mark.parametrize("life", [5, 33, 80])
def test_a_finish_that_repeats_does_not_run_dry(life: int) -> None:
    """Each turn of the loop ends so that the next can begin: what its own abilities tapped stands again, whatever colours were asked for."""
    state, _, _ = fixture("sisay_ioreth")
    then = ahead.next_turn(replace(state, stack=(), pool=""), DECK)
    built = next(p.after for p in plans(then, DECK) if p.name == TURNS)                                  # type: ignore[arg-type]
    assert riches.finish(replace(built, others=tuple(replace(o, life=life) for o in built.others)), None, DECK) is not None
