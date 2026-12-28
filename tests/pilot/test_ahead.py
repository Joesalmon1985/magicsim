"""Our next turn counts: a win we can make then is seen, prepared for, and not given away."""

from itertools import product

import pytest

from commander_lab.pilot.decks import rogsi
from commander_lab.pilot.model.state import State, Thing, replace
from commander_lab.pilot.cards import TABLE, find
from commander_lab.pilot.cards import vocabulary as v
from commander_lab.pilot.strategy.choose import choose, inclined
from commander_lab.pilot.tactics import ahead, facts
from commander_lab.pilot.tactics.planner import plans
from commander_lab.pilot.tactics.value import value
from test_wanted import position

LANDS = ("Underground Sea", "Volcanic Island", "Badlands", "Watery Grave")
PIECES = ("Demonic Consultation", "Thassa's Oracle")
SEARCHES = ("Vampiric Tutor", "Imperial Seal", "Mystical Tutor", "Demonic Tutor", "Diabolic Intent")


def best(state: State):                                                                # type: ignore[no-untyped-def]
    found = plans(state, rogsi.DECK)
    return found[choose(found, inclined(rogsi.DECK.style), 0.0)]


@pytest.mark.parametrize("held, search", [(h, s) for h, s in product(PIECES, SEARCHES) if (h, s) != (PIECES[0], "Mystical Tutor")])
def test_the_last_piece_is_fetched_and_wins_next_turn(held: str, search: str) -> None:
    """Too little mana to win now, enough next turn: whichever piece is missing and wherever the search puts it."""
    board = LANDS[:3] if search != "Diabolic Intent" else (*LANDS[:3], "Hexing Squelcher")
    state, deck = position((held, search), board, lands_played=1)
    plan = best(state)
    assert 0.4 < plan.features.wins_next < 1.0 and search in str(plan.steps[0]) + str(plan.steps[-2])
    then = ahead.next_turn(plan.after, deck)
    assert then is not None and any(p.certain and p.after.won for p in plans(then, deck))


def test_a_win_of_next_turn_is_not_given_away() -> None:
    """All we need but one land drop: new cards would cost us the win, so we wait or do something else."""
    state, _ = position((*PIECES, "Wheel of Fortune", "Underground Sea"), ("Underground Sea", "Badlands", "Sol Ring"), lands_played=1)
    plan = best(state)
    assert 0.4 < plan.features.wins_next < 1.0 and "Wheel of Fortune" not in str(plan.steps)


def test_next_turn_as_the_rules_have_it() -> None:
    state, deck = position(tuple(rogsi.DECK.recipes[1].pieces[k][0] for k in range(3)) + ("Island",) * 7, ("Mana Vault", "Underground Sea"), lands_played=1)
    tapped = replace(state, top=("Dark Ritual",), pool="C", me=replace(state.me, battlefield=tuple(replace(t, tapped=True) for t in state.me.battlefield)))
    then = ahead.next_turn(tapped, deck)
    assert then is not None and len(then.hand) == 8 and "Dark Ritual" in {t.card.name for t in then.hand} and not then.pool
    assert {t.card.name for t in then.me.battlefield if t.tapped} == {"Mana Vault"} and then.me.life == state.me.life - 1
    necro = replace(tapped, me=replace(tapped.me, battlefield=(*tapped.me.battlefield, Thing("n", find("Necropotence")))))
    then = ahead.next_turn(necro, deck)
    assert then is not None and len(then.hand) == 7 and then.me.library_size == state.me.library_size


def test_seven_new_cards_are_a_chance() -> None:
    """A dead hand is given for a new one."""
    state, _ = position(("Wheel of Fortune", "Red Elemental Blast", "Pyroblast"), ("Badlands", "Volcanic Island", "Sol Ring", "Arcane Signet"), lands_played=1)
    assert any("Wheel of Fortune" in str(a) for a in best(state).steps)


def test_the_more_can_happen_until_then_the_less_it_is_worth() -> None:
    state, _ = position((*PIECES, "Underground Sea"), ("Underground Sea", "Badlands"), lands_played=1)
    alone = replace(state, others=state.others[:1])
    assert 0.0 < best(state).features.wins_next < best(alone).features.wins_next < 1.0


@pytest.mark.parametrize("draw", [0.0, 0.3, 0.6, 0.99])
def test_what_is_a_little_better_than_waiting_is_done(draw: float) -> None:
    """A draw of the seed decides between ways to play, not whether we use our mana: floating mana is lost."""
    state, _ = position(("Fellwar Stone",), ("Badlands",), lands_played=1)
    state = replace(state, pool="BBB", me=replace(state.me, battlefield=tuple(replace(t, tapped=True) for t in state.me.battlefield)))
    found = plans(state, rogsi.DECK)
    assert "Fellwar Stone" in str(found[choose(found, inclined("even"), draw)].steps)


@pytest.mark.parametrize("name", [n for n in sorted(TABLE) if any(tr.when in (v.UPKEEP, v.DRAW_STEP) and tr.who == v.YOU and any(isinstance(e, (v.LoseLife, v.Damage)) for e in tr.effects)
                                                            for tr in find(n).triggers)])
def test_life_our_own_permanent_takes_before_next_turn_is_seen(name: str) -> None:
    """Whatever the card is and however it counts (a number, its counters, tapped): with no more life than it takes the next turn never comes."""
    state, deck = position((), LANDS[:2])
    thing = Thing("own", find(name), tapped=True, counters=(("burden", 3),))
    there = replace(state, me=replace(state.me, battlefield=(*state.me.battlefield, thing)))
    takes = facts.hurts(thing)
    assert takes > 0
    assert ahead.next_turn(replace(there, me=replace(there.me, life=takes)), deck) is None
    after = ahead.next_turn(replace(there, me=replace(there.me, life=takes + 1)), deck)
    assert after is not None and after.me.life == 1
    assert value(replace(there, me=replace(there.me, life=takes)), deck) < value(replace(there, me=replace(there.me, life=takes + 1)), deck) - 5
