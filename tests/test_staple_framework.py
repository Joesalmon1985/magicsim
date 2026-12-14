"""SCS-001 framework tests: registry, relevant-card filtering, bands, reservations, supersession, config switch.

All scenarios are MOCKED (hand-built seat-visible requests).
"""

from __future__ import annotations

import pytest

from commander_lab.agents.staple import build_registry
from commander_lab.agents.staple.framework import BANDS
from tests.staple_fixtures import (CAT, agent, cast, card, decide, land, me_player, opps, request, score_for,
                                   staple_recs)

pytestmark = pytest.mark.skipif(not CAT.exists(), reason="catalogue not built")


def test_registry_is_indexed_and_cached():
    r1, r2 = build_registry(), build_registry()
    assert r1 is r2
    assert "Sol Ring" in r1 and r1.get("Sol Ring").card == "Sol Ring"
    assert r1.get("Not A Card") is None


def test_disabled_by_default_and_switchable():
    off = agent(scs=False)
    on = agent(scs=True)
    assert "staple" not in {s.id for s in off.specialists}
    assert "staple" in {s.id for s in on.specialists}


def test_no_relevant_card_means_no_work():
    a = agent()
    hand = [card("Island", id="h1")]
    req = request(me=me_player(hand), opps=opps(), choices=[])
    assert staple_recs(a, req) == []
    st = a.memory.__dict__["scs_stats"]
    assert st["activations"] == 0 and st["decisions"] == 1


def test_scores_are_clamped_to_bands():
    a = agent()
    hand = [card("Sol Ring", id="pS")]
    req = request(me=me_player(hand), opps=opps(), choices=[cast("Sol Ring", "pS")], turn=1)
    for r in staple_recs(a, req):
        cap = BANDS[r.features["band"]][0]
        assert abs(r.score) <= cap


def test_sol_ring_is_valued_once_superseded_specialists_drop_it():
    a = agent()
    hand = [card("Sol Ring", id="pS"), card("Island", id="pI")]
    req = request(me=me_player(hand, lands=("Island",)), opps=opps(), choices=[cast("Sol Ring", "pS")], turn=1)
    d = decide(a, req)
    contribs = d.plan.get("contributions") if isinstance(d.plan, dict) else None
    assert d.params == {"choice": "pS"}
    if contribs:
        sources = [c["specialist"] for c in contribs]
        assert "ramp" not in sources and "card_adviser" not in sources, sources
        assert "staple" in sources


def test_oracle_is_reserved_while_a_partner_is_in_the_library():
    a = agent("bluefarm")
    hand = [card("Thassa's Oracle", id="pO")]
    req = request(me=me_player(hand), opps=opps(), choices=[cast("Thassa's Oracle", "pO")])
    recs = staple_recs(a, req)
    assert score_for(recs, "pO") <= -60
    book = a.memory.__dict__["scs_book"]
    assert any("Thassa" in rid for rid in book.active)


def test_reservation_released_when_partners_are_gone():
    a = agent("bluefarm")
    hand = [card("Thassa's Oracle", id="pO")]
    req = request(me=me_player(hand), opps=opps(), choices=[cast("Thassa's Oracle", "pO")])
    staple_recs(a, req)
    gy = [card("Demonic Consultation"), card("Tainted Pact")]
    req2 = request(me=me_player(hand, graveyard=gy), opps=opps(), choices=[cast("Thassa's Oracle", "pO")], turn=13)
    recs = staple_recs(a, req2)
    book = a.memory.__dict__["scs_book"]
    assert not any("Thassa" in rid for rid in book.active)
    assert any("prerequisite failed" in r["reason"] for r in book.released)
    assert score_for(recs, "pO") > -60
