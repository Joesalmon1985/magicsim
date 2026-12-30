"""An opponent's optional tax in the middle of a winning plan. A Hashaton that had the win paid {1} for a Rhystic Study with the Fellwar Stone the win
was to be paid with (tr-s10-r25-ia-fresh-10-a-w1), and passed. A tax is paid only while the win stays safe; otherwise they draw."""

import pytest
from test_carrying_out import LANDS, SPENDER, after, cards, made
from test_mend import SIX, tapped

from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.vocabulary import Draw
from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.execute.pilot import Phase, Pilot, Progress
from commander_lab.pilot.model.state import Item, State, replace
from commander_lab.pilot.tactics import Aim, Plan
from commander_lab.pilot.wire import answers as w
from commander_lab.pilot.wire.prompts import Ask, Prompt, Topic

STUDY = Item("s1", find("Rhystic Study"), mine=False, owner="o", effects=(Draw(1, may=True, unless_paid="{1}"),), is_spell=False)
PIERCE = Item("s2", find("Spell Pierce"), mine=False, owner="o")
ASKED = Prompt(Ask.YES_NO, Topic.PAY_TAX, names=frozenset({"Rhystic Study"}), cost="{1}")


def on_the_way(deck, wins: bool, by: Item) -> tuple[Pilot, State]:
    """Sol Ring is cast, somebody asks for mana, and the spender is still to come."""
    state = made(cards(deck.name), hand=("Sol Ring", SPENDER), field=LANDS)
    steps, there = after(state, "Sol Ring")
    rest, end = after(there, SPENDER)
    pilot = Pilot(state.me.name, cards(deck.name), deck.commanders, "a seed")
    pilot.progress = Progress(Phase.ACTIVE, Plan(Aim.WIN if wins else Aim.DEVELOP, "a plan", (*steps, *rest), replace(end, won=wins), True), len(steps), there)
    return pilot, replace(there, stack=(by,))


@pytest.mark.parametrize("deck", SIX, ids=lambda d: d.name)
def test_the_mana_of_a_win_is_not_given_away(deck) -> None:
    pilot, state = on_the_way(deck, True, STUDY)
    assert pilot._question(ASKED, state) == w.NO


@pytest.mark.parametrize(("wins", "by"), [(False, STUDY), (True, PIERCE)], ids=["no win at stake", "our spell would be countered"])
def test_otherwise_it_is_paid(wins: bool, by: Item) -> None:
    pilot, state = on_the_way(DECKS[0], wins, by)
    assert pilot._question(ASKED, state) == w.YES


def test_paid_when_the_rest_of_the_win_costs_nothing() -> None:
    pilot, state = on_the_way(DECKS[0], True, STUDY)
    pilot.progress.at = len(pilot.progress.plan.steps)
    assert pilot._question(ASKED, state) == w.YES
    assert pilot._question(ASKED, tapped(state, {t.id for t in state.me.battlefield})) == w.NO, "but not with nothing to pay with"
