"""SCS-001 creature engines (owner: lead): Ragavan, Nimble Pilferer."""
from __future__ import annotations

from tests.staple_fixtures import agent, card, cast, creature, me_player, opps, player, request, score_for, staple_recs

RAG = "Ragavan, Nimble Pilferer"


def _req(turn, opp_bf=(), step="PRECOMBAT_MAIN"):
    o = [player("Opp1", battlefield=list(opp_bf)), player("Opp2", battlefield=list(opp_bf)),
         player("Opp3", battlefield=list(opp_bf))]
    return request(me=me_player([card(RAG, id="pR")], lands=("Mountain",)), opps=o, choices=[cast(RAG, "pR")],
                   turn=turn, step=step)


def test_ragavan_is_a_strong_early_play_with_open_lanes():
    """Ragavan, Nimble Pilferer."""
    a = agent("bluefarm", extra_cards=[RAG])
    assert score_for(staple_recs(a, _req(1)), "pR") >= 5


def test_ragavan_is_barely_worth_casting_into_untapped_blockers():
    """Ragavan, Nimble Pilferer."""
    a = agent("bluefarm", extra_cards=[RAG])
    walls = [creature("Birds of Paradise", 0, 1), creature("Tymna the Weaver", 2, 2)]
    early_open = score_for(staple_recs(a, _req(1)), "pR")
    blocked = score_for(staple_recs(agent("bluefarm", extra_cards=[RAG]), _req(1, walls)), "pR")
    assert blocked < 1 < early_open


def test_opposing_ragavan_is_graded_higher_when_we_cannot_block():
    """Ragavan, Nimble Pilferer."""
    from commander_lab.agents.staple.framework import THREAT_LEVELS
    from commander_lab.agents.staple import build_registry
    adv = build_registry().get(RAG)

    class S:  # minimal state for the threat hook
        def __init__(self, blockers):
            self.view = type("V", (), {"me": type("M", (), {"battlefield": blockers})()})()

    open_ = adv.threat(S([]), "Opp1", "opp_battlefield")
    guarded_bf = [type("P", (), {"is_creature": True, "tapped": False})()]
    guarded = adv.threat(S(guarded_bf), "Opp1", "opp_battlefield")
    assert THREAT_LEVELS.index(open_.level) > THREAT_LEVELS.index(guarded.level)
    assert adv.threat(S([]), "Opp1", "opp_graveyard") is None
