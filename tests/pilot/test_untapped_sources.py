"""Mana that costs something else than tapping its source: the source stays as it is and can be used again."""

import pytest
from test_model import at

from commander_lab.pilot.cards.card import TABLE, cost_of
from commander_lab.pilot.cards.vocabulary import Sacrifice, TapOther, TapSelf
from commander_lab.pilot.model.move import paid, steps_of
from commander_lab.pilot.model.pay import payments
from commander_lab.pilot.model.state import Tap, replace

ODD = sorted(n for n, c in TABLE.items() if c.is_permanent and any(
    a.zone == "battlefield" and not any(isinstance(x, (TapSelf, Sacrifice)) for x in a.extra) for a in c.mana_abilities) and n != "The Cabbage Merchant")      # it taps two Foods


@pytest.mark.parametrize("name", ODD)
def test_only_what_the_cost_says_is_tapped(name: str) -> None:
    s = replace(at("Ponder", f"{name}|Rograkh, Son of Rohgahh"), pool="CC")
    other = any(isinstance(x, TapOther) for a in TABLE[name].mana_abilities for x in a.extra)
    found = [p for p in payments(s, cost_of("{R}"), limit=8) if any(isinstance(x, Tap) and x.source.name == name for x in steps_of(p)) and bool(p.tapped) == other]
    assert found
    assert {t.card.name: t.tapped for t in paid(s, found[0]).me.battlefield} == {name: False, "Rograkh, Son of Rohgahh": other}
