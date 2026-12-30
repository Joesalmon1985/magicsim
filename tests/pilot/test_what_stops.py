"""What an opponent holds is feared only for what it can do: new targets mean nothing to a spell without any, and what counters abilities counters
no spell. (Handovers one turn before the win: RogSi kept Necropotence and Mystical Tutor in hand, turn after turn, for a Deflecting Swat it had seen.)"""

from __future__ import annotations

import pytest

from commander_lab.pilot.cards import TABLE, find
from commander_lab.pilot.decks import rogsi
from commander_lab.pilot.model.state import Side, State, Thing
from commander_lab.pilot.strategy import choose
from commander_lab.pilot.tactics import facts, plans
from commander_lab.pilot.tactics.risk import stops
from commander_lab.pilot.weights import WEIGHTS



@pytest.mark.parametrize("answer,spell,aimed,yes", [
    ("Deflecting Swat", "Necropotence", 0, False), ("Deflecting Swat", "Mystical Tutor", 0, False), ("Deflecting Swat", "Brain Freeze", 1, True),
    ("Misdirection", "Brain Freeze", 1, True), ("Misdirection", "Ad Nauseam", 0, False), ("Misdirection", "Brain Freeze", 2, False),
    ("Commandeer", "Ad Nauseam", 0, True), ("Commandeer", "Thassa's Oracle", 0, False),
    ("Twincast", "Brain Freeze", 1, False), ("Flare of Duplication", "Ad Nauseam", 0, False),
    ("Force of Will", "Necropotence", 0, True), ("Flusterstorm", "Necropotence", 0, False), ("Flusterstorm", "Mystical Tutor", 0, True),
])
def test_what_an_answer_can_do(answer: str, spell: str, aimed: int, yes: bool) -> None:
    assert stops(find(answer), find(spell), aimed) is yes


def test_what_counters_abilities_only_counters_no_spell() -> None:
    only = [c for c in TABLE.values() if (a := facts.answers(c)) and all(f.ability for e in a for f in (e.what.either or (e.what,)))]
    assert not any(stops(c, find(n), k) for c in only for n in ("Necropotence", "Brain Freeze", "Thassa's Oracle") for k in (0, 1))


def played(seen: str) -> list[str]:
    """RogSi's turn with Necropotence and the mana for it, against a player who can pay for the card we saw."""
    def zone(text: str) -> tuple[Thing, ...]:
        return tuple(Thing(n, find(n), commander=n in rogsi.DECK.commanders) for n in text.split("|") if n)
    hand, here = zone("Necropotence|Windfall|Watery Grave"), zone("Badlands|Underground Sea|Blood Crypt|Mox Opal")
    theirs = Side("o0", 40, 3, 80, zone("Island|Volcanic Island|Steam Vents|Rograkh, Son of Rohgahh"), known_hand=(find(seen),) if seen else (), id="o0")
    others = (theirs, *(Side(f"o{k}", 40, 0, 80, id=f"o{k}") for k in (1, 2)))
    state = State(Side("me", 33, 3, 80, here, command=zone("|".join(sorted(rogsi.DECK.commanders))), id="me"), hand, others, round=4, active="me",
                  colours="UBR", unseen=frozenset({"Ad Nauseam", "Thassa's Oracle", "Demonic Consultation", "Underworld Breach"}))
    p = plans(state, rogsi.DECK)
    return [a.source.name for a in p[choose(p, WEIGHTS.plan, 0.5)].steps if a.source is not None]


def test_the_turn_goes_on_against_what_cannot_stop_it() -> None:
    assert "Necropotence" in played("Deflecting Swat") and "Necropotence" in played("Twincast")


def test_what_can_stop_it_is_still_feared() -> None:
    assert "Necropotence" in played("") and "Necropotence" not in played("Mana Drain")
