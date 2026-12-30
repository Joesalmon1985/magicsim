"""A win is claimed only if its finish can be played, and a loop keeps the mana that its source asks for."""

import pytest
from test_deck_sisay import CARDS, CRADLE, DECK, DEREVI, EMIEL, LANDS, LOTHO, MAGDA, RECIPES, RETURNS, SAMUT, SELVALA, SISAY, TENDER, UNTAPS, made

from commander_lab.pilot.model.state import Action, Kind, Payment, Pick, Ref, State, replace
from commander_lab.pilot.tactics import loops, riches

RITE = "Cryptolith Rite"                                 # every creature taps for one mana too


def there(*field: str, pool: str = "") -> State:
    return replace(made(CARDS, field=field), pool=pool)


@pytest.mark.parametrize(("field", "kept"), [
    ((SISAY, EMIEL, SELVALA, SAMUT, LOTHO), "{G}"),
    ((SISAY, EMIEL, SELVALA, SAMUT, LOTHO, RITE), "{G}"),                          # her free ability does not turn the loop
    ((SISAY, EMIEL, TENDER, SAMUT, LOTHO), "{0}"),
])
def test_a_loop_keeps_what_its_source_asks_for(field: tuple[str, ...], kept: str) -> None:
    assert str(loops.upkeep(there(*field), RECIPES[RETURNS])) == kept


def test_with_that_mana_the_loop_wins() -> None:
    state = there(SISAY, EMIEL, SELVALA, SAMUT, RITE, LOTHO, pool="G")
    assert riches.proven(state, DECK, RECIPES[RETURNS]) == 1.0
    assert riches.finish(state, RECIPES[RETURNS], DECK).after.won


@pytest.mark.parametrize(("lands", "wins"), [(LANDS, True), ((), False)])
def test_green_without_end_is_no_win_if_the_finish_wants_five_colours(lands: tuple[str, ...], wins: bool) -> None:
    state, r = there(SISAY, EMIEL, DEREVI, CRADLE, LOTHO, MAGDA, *lands), RECIPES[UNTAPS]
    assert riches.prospect(state, DECK, r) == 1.0, "the engine turns and its finish lies in the library"
    assert (riches.proven(state, DECK, r) == 1.0) is wins
    assert (riches.finish(state, r, DECK) is not None) is wins, "the short proof says what the whole finish says"


@pytest.mark.parametrize(("of", "mode", "tapped", "idle"), [
    (DEREVI, "0", False, True), (DEREVI, "0", True, False),
    ("Hullbreaker Horror", "1", False, False),                                    # it returns what it is aimed at: no matter whether that is tapped
])
def test_only_to_untap_what_is_untapped_is_idle(of: str, mode: str, tapped: bool, idle: bool) -> None:
    state = made(CARDS, field=(SISAY, EMIEL, CRADLE), tapped=(CRADLE,) if tapped else ())
    aim = next(t.ref for t in state.me.battlefield if t.card.name == CRADLE)
    play = Action(Kind.ACTIVATE, Ref("x", EMIEL), "blink", targets=(), payment=Payment(), picks=(Pick("target", refs=(aim,), of=of), Pick("mode", word=mode, of=of)))
    assert loops._wakes_the_wakeful(state, play) is idle
