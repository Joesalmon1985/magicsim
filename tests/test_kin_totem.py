"""Hullbreaker Horror's loop under an opponent's Cursed Totem (tr-r16 ia-seen-04: in play from round 4, won on game turn 29)."""
from __future__ import annotations

import json

import pytest

from commander_lab.agents.csi import win_search as W
from tests.test_kin_r16ia import ROOT, ask, pilot

ROWS = json.loads((ROOT / "tests/fixtures/kin-totem.json").read_text(encoding="utf-8"))


def test_kinnans_extra_mana_is_no_activated_ability():
    """Hullbreaker Horror, Sol Ring and a second rock under an opponent's Cursed Totem: Sol Ring still makes three and pays for the loop,
    another spell returns the Totem, and Kinnan's ability is there again: the win of this turn."""
    p, route = found(ROWS["totem"][0])
    assert "bounce Simic Signet -> Sol Ring" in route.labels() and any(st.clear for st in route.steps) and "finish" in {st.kind for st in route.steps}


def found(row):
    """(the position, the win proved from it before the order of its first spell is looked at)."""
    seen = []
    with pytest.MonkeyPatch.context() as m:
        m.setattr(W, "way_first", lambda pos, route, again: seen.append((pos, route)) or route)
        ask(pilot(), row)
    return seen[0]


def test_the_totem_goes_back_with_the_first_spell():
    """Played on from row 85 with Sol Ring returned first, Mental Misstep countered it, Cursed Totem stayed and the turn was over."""
    d = ask(pilot(), ROWS["totem"][0])
    assert "committed: cast Simic Signet (returns a permanent);" in d.rationale and "finish Finale" in d.rationale
    pos, route = found(ROWS["totem"][0])
    got = W.way_first(pos, route, W.prove)
    assert got.steps[0].clear and W._digger_off(pos)


def test_the_order_stays_where_no_win_follows_the_other_way():
    pos, route = found(ROWS["totem"][0])
    assert W.way_first(pos, route, lambda q: None) is route and W.way_first(pos, None, W.prove) is None


def test_with_the_drum_alone_the_first_spell_starts_the_loop():
    """Without a second rock whose mana pays for a round (Simic Signet), a spell of another kind starts Sol Ring and Springleaf Drum."""
    def gone(me):
        me["hand"] = [c for c in me["hand"] if c["name"] != "Simic Signet"]
    d = ask(pilot(), ROWS["totem"][0], gone)
    assert "bounce Sol Ring -> Springleaf Drum" in d.rationale and "dig Kinnan" in d.rationale, d.rationale


def test_the_loop_under_the_totem_is_a_win_with_an_outlet_to_copy():
    """A turn later, Mirage Mirror in play and Thrasios on another board."""
    d = ask(pilot(), ROWS["totem"][1])
    assert "committed: cast Sink into Stupor -> Cursed Totem; bounce Sol Ring -> S" in d.rationale and "finish Finale" in d.rationale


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
