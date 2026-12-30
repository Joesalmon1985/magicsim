"""What keeps opponents from casting counts in the risk of a win, and is played before it.

tr-s10-s03-ia-fresh-16-b-w1: a Blue Farm held Grand Abolisher, Rain of Filth and a certain win with Underworld Breach. It cast the Breach bare, and that was
countered: a win behind the Abolisher was reckoned as risky as one without."""

import pytest
from test_carrying_out import cards
from test_deck_hashaton import made

from commander_lab.pilot.cards import find
from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.model.state import State, replace
from commander_lab.pilot.strategy import choose, inclined
from commander_lab.pilot.tactics import Plan, plans, risk, shield

DECK = next(d for d in DECKS if d.name == "Blue Farm")
WIN = ("Thassa's Oracle", "Demonic Consultation")
THREE = ("Tundra", "Underground Sea", "Scrubland")
FIVE = (*THREE, "Badlands", "Plateau")
COUNTER = "Force of Will"


def table(hand: tuple[str, ...], field: tuple[str, ...], held: int = 4, against: tuple[str, ...] = ()) -> State:
    state = made(cards("BlueFarm"), hand=hand, field=field, against=against)
    return replace(state, others=tuple(replace(o, hand_size=held) for o in state.others))


def chosen(state: State) -> Plan:
    offered = plans(state, DECK)
    return offered[choose(offered, inclined(DECK.style), 0.0)]


def names(p: Plan) -> list[str]:
    return [a.source.name for a in p.steps if a.source is not None]


@pytest.mark.parametrize("card", ["Silence", "Grand Abolisher"])
def test_the_shield_comes_before_the_win(card: str) -> None:
    p = chosen(table((*WIN, card), FIVE))
    assert p.certain and p.after.won and p.features.risk == 0.0
    assert names(p)[0] == card


def test_one_that_is_given_up_from_play() -> None:
    p = chosen(table(WIN, (*THREE, "Ranger-Captain of Eos")))
    assert p.after.won and p.features.risk == 0.0 and names(p)[0] == "Ranger-Captain of Eos"


def test_one_that_stands_needs_no_play() -> None:
    p = chosen(table(WIN, (*THREE, "Grand Abolisher")))
    assert p.after.won and p.features.risk == 0.0 and "Grand Abolisher" not in names(p)


def test_no_mana_for_it() -> None:
    """The win alone takes all three lands: it is offered with its risk, and no win is lost for the shield."""
    offered = plans(table((*WIN, "Silence"), THREE), DECK)
    wins = [p for p in offered if p.after.won]
    assert wins and all(p.features.risk > 0.0 and "Silence" not in names(p) for p in wins)


def test_nobody_to_fear() -> None:
    """Against empty hands the shield stays in ours."""
    p = chosen(table((*WIN, "Silence"), FIVE, held=0))
    assert p.after.won and "Silence" not in names(p)


def test_theirs_does_not_shield_us() -> None:
    state = table(WIN, THREE, against=("Grand Abolisher",))
    assert not any(shield.silent(state, o, 3) for o in state.others)


def test_an_answer_we_know_of() -> None:
    state = table(WIN, THREE, against=("Island",))
    state = replace(state, others=(replace(state.others[0], known_hand=(find(COUNTER),)), *state.others[1:]))
    oracle = find("Thassa's Oracle")
    assert risk.known_answers(state, oracle)
    behind = replace(state, me=replace(state.me, battlefield=(*state.me.battlefield, *table((), ("Grand Abolisher",)).me.battlefield)))
    assert not risk.known_answers(behind, oracle)


def test_a_tax_shuts_out_who_cannot_pay() -> None:
    """Defense Grid: three more in our turn."""
    state = table((), ("Tundra",))
    grid = replace(state.me.battlefield[0], id="grid", card=find("Defense Grid"))
    state = replace(state, me=replace(state.me, battlefield=(*state.me.battlefield, grid)))
    assert shield.silent(state, state.others[0], 2) and not shield.silent(state, state.others[0], 3)
