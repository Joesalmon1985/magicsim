"""What comes between a plan and its next step, and what cannot pay for itself. Found in XMage: Ultron's endless loop was thrown away for
the game's own "Speed" trigger, and Basalt Monolith's untap was paid with three lands because a permanent cannot pay for its own ability."""

import pytest
from test_carrying_out import LANDS, LISTS, cards, quick  # noqa: F401
from test_mend import begun
from test_unwritten import at

from commander_lab.pilot.decks import DECKS
from commander_lab.pilot.cards import find
from commander_lab.pilot.cards.vocabulary import LoseLife, Unsaid
from commander_lab.pilot.execute.send import floated_first, pays_for_itself
from commander_lab.pilot.model.actions import actions
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.legal import refused
from commander_lab.pilot.model.state import Item, Kind, PASS, replace

SIX = [d for d in DECKS if d.name in LISTS]


def trigger(k: int, *effects, mine: bool = True) -> Item:
    return Item(f"s{k}", find("Sol Ring"), mine, "" if mine else "you", effects, is_spell=False, trigger=True)


@pytest.mark.parametrize("deck", SIX, ids=lambda d: d.name)
@pytest.mark.parametrize("many", (1, 2))
def test_a_trigger_nobody_reads_resolves_and_the_plan_goes_on(deck, many: int) -> None:
    pilot, there, _ = begun(deck)
    at_step = pilot.progress.at
    for left in range(many, 0, -1):
        pilot._priority(replace(there, stack=tuple(trigger(k, Unsaid("increase your speed by 1")) for k in range(left))))
        assert pilot.sent.action is PASS and pilot.progress.at == at_step
    pilot._priority(there)
    assert pilot.record.kind == "step" and pilot.progress.at == at_step + 1 and not pilot.counts.broken


def test_but_not_if_it_takes_what_the_plan_needs() -> None:
    """What the trigger did is seen when it has resolved: with everything tapped the plan ends."""
    pilot, there, _ = begun(SIX[0])
    pilot._priority(replace(there, stack=(trigger(0, Unsaid("tap all your lands")),)))
    spent = replace(there, me=replace(there.me, battlefield=tuple(replace(t, tapped=True) for t in there.me.battlefield)))
    pilot._priority(spent)
    assert pilot.record.kind == "plan" and pilot.counts.broken


def test_what_an_opponent_puts_there_is_thought_about() -> None:
    pilot, there, _ = begun(SIX[0])
    assert not pilot._comes_between(replace(there, stack=(trigger(0, LoseLife(1), mine=False),)))


def untap(field: str):
    s = at(field)
    return s, next(a for a in actions(s) if a.kind is Kind.ACTIVATE and a.source.name.endswith("Monolith"))


def test_a_monolith_makes_its_mana_before_it_untaps_itself() -> None:
    s, play = untap("Kinnan, Bonder Prodigy|Basalt Monolith")
    assert pays_for_itself(play)
    steps = floated_first(play, s)
    assert [a.kind for a in steps] == [Kind.MANA, Kind.ACTIVATE] and not pays_for_itself(steps[-1])
    for a in (*steps, PASS):
        assert not refused(s, a)
        s = apply(s, a)
    assert len(s.pool) == 1 and not any(t.tapped for t in s.me.battlefield)


def test_what_others_pay_for_is_sent_as_it_is() -> None:
    s, play = untap("Basalt Monolith|Sol Ring|Ancient Tomb")
    others = next((a for a in actions(s) if a.kind is Kind.ACTIVATE and not pays_for_itself(a) and a.source == play.source), None)
    assert others is None or not any(x.kind is Kind.MANA and x.source == play.source for x in floated_first(others, s))
