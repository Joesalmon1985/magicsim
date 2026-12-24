"""Hullbreaker Horror's loop under an opponent's Cursed Totem (tr-r16 ia-seen-04: in play from round 4, won on game turn 29)."""
from __future__ import annotations

import json

from tests.test_kin_r16ia import ROOT, ask, pilot

ROWS = json.loads((ROOT / "tests/fixtures/kin-totem.json").read_text(encoding="utf-8"))


def test_kinnans_extra_mana_is_no_activated_ability():
    """Hullbreaker Horror, Sol Ring and Springleaf Drum under an opponent's Cursed Totem: Sol Ring still makes three, the first spell
    starts the loop, another one returns the Totem, and Kinnan's ability is there again."""
    d = ask(pilot(), ROWS["totem"][0])
    assert d.params["choice"] == "p272" and "bounce Sol Ring -> Springleaf Drum; cast Mirage Mirror (returns a permanent); dig Kinnan" in d.rationale


def test_the_loop_under_the_totem_is_a_win_with_an_outlet_to_copy():
    """A turn later, Mirage Mirror in play and Thrasios on another board."""
    d = ask(pilot(), ROWS["totem"][1])
    assert "cast Sink into Stupor -> Cursed Totem; bounce Sol Ring -> Springleaf Drum; activate Mirage Mirror -> Thrasios" in d.rationale


def test_a_card_of_the_running_loop_does_not_clear_the_way():
    """Without the spell that takes the Totem itself, only Force of Negation is left in hand: nothing starts the loop."""
    def gone(me):
        me["hand"] = [c for c in me["hand"] if c["name"] != "Sink into Stupor"]
    d = ask(pilot(), ROWS["totem"][1], gone)
    assert "returns a permanent" not in d.rationale and "committed win" not in d.rationale


def test_without_the_bounce_creature_there_is_no_loop():
    def gone(me):
        me["battlefield"] = [p for p in me["battlefield"] if p["name"] != "Hullbreaker Horror"]
    assert "bounce" not in ask(pilot(), ROWS["totem"][1], gone).rationale
