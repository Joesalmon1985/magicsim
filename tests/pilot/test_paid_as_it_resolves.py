"""The engine taps what it likes for a price asked while something of ours resolves. So the mana we would use is made before."""

import pytest
from desk import fixture
from test_foreseen import upkeep

from commander_lab.pilot.execute.pilot import Pilot
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.state import Kind, PASS, replace

HARM = ("Ancient Tomb", "City of Brass", "Mana Confluence")


@pytest.mark.parametrize("field", ["Island", "Island|Swamp", "Badlands|Sol Ring", "Arcane Signet|Underground Sea"])
@pytest.mark.parametrize("harm", HARM)
@pytest.mark.parametrize("first", [True, False])
def test_what_costs_life_is_not_tapped_while_another_source_pays(field: str, harm: str, first: bool) -> None:
    _, deck, commanders = fixture("rogsi_turn3")
    pilot = Pilot("me", deck, commanders, seed="1")
    s = upkeep("Mystic Remora", f"{harm}|{field}" if first else f"{field}|{harm}")
    life, sent = s.me.life, []
    while s.stack and len(sent) < 9:
        pilot.offered = {}
        pilot._send(PASS, s)
        did = pilot.sent
        assert did is not None
        sent.append(did.action)
        s = apply(did.before, did.action)
    assert s.me.life == life
    mana = [a for a in sent if a.kind is Kind.MANA]
    if len(mana):
        assert len(mana) == 1 and mana[0].source.name != harm and sent[-1] is PASS and any(t.card.name == "Mystic Remora" for t in s.me.battlefield)
    else:
        assert not any(t.card.name == "Mystic Remora" for t in s.me.battlefield), "paid for, and the engine chose with what"


def test_a_plan_that_waits_for_it_still_waits_after_the_mana() -> None:
    from commander_lab.pilot.execute.pilot import Phase, Progress
    _, deck, commanders = fixture("rogsi_turn3")
    pilot = Pilot("me", deck, commanders, seed="1")
    s = upkeep("Mystic Remora", "Island|Swamp|Ancient Tomb")
    pilot.offered, pilot.progress = {}, Progress(Phase.ACTIVE, None, at=1)
    pilot._send(PASS, s)
    if pilot.sent.action.kind is Kind.MANA:
        assert pilot.progress.at == 0
        pilot._send(PASS, replace(pilot.sent.foreseen))
        assert pilot.sent.action is PASS
