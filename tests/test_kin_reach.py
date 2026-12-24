"""Above the spell that would end our win (win_search.reach, coordinator._reach, interact/ours.py): the running engine digs for an answer
while that spell waits on the stack. tr-r17 ia-fresh-01: Orim's Chant aimed at Kinnan over the first untap of Basalt Monolith."""
from __future__ import annotations

import json
from dataclasses import replace

import pytest

from commander_lab.agents.csi import win_search as W
from commander_lab.agents.csi.interact.ours import STOPPED
from tests.test_kin_r16ia import ask, pilot
from tests.test_win_exec import ROOT

ROWS = json.loads((ROOT / "tests/fixtures/kin-reach.json").read_text(encoding="utf-8"))
BEFORE = ("191", "192")


def upto(row, change=None, stack=None, legal=None, before=BEFORE):
    """What Kinnan does at ``row`` after the prompts before it."""
    ag = pilot()
    for k in before:
        ask(ag, ROWS[k])
    r = json.loads(json.dumps(ROWS[row]))
    if stack is not None:
        stack(r["observation"]["stack"])
    if legal is not None:
        legal(r["legal"]["choices"])
    return ag, ask(ag, r, change)


def position():
    """The position under the Chant, as the search has it."""
    ag, seen, real = pilot(), [], W.reach
    try:
        W.reach = lambda pos, want, at="": seen.append((pos, want)) or real(pos, want, at)
        for k in (*BEFORE, "193"):
            ask(ag, ROWS[k])
    finally:
        W.reach = real
    return seen[0]


def test_the_engine_goes_on_above_the_chant():
    _ag, d = upto("193")
    assert d.params["choice"] == "p53" and "Orim's Chant would end it" in d.rationale


def test_it_digs_for_a_card_that_draws_and_then_draws():
    ag, d = upto("211", before=(*BEFORE, "193"))
    assert d.params["choice"] == "p8" and "Thrasios" in d.rationale
    assert ask(ag, ROWS["216"]).params["choice"] == "p9"
    assert "answers in" in ask(ag, ROWS["217"]).rationale


def test_the_answer_it_finds_is_cast_at_the_chant():
    _ag, d = upto("487", before=(*BEFORE, "193", "211", "216", "217"))
    assert "cast Force of Negation -> Orim's Chant" in d.rationale


def test_an_answer_in_hand_is_the_interaction_parts():
    def hand(b):
        b["hand"][0] = {"name": "Flusterstorm", "mana_cost": "{U}", "id": "p29", "playable": True}
        next(p for p in b["battlefield"] if p["name"] == "City of Brass")["tapped"] = not blue

    def offered(c):
        c[1].update(name="Flusterstorm", mana_cost="{U}")
    blue = False                                # no blue source: the engine makes the mana for it
    assert "Flusterstorm is in hand" in upto("193", hand, legal=offered)[1].rationale
    blue = True
    _ag, d = upto("193", hand, legal=offered)
    assert d.params["choice"] == "p29" and "protect our win" in d.rationale


def test_a_chant_at_another_seat_stops_nothing():
    ag, d = upto("193", stack=lambda s: s[0].update(targets=[{"name": "Sisay", "id": "p4"}]))
    assert "would end it" not in d.rationale and STOPPED not in ag.memory.__dict__


def test_a_win_that_stands_is_not_given_up(monkeypatch):
    real = W.without
    monkeypatch.setattr(W, "without", lambda pos, item, what, ours=(): real(pos, item, "", ours))          # it changes nothing
    ag, d = upto("193")
    assert "would end it" not in d.rationale and STOPPED not in ag.memory.__dict__


def test_it_stops_at_the_interaction_limit(monkeypatch):
    from commander_lab.agents.csi import coordinator
    monkeypatch.setattr(coordinator, "budget_left", lambda *a, **k: coordinator.REACH_BUDGET - 1)
    assert "would end it" not in upto("193")[1].rationale


def test_the_same_position_twice_is_no_progress():
    ag, _d = upto("193")
    assert "would end it" not in ask(ag, ROWS["193"]).rationale


@pytest.mark.parametrize("why,change", [
    ("no draws", lambda p: setattr(p, "hate", replace(p.hate, no_draw=True))),
    ("Orcish Bowmasters", lambda p: setattr(p, "hate", replace(p.hate, draw_pain=5))),
    ("no spell may be cast", lambda p: setattr(p, "hate", replace(p.hate, spells_left=0))),
    ("no noncreature spell", lambda p: setattr(p, "hate", replace(p.hate, noncreature_left=0))),
    ("a library that is nearly gone", lambda p: setattr(p, "lib_size", W.REACH_LIBRARY)),
    ("no engine", lambda p: setattr(p, "bf", [x for x in p.bf if x.name != "Basalt Monolith"])),
])
def test_no_look_is_worth_it(why, change):
    pos, want = position()
    assert W.reach(pos, want) is not None
    q = pos.copy()
    q._src = None
    change(q)
    assert W.reach(q, want) is None, why


def test_only_cards_that_are_in_the_library_and_can_be_paid_for():
    pos, want = position()
    assert "Force of Negation" in want and "Misdirection" not in want
    assert W.reach(pos, ()) is None
    assert W.reach(pos, [n for n in want if n not in pos.lib]) is None


def test_what_is_left_once_the_object_has_resolved():
    pos, _want = position()
    q = W.without(pos, {"name": "Orim's Chant", "targets": []}, "all")
    assert (q.hate.spells_left, q.hate.noncreature_left, q.main) == (0, 0, True) and W.prove(q) is None
    mine = [{"name": "Basalt Monolith", "ability_text": "{3}: Untap Basalt Monolith."}, {"name": "Trophy Mage"}, {"name": "Finale of Devastation"}]
    under = W.without(pos, {"name": "Orim's Chant", "targets": [{"name": "Kinnan (you)", "id": "p3"}]}, "all", mine)
    assert not next(p for p in under.bf if p.name == "Basalt Monolith").tapped and "Trophy Mage" in {p.name for p in under.bf}
    hit = W.without(pos, {"name": "Counterspell", "targets": [{"name": "Trophy Mage"}]}, "", mine)
    assert not {"Trophy Mage", "Finale of Devastation"} & {p.name for p in hit.bf}
    rock = next(p for p in pos.bf if p.name == "Basalt Monolith")
    gone = W.without(pos, {"name": "Chain of Vapor", "targets": [{"id": str(rock.id)}]}, "")
    assert all(p.name != "Basalt Monolith" for p in gone.bf) and any(p.name == "Basalt Monolith" for p in pos.bf)
