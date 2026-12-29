"""The engine taps what it likes for a price asked while something of ours resolves. So the mana we would use is made before."""

import pytest
from desk import fixture
from test_foreseen import upkeep

from commander_lab.pilot.execute.pilot import Pilot
from commander_lab.pilot.model.apply import apply
from commander_lab.pilot.model.state import Kind, PASS, replace
from commander_lab.pilot.wire.answers import POOL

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


@pytest.mark.parametrize("field", ["Island", "Swamp|Ancient Tomb", "Badlands|Sol Ring"])
def test_the_mana_made_for_it_does_not_take_over_its_answer(field: str) -> None:
    """The engine's next request shows the trigger again, and memory says whose it is: it stays the one we decided for."""
    _, deck, commanders = fixture("rogsi_turn3")
    pilot = Pilot("me", deck, commanders, seed="1")
    s = upkeep("Mystic Remora", field)
    pilot.offered = {}
    pilot._send(PASS, s)
    if pilot.sent.action.kind is Kind.MANA:
        top = s.stack[0]
        voice = pilot.memory.voices[top.id]
        assert voice.kind is Kind.ANSWER and voice.source.name == top.card.name


@pytest.mark.parametrize("age", range(5))
@pytest.mark.parametrize("field", ["Swamp|Badlands|Ancient Tomb|Sol Ring|Underground Sea|Command Tower", "Ancient Tomb|City of Brass|Island|Swamp|Badlands|Underground Sea|Volcanic Island"])
def test_all_the_mana_for_a_price_is_made_before_it_is_asked(field: str, age: int) -> None:
    """Made in part, the rest was the engine's choice: at one life it tapped the land that hurts, and the game was lost."""
    _, deck, commanders = fixture("rogsi_turn3")
    pilot = Pilot("me", deck, commanders, seed="1")
    s = upkeep("Mystic Remora", field, age=age)
    s = replace(s, me=replace(s.me, life=1))
    made = 0
    for _ in range(12):
        pilot.offered = {}
        s = pilot._with_decided(s)
        said = pilot._send(PASS, s)
        if pilot.sent.action is PASS:
            break
        assert set(said["mana_plan"].split(",")) >= set(POOL.values()), "the bridge would tap a permanent before it looks at what floats"
        made += 1
        s = replace(apply(pilot.sent.before, pilot.sent.action), stack=tuple(replace(i, action=None) for i in s.stack))
    paid = any(k.word == "yes" for k in pilot.sent.before.stack[0].action.picks)
    assert len(s.pool) == (age + 1 if paid else 0) and s.me.life == 1 and bool(made) == paid
    assert paid or age, "a price of one is paid with idle mana"
